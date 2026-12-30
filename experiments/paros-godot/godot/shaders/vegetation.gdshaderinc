#include "town.gdshaderinc"

// Shared by foliage.gdshader and bark.gdshader. COLOR_0 of every vegetation model holds
//   red   sway: 0 = fixed (trunk, foot of a grass blade) .. 1 = twig tips
//   green phase: a smooth random wind phase, the same for a twig and the wood it sits on
//   blue  open sky: 1 = outside of the crown .. about 0.15 = deep inside it
//   alpha a random number per twig card (its brightness)

group_uniforms wind;
/// How far the tips move, in metres.
uniform float sway_metres : hint_range(0.0, 0.5) = 0.06;
/// How fast they move; 1 is a light sea breeze.
uniform float sway_speed : hint_range(0.0, 4.0) = 1.0;
/// Trembling of single leaves, in metres.
uniform float flutter_metres : hint_range(0.0, 0.05) = 0.006;
/// Where the wind blows to (world x, z).
uniform vec2 wind_to = vec2(0.45, 0.9);
group_uniforms;

vec3 wind_offset(vec3 world, vec4 data, float time) {
	float t = time * sway_speed;
	float gust = 0.65 + 0.35 * sin(t * 0.37 + dot(world.xz, vec2(0.06, 0.045)));
	float a = data.g * 6.2832 + dot(world.xz, vec2(0.31, 0.23));
	float swing = 0.35 + 0.65 * sin(t * 1.25 + a) + 0.25 * sin(t * 2.9 + a * 1.7);
	vec3 to = vec3(wind_to.x, 0.0, wind_to.y);
	vec3 across = vec3(-wind_to.y, 0.35 * sin(a * 2.0), wind_to.x);
	vec3 push = to * swing + across * 0.35 * sin(t * 1.7 + a * 2.3);
	float quick = dot(world, vec3(9.1, 7.3, 8.3));
	vec3 tremble = vec3(sin(t * 7.1 + quick), sin(t * 8.3 + quick * 1.3), sin(t * 6.4 + quick * 0.8));
	return (push * sway_metres + tremble * flutter_metres) * gust * data.r;
}

// Turns a world space offset into model space (the model may be turned and stretched, not sheared).
vec3 to_model(vec3 offset, mat4 model) {
	mat3 m = mat3(model);
	return (offset * m) / vec3(dot(m[0], m[0]), dot(m[1], m[1]), dot(m[2], m[2]));
}

// The town's light that reaches a plant from the side of `normal` (world space), instead of the
// open sky's: a pot in an alley is as dark as the alley.
vec3 ambient_light(vec3 world_pos, vec3 normal) {
	return open_air_light(world_pos, normal);
}
