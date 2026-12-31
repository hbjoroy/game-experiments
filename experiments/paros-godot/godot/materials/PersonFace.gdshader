// Eyebrows, eyelashes and beard: small cards of hair, matt, and blended: they are too fine for a cut edge.
shader_type spatial;
render_mode cull_disabled, depth_prepass_alpha;

#include "res://shaders/town.gdshaderinc"

uniform float surroundings = 1.0; // the light from around, against that of the open air here
uniform sampler2D colour_map : source_color, filter_linear_mipmap_anisotropic, repeat_disable;

void fragment() {
	IRRADIANCE = vec4(open_air_light((INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz, normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz)) * surroundings, 1.0);
	vec4 hair = texture(colour_map, UV);
	ALBEDO = hair.rgb * 0.8;
	ALPHA = smoothstep(0.08, 0.85, hair.a);
	ROUGHNESS = 0.7;
	SPECULAR = 0.2;
	AO = COLOR.r;
}
