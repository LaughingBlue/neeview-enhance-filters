#!/usr/bin/env python3
"""Convert an ncnn image-restoration model (.param/.bin) to a NeeView effect (FORMAT v1).

Supports the layer types the OpenComic AI models use: Compact (SRVGGNetCompact) and MoSRV2,
including the pixel-unshuffle ("-ps") variant. Any other layer or parameter is an error.

Lowering:
  - Every tensor is stored in RGBA16F (or RGBA32F) textures, four channels per texture.
  - A convolution becomes one or more compute passes (at most 8 output textures and
    MAX_WEIGHTS fp16 weights each). Bias, activation (PReLU, Mish, ...), a following per-channel
    scale (MemoryData) and residual add are fused; so is a channel LayerNorm on its input
    (Permute + LayerNorm + Permute) and a pixel-unshuffle (Reorg) of the image.
  - Point-wise layers (Mish, BinaryOp) and depthwise convolutions are fused into the passes that
    materialize their result.
  - PixelShuffle + Interp(image) + add become the final pass that writes OUTPUT.
Weights (--weights):
  icb      fp16 bit patterns packed two per uint in a constant array, unpacked in the shader
           (exact; small source; loops over the kernel taps)
  literal  weights written as float literals in unrolled code (exact; large source)

Usage:
    python -I convert_ncnn.py MODEL.param OUT.hlsl [--desc TEXT] [--when EXPR] [--source TEXT] [--notice TEXT ...]
                              [--weights icb|literal] [--storage 16|32]
"""

import argparse
import hashlib
import os
import struct
import sys

import numpy as np

FP16_TAG = 0x01306B47
MAX_WEIGHTS = 32000          # fp16 weights per pass (the immediate constant buffer holds 4096 uint4)
MAX_OUTPUT_TEXTURES = 8      # UAVs per compute pass in cs_5_0


# ---------------------------------------------------------------- ncnn files

class Layer:
    def __init__(self, type_, name, bottoms, tops, params, arrays):
        self.type, self.name, self.bottoms, self.tops = type_, name, bottoms, tops
        self.params, self.arrays = params, arrays
        self.weights = {}

    def p(self, key, default=None):
        return self.params.get(key, default)


def number(text):
    return float(text) if any(c in text for c in ".eE") else int(text)


def parse_param(path):
    with open(path, encoding="ascii") as f:
        lines = [l for l in f.read().split("\n") if l.strip()]
    if lines[0].strip() != "7767517":
        raise ValueError("not an ncnn .param file")
    count = int(lines[1].split()[0])
    layers = []
    for line in lines[2:]:
        parts = line.split()
        nb, nt = int(parts[2]), int(parts[3])
        params, arrays = {}, {}
        for item in parts[4 + nb + nt:]:
            key, value = item.split("=", 1)
            key = int(key)
            if key <= -23300:
                values = value.split(",")
                arrays[-key - 23300] = [number(v) for v in values[1:1 + int(values[0])]]
            else:
                params[key] = number(value)
        layers.append(Layer(parts[0], parts[1], parts[4:4 + nb], parts[4 + nb:4 + nb + nt], params, arrays))
    if len(layers) != count:
        raise ValueError(f"layer count {len(layers)} != header {count}")
    return layers


class ModelBin:
    def __init__(self, data):
        self.data, self.pos = data, 0

    def tagged(self, count):
        """Weight data with a storage tag. Returns fp16 bit patterns (uint16)."""
        tag = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        if tag == FP16_TAG:
            bits = np.frombuffer(self.data, "<u2", count, self.pos).copy()
            self.pos += (count * 2 + 3) & ~3
            return bits
        if tag == 0:
            values = np.frombuffer(self.data, "<f4", count, self.pos)
            self.pos += count * 4
            print("warning: fp32 weights rounded to fp16", file=sys.stderr)
            return values.astype(np.float16).view(np.uint16)
        raise ValueError(f"unsupported weight storage tag 0x{tag:08x}")

    def raw(self, count):
        values = np.frombuffer(self.data, "<f4", count, self.pos).copy()
        self.pos += count * 4
        return values


def load_weights(layers, data):
    mb = ModelBin(data)
    for l in layers:
        if l.type in ("Convolution", "ConvolutionDepthWise"):
            l.weights["w"] = mb.tagged(l.p(6))
            if l.p(5, 0):
                l.weights["b"] = mb.raw(l.p(0))
        elif l.type == "PReLU":
            l.weights["slope"] = mb.raw(l.p(0, 1))
        elif l.type == "LayerNorm":
            if l.p(2, 1):
                l.weights["gamma"] = mb.raw(l.p(0))
                l.weights["beta"] = mb.raw(l.p(0))
        elif l.type == "MemoryData":
            l.weights["data"] = mb.raw(l.p(0, 1) * max(l.p(1, 1), 1) * max(l.p(2, 1), 1))
    if mb.pos != len(data):
        raise ValueError(f".bin: {len(data) - mb.pos} bytes left over")


def h2f(bits):
    return np.asarray(bits, np.uint16).view(np.float16).astype(np.float32)


def flit(x):
    """Exact float literal."""
    x = float(x)
    if x == 0:
        return "0.0"
    return repr(np.float32(x).item()) if abs(x) >= 1e-4 else f"{x:.9e}"


def f4(values):
    return "float4(" + ", ".join(flit(v) for v in values) + ")"


# ---------------------------------------------------------------- values

class Tex:
    """A materialized tensor."""
    def __init__(self, names, channels, low):
        self.names, self.channels, self.low = names, channels, low


class Group:
    """Four channels of a value, as an expression."""
    def __init__(self, kind, *args):
        self.kind, self.args = kind, args


class Expr:
    """A value made of 4-channel group expressions."""
    def __init__(self, groups, low):
        self.groups, self.low = groups, low

    @property
    def channels(self):
        return len(self.groups) * 4


class Input:
    pass


class Reorg:
    def __init__(self, stride):
        self.stride = stride


class Norm:
    def __init__(self, src, gamma, beta, eps):
        self.src, self.gamma, self.beta, self.eps = src, gamma, beta, eps


class Const:
    def __init__(self, data):
        self.data = data


class Shuffle:
    def __init__(self, src, factor):
        self.src, self.factor = src, factor


class Interp:
    def __init__(self, mode, scale):
        self.mode, self.scale = mode, scale


def groups_of(value):
    if isinstance(value, Tex):
        if value.channels % 4:
            raise ValueError("tensor channels must be a multiple of 4")
        return [Group("tex", n) for n in value.names]
    if isinstance(value, Expr):
        return list(value.groups)
    raise ValueError(f"cannot use {type(value).__name__} here")


# ---------------------------------------------------------------- converter

class Converter:
    def __init__(self, layers, weights_mode, storage):
        self.layers = layers
        self.weights_mode = weights_mode
        self.format = "R16G16B16A16_FLOAT" if storage == 16 else "R32G32B32A32_FLOAT"
        self.values = {}
        self.textures = []          # (name, low)
        self.passes = []            # (desc, inputs, outputs, code)
        self.consumers = {}
        self.done = set()
        self.low_factor = 1         # pixel-unshuffle factor of the network resolution
        self.scale = 1
        self.interp = None
        for i, l in enumerate(layers):
            for b in l.bottoms:
                self.consumers.setdefault(b, []).append(i)

    # -- helpers

    def new_tex(self, channels, low):
        index = len(self.textures)
        names = [f"T{index}_{g}" for g in range((channels + 3) // 4)]
        for n in names:
            self.textures.append((n, low))
        return Tex(names, channels, low)

    def single_consumer(self, blob):
        c = self.consumers.get(blob, [])
        return self.layers[c[0]] if len(c) == 1 else None

    def size_code(self, low):
        return "((GetInputSize() + {0}u) / {1}u)".format(self.low_factor - 1, self.low_factor) if low and self.low_factor > 1 else "GetInputSize()"

    def add_pass(self, desc, inputs, outputs, body):
        n = len(self.passes) + 1
        inputs = list(dict.fromkeys(inputs))
        code = body.replace("PASSN", f"Pass{n}")
        self.passes.append((desc, inputs, outputs, code))

    # -- main loop

    def run(self):
        for i, l in enumerate(self.layers):
            if i in self.done:
                continue
            handler = getattr(self, "on_" + l.type, None)
            if handler is None:
                raise ValueError(f"layer {l.name}: type {l.type} is not supported")
            handler(i, l)
        if not any(o == ["OUTPUT"] for _, _, o, _ in self.passes):
            raise ValueError("the model output was not written")

    def on_Input(self, i, l):
        self.values[l.tops[0]] = Input()

    def on_Split(self, i, l):
        for t in l.tops:
            self.values[t] = self.values[l.bottoms[0]]

    def on_MemoryData(self, i, l):
        self.values[l.tops[0]] = Const(l.weights["data"])

    def on_Reorg(self, i, l):
        if not isinstance(self.values[l.bottoms[0]], Input) or l.p(1, 0) != 0:
            raise ValueError(f"{l.name}: only a pixel-unshuffle of the image is supported")
        self.low_factor = l.p(0)
        self.values[l.tops[0]] = Reorg(l.p(0))

    def on_Permute(self, i, l):
        # Permute(3) + LayerNorm + Permute(4): a LayerNorm over the channels of each pixel.
        ln = self.single_consumer(l.tops[0])
        back = ln and self.single_consumer(ln.tops[0])
        if l.p(0) != 3 or not ln or ln.type != "LayerNorm" or not back or back.type != "Permute" or back.p(0) != 4:
            raise ValueError(f"{l.name}: only Permute + LayerNorm + Permute (channel LayerNorm) is supported")
        src = self.values[l.bottoms[0]]
        if not isinstance(src, Tex) or ln.p(0) != src.channels:
            raise ValueError(f"{ln.name}: LayerNorm over all channels of a stored tensor expected")
        self.values[back.tops[0]] = Norm(src, ln.weights["gamma"], ln.weights["beta"], ln.p(1, 1e-5))
        self.done.update({self.layers.index(ln), self.layers.index(back)})

    def on_Slice(self, i, l):
        if l.p(1, 0) != 0:
            raise ValueError(f"{l.name}: only channel slices are supported")
        groups = groups_of(self.values[l.bottoms[0]])
        low = self.values[l.bottoms[0]].low
        offset = 0
        for top, size in zip(l.tops, l.arrays[0]):
            if offset % 4 or size % 4:
                raise ValueError(f"{l.name}: slices must be multiples of 4 channels")
            self.values[top] = Expr(groups[offset // 4:(offset + size) // 4], low)
            offset += size

    def on_Concat(self, i, l):
        if l.p(0, 0) != 0:
            raise ValueError(f"{l.name}: only channel concat is supported")
        groups = []
        for b in l.bottoms:
            groups += groups_of(self.values[b])
        self.values[l.tops[0]] = Expr(groups, self.values[l.bottoms[0]].low)

    def on_Mish(self, i, l):
        v = self.values[l.bottoms[0]]
        self.values[l.tops[0]] = Expr([Group("mish", g) for g in groups_of(v)], v.low)

    def on_BinaryOp(self, i, l):
        a, b = (self.values[x] for x in l.bottoms)
        op = l.p(0, 0)
        if isinstance(a, Shuffle) or isinstance(b, Shuffle):
            if op != 0:
                raise ValueError(f"{l.name}: only add after PixelShuffle is supported")
            self.output_pass(a if isinstance(a, Shuffle) else b, b if isinstance(a, Shuffle) else a)
            return
        if op == 0 and (isinstance(a, Input) or isinstance(b, Input)):
            # Same-size model without a PixelShuffle: the result plus the image.
            self.output_pass(Shuffle(b if isinstance(a, Input) else a, 1), Input())
            return
        if op not in (0, 2) or l.p(1, 0):
            raise ValueError(f"{l.name}: BinaryOp {op} is not supported here")
        kind = "add" if op == 0 else "mul"
        ga, gb = groups_of(a), groups_of(b)
        if len(ga) != len(gb):
            raise ValueError(f"{l.name}: channel counts differ")
        self.values[l.tops[0]] = Expr([Group(kind, x, y) for x, y in zip(ga, gb)], a.low)

    def on_ConvolutionDepthWise(self, i, l):
        v = self.values[l.bottoms[0]]
        ch = l.p(0)
        if l.p(7) != ch or l.p(2, 1) != 1 or l.p(3, 1) != 1 or l.p(9, 0):
            raise ValueError(f"{l.name}: unsupported depthwise parameters")
        kw, kh = l.p(1), l.p(11, l.p(1))
        pw, ph = l.p(4, 0), l.p(14, l.p(4, 0))
        w = h2f(l.weights["w"]).reshape(ch, kh, kw)
        bias = l.weights.get("b", np.zeros(ch, np.float32))
        src = self.materialize(v, l.name)
        groups = [Group("dw", src.names[g], w[g * 4:g * 4 + 4], bias[g * 4:g * 4 + 4], kw, kh, pw, ph, src.low)
                  for g in range(len(src.names))]
        self.values[l.tops[0]] = Expr(groups, src.low)

    def on_PixelShuffle(self, i, l):
        if l.p(1, 0) != 0:
            raise ValueError(f"{l.name}: only PixelShuffle mode 0 is supported")
        self.values[l.tops[0]] = Shuffle(self.values[l.bottoms[0]], l.p(0, 1))

    def on_Interp(self, i, l):
        sh, sw = l.p(1, 1.0), l.p(2, 1.0)
        if not isinstance(self.values[l.bottoms[0]], Input) or sh != sw or l.p(3, 0) or l.p(4, 0) or l.p(6, 0):
            raise ValueError(f"{l.name}: only a uniform resize of the image by a scale is supported")
        if l.p(0, 0) not in (1, 2):
            raise ValueError(f"{l.name}: resize type {l.p(0, 0)} is not supported")
        self.values[l.tops[0]] = Interp("nearest" if l.p(0) == 1 else "bilinear", sh)

    def on_Convolution(self, i, l):
        if l.p(2, 1) != 1 or l.p(3, 1) != 1 or l.p(7, 1) != 1:
            raise ValueError(f"{l.name}: dilation, stride and groups must be 1")
        cout = l.p(0)
        kw, kh = l.p(1), l.p(11, l.p(1))
        pw, ph = l.p(4, 0), l.p(14, l.p(4, 0))
        if pw != kw // 2 or ph != kh // 2:
            raise ValueError(f"{l.name}: only 'same' padding is supported")
        src = self.values[l.bottoms[0]]
        if isinstance(src, Input):
            cin, low = 3, False
        elif isinstance(src, Reorg):
            cin, low = 3 * src.stride * src.stride, True
        elif isinstance(src, Norm):
            cin, low = src.src.channels, src.src.low
        else:
            src = self.materialize(src, l.name)
            cin, low = src.channels, src.low
        w = l.weights["w"].reshape(cout, cin, kh, kw)
        bias = l.weights.get("b", np.zeros(cout, np.float32))

        act, act_arg = {0: ("none", None), 1: ("relu", None), 2: ("lrelu", None), 5: ("mish", None)}.get(l.p(9, 0), (None, None))
        if act is None:
            raise ValueError(f"{l.name}: activation {l.p(9)} is not supported")
        if act == "lrelu":
            act_arg = l.arrays.get(10, [0.0])[0]
        top = l.tops[0]

        # Fuse what follows: PReLU, per-channel scale (MemoryData), residual add.
        nxt = self.single_consumer(top)
        if nxt and nxt.type == "PReLU" and act == "none":
            act, act_arg = "prelu", nxt.weights["slope"]
            self.done.add(self.layers.index(nxt))
            top = nxt.tops[0]
            nxt = self.single_consumer(top)
        scale = None
        if nxt and nxt.type == "BinaryOp" and nxt.p(0, 0) == 2:
            other = [b for b in nxt.bottoms if b != top][0]
            if isinstance(self.values.get(other), Const):
                scale = self.values[other].data
                self.done.add(self.layers.index(nxt))
                top = nxt.tops[0]
                nxt = self.single_consumer(top)
        residual = None
        if nxt and nxt.type == "BinaryOp" and nxt.p(0, 0) == 0 and scale is not None:
            other = [b for b in nxt.bottoms if b != top][0]
            if isinstance(self.values.get(other), Tex):
                residual = self.values[other]
                self.done.add(self.layers.index(nxt))
                top = nxt.tops[0]

        out = self.new_tex(cout, low)
        self.conv_passes(l.name, src, cin, w, bias, kw, kh, act, act_arg, scale, residual, out, low)
        self.values[top] = out

    # -- passes

    def materialize(self, value, name):
        if isinstance(value, Tex):
            return value
        groups = groups_of(value)
        if all(g.kind == "tex" for g in groups):
            return Tex([g.args[0] for g in groups], len(groups) * 4, value.low)
        out = self.new_tex(len(groups) * 4, value.low)
        for start in range(0, len(groups), MAX_OUTPUT_TEXTURES):
            part = groups[start:start + MAX_OUTPUT_TEXTURES]
            names = out.names[start:start + len(part)]
            self.expr_pass(f"{name} input [{start * 4}..{(start + len(part)) * 4})", part, names, value.low)
        return out

    def expr_pass(self, desc, groups, outputs, low):
        inputs, lines, cache, counter = [], [], {}, [0]

        def emit(g):
            key = id(g)
            if key in cache:
                return cache[key]
            var = f"e{counter[0]}"
            counter[0] += 1
            if g.kind == "tex":
                inputs.append(g.args[0])
                lines.append(f"    float4 {var} = {g.args[0]}.Load(int3(gxy, 0));")
            elif g.kind == "mish":
                lines.append(f"    float4 {var} = Mish4({emit(g.args[0])});")
            elif g.kind in ("add", "mul"):
                a, b = emit(g.args[0]), emit(g.args[1])
                lines.append(f"    float4 {var} = {a} {'+' if g.kind == 'add' else '*'} {b};")
            elif g.kind == "dw":
                tex, w, bias, kw, kh, pw, ph, _ = g.args
                inputs.append(tex)
                lines.append(f"    float4 {var} = {f4(bias)};")
                for ky in range(kh):
                    for kx in range(kw):
                        lines.append(f"    {var} += {f4(w[:, ky, kx])} * TapLoad({tex}, int2(gxy) + int2({kx - pw}, {ky - ph}), sz);")
            else:
                raise ValueError(g.kind)
            cache[key] = var
            return var

        results = [emit(g) for g in groups]
        writes = [f"    {o}[gxy] = {r};" for o, r in zip(outputs, results)]
        body = "\n".join([
            "void PASSN(uint2 blockStart, uint3 tid) {",
            "    uint2 gxy = blockStart + Rmp8x8(tid.x);",
            f"    uint2 sz = {self.size_code(low)};",
            "    if (gxy.x >= sz.x || gxy.y >= sz.y) return;",
            *lines, *writes, "}"])
        self.add_pass(desc, inputs, outputs, body)

    def conv_passes(self, name, src, cin, w, bias, kw, kh, act, act_arg, scale, residual, out, low):
        cg = (cin + 3) // 4
        taps = kw * kh
        per_out = cg * 4 * taps
        n = min(MAX_OUTPUT_TEXTURES * 4, (MAX_WEIGHTS // per_out) // 4 * 4)
        if n < 4:
            raise ValueError(f"{name}: too many weights per output channel")
        cout = w.shape[0]
        # Pad input channels to a multiple of 4 with zero weights.
        wp = np.zeros((cout, cg * 4, kh, kw), np.uint16)
        wp[:, :cin] = w
        for o0 in range(0, cout, n):
            o1 = min(cout, o0 + n)
            self.conv_pass(f"{name} [{o0}..{o1})", src, cg, wp[o0:o1], bias[o0:o1], kw, kh, act,
                           act_arg[o0:o1] if act == "prelu" else act_arg,
                           None if scale is None else scale[o0:o1],
                           None if residual is None else residual.names[o0 // 4:(o1 + 3) // 4],
                           out.names[o0 // 4:(o1 + 3) // 4], low)

    def load_code(self, src, cg, coord, low):
        """Lines that set x0..x{cg-1} to the input channel groups at pixel `coord` (zero outside)."""
        lines, inputs = [], []
        sz = self.size_code(low)
        if isinstance(src, (Input, Tex, Norm)):
            names = ["INPUT"] if isinstance(src, Input) else (src.names if isinstance(src, Tex) else src.src.names)
            inputs += names
            lines.append(f"        if (Inside({coord}, sz)) {{")
            for g, nm in enumerate(names):
                lines.append(f"            x{g} = {nm}.Load(int3({coord}, 0));")
            if isinstance(src, Input):
                lines.append("            x0.w = 0;")
            if isinstance(src, Norm):
                c = src.src.channels
                lines.append("            float m = (" + " + ".join(f"dot(x{g}, float4(1, 1, 1, 1))" for g in range(cg)) + f") / {c}.0;")
                for g in range(cg):
                    lines.append(f"            x{g} -= m;")
                lines.append("            float r = rsqrt((" + " + ".join(f"dot(x{g}, x{g})" for g in range(cg)) + f") / {c}.0 + {flit(src.eps)});")
                for g in range(cg):
                    lines.append(f"            x{g} = x{g} * r * {f4(src.gamma[g * 4:g * 4 + 4])} + {f4(src.beta[g * 4:g * 4 + 4])};")
            lines.append("        }")
        elif isinstance(src, Reorg):
            s = src.stride
            inputs.append("INPUT")
            lines.append(f"        if (Inside({coord}, sz)) {{")
            lines.append("            int2 last = int2(GetInputSize()) - 1;")
            for i in range(s):
                for j in range(s):
                    lines.append(f"            float4 p{i}_{j} = INPUT.Load(int3(min({coord} * {s} + int2({j}, {i}), last), 0));")
            # Unshuffled channel k = c * s * s + i * s + j; group k / 4.
            for c in range(3):
                comp = "rgb"[c]
                for i in range(s):
                    g = c * s + i
                    lines.append(f"            x{g} = float4(" + ", ".join(f"p{i}_{j}.{comp}" for j in range(s)) + ");")
            lines.append("        }")
        else:
            raise ValueError(type(src).__name__)
        return lines, inputs

    def conv_pass(self, desc, src, cg, w, bias, kw, kh, act, act_arg, scale, residual, outputs, low):
        n = w.shape[0]
        ng = (n + 3) // 4
        taps = kw * kh
        decl = []
        body = ["void PASSN(uint2 blockStart, uint3 tid) {",
                "    uint2 gxy = blockStart + Rmp8x8(tid.x);",
                f"    uint2 sz = {self.size_code(low)};",
                "    if (gxy.x >= sz.x || gxy.y >= sz.y) return;",
                "    float4 " + ", ".join(f"a{j} = 0" for j in range(ng)) + ";",
                "    float4 " + ", ".join(f"x{g}" for g in range(cg)) + ";"]
        inputs = []
        # Weights as 4x4 blocks (4 inputs x 4 outputs): a{j} += mul(x{g}, M), M[i][o] = w[4j+o][4g+i].
        wpad = np.zeros((ng * 4, cg * 4, kh, kw), np.uint16)
        wpad[:n] = w
        if self.weights_mode == "icb":
            # Each block is 16 fp16 values in two uint4 (one row of 4 halves per uint2). One small array
            # per tap and the taps unrolled: the indices are constant, so the compiler turns the weights
            # into immediates (the same code as literal weights). One large array indexed in a loop
            # compiles extremely slowly in fxc.
            for t in range(taps):
                ky, kx = divmod(t, kw)
                rows = []
                for g in range(cg):
                    for j in range(ng):
                        block = wpad[j * 4:j * 4 + 4, g * 4:g * 4 + 4, ky, kx].T.astype(np.uint32)   # [i][o]
                        # Row i -> two uints (outputs 0,1 and 2,3), in the order the M44 helper expects.
                        packed = []
                        for i in range(4):
                            packed += [int(block[i][0] | (block[i][1] << 16)), int(block[i][2] | (block[i][3] << 16))]
                        rows.append(packed[:4])
                        rows.append(packed[4:])
                decl.append(f"static const uint4 W{t}[{len(rows)}] = {{")
                for k in range(0, len(rows), 4):
                    decl.append("    " + ", ".join("uint4(" + ", ".join(f"0x{v:08x}" for v in row) + ")" for row in rows[k:k + 4]) + ",")
                decl.append("};")
        for t in range(taps):
            ky, kx = divmod(t, kw)
            body.append("    {")
            body.append(f"        int2 p = int2(gxy) + int2({kx - kw // 2}, {ky - kh // 2});")
            body.append("        " + "; ".join(f"x{g} = 0" for g in range(cg)) + ";")
            lines, inputs = self.load_code(src, cg, "p", low)
            body += lines
            for g in range(cg):
                for j in range(ng):
                    if self.weights_mode == "icb":
                        k = (g * ng + j) * 2
                        body.append(f"        a{j} += mul(x{g}, M44(W{t}[{k}], W{t}[{k + 1}]));")
                    else:
                        block = h2f(wpad[j * 4:j * 4 + 4, g * 4:g * 4 + 4, ky, kx].T)
                        body.append(f"        a{j} += mul(x{g}, float4x4({', '.join(flit(v) for v in block.reshape(-1))}));")
            body.append("    }")
        # Epilogue: bias, activation, scale, residual.
        for j in range(ng):
            chans = list(range(j * 4, min(n, j * 4 + 4)))
            bias4 = list(bias[j * 4:j * 4 + 4]) + [0] * (4 - len(chans))
            body.append(f"    float4 v{j} = a{j} + {f4(bias4)};")
            if act == "relu":
                body.append(f"    v{j} = max(v{j}, 0);")
            elif act == "lrelu":
                body.append(f"    v{j} = v{j} > 0 ? v{j} : v{j} * {flit(act_arg)};")
            elif act == "prelu":
                slope = list(act_arg[j * 4:j * 4 + 4]) + [0] * (4 - len(chans))
                body.append(f"    v{j} = v{j} > 0 ? v{j} : v{j} * {f4(slope)};")
            elif act == "mish":
                body.append(f"    v{j} = Mish4(v{j});")
            if scale is not None:
                s4 = list(scale[j * 4:j * 4 + 4]) + [0] * (4 - len(chans))
                body.append(f"    v{j} *= {f4(s4)};")
            if residual is not None:
                inputs.append(residual[j])
                body.append(f"    v{j} += {residual[j]}.Load(int3(gxy, 0));")
            body.append(f"    {outputs[j]}[gxy] = v{j};")
        body.append("}")
        self.add_pass(desc, inputs, outputs, "\n".join(decl + body))

    def output_pass(self, shuffle, base):
        src = self.materialize(shuffle.src, "output")
        r = shuffle.factor
        if src.channels < 3 * r * r:
            raise ValueError("PixelShuffle input has too few channels")
        inputs = list(src.names) + ["INPUT"]
        lines = ["void PASSN(uint2 blockStart, uint3 tid) {",
                 "    uint2 gxy = blockStart + Rmp8x8(tid.x);",
                 "    uint2 osz = GetOutputSize();",
                 "    if (gxy.x >= osz.x || gxy.y >= osz.y) return;",
                 f"    uint2 q = gxy / {r}u;",
                 f"    uint s = (gxy.y % {r}u) * {r}u + (gxy.x % {r}u);",
                 f"    float4 v[{len(src.names)}];"]
        for g, nm in enumerate(src.names):
            lines.append(f"    v[{g}] = {nm}.Load(int3(q, 0));")
        lines.append("    float3 rgb;")
        lines.append("    [unroll] for (uint c = 0; c < 3u; c++) {")
        lines.append(f"        uint k = c * {r * r}u + s;")
        lines.append("        rgb[c] = v[k >> 2u][k & 3u];")
        lines.append("    }")
        if isinstance(base, Interp):
            if base.scale != r * self.low_factor and not (self.low_factor > 1 and base.scale == 1):
                raise ValueError("Interp scale does not match the output")
            self.scale = int(round(base.scale))
            if base.mode == "nearest":
                lines.append(f"    rgb += INPUT.Load(int3(gxy / {self.scale}u, 0)).rgb;")
            else:
                lines.append("    rgb += INPUT.SampleLevel(SL, (float2(gxy) + 0.5) * GetOutputPt(), 0).rgb;")
        elif isinstance(base, Input):
            if r != self.low_factor:
                raise ValueError("adding the image needs an output of the image size")
            self.scale = 1
            lines.append("    rgb += INPUT.Load(int3(gxy, 0)).rgb;")
        else:
            raise ValueError("unsupported add after PixelShuffle")
        lines.append("    OUTPUT[gxy] = float4(rgb, 1);")
        lines.append("}")
        self.add_pass("output", inputs, ["OUTPUT"], "\n".join(lines))


COMMON = """
float4 H4(uint2 u) { return float4(f16tof32(u.x), f16tof32(u.x >> 16), f16tof32(u.y), f16tof32(u.y >> 16)); }
// 4x4 weight block from 16 fp16 values: row i (input i, outputs 0..3) is a.xy, a.zw, b.xy, b.zw.
float4x4 M44(uint4 a, uint4 b) { return float4x4(H4(a.xy), H4(a.zw), H4(b.xy), H4(b.zw)); }
bool Inside(int2 p, uint2 sz) { return p.x >= 0 && p.y >= 0 && p.x < int(sz.x) && p.y < int(sz.y); }
float4 TapLoad(Texture2D<float4> t, int2 p, uint2 sz) { return Inside(p, sz) ? t.Load(int3(p, 0)) : 0; }
float4 Mish4(float4 x) {
    float4 sp = x > 20 ? x : log(1 + exp(x));
    return x * (1 - 2 / (exp(2 * sp) + 1));
}
"""


def write_effect(conv, args, digest, name):
    out = ["//!NEEVIEW EFFECT", "//!VERSION 1", f"//!DESC {args.desc or name}"]
    if args.when:
        out.append(f"//!WHEN {args.when}")
    out += ["", f"// Converted from {name}.param/.bin (sha256 {digest}).",
            f"// Intermediate storage: {conv.format}."]
    if args.source:
        out.append(f"// Source: {args.source}")
    out += [f"// {notice}" for notice in args.notice]
    out += ["", "//!TEXTURE", "Texture2D INPUT;", "", "//!TEXTURE",
            f"//!WIDTH INPUT_WIDTH * {conv.scale}", f"//!HEIGHT INPUT_HEIGHT * {conv.scale}", "Texture2D OUTPUT;", ""]
    for tex, low in conv.textures:
        if low and conv.low_factor > 1:
            wexp, hexp = f"ceil(INPUT_WIDTH / {conv.low_factor})", f"ceil(INPUT_HEIGHT / {conv.low_factor})"
        else:
            wexp, hexp = "INPUT_WIDTH", "INPUT_HEIGHT"
        out += ["//!TEXTURE", f"//!WIDTH {wexp}", f"//!HEIGHT {hexp}", f"//!FORMAT {conv.format}", f"Texture2D {tex};", ""]
    out += ["//!SAMPLER", "//!FILTER LINEAR", "SamplerState SL;", "", "//!COMMON", COMMON.strip(), ""]
    for n, (desc, inputs, outputs, code) in enumerate(conv.passes, 1):
        out += [f"//!PASS {n}", f"//!DESC {desc}", f"//!IN {', '.join(inputs)}", f"//!OUT {', '.join(outputs)}",
                "//!BLOCK_SIZE 8", "//!NUM_THREADS 64", "", code, ""]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("param")
    parser.add_argument("output")
    parser.add_argument("--desc")
    parser.add_argument("--when")
    parser.add_argument("--source")
    parser.add_argument("--notice", action="append", default=[],
                        help="comment line added after the source line (repeatable), e.g. license and modification date")
    parser.add_argument("--weights", choices=["icb", "literal"], default="icb")
    parser.add_argument("--storage", type=int, choices=[16, 32], default=16)
    args = parser.parse_args()

    base = os.path.splitext(args.param)[0]
    name = os.path.basename(base)
    with open(base + ".bin", "rb") as f:
        data = f.read()
    with open(args.param, "rb") as f:
        digest = hashlib.sha256(f.read() + data).hexdigest()
    try:
        layers = parse_param(args.param)
        load_weights(layers, data)
        conv = Converter(layers, args.weights, args.storage)
        conv.run()
        text = write_effect(conv, args, digest, name)
    except ValueError as ex:
        print(f"{args.param}: {ex}", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(text + "\n")
    print(f"{args.output}: {len(conv.passes)} passes, {len(conv.textures)} textures, scale {conv.scale}, {len(text) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
