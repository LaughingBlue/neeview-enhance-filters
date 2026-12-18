//!NEEVIEW EFFECT
//!VERSION 1
//!DESC Anime4K_Denoise_Bilateral_Mean

// Converted from Anime4K_Denoise_Bilateral_Mean.glsl
// (sha256 6828ef789f26c87353474384286358c62573438a6dddd76add4f5d7c7dca8413).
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

//!SAMPLER
//!FILTER LINEAR
SamplerState sam;

//!COMMON
// Normalized position of the current output pixel (HOOKED_pos in the original GLSL).
static float2 __pos;

//!PASS 1
//!DESC [Anime4K_Denoise_Bilateral_Mean][v3.2]
//!STYLE PS
//!IN INPUT
//!OUT OUTPUT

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

#define INTENSITY_SIGMA 0.1 //Intensity window size, higher is stronger denoise, must be a positive real number
#define SPATIAL_SIGMA 1.0 //Spatial window size, higher is stronger denoise, must be a positive real number.

#define INTENSITY_POWER_CURVE 1.0 //Intensity window power curve. Setting it to 0 will make the intensity window treat all intensities equally, while increasing it will make the window narrower in darker intensities and wider in brighter intensities.

#define KERNELSIZE (max(((int)(ceil(SPATIAL_SIGMA * 2.0))), 1) * 2 + 1) //Kernel size, must be an positive odd integer.
#define KERNELHALFSIZE (((int)(KERNELSIZE/2))) //Half of the kernel size without remainder. Must be equal to trunc(KERNELSIZE/2).
#define KERNELLEN (KERNELSIZE * KERNELSIZE) //Total area of kernel. Must be equal to KERNELSIZE * KERNELSIZE.

#define GETOFFSET(i) float2((i % KERNELSIZE) - KERNELHALFSIZE, (i / KERNELSIZE) - KERNELHALFSIZE)

float4 gaussian_vec(float4 x, float4 s, float4 m) {
	float4 scaled = (x - m) / s;
	return exp(-0.5 * scaled * scaled);
}

float gaussian(float x, float s, float m) {
	float scaled = (x - m) / s;
	return exp(-0.5 * scaled * scaled);
}

float4 hook() {
	float4 sum = ((float4)(0.0));
	float4 n = ((float4)(0.0));
	
	float4 vc = HOOKED_tex(HOOKED_pos);
	
	float4 is = pow(vc + 0.0001, ((float4)(INTENSITY_POWER_CURVE))) * INTENSITY_SIGMA;
	float ss = SPATIAL_SIGMA;
	
	for (int i=0; i<KERNELLEN; i++) {
		float2 ipos = GETOFFSET(i);
		float4 v = HOOKED_texOff(ipos);
		float4 d = gaussian_vec(v, is, vc) * gaussian(length(ipos), ss, 0.0);
		sum += d * v;
		n += d;
	}
	
	return sum / n;
}

float4 Pass1(float2 pos)
{
    __pos = pos;
    return hook();
}
