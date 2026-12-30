shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "town.gdshaderinc"

// Everything on a boat: painted planks and glass fibre, wood, rope and nets, canvas, steel. `kind` picks one.
//
// COLOR.rgb = colour (linear); COLOR.a = whose colour it is: 1 as given, 0.5 times this boat's
// `paint_colour`, 0 times its stripe colour (one of a few harbour colours, picked by `dust`, which is
// different for every boat and does not change while it bobs).
// UV (with V as in Blender): metres. On planked hulls y counts the planks; y > 90 is plain paint. On decks y > 400 has caulked seams.
// VERTEX.y = 0 is the waterline.

instance uniform vec3 paint_colour : instance_index(0) = vec3(0.75, 0.75, 0.73); // linear
instance uniform float dust : hint_range(0.0, 1.0), instance_index(1) = 0.45; // also how worn it is

uniform int kind : hint_enum("Paint", "Wood", "Rope", "Canvas", "Metal") = 0;
uniform float rough = 0.35;
uniform float relief = 1.0;

varying vec3 at;
varying vec3 up_side;

float hash12(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * 0.1031);
	q += dot(q, q.yzx + 33.33);
	return fract((q.x + q.y) * q.z);
}

float noise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash12(i), hash12(i + vec2(1, 0)), f.x), mix(hash12(i + vec2(0, 1)), hash12(i + vec2(1, 1)), f.x), f.y);
}

float cloud(vec2 p) {
	return noise2(p) * 0.55 + noise2(p * 2.3 + 7.0) * 0.3 + noise2(p * 5.1 + 3.0) * 0.15;
}

vec3 stripe_colour() {
	const vec3 tones[6] = vec3[6](vec3(0.015, 0.09, 0.30), vec3(0.02, 0.23, 0.33), vec3(0.012, 0.035, 0.13), vec3(0.02, 0.16, 0.10), vec3(0.33, 0.03, 0.02), vec3(0.03, 0.17, 0.42));
	return tones[int(floor(fract(dust * 47.31) * 5.999))];
}

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	at = VERTEX;
	up_side = NORMAL;
}

void fragment() {
	vec4 tone = clamp(COLOR, 0.0, 1.0); // at the edge of a sliver MSAA shoots far past the corners' colours
	vec2 uv = vec2(UV.x, 1.0 - UV.y); // glTF turns V upside down
	vec3 n = normalize((FRONT_FACING ? up_side : -up_side) + vec3(0.0, 1e-4, 0.0));
	vec2 side = abs(n.y) > 0.7 ? at.xz : vec2(at.x + at.z * 0.8, at.y);
	vec3 base = tone.rgb * mix(mix(stripe_colour(), paint_colour, clamp(tone.a * 2.0, 0.0, 1.0)), vec3(1.0), clamp(tone.a * 2.0 - 1.0, 0.0, 1.0));
	float r = rough;
	float metal = 0.0;
	float bump = 0.0; // height in metres
	float shade = 1.0;
	float near = clamp(1.0 - (length(fwidth(at)) - 0.004) * 90.0, 0.0, 1.0);
	if (kind == 0) {
		float worn = 0.35 + 0.65 * dust;
		float patchy = cloud(side * 2.1 + dust * 31.0);
		base *= 0.93 + 0.12 * patchy;
		if (uv.y < 90.0) {
			// planks: a hairline seam that has opened here and there, each plank a shade of its own
			float plank = floor(uv.y);
			float d = min(fract(uv.y), 1.0 - fract(uv.y));
			float w = max(fwidth(uv.y), 0.02);
			float seam = (1.0 - smoothstep(0.02, 0.02 + w * 1.5, d)) * clamp(0.05 / w, 0.0, 1.0);
			float opened = smoothstep(0.35, 0.75, noise2(vec2(uv.x * 1.7, plank * 3.7)));
			base *= 0.97 + 0.06 * hash12(vec2(plank, floor(uv.x / 2.6 + hash12(vec2(plank, 3.0)))));
			shade *= 1.0 - seam * (0.22 + 0.45 * opened);
			bump -= 0.0022 * smoothstep(0.10, 0.0, d) * near;
			bump += 0.0012 * noise2(vec2(uv.x * 1.3, uv.y * 2.0));
		}
		// brush marks and flaking: older coats show through on wooden boats
		float flake = smoothstep(0.725, 0.765, cloud(side * vec2(5.0, 9.0) + 11.0) + 0.05 * worn + 0.05 * noise2(side * 60.0)) * (uv.y < 90.0 ? 1.0 : 0.0) * worn;
		base = mix(base, mix(vec3(0.30, 0.24, 0.17), stripe_colour() * 1.3 + 0.05, step(0.5, noise2(side * 1.1))), flake * 0.75);
		bump -= 0.0008 * flake * near;
		// rust and dirt running down from the rail, and the green line at the water
		float run = smoothstep(0.62, 0.95, noise2(vec2(side.x * 9.0, side.y * 0.7 + dust * 9.0))) * (1.0 - abs(n.y)) * smoothstep(0.1, 0.5, at.y);
		base = mix(base, base * vec3(0.72, 0.58, 0.42), run * 0.55 * worn);
		float slime = smoothstep(0.17, 0.02, at.y + 0.10 * (cloud(vec2(side.x * 3.0, 2.0)) - 0.5) - 0.02) * (1.0 - smoothstep(0.7, 0.9, abs(n.y)));
		base = mix(base, vec3(0.055, 0.060, 0.028) * (0.6 + patchy), slime * (0.35 + 0.4 * worn));
		r = mix(r, 0.62, max(max(flake, run * 0.5), worn * 0.45 * patchy));
		r = mix(r, 0.22, slime * 0.6);
		// salt and dust on what lies flat
		base = mix(base, vec3(0.60, 0.56, 0.48), clamp(n.y, 0.0, 1.0) * dust * 0.28 * patchy);
	} else if (kind == 1) {
		vec2 g = uv.y > 90.0 ? uv - vec2(0.0, 500.0) : uv;
		float strip = 0.0;
		if (uv.y > 400.0) {
			strip = floor(g.y / 0.06);
			float d = abs(fract(g.y / 0.06) - 0.5) * 0.06;
			float w = max(fwidth(g.y), 0.002);
			float caulk = smoothstep(0.03 - 0.0025 - w, 0.03 - 0.0025, d) * clamp(0.006 / w, 0.0, 1.0);
			shade *= 1.0 - 0.85 * caulk;
			base *= 0.85 + 0.3 * hash12(vec2(strip, floor(g.x / 1.7 + hash12(vec2(strip, 1.0)))));
		}
		float grain = noise2(vec2(g.x * 3.0 + strip * 7.0, g.y * 160.0)) * 0.6 + noise2(vec2(g.x * 9.0, g.y * 420.0)) * 0.4;
		base *= mix(1.0, 0.68 + 0.6 * grain, near);
		// varnish gone in places: grey bare wood
		float bare = smoothstep(0.42, 0.68, cloud(at.xz * 1.7 + at.y + dust * 13.0) + 0.25 * dust - 0.08);
		float grey = dot(base, vec3(0.3, 0.6, 0.1));
		base = mix(base * vec3(0.86, 0.72, 0.56), vec3(grey) * vec3(1.02, 0.97, 0.90), bare * 0.8);
		r = mix(0.38, 0.85, bare);
		bump += 0.0006 * grain * near;
	} else if (kind == 2) {
		if (uv.y > 30.0) {
			// a heap of net: folds, and meshes when you stand next to it
			vec2 g = uv + 0.05 * vec2(noise2(uv * 6.0), noise2(uv * 6.0 + 9.0));
			float fold = noise2(vec2(g.x * 7.0 + 3.0 * noise2(g * 3.0), g.y * 19.0)) * 0.6 + noise2(g * 34.0) * 0.4;
			vec2 m = abs(fract(mat2(vec2(0.7, 0.7), vec2(-0.7, 0.7)) * g / 0.022) - 0.5);
			float thread = smoothstep(0.30, 0.46, max(m.x, m.y));
			shade *= mix(0.62, mix(0.34, 1.15, thread), near) * (0.45 + 0.9 * fold);
			bump += 0.018 * fold + 0.002 * thread * near;
		} else {
			float lay = abs(fract(uv.x / 0.030 + uv.y / 0.030) - 0.5) * 2.0;
			shade *= mix(0.85, 0.45 + 0.65 * smoothstep(0.0, 0.6, lay), near);
			bump += 0.0022 * lay * near;
		}
		base *= 0.85 + 0.3 * cloud(at.xz * 5.0 + at.y * 3.0);
		r = 0.92;
	} else if (kind == 3) {
		vec2 g = vec2(at.x, at.z + at.y);
		float weave = noise2(g * vec2(500.0, 160.0)) * 0.5 + noise2(g * vec2(160.0, 500.0)) * 0.5;
		base *= (0.90 + 0.2 * weave * near) * (0.92 + 0.16 * cloud(g * 3.0));
		base = mix(base, base * 0.75 + 0.10, (0.25 + 0.5 * dust) * clamp(n.y, 0.0, 1.0)); // bleached on top
		bump += 0.010 * noise2(g * vec2(3.0, 1.2)) + 0.004 * noise2(g * vec2(9.0, 3.0));
		r = 0.88;
		BACKLIGHT = base * 0.35;
	} else {
		metal = 0.85;
		float stain = smoothstep(0.62, 0.82, cloud(vec2(at.x + at.z, at.y) * 7.0)) * dust;
		base = mix(base, vec3(0.28, 0.15, 0.07), stain * 0.5);
		metal *= 1.0 - 0.7 * stain;
		r = mix(rough, 0.6, stain);
	}
	ALBEDO = base * shade;
	ROUGHNESS = clamp(r, 0.05, 1.0);
	METALLIC = metal;
	SPECULAR = kind == 0 ? 0.5 : 0.35;
	AO = kind == 0 && !FRONT_FACING ? 0.35 : 1.0;
	// the slope of `bump`, from how it changes between pixels
	vec3 px = dFdx(VERTEX);
	vec3 py = dFdy(VERTEX);
	vec3 r1 = cross(py, NORMAL);
	vec3 r2 = cross(NORMAL, px);
	float area = dot(px, r1);
	vec3 slope = sign(area) * (dFdx(bump) * r1 + dFdy(bump) * r2);
	NORMAL = normalize(abs(area) * NORMAL - slope * relief);
	// the town's baked light, in place of the open sky everywhere
	IRRADIANCE = vec4(open_air_light(world_pos, normalize(mat3(INV_VIEW_MATRIX) * NORMAL)), 1.0);
}
