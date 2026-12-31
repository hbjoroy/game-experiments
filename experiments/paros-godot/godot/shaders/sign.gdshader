shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// Painted boards: UV points into the sheet of signs.
uniform sampler2D sheet : source_color, filter_linear_mipmap_anisotropic, repeat_disable;

void fragment() {
	vec4 n = texture(town_noise, UV * vec2(3.0, 9.0));
	vec3 c = texture(sheet, UV).rgb;
	ALBEDO = mix(c, vec3(dot(c, vec3(0.33))), 0.12) * (0.82 + 0.2 * n.r);
	ROUGHNESS = 0.45 + 0.2 * n.g;
	IRRADIANCE = vec4(baked_light(UV2), 1.0);
}
