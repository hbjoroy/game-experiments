shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// Everything painted, plastic or metal in the streets: COLOR.rgb is its colour, a its roughness.
uniform sampler2D nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;

void fragment() {
	vec4 fine = texture(town_noise, UV * 0.9 + UV2 * 40.0);
	vec4 grain = texture(town_noise, UV * 5.0);
	vec3 c = COLOR.rgb;
	// Salt and sun: chalky where it faces up, a little uneven everywhere.
	vec3 up = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
	float top = clamp(dot(NORMAL, up), 0.0, 1.0);
	float luma = dot(c, vec3(0.3, 0.6, 0.1));
	c = mix(c, vec3(0.42, 0.40, 0.36), (0.05 + 0.16 * top) * smoothstep(0.35, 0.9, fine.g) * (1.0 - luma));
	c *= 0.90 + 0.18 * fine.r;
	ALBEDO = c;
	ROUGHNESS = clamp(COLOR.a + (grain.g - 0.5) * 0.18 + 0.12 * top * fine.g, 0.04, 1.0);
	SPECULAR = 0.5;
	NORMAL = bend_normal(NORMAL, VERTEX, UV, slope_of(texture(nor, UV * 1.7).xyz) * 0.35);
	IRRADIANCE = vec4(baked_light(UV2), 1.0);
}
