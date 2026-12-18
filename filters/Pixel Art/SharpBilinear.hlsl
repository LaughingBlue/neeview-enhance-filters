//!NEEVIEW EFFECT
//!VERSION 1
//!DESC SharpBilinear
//!WHEN TARGET_WIDTH > INPUT_WIDTH && TARGET_HEIGHT > INPUT_HEIGHT

// Converted from SharpBilinear.hlsl
// (sha256 7233cc9b5f0580b46da3a1500897ae0774ae8ff7f83d483a2789fd902ad5474b).
// Obtained from Magpie v0.10.4 (https://github.com/Blinue/Magpie), which distributes it under GPL-3.0.
// Original work: sharp-bilinear.cg by Themaister, from libretro common-shaders (https://github.com/libretro/common-shaders), public domain.
// Modified 2026-12-14: converted to the NeeView filter format. See THIRD-PARTY-NOTICES.md for the licenses.
//
// Original file header:
// 移植自 https://github.com/libretro/common-shaders/blob/master/interpolation/shaders/sharp-bilinear.cg



//!TEXTURE
Texture2D INPUT;

//!TEXTURE
Texture2D OUTPUT;

//!SAMPLER
//!FILTER LINEAR

// sharp-bilinear 使用双线性插值
SamplerState sam;


//!PASS 1
//!STYLE PS
//!IN INPUT
//!OUT OUTPUT

float4 Pass1(float2 pos) {
	float2 inputPt = GetInputPt();
	float2 scale = GetScale();

	float2 texel = pos * GetInputSize();
//   float2 texel_floored = floor(texel);
//   float scale = (AUTO_PRESCALE > 0.5) ? floor(output_size.y / video_size.y) : SHARP_BILINEAR_PRE_SCALE;
	float2 texel_floored = floor(texel);
	float2 s = frac(texel);
	float2 region_range = 0.5 - 0.5 / scale;

	// Figure out where in the texel to sample to get correct pre-scaled bilinear.
	// Uses the hardware bilinear interpolator to avoid having to sample 4 times manually.

	float2 center_dist = s - 0.5;
	float2 f = (center_dist - clamp(center_dist, -region_range, region_range)) * scale + 0.5;

	float2 mod_texel = texel_floored + f;
	return INPUT.SampleLevel(sam, mod_texel * inputPt, 0);
}
