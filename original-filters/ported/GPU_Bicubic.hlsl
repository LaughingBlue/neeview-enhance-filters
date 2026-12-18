//!NEEVIEW EFFECT
//!VERSION 1
//!DESC GPU_Bicubic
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

// Bicubic (Mitchell-Netravali B/C family) resampling on the GPU, done as a horizontal pass and a
// vertical pass. When shrinking, the kernel is widened by the scale ratio, so the result is free of
// aliasing. An axis whose size does not change is copied as is.
//
// Common (B, C) values:
//   Catmull-Rom  B = 0,   C = 0.5   (default)
//   Mitchell     B = 1/3, C = 1/3
//   Hermite      B = 0,   C = 0
//   B-spline     B = 1,   C = 0

//!PARAMETER
//!LABEL B
//!DEFAULT 0
//!MIN 0
//!MAX 1
//!STEP 0.01
float paramB;

//!PARAMETER
//!LABEL C
//!DEFAULT 0.5
//!MIN 0
//!MAX 1
//!STEP 0.01
float paramC;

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
    return 2.0;
}

float Kernel(float x)
{
    float ax = abs(x);
    float ax2 = ax * ax;
    float ax3 = ax2 * ax;
    if (ax < 1.0)
    {
        return ((12.0 - 9.0 * paramB - 6.0 * paramC) * ax3 + (-18.0 + 12.0 * paramB + 6.0 * paramC) * ax2 + (6.0 - 2.0 * paramB)) / 6.0;
    }
    if (ax < 2.0)
    {
        return ((-paramB - 6.0 * paramC) * ax3 + (6.0 * paramB + 30.0 * paramC) * ax2 + (-12.0 * paramB - 48.0 * paramC) * ax + (8.0 * paramB + 24.0 * paramC)) / 6.0;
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
    return float4(ResampleAxis(INPUT, index.x, index.y, true, GetInputSize().x, GetOutputSize().x, linearLight != 0, 0.0), 1.0);
}

//!PASS 2
//!DESC Vertical
//!STYLE PS
//!IN tmp
//!OUT OUTPUT

float4 Pass2(float2 pos)
{
    uint2 index = uint2(pos * GetOutputSize());
    float3 v = ResampleAxis(tmp, index.y, index.x, false, GetInputSize().y, GetOutputSize().y, false, 0.0);
    if (linearLight != 0)
    {
        v = LinearToSrgb(max(v, 0.0));
    }
    return float4(v, 1.0);
}
