// Copyright (C) 2026 NeeView enhance filter pack contributors
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.

#pragma once

// Shared code of the GPU_* resampling filters.
//
// The including filter defines, before including this file:
//   float KernelRadius()   radius of the kernel in kernel units (Bilinear 1, Bicubic 2, Lanczos = lobes)
//   float Kernel(float x)  the reconstruction kernel K(x), zero outside [-radius, radius]
//
// Pixel centers are aligned: output pixel o samples the input at c = (o + 0.5) * inN / outN - 0.5.
// When shrinking, the kernel is stretched by the scale ratio, so every input pixel contributes.

// IEC 61966-2-1 transfer functions (exact piecewise formulas).
float3 SrgbToLinear(float3 c)
{
    return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4);
}

float3 LinearToSrgb(float3 l)
{
    return l <= 0.0031308 ? l * 12.92 : 1.055 * pow(l, 1.0 / 2.4) - 0.055;
}

// Reads one pixel of the line "other" along an axis; the index is clamped to [0, inN - 1].
float3 FetchAxis(Texture2D<float4> tex, int i, int other, bool horizontal, int inN, bool decode)
{
    i = clamp(i, 0, inN - 1);
    float3 rgb = tex.Load(int3(horizontal ? int2(i, other) : int2(other, i), 0)).rgb;
    return decode ? SrgbToLinear(rgb) : rgb;
}

// Resamples one output pixel along one axis.
//   o:        output index along the axis,  other: index on the other axis (not resampled)
//   horizontal: true when the axis is x
//   inN, outN: input and output pixel counts along the axis
//   decode:   convert the fetched sRGB values to linear light
//   antiRinging: 0..1, clamps the result to the range of the two nearest input pixels (enlarging only)
float3 ResampleAxis(Texture2D<float4> tex, int o, int other, bool horizontal, int inN, int outN, bool decode, float antiRinging)
{
    if (inN == outN)
    {
        return FetchAxis(tex, o, other, horizontal, inN, decode);
    }

    // c = q + frac with an integer q, computed with integers to stay exact for large images.
    int d = 2 * outN;
    int num = (2 * o + 1) * inN - outN;
    int q = num >= 0 ? num / d : -((-num + d - 1) / d);
    float frac = (float)(num - q * d) / (float)d;

    float radius = KernelRadius();
    float fs = min(max((float)inN / (float)outN, 1.0), 64.0 / radius);
    float range = radius * fs;

    int first = q + (int)ceil(frac - range);
    int last = q + (int)floor(frac + range);

    float3 sum = 0;
    float weightSum = 0;
    [loop]
    for (int i = first; i <= last; i++)
    {
        float w = Kernel(((float)(i - q) - frac) / fs);
        sum += w * FetchAxis(tex, i, other, horizontal, inN, decode);
        weightSum += w;
    }
    float3 v = sum / weightSum;

    if (antiRinging > 0.0 && outN > inN)
    {
        float3 a = FetchAxis(tex, q, other, horizontal, inN, decode);
        float3 b = FetchAxis(tex, q + 1, other, horizontal, inN, decode);
        v = lerp(v, clamp(v, min(a, b), max(a, b)), antiRinging);
    }
    return v;
}
