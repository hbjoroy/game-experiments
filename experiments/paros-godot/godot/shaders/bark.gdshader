shader_type spatial;
// Trunks, branches and stems. Moves with the same wind as foliage.gdshader, so twigs stay attached.
// For the vertex colours see vegetation.gdshaderinc.

#include "vegetation.gdshaderinc"

uniform sampler2D albedo_map : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
/// Red: occlusion, green: roughness.
uniform sampler2D orm_map : hint_default_white, filter_linear_mipmap, repeat_enable;
/// Multiplies the colour.
uniform vec3 tint : source_color = vec3(1.0);
/// 0 = grey, 1 = as scanned.
uniform float saturation : hint_range(0.0, 2.0) = 1.0;
/// Brightness multiplier (the scans of bark are dark).
uniform float brightness : hint_range(0.0, 4.0) = 1.0;
uniform float normal_depth : hint_range(0.0, 3.0) = 1.0;
/// Darkness inside the crown (from the vertex colour).
uniform float occlusion : hint_range(0.0, 1.0) = 0.9;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 offset = wind_offset(world_pos, vec4(COLOR.rgb, 0.0), TIME);
	world_pos += offset;
	VERTEX += to_model(offset, MODEL_MATRIX);
}

void fragment() {
	vec3 colour = texture(albedo_map, UV).rgb;
	vec3 orm = texture(orm_map, UV).rgb;
	ALBEDO = clamp(mix(vec3(dot(colour, vec3(0.3, 0.6, 0.1))), colour, saturation) * tint * brightness, 0.0, 1.0);
	NORMAL_MAP = texture(normal_map, UV).rgb;
	NORMAL_MAP_DEPTH = normal_depth;
	ROUGHNESS = orm.g;
	SPECULAR = 0.3;
	AO = orm.r * mix(1.0, COLOR.b, occlusion);
	AO_LIGHT_AFFECT = 0.2;
	IRRADIANCE = vec4(ambient_light(world_pos, normalize(mat3(INV_VIEW_MATRIX) * NORMAL)), 1.0);
}
