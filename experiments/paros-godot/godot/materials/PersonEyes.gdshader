// Eyes (left half of the image) and teeth (right half): wet, with a clear coat over the iris.
shader_type spatial;

#include "res://shaders/town.gdshaderinc"

uniform float surroundings = 1.0; // the light from around, against that of the open air here
uniform sampler2D colour_map : source_color, filter_linear_mipmap_anisotropic, repeat_disable;

void fragment() {
	IRRADIANCE = vec4(open_air_light((INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz, normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz)) * surroundings, 1.0);
	bool tooth = UV.x > 0.5;
	vec3 colour = texture(colour_map, UV).rgb;
	// The lids and the socket shade the white of the eye.
	ALBEDO = colour * (tooth ? vec3(0.62, 0.58, 0.52) : vec3(0.80, 0.77, 0.75)) * mix(0.45, 1.0, COLOR.r);
	ROUGHNESS = tooth ? 0.35 : 0.12;
	SPECULAR = 0.5;
	CLEARCOAT = tooth ? 0.0 : 1.0;
	CLEARCOAT_ROUGHNESS = 0.03;
	AO = tooth ? COLOR.r * 0.6 : 0.4 + 0.6 * COLOR.r;
	AO_LIGHT_AFFECT = 0.5;
	SSS_STRENGTH = tooth ? 0.0 : 0.05;
}
