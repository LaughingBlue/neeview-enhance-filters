//!NEEVIEW EFFECT
//!VERSION 1
//!DESC LCAS

// Converted from LCAS.hlsl
// (sha256 3d030d7ed3b242f02a39a5c197e28d21185b52dda284ac44f497410beb550ffe).
// Obtained from Magpie v0.10.4 (https://github.com/Blinue/Magpie), which distributes it under GPL-3.0.
// Original work: Magpie, based on FidelityFX CAS by Advanced Micro Devices, Inc. (https://github.com/GPUOpen-Effects/FidelityFX-CAS), MIT License.
// Modified 2026-12-14: converted to the NeeView filter format. See THIRD-PARTY-NOTICES.md for the licenses.
//
// Original file header:
// This is a combination of linear interpolation and light version of cas


//!PARAMETER
//!LABEL Sharpness
//!DEFAULT 0.5
//!MIN 0
//!MAX 1
//!STEP 0.01
float sharpness;

//!TEXTURE
Texture2D INPUT;

//!TEXTURE
Texture2D OUTPUT;

//!SAMPLER
//!FILTER LINEAR
SamplerState sam;

//!PASS 1
//!IN INPUT
//!OUT OUTPUT
//!BLOCK_SIZE 16
//!NUM_THREADS 64

float3 LCAS(uint2 ip, float peak) {

	float2 pos = (ip + 0.5f) * GetOutputPt();
	float2 inputPt = GetInputPt();

	// fetch a 3x3 neighborhood around the pixel 'e',
	//	a b c
	//	d(e)f
	//	g h i
	float3 a = INPUT.SampleLevel(sam, pos + float2(-inputPt.x, -inputPt.y), 0).rgb;
	float3 b = INPUT.SampleLevel(sam, pos + float2(0, -inputPt.y), 0).rgb;
	float3 c = INPUT.SampleLevel(sam, pos + float2(inputPt.x, -inputPt.y), 0).rgb;
	float3 d = INPUT.SampleLevel(sam, pos + float2(-inputPt.x, 0), 0).rgb;
	float3 f = INPUT.SampleLevel(sam, pos + float2(inputPt.x, 0), 0).rgb;
	float3 g = INPUT.SampleLevel(sam, pos + float2(-inputPt.x, inputPt.y), 0).rgb;
	float3 h = INPUT.SampleLevel(sam, pos + float2(0, inputPt.y), 0).rgb;
	float3 i = INPUT.SampleLevel(sam, pos + float2(inputPt.x, inputPt.y), 0).rgb;

	float3 x = a + c + g + i;
	float3 y = b + d + f + h;
	
	float3 e = INPUT.SampleLevel(sam, pos + float2(inputPt.x * 0.25, inputPt.y * 0.5), 0).rgb;
	e += INPUT.SampleLevel(sam, pos + float2(-inputPt.x * 0.25, -inputPt.y * 0.5), 0).rgb;
	e += INPUT.SampleLevel(sam, pos + float2(inputPt.x * 0.5, -inputPt.y * 0.25), 0).rgb;
	e += INPUT.SampleLevel(sam, pos + float2(-inputPt.x * 0.5, inputPt.y * 0.25), 0).rgb;
	e /= 4;

	// Soft min and max.
	//  a b c
	//  d e f
	//  g h i
	float3 mnRGB = min(min(min(min(d, e), min(f, b)), h), min(min(a, i), min(c, g)));

	float3 mxRGB = max(max(max(max(d, e), max(f, b)), h), max(max(a, i), max(c, g)));

	// Shaping amount of sharpening.
	float3 wRGB = sqrt(min(mnRGB, 1.0 - mxRGB) / mxRGB) * peak;

	// Filter shape.
	//  w w w 
	//  w 1 w
	//  w w w 
	float3 color = ((x + y) * wRGB + (e * 5.0 - (x + y * 2.0 + e * 4.0) / 4.0)) / (1.0 + 8.0 * wRGB);
	return (color + clamp(color, mnRGB, mxRGB) * 4.0) / 5.0;
}

void Pass1(uint2 blockStart, uint3 threadId) {
	uint2 gxy = blockStart + Rmp8x8(threadId.x);

	const uint2 outputSize = GetOutputSize();
	if (gxy.x >= outputSize.x || gxy.y >= outputSize.y) {
		return;
	}

	const float peak = lerp(0, -0.1111111111111111, sharpness);

	OUTPUT[gxy] = float4(LCAS(gxy, peak), 1);

	gxy.x += 8u;
	OUTPUT[gxy] = float4(LCAS(gxy, peak), 1);

	gxy.y += 8u;
	OUTPUT[gxy] = float4(LCAS(gxy, peak), 1);

	gxy.x -= 8u;
	OUTPUT[gxy] = float4(LCAS(gxy, peak), 1);
}
