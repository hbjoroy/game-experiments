// Skin. Vertex colour (blender_people.py): red is openness to the sky, green nearness of the hair, blue the beard.
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;

#include "res://shaders/town.gdshaderinc"

uniform float surroundings = 1.0; // the light from around, against that of the open air here
uniform sampler2D colour_map : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D detail_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 tone : source_color = vec3(1.0);
uniform vec3 scalp : source_color = vec3(0.12, 0.09, 0.07);
uniform vec3 beard : source_color = vec3(0.10, 0.07, 0.05);
uniform float tan : hint_range(0.0, 1.0) = 0.35;

void fragment() {
	IRRADIANCE = vec4(open_air_light((INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz, normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz)) * surroundings, 1.0);
	vec3 skin = texture(colour_map, UV).rgb * tone;
	// A summer outdoors: more red-brown pigment, most where the sun gets to.
	float sun = tan * (0.55 + 0.45 * COLOR.r);
	skin *= mix(vec3(1.0), vec3(0.80, 0.62, 0.47), sun);
	float under_hair = smoothstep(0.35, 0.9, COLOR.g);
	ALBEDO = mix(skin, scalp * 0.6, under_hair * 0.85);

	// A short beard: strokes of hair over the skin, dense in the middle and thin at the edge.
	vec2 whisker = texture(detail_map, UV * vec2(74.0, 17.0)).xy * 2.0 - 1.0;
	float bearded = smoothstep(0.0, 0.75, COLOR.b + (whisker.x + whisker.y) * 0.9 * (1.0 - COLOR.b)) * smoothstep(0.02, 0.3, COLOR.b);
	ALBEDO = mix(ALBEDO, beard * (0.8 + (whisker.x + whisker.y) * 2.2), bearded * (0.82 + whisker.y));

	vec3 pores = texture(detail_map, UV * 26.0).xyz;
	pores.xy = mix(pores.xy, whisker * 0.5 + 0.5, bearded);
	NORMAL_MAP = pores;
	float near = smoothstep(4.0, 0.8, length(VERTEX));
	NORMAL_MAP_DEPTH = mix(0.45, 1.6, bearded) * near;

	// Oilier where the light skin of nose, forehead and lips is, drier in the creases of the detail map.
	float light = dot(skin, vec3(0.3, 0.6, 0.1));
	ROUGHNESS = clamp(0.56 - 0.10 * smoothstep(0.25, 0.6, light) + 0.22 * (1.0 - pores.z) + 0.3 * max(under_hair, bearded), 0.3, 0.95);
	SPECULAR = 0.42 * COLOR.r;
	AO = COLOR.r;
	AO_LIGHT_AFFECT = 0.25;
	SSS_STRENGTH = 0.16 * (1.0 - max(under_hair, bearded));
	// Light through ears, nostrils and fingers.
	BACKLIGHT = vec3(0.030, 0.008, 0.004) * (1.0 - under_hair);
}
