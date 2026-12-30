shader_type spatial;
render_mode specular_schlick_ggx, blend_mix, depth_draw_never;
#include "town.gdshaderinc"

// Road paint, worn off where the stones of the asphalt stand highest. UV: metres.
uniform sampler2D col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm : filter_linear_mipmap_anisotropic, repeat_enable;

void fragment() {
	vec2 place = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xz;
	float stone = texture(orm, place * 0.5).b;
	vec4 n = texture(town_noise, place * 0.09);
	vec4 f = texture(town_noise, place * 0.9);
	ALBEDO = vec3(0.70, 0.69, 0.65) * (0.75 + 0.3 * f.r);
	ALPHA = smoothstep(0.25, 0.60, 1.05 - n.r * 0.7 - f.g * 0.35 - (stone - 0.5) * 0.5) * 0.88;
	ROUGHNESS = 0.7;
	IRRADIANCE = vec4(baked_light(UV2), 1.0);
}
