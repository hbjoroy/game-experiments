shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, specular_schlick_ggx;
#include "town.gdshaderinc"

// Window glass seen from a room: what it mirrors is the room, not the sky.
varying vec3 place;

void vertex() {
	place = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 around = open_air_light(place, vec3(0.0));
	ALBEDO = vec3(0.80, 0.90, 0.92);
	ALPHA = 0.06 + 0.35 * pow(1.0 - abs(dot(NORMAL, VIEW)), 4.0);
	ROUGHNESS = 0.05;
	SPECULAR = 0.5;
	IRRADIANCE = vec4(around, 1.0);
	RADIANCE = vec4(around, 1.0);
}
