shader_type spatial;
#include "town.gdshaderinc"

// A made-up Greek number plate drawn from UV 0..1 (52 x 11 cm): blue EU band, a black rim, three letters
// and four digits picked from the car's position, so that no two parked cars share a plate. The first
// letter is always a capital pi, which real plates never carry.

instance uniform float dust : hint_range(0.0, 1.0), instance_index(1) = 0.45;

const int GLYPHS = 22; // 0-9, then Pi Alpha Rho Beta Epsilon Eta Kappa Mu Nu Tau Chi Upsilon
const int START[23] = { 0, 8, 10, 16, 27, 30, 38, 48, 50, 65, 75, 78, 81, 87, 97, 101, 104, 107, 111, 114, 116, 118, 121 };
// strokes (x0, y0, x1, y1) on a grid 4 wide and 8 high
const vec4 STROKE[121] = {
	vec4(0.0, 1.3, 0.0, 6.7), vec4(0.0, 6.7, 1.3, 8.0), vec4(1.3, 8.0, 2.7, 8.0), vec4(2.7, 8.0, 4.0, 6.7), vec4(4.0, 6.7, 4.0, 1.3), vec4(4.0, 1.3, 2.7,
	0.0), vec4(2.7, 0.0, 1.3, 0.0), vec4(1.3, 0.0, 0.0, 1.3), vec4(2.4, 0.0, 2.4, 8.0), vec4(2.4, 8.0, 0.6, 6.2), vec4(0.0, 6.5, 1.3, 8.0), vec4(1.3, 8.0,
	2.7, 8.0), vec4(2.7, 8.0, 4.0, 6.7), vec4(4.0, 6.7, 4.0, 5.2), vec4(4.0, 5.2, 0.0, 0.0), vec4(0.0, 0.0, 4.0, 0.0), vec4(0.0, 7.0, 1.2, 8.0), vec4(1.2,
	8.0, 2.8, 8.0), vec4(2.8, 8.0, 3.9, 6.9), vec4(3.9, 6.9, 3.9, 5.3), vec4(3.9, 5.3, 2.8, 4.3), vec4(2.8, 4.3, 4.0, 3.1), vec4(4.0, 3.1, 4.0, 1.3),
	vec4(4.0, 1.3, 2.7, 0.0), vec4(2.7, 0.0, 1.2, 0.0), vec4(1.2, 0.0, 0.0, 1.0), vec4(2.8, 4.3, 1.6, 4.3), vec4(3.0, 0.0, 3.0, 8.0), vec4(3.0, 8.0, 0.0,
	2.2), vec4(0.0, 2.2, 4.0, 2.2), vec4(3.7, 8.0, 0.5, 8.0), vec4(0.5, 8.0, 0.2, 4.6), vec4(0.2, 4.6, 2.7, 4.9), vec4(2.7, 4.9, 4.0, 3.6), vec4(4.0, 3.6,
	4.0, 1.3), vec4(4.0, 1.3, 2.7, 0.0), vec4(2.7, 0.0, 1.2, 0.0), vec4(1.2, 0.0, 0.0, 1.1), vec4(3.0, 8.0, 0.4, 4.0), vec4(0.4, 4.0, 0.0, 2.8), vec4(0.0,
	2.8, 0.0, 1.3), vec4(0.0, 1.3, 1.3, 0.0), vec4(1.3, 0.0, 2.7, 0.0), vec4(2.7, 0.0, 4.0, 1.3), vec4(4.0, 1.3, 4.0, 3.3), vec4(4.0, 3.3, 2.7, 4.6),
	vec4(2.7, 4.6, 1.3, 4.6), vec4(1.3, 4.6, 0.2, 3.5), vec4(0.0, 8.0, 4.0, 8.0), vec4(4.0, 8.0, 1.4, 0.0), vec4(1.2, 4.3, 0.1, 5.4), vec4(0.1, 5.4, 0.1,
	6.9), vec4(0.1, 6.9, 1.2, 8.0), vec4(1.2, 8.0, 2.8, 8.0), vec4(2.8, 8.0, 3.9, 6.9), vec4(3.9, 6.9, 3.9, 5.4), vec4(3.9, 5.4, 2.8, 4.3), vec4(2.8, 4.3,
	1.2, 4.3), vec4(1.2, 4.3, 0.0, 3.1), vec4(0.0, 3.1, 0.0, 1.3), vec4(0.0, 1.3, 1.3, 0.0), vec4(1.3, 0.0, 2.7, 0.0), vec4(2.7, 0.0, 4.0, 1.3), vec4(4.0,
	1.3, 4.0, 3.1), vec4(4.0, 3.1, 2.8, 4.3), vec4(1.0, 0.0, 3.6, 4.0), vec4(3.6, 4.0, 4.0, 5.2), vec4(4.0, 5.2, 4.0, 6.7), vec4(4.0, 6.7, 2.7, 8.0),
	vec4(2.7, 8.0, 1.3, 8.0), vec4(1.3, 8.0, 0.0, 6.7), vec4(0.0, 6.7, 0.0, 4.7), vec4(0.0, 4.7, 1.3, 3.4), vec4(1.3, 3.4, 2.7, 3.4), vec4(2.7, 3.4, 3.8,
	4.5), vec4(0.0, 0.0, 0.0, 8.0), vec4(0.0, 8.0, 4.0, 8.0), vec4(4.0, 8.0, 4.0, 0.0), vec4(0.0, 0.0, 2.0, 8.0), vec4(2.0, 8.0, 4.0, 0.0), vec4(0.8, 2.6,
	3.2, 2.6), vec4(0.0, 0.0, 0.0, 8.0), vec4(0.0, 8.0, 2.8, 8.0), vec4(2.8, 8.0, 4.0, 6.8), vec4(4.0, 6.8, 4.0, 5.0), vec4(4.0, 5.0, 2.8, 3.8), vec4(2.8,
	3.8, 0.0, 3.8), vec4(0.0, 0.0, 0.0, 8.0), vec4(0.0, 8.0, 2.7, 8.0), vec4(2.7, 8.0, 3.8, 7.0), vec4(3.8, 7.0, 3.8, 5.3), vec4(3.8, 5.3, 2.7, 4.3),
	vec4(2.7, 4.3, 0.0, 4.3), vec4(2.7, 4.3, 4.0, 3.1), vec4(4.0, 3.1, 4.0, 1.2), vec4(4.0, 1.2, 2.7, 0.0), vec4(2.7, 0.0, 0.0, 0.0), vec4(4.0, 8.0, 0.0,
	8.0), vec4(0.0, 8.0, 0.0, 0.0), vec4(0.0, 0.0, 4.0, 0.0), vec4(0.0, 4.1, 3.2, 4.1), vec4(0.0, 0.0, 0.0, 8.0), vec4(4.0, 0.0, 4.0, 8.0), vec4(0.0, 4.1,
	4.0, 4.1), vec4(0.0, 0.0, 0.0, 8.0), vec4(4.0, 8.0, 0.0, 3.2), vec4(1.4, 4.9, 4.0, 0.0), vec4(0.0, 0.0, 0.0, 8.0), vec4(0.0, 8.0, 2.0, 3.0), vec4(2.0,
	3.0, 4.0, 8.0), vec4(4.0, 8.0, 4.0, 0.0), vec4(0.0, 0.0, 0.0, 8.0), vec4(0.0, 8.0, 4.0, 0.0), vec4(4.0, 0.0, 4.0, 8.0), vec4(0.0, 8.0, 4.0, 8.0),
	vec4(2.0, 8.0, 2.0, 0.0), vec4(0.0, 0.0, 4.0, 8.0), vec4(0.0, 8.0, 4.0, 0.0), vec4(0.0, 8.0, 2.0, 3.6), vec4(2.0, 3.6, 4.0, 8.0), vec4(2.0, 3.6, 2.0,
	0.0)
};

varying flat vec4 pick_a;
varying flat vec4 pick_b;

float hash11(float p) {
	p = fract(p * 0.1031);
	p *= p + 33.33;
	return fract(p * (p + p));
}

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float seed = floor(NODE_POSITION_WORLD.x * 10.0) * 0.731 + floor(NODE_POSITION_WORLD.z * 10.0) * 1.137 + 211.0;
	pick_a = vec4(10.0, 11.0 + floor(hash11(seed) * 11.0), 11.0 + floor(hash11(seed + 7.7) * 11.0), 1.0 + floor(hash11(seed + 13.1) * 9.0));
	pick_b = vec4(floor(hash11(seed + 19.3) * 10.0), floor(hash11(seed + 23.9) * 10.0), floor(hash11(seed + 31.7) * 10.0), 0.0);
}

float glyph(int k, vec2 p) {
	float d = 9.0;
	for (int i = START[k]; i < START[k + 1]; i++) {
		vec2 a = STROKE[i].xy;
		vec2 b = STROKE[i].zw - a;
		vec2 q = p - a;
		d = min(d, length(q - b * clamp(dot(q, b) / dot(b, b), 0.0, 1.0)));
	}
	return d;
}

void fragment() {
	vec2 p = vec2(UV.x * 520.0, (1.0 - UV.y) * 112.0); // millimetres
	float soft = max(length(fwidth(p)) * 0.5, 0.3);
	vec3 ink = vec3(0.012);
	vec3 col = vec3(0.80, 0.80, 0.78);
	if (p.x < 44.0) {
		col = vec3(0.01, 0.045, 0.30);
		vec2 s = p - vec2(22.0, 78.0);
		float ring = abs(length(s) - 13.0);
		float beat = abs(fract(atan(s.y, s.x) * 12.0 / TAU) - 0.5) * 2.0;
		col = mix(col, vec3(0.75, 0.55, 0.03), smoothstep(2.2 + soft, 2.2 - soft, ring + beat * 2.6));
		vec2 g = (p - vec2(10.0, 14.0)) / 2.6;
		float gr = min(glyph(0, g), glyph(12, g - vec2(6.0, 0.0)));
		vec2 leg = g - vec2(8.0, 3.8);
		gr = min(gr, length(leg - vec2(2.0, -3.8) * clamp(dot(leg, vec2(2.0, -3.8)) / 18.44, 0.0, 1.0)));
		if (g.x > 2.4 && g.x < 5.0 && g.y > 4.4 && g.y < 6.4) { gr = 9.0; }
		col = mix(col, vec3(0.8), smoothstep(0.55 + soft / 2.6, 0.55 - soft / 2.6, gr));
	} else {
		float x = (p.x - 66.0) / 61.5;
		x -= x > 3.0 ? 0.30 : 0.0;
		int slot = int(floor(x));
		if (slot >= 0 && slot < 7) {
			float id = slot < 4 ? pick_a[slot] : pick_b[slot - 4];
			vec2 q = vec2(fract(x) * 61.5 - 4.0, p.y - 19.0) / 9.3;
			float d = glyph(int(id), q);
			col = mix(col, ink, smoothstep(0.62 + soft / 9.3, 0.62 - soft / 9.3, d));
		}
	}
	vec2 rim = min(p, vec2(520.0, 112.0) - p);
	col = mix(ink, col, smoothstep(2.5 - soft, 2.5 + soft, min(rim.x, rim.y)));
	float lie = dust * 0.16;
	ALBEDO = mix(col, vec3(0.45, 0.35, 0.22), lie);
	ROUGHNESS = mix(0.35, 0.85, lie);
	SPECULAR = 0.5;
	// the town's baked light, in place of the open sky everywhere
	IRRADIANCE = vec4(open_air_light(world_pos, normalize(mat3(INV_VIEW_MATRIX) * NORMAL)), 1.0);
}
