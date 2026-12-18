#!/usr/bin/env python3
"""Port a Magpie effect (format v4) to the NeeView effect format v1 (FORMAT.md §10).

Only the header changes; passes, textures, samplers and parameters are kept as they are:
  - //!MAGPIE EFFECT -> //!NEEVIEW EFFECT (moved to the first line, as NeeView requires)
  - //!VERSION 4     -> //!VERSION 1
  - //!SORT_NAME     -> removed (the display name is //!DESC, default: the file name)
  - #include "...StubDefs.hlsli" (editor-only) -> removed
  - comments above //!MAGPIE EFFECT are kept, right after the header directives
Optionally adds a //!WHEN condition (NeeView extension).

Usage:
    python -I convert_magpie.py IN.hlsl OUT.hlsl [--desc TEXT] [--when EXPR] [--notice TEXT ...] [--notice-file PATH ...]
"""

import argparse
import hashlib
import os
import re
import sys

SUPPORTED_HEADER = {"USE", "CAPABILITY"}
UNSUPPORTED_CALLS = ["GetFrameCount", "GetCursorPos", "GetTimer"]


def convert(text, name, desc, when, notices=(), embedded=()):
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "//!MAGPIE EFFECT")
    except StopIteration:
        raise ValueError("no //!MAGPIE EFFECT line: not a Magpie effect")

    # The header block runs until the next block directive.
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"//!(PARAMETER|TEXTURE|SAMPLER|COMMON|PASS)\b", lines[i].strip())), len(lines))

    header, body = [], []
    for line in lines[start + 1:end]:
        stripped = line.strip()
        m = re.match(r"//!(\w+)\s*(.*)", stripped)
        if m:
            key, value = m.group(1).upper(), m.group(2)
            if key == "VERSION":
                if value.strip() != "4":
                    raise ValueError(f"Magpie format version {value} (only 4 is known)")
            elif key == "SORT_NAME":
                pass
            elif key in SUPPORTED_HEADER:
                header.append(stripped)
            else:
                raise ValueError(f"unsupported header directive //!{key}")
        elif re.match(r'#include\s+"[^"]*StubDefs\.hlsli"', stripped):
            pass
        else:
            body.append(line)

    for call in UNSUPPORTED_CALLS:
        if re.search(r"\b" + call + r"\s*\(", text):
            raise ValueError(f"uses {call}(), which NeeView does not provide (static images)")

    out = ["//!NEEVIEW EFFECT", "//!VERSION 1", f"//!DESC {desc}"]
    if when:
        out.append(f"//!WHEN {when}")
    out += header
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    out += ["", f"// Converted from {name}", f"// (sha256 {digest})."]
    out += [f"// {notice}" for notice in notices]
    # License texts that must stay in the file (e.g. BSD notices dropped by the port this is based on).
    for notice_lines in embedded:
        out.append("//")
        out += [f"// {line}" if line else "//" for line in notice_lines]
    out += ["//", "// Original file header:"]
    out += lines[:start]
    out += body
    out += lines[end:]
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--desc", help="display name (default: the input file name)")
    parser.add_argument("--when", help="//!WHEN expression (NeeView extension)")
    parser.add_argument("--notice", action="append", default=[],
                        help="comment line added after the conversion note (repeatable), e.g. origin and modification date")
    parser.add_argument("--notice-file", action="append", default=[],
                        help="text file embedded as comments after the notices (repeatable), e.g. a license the original requires in the file")
    args = parser.parse_args()

    with open(args.input, encoding="utf-8-sig") as f:
        text = f.read()
    name = os.path.basename(args.input)
    desc = args.desc or os.path.splitext(name)[0]
    try:
        embedded = []
        for path in args.notice_file:
            with open(path, encoding="utf-8") as f:
                embedded.append(f.read().rstrip("\n").split("\n"))
        result = convert(text, name, desc, args.when, args.notice, embedded)
    except ValueError as ex:
        print(f"{args.input}: {ex}", file=sys.stderr)
        return 1

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(result)
    print(f"{args.output}: {result.count(chr(10))} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
