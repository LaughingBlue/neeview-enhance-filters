//!NEEVIEW EFFECT
//!VERSION 1
//!DESC GPU_Nearest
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

// Nearest-neighbor resampling on the GPU. The source index is computed with integer arithmetic so
// that pixel boundaries are decided exactly. No color space conversion is involved.

//!TEXTURE
Texture2D INPUT;

//!TEXTURE
Texture2D OUTPUT;

//!PASS 1
//!STYLE PS
//!IN INPUT
//!OUT OUTPUT

float4 Pass1(float2 pos)
{
    uint2 inSize = GetInputSize();
    uint2 outSize = GetOutputSize();
    uint2 o = uint2(pos * outSize);
    uint2 src = min(((2 * o + 1) * inSize) / (2 * outSize), inSize - 1);
    return INPUT.Load(int3(src, 0));
}
