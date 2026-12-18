//!NEEVIEW EFFECT
//!VERSION 1
//!DESC Anime4K_Clamp_Highlights

// Converted from Anime4K_Clamp_Highlights.glsl
// (sha256 308db5cc1196ef8027369fff62950355af3f7a799f6439ddf7b780ab6ad7ef39).
// Obtained from mpv_PlayKit (https://github.com/hooke007/mpv_PlayKit); original work: Anime4K (https://github.com/bloc97/Anime4K).
// Modified 2026-12-14: converted to the NeeView filter format. See THIRD-PARTY-NOTICES.md for the licenses.
//
// Original file header:
// MIT License
//
// Copyright (c) 2019-2021 bloc97
// All rights reserved.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.

//!TEXTURE
Texture2D INPUT;

//!TEXTURE
//!WIDTH INPUT_WIDTH
//!HEIGHT INPUT_HEIGHT
Texture2D OUTPUT;

//!TEXTURE
//!WIDTH INPUT_WIDTH
//!HEIGHT INPUT_HEIGHT
//!FORMAT R16G16B16A16_FLOAT
Texture2D STATSMAX;

//!TEXTURE
//!WIDTH INPUT_WIDTH
//!HEIGHT INPUT_HEIGHT
//!FORMAT R16G16B16A16_FLOAT
Texture2D STATSMAX_2;

//!SAMPLER
//!FILTER LINEAR
SamplerState sam;

//!COMMON
// Normalized position of the current output pixel (HOOKED_pos in the original GLSL).
static float2 __pos;

//!PASS 1
//!DESC [Anime4K_Clamp_Highlights][v4.0] De-Ring-Compute-Statistics
//!STYLE PS
//!IN INPUT
//!OUT STATSMAX

#define HOOKED_tex(p) (INPUT.SampleLevel(sam, (p), 0))
#define HOOKED_pos (__pos)
#define HOOKED_size (float2(GetInputSize()))
#define HOOKED_pt (1.0 / HOOKED_size)
#define HOOKED_texOff(off) (HOOKED_tex(HOOKED_pos + HOOKED_pt * (off)))
#define MAIN_tex(p) (INPUT.SampleLevel(sam, (p), 0))
#define MAIN_pos (__pos)
#define MAIN_size (float2(GetInputSize()))
#define MAIN_pt (1.0 / MAIN_size)
#define MAIN_texOff(off) (MAIN_tex(MAIN_pos + MAIN_pt * (off)))

#define KERNELSIZE 5 //Kernel size, must be an positive odd integer.
#define KERNELHALFSIZE 2 //Half of the kernel size without remainder. Must be equal to trunc(KERNELSIZE/2).

float get_luma(float4 rgba) {
	return dot(float4(0.299, 0.587, 0.114, 0.0), rgba);
}

float4 hook() {

	float gmax = 0.0;
	
	for (int i=0; i<KERNELSIZE; i++) {
		float g = get_luma(MAIN_texOff(float2(i - KERNELHALFSIZE, 0)));
		
		gmax = max(g, gmax);
	}
	
	return float4(gmax, 0.0, 0.0, 0.0);
}

float4 Pass1(float2 pos)
{
    __pos = pos;
    return hook();
}

//!PASS 2
//!DESC [Anime4K_Clamp_Highlights][v4.0] De-Ring-Compute-Statistics
//!STYLE PS
//!IN INPUT, STATSMAX
//!OUT STATSMAX_2

#define HOOKED_tex(p) (INPUT.SampleLevel(sam, (p), 0))
#define HOOKED_pos (__pos)
#define HOOKED_size (float2(GetInputSize()))
#define HOOKED_pt (1.0 / HOOKED_size)
#define HOOKED_texOff(off) (HOOKED_tex(HOOKED_pos + HOOKED_pt * (off)))
#define MAIN_tex(p) (INPUT.SampleLevel(sam, (p), 0))
#define MAIN_pos (__pos)
#define MAIN_size (float2(GetInputSize()))
#define MAIN_pt (1.0 / MAIN_size)
#define MAIN_texOff(off) (MAIN_tex(MAIN_pos + MAIN_pt * (off)))
#define STATSMAX_tex(p) (STATSMAX.SampleLevel(sam, (p), 0))
#define STATSMAX_pos (__pos)
#define STATSMAX_size (float2(GetInputSize()))
#define STATSMAX_pt (1.0 / STATSMAX_size)
#define STATSMAX_texOff(off) (STATSMAX_tex(STATSMAX_pos + STATSMAX_pt * (off)))

#define KERNELSIZE 5 //Kernel size, must be an positive odd integer.
#define KERNELHALFSIZE 2 //Half of the kernel size without remainder. Must be equal to trunc(KERNELSIZE/2).

float4 hook() {

	float gmax = 0.0;
	
	for (int i=0; i<KERNELSIZE; i++) {
		float g = STATSMAX_texOff(float2(0, i - KERNELHALFSIZE)).x;
		
		gmax = max(g, gmax);
	}
	
	return float4(gmax, 0.0, 0.0, 0.0);
}

float4 Pass2(float2 pos)
{
    __pos = pos;
    return hook();
}

//!PASS 3
//!DESC [Anime4K_Clamp_Highlights][v4.0] De-Ring-Clamp
//!STYLE PS
//!IN INPUT, STATSMAX_2
//!OUT OUTPUT
//!DEFERRED

#define HOOKED_tex(p) (INPUT.SampleLevel(sam, (p), 0))
#define HOOKED_pos (__pos)
#define HOOKED_size (float2(GetInputSize()))
#define HOOKED_pt (1.0 / HOOKED_size)
#define HOOKED_texOff(off) (HOOKED_tex(HOOKED_pos + HOOKED_pt * (off)))
#define PREKERNEL_tex(p) (INPUT.SampleLevel(sam, (p), 0))
#define PREKERNEL_pos (__pos)
#define PREKERNEL_size (float2(GetInputSize()))
#define PREKERNEL_pt (1.0 / PREKERNEL_size)
#define PREKERNEL_texOff(off) (PREKERNEL_tex(PREKERNEL_pos + PREKERNEL_pt * (off)))
#define MAIN_tex(p) (INPUT.SampleLevel(sam, (p), 0))
#define MAIN_pos (__pos)
#define MAIN_size (float2(GetInputSize()))
#define MAIN_pt (1.0 / MAIN_size)
#define MAIN_texOff(off) (MAIN_tex(MAIN_pos + MAIN_pt * (off)))
#define STATSMAX_tex(p) (STATSMAX_2.SampleLevel(sam, (p), 0))
#define STATSMAX_pos (__pos)
#define STATSMAX_texOff(off) (STATSMAX_tex(STATSMAX_pos + STATSMAX_pt * (off)))

float get_luma(float4 rgba) {
	return dot(float4(0.299, 0.587, 0.114, 0.0), rgba);
}

float4 hook() {

	float current_luma = get_luma(HOOKED_tex(HOOKED_pos));
	float new_luma = min(current_luma, STATSMAX_tex(HOOKED_pos).x);
	
	//This trick is only possible if the inverse Y->RGB matrix has 1 for every row... (which is the case for BT.709)
	//Otherwise we would need to convert RGB to YUV, modify Y then convert back to RGB.
    return HOOKED_tex(HOOKED_pos) - (current_luma - new_luma); 
}

float4 Pass3(float2 pos)
{
    __pos = pos;
    return hook();
}
