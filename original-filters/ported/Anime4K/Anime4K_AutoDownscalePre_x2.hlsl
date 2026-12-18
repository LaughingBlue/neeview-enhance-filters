//!NEEVIEW EFFECT
//!VERSION 1
//!DESC Anime4K_AutoDownscalePre_x2
//!WHEN TARGET_WIDTH > SOURCE_WIDTH * 1.2 && TARGET_WIDTH < SOURCE_WIDTH * 2.0 && TARGET_HEIGHT > SOURCE_HEIGHT * 1.2 && TARGET_HEIGHT < SOURCE_HEIGHT * 2.0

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

// NeeView port of Anime4K_AutoDownscalePre_x2.glsl (Anime4K v4.0.1, https://github.com/bloc97/Anime4K,
// MIT License, Copyright (c) 2019-2021 bloc97; see THIRD-PARTY-NOTICES.md).
// When the final upscale ratio is between 1.2 and 2, the image produced by the previous x2 upscale
// is already larger than the target: shrink it to the target here, so that the later layers work at
// the target size and the result needs no final resize. (The next x2 upscale is skipped either way:
// its own condition does not hold for an input that is already larger than the target.)
// Same sampling as the original: one bilinear tap per output pixel.

//!TEXTURE
Texture2D INPUT;

//!TEXTURE
//!WIDTH TARGET_WIDTH
//!HEIGHT TARGET_HEIGHT
Texture2D OUTPUT;

//!SAMPLER
//!FILTER LINEAR
SamplerState sam;

//!PASS 1
//!STYLE PS
//!IN INPUT
//!OUT OUTPUT

float4 Pass1(float2 pos)
{
    return INPUT.SampleLevel(sam, pos, 0);
}
