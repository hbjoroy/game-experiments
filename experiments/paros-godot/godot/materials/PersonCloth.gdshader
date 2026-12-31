// Cloth: the garment's light and shade times its dye, a woven thread, soft creases and a faint fuzz.
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

#include "res://shaders/town.gdshaderinc"

uniform float surroundings = 1.0; // the light from around, against that of the open air here
uniform sampler2D colour_map : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D weave_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D folds_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 dye : source_color = vec3(1.0);
uniform float metres = 1.0; // of cloth to one unit of UV
uniform float own_normal = 0.0; // strength of the garment's own normal map
uniform float weave = 0.5;
uniform float folds = 0.25;
uniform float thin = 0.0; // how much light comes through
uniform float base_roughness = 0.86;

void fragment() {
	IRRADIANCE = vec4(open_air_light((INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz, normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz)) * surroundings, 1.0);
	vec4 cloth = texture(colour_map, UV);
	if (cloth.a < 0.4) {
		discard;
	}
	vec3 colour = cloth.rgb * dye;
	vec2 size = UV * metres;
	float distance_to_eye = length(VERTEX);
	vec2 thread = texture(weave_map, size * 28.0).xy * 2.0 - 1.0;
	vec2 crease = texture(folds_map, size * 1.1).xy * 2.0 - 1.0;
	vec2 sewn = (texture(normal_map, UV).xy * 2.0 - 1.0) * own_normal;
	float near = smoothstep(5.0, 1.0, distance_to_eye);
	vec2 bump = sewn + crease * folds + thread * weave * near;
	NORMAL_MAP = vec3(clamp(bump, -0.95, 0.95) * 0.5 + 0.5, 1.0);
	NORMAL_MAP_DEPTH = 1.0;

	float inside = FRONT_FACING ? 1.0 : 0.7;
	ALBEDO = colour * inside * (1.0 - 0.12 * length(thread) * near);
	ROUGHNESS = base_roughness + 0.08 * length(thread) * near;
	SPECULAR = 0.22 * COLOR.r;
	AO = COLOR.r * inside;
	AO_LIGHT_AFFECT = 0.35;
	BACKLIGHT = colour * thin;
}
