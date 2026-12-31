shader_type spatial;
render_mode specular_schlick_ggx, cull_back;
#include "town.gdshaderinc"

// A surface in the home: a scan laid on from the three directions of the house, tinted by COLOR.rgb,
// lit by the rooms' own light map (UV2).
global uniform sampler2D home_sky : hint_default_black, filter_linear, repeat_disable;
global uniform sampler2D home_sun : hint_default_black, filter_linear, repeat_disable;
uniform sampler2D col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D grain : source_color, filter_linear_mipmap_anisotropic, repeat_enable; // oak
uniform float tile = 1.0; // repeats per metre
uniform float relief = 1.0;
uniform float rough = 1.0;
uniform float own : hint_range(0.0, 1.0) = 0.5; // how much of the scan's pattern shows in the paint
uniform float wooden = 0.0; // brown paint is not paint but wood
uniform float metal = 0.0;

// The house stands askew: its own directions, east and south (world x, z).
const vec2 ALONG = vec2(-0.690457, -0.723374);
const vec2 INTO = vec2(0.723374, -0.690457);
const vec2 CORNER = vec2(396.63, -166.85);

varying vec3 place; // in the house: along the street wall, into the house, up
varying vec3 facing;

void vertex() {
	vec3 w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 n = mat3(MODEL_MATRIX) * NORMAL;
	vec2 d = w.xz - CORNER;
	place = vec3(dot(d, ALONG), dot(d, INTO), w.y);
	facing = vec3(dot(n.xz, ALONG), dot(n.xz, INTO), n.y);
}

void fragment() {
	vec3 f = abs(facing);
	vec2 uv = f.z > max(f.x, f.y) ? place.xy : f.x > f.y ? place.yz : place.xz;
	vec2 metres = uv;
	uv *= tile;
	vec3 paint = COLOR.rgb;
	vec3 scan = texture(col, uv).rgb;
	vec3 even = textureLod(col, uv, 20.0).rgb;
	vec3 o = texture(orm, uv).rgb;
	vec3 c = paint * mix(vec3(1.0), scan / max(even, vec3(0.05)), own);
	float r = clamp(rough * mix(1.0, o.g / max(textureLod(orm, uv, 20.0).g, 0.1), 0.6), 0.04, 1.0);
	if (wooden > 0.0) {
		float brown = smoothstep(0.55, 0.30, paint.b / max(paint.r, 0.01)) * step(0.02, paint.r);
		vec2 along = f.z > max(f.x, f.y) ? metres.yx : metres;
		vec3 g = texture(grain, along * vec2(1.1, 0.55)).rgb / max(textureLod(grain, along, 20.0).rgb, vec3(0.05));
		c *= mix(vec3(1.0), g, brown);
	}
	ALBEDO = c;
	METALLIC = metal;
	ROUGHNESS = r;
	SPECULAR = 0.45;
	NORMAL = bend_normal(NORMAL, VERTEX, metres, slope_of(texture(nor, uv).xyz) * relief);
	vec3 a = texture(home_sky, UV2).rgb;
	vec3 b = texture(home_sun, UV2).rgb;
	vec3 light = as_seen(a * a * home_scale.x + b * b * home_scale.y);
	IRRADIANCE = vec4(light * mix(1.0, o.r, 0.6), 1.0);
	// What a wall mirrors is a room about as bright as the light that falls on it.
	float seen = clamp(dot(light, vec3(0.3, 0.6, 0.1)) / (0.35 * home_scale.x + 1e-4), 0.0, 1.0);
	RADIANCE = vec4(light * 0.8, 1.0);
	AO = mix(1.0, o.r, 0.5) * mix(0.8, 1.0, seen);
	AO_LIGHT_AFFECT = 0.2;
}
