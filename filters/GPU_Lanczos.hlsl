//!NEEVIEW EFFECT
//!VERSION 1
//!DESC GPU_Lanczos
//!WHEN TARGET_WIDTH != INPUT_WIDTH || TARGET_HEIGHT != INPUT_HEIGHT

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

// Lanczos resampling on the GPU, done as a horizontal pass and a vertical pass. When shrinking, the
// kernel is widened by the scale ratio, so the result is free of aliasing. An axis whose size does
// not change is copied as is. Anti-ringing limits overshoot on enlarged axes.

//!PARAMETER
//!LABEL Lobes
//!DEFAULT 3
//!MIN 2
//!MAX 4
//!STEP 1
int lobes;

//!PARAMETER
//!LABEL Anti-ringing
//!DEFAULT 0
//!MIN 0
//!MAX 1
//!STEP 0.01
float antiRinging;

//!PARAMETER
//!LABEL Linear light
//!DEFAULT 1
//!MIN 0
//!MAX 1
//!STEP 1
int linearLight;

//!TEXTURE
Texture2D INPUT;

//!TEXTURE
Texture2D OUTPUT;

//!TEXTURE
//!WIDTH TARGET_WIDTH
//!HEIGHT INPUT_HEIGHT
Texture2D tmp;

//!COMMON

float KernelRadius()
{
    return (float)lobes;
}

float Kernel(float x)
{
    float a = (float)lobes;
    float ax = abs(x);
    if (ax < 1e-6)
    {
        return 1.0;
    }
    if (ax < a)
    {
        float px = 3.14159265358979 * ax;
        return a * sin(px) * sin(px / a) / (px * px);
    }
    return 0.0;
}

#include "GPU_Resample.hlsli"

//!PASS 1
//!DESC Horizontal
//!STYLE PS
//!IN INPUT
//!OUT tmp

float4 Pass1(float2 pos)
{
    uint2 index = uint2(pos * float2(GetOutputSize().x, GetInputSize().y));
    return float4(ResampleAxis(INPUT, index.x, index.y, true, GetInputSize().x, GetOutputSize().x, linearLight != 0, antiRinging), 1.0);
}

//!PASS 2
//!DESC Vertical
//!STYLE PS
//!IN tmp
//!OUT OUTPUT

float4 Pass2(float2 pos)
{
    uint2 index = uint2(pos * GetOutputSize());
    float3 v = ResampleAxis(tmp, index.y, index.x, false, GetInputSize().y, GetOutputSize().y, false, antiRinging);
    if (linearLight != 0)
    {
        v = LinearToSrgb(max(v, 0.0));
    }
    return float4(v, 1.0);
}
