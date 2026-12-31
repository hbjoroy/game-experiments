// Shared by everything built by assets/scripts/build_town.py.
//
// Light: the direct sun is Godot's own lamp; everything else that reaches a surface was baked into
// the light atlas (UV2) by assets/scripts/blender_light.py, as sqrt(irradiance / pi / scale).
global uniform sampler2D light_sky : hint_default_black, filter_linear_mipmap, repeat_disable;
global uniform sampler2D light_sun : hint_default_black, filter_linear_mipmap, repeat_disable;
global uniform vec4 light_scale; // of the sky's map, of the sun's map
global uniform vec4 light_ground; // world x, z to atlas: u = x * a + b, v = -z * c + d
global uniform vec4 home_air; // the light in the middle of the home's rooms
global uniform vec4 home_scale; // of the rooms' two maps
global uniform sampler2D town_noise : filter_linear_mipmap, repeat_enable;

// Under a canopy a camera sees black; eyes get used to it. Lifts only what is in deep shade.
vec3 eased(vec3 light) {
	float amount = max(dot(light, vec3(0.3, 0.6, 0.1)), 0.0005);
	return light * pow(max(0.12 / amount, 1.0), 0.36);
}

vec3 baked_light(vec2 uv) {
	vec3 a = textureLod(light_sky, uv, 0.0).rgb;
	vec3 b = textureLod(light_sun, uv, 0.0).rgb;
	return eased(a * a * light_scale.x + b * b * light_scale.y);
}

// Rooms are a hundred times darker than the street, and their corners ten times darker than the window
// sill. The eye evens that out; a camera does not. This is the eye.
vec3 as_seen(vec3 light) {
	float amount = max(dot(light, vec3(0.3, 0.6, 0.1)), 0.0005);
	return light * 2.6 * pow(amount / 0.1, -0.38);
}

// The light on the ground at a place, for things that stand on it.
vec3 ground_light(vec2 xz) {
	return baked_light(vec2(xz.x * light_ground.x + light_ground.y, -xz.y * light_ground.z + light_ground.w));
}

// Tilts a normal by a tangent-space one, from the screen derivatives of position and uv: the town's
// meshes carry no tangents.
vec3 bend_normal(vec3 n, vec3 vertex, vec2 uv, vec2 slope) {
	vec3 px = dFdx(vertex), py = dFdy(vertex);
	vec2 ux = dFdx(uv), uy = dFdy(uv);
	vec3 a = cross(py, n), b = cross(n, px);
	vec3 t = a * ux.x + b * uy.x;
	vec3 s = a * ux.y + b * uy.y;
	float k = inversesqrt(max(max(dot(t, t), dot(s, s)), 1e-20));
	return normalize(n + (t * slope.x + s * slope.y) * k);
}

vec2 slope_of(vec3 normal_sample) {
	return normal_sample.xy * 2.0 - 1.0;
}

// The light reaching something that stands in the open, for models that are not in the light maps:
// people, cars, plants. Between the houses it is the light of the ground there; above the roofs, and
// outside the mapped ground, that of the open sky. The surroundings' answer to the sun comes from
// below and the sides, the sky's from above.
vec3 open_air_light(vec3 world, vec3 n) {
	vec2 door = world.xz - vec2(396.63, -166.85); // the home's own corner and directions, as in room.gdshader
	vec2 room = vec2(dot(door, vec2(-0.690457, -0.723374)), dot(door, vec2(0.723374, -0.690457)));
	if (world.y > 5.9 && world.y < 8.8 && room.x > -2.3 && room.x < 5.7 && room.y > 0.0 && room.y < 10.0) {
		return as_seen(home_air.rgb) * (1.0 + 0.2 * n.y);
	}
	const vec4 window = vec4(225.0, -335.0, 575.0, 15.0); // of the ground's map: world x and z
	// The open sky, and sunlit ground around.
	vec3 a = sqrt(vec3(0.20, 0.27, 0.40) / max(light_scale.x, 0.01));
	vec3 b = sqrt(vec3(0.20, 0.16, 0.12) / max(light_scale.y, 0.01));
	if (all(greaterThan(world.xz, window.xy)) && all(lessThan(world.xz, window.zw))) {
		vec2 uv = vec2(world.x * light_ground.x + light_ground.y, -world.z * light_ground.z + light_ground.w);
		float high = smoothstep(5.0, 13.0, world.y);
		a = mix(textureLod(light_sky, uv, 0.0).rgb, a, high);
		b = mix(textureLod(light_sun, uv, 0.0).rgb, b, high);
	}
	float up = 0.5 + 0.5 * n.y;
	vec3 sky = a * a * light_scale.x;
	vec3 sun = b * b * light_scale.y;
	// What the sunlit ground sends back up: most where much of the sky is open.
	float open = clamp(dot(sky, vec3(0.3, 0.6, 0.1)) * 3.4, 0.0, 1.0);
	vec3 ground = light_scale.z * vec3(0.17, 0.145, 0.11) * open * open;
	return eased(sky * mix(0.28, 1.0, up) + sun * mix(1.1, 0.7, up) + ground * (1.0 - up) * (1.0 - 0.5 * up));
}
