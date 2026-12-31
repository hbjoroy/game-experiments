// Hair cards: two highlights along the strands (Kajiya and Kay's model, one the colour of the light
// and one tinted), and edges that alpha-to-coverage smooths where MSAA is on.
shader_type spatial;
render_mode cull_disabled, depth_draw_opaque;

#include "res://shaders/town.gdshaderinc"

uniform float surroundings = 1.0; // the light from around, against that of the open air here
uniform sampler2D colour_map : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 dye : source_color = vec3(0.3, 0.2, 0.12);
uniform float gloss : hint_range(0.0, 1.0) = 0.5;
uniform float cut = 0.38;

varying vec3 strand;

void vertex() {
	strand = normalize((MODELVIEW_MATRIX * vec4(BINORMAL, 0.0)).xyz);
}

void fragment() {
	IRRADIANCE = vec4(open_air_light((INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz, normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz)) * surroundings, 1.0);
	vec4 lock = texture(colour_map, UV);
	// Keep the cards as dense from afar as they are up close, although smaller mips average the gaps in.
	vec2 texels = UV * vec2(textureSize(colour_map, 0));
	float level = max(0.0, 0.5 * log2(max(dot(dFdx(texels), dFdx(texels)), dot(dFdy(texels), dFdy(texels)))));
	float alpha = lock.a * (1.0 + 0.22 * level);
	ALPHA = clamp((alpha - cut) / max(fwidth(alpha), 0.0001) + 0.5, 0.0, 1.0);
	ALPHA_SCISSOR_THRESHOLD = 0.5;
	ALPHA_ANTIALIASING_EDGE = 0.3;
	ALPHA_TEXTURE_COORDINATE = texels;
	float shade = lock.r;
	ALBEDO = (dye + 0.006) * (0.6 + 0.9 * shade * shade);
	ROUGHNESS = 0.55;
	SPECULAR = 0.12;
	METALLIC = shade; // handed to light(): lifts the highlight on the bright strands
	AO = mix(0.35, 1.0, COLOR.r);
	AO_LIGHT_AFFECT = 0.45;
}

float along(vec3 t, vec3 n, float shift, vec3 h, float power) {
	float th = dot(normalize(t + n * shift), h);
	return pow(sqrt(max(1.0 - th * th, 0.0)), power) * smoothstep(-1.0, 0.0, th + 0.6);
}

void light() {
	vec3 n = NORMAL;
	float wrap = clamp((dot(n, LIGHT) + 0.35) / 1.35, 0.0, 1.0);
	DIFFUSE_LIGHT += wrap * wrap * ATTENUATION * LIGHT_COLOR / PI;
	vec3 h = normalize(LIGHT + VIEW);
	float lit = clamp(dot(n, LIGHT) * 1.5 + 0.2, 0.0, 1.0) * ATTENUATION;
	float first = along(strand, n, 0.08, h, 90.0) * 0.045;
	float second = along(strand, n, -0.12, h, 26.0) * 0.075;
	SPECULAR_LIGHT += (vec3(first) + second * mix(ALBEDO * 3.0, vec3(0.5), 0.06)) * gloss * lit * LIGHT_COLOR * (0.4 + 0.6 * METALLIC);
}
