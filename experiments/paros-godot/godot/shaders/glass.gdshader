shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// A window with a room that is not there: the view ray is followed into a box behind the pane.
// COLOR: seed, width / 4, height / 4, how far a curtain is drawn. UV: 0..1 over the pane.

float hash(float n) {
	return fract(sin(n * 91.345) * 47453.5453);
}

void fragment() {
	float seed = COLOR.r;
	vec2 size = COLOR.gb * 4.0;
	vec3 px = dFdx(VERTEX), py = dFdy(VERTEX);
	vec2 ux = dFdx(UV), uy = dFdy(UV);
	vec3 n = NORMAL;
	vec3 a = cross(py, n), b = cross(n, px);
	vec3 right = normalize(a * ux.x + b * uy.x);
	vec3 down = normalize(a * ux.y + b * uy.y);
	vec3 ray = -VIEW; // from the eye
	vec3 d = vec3(dot(ray, right), dot(ray, down), -dot(ray, n));

	// The room: wider than its window, a door's height, a few metres deep.
	vec3 room = vec3(size.x + 1.2 + hash(seed) * 1.5, 2.8, 2.6 + 2.0 * hash(seed + 0.3));
	vec3 p = vec3((UV.x - 0.5) * size.x, UV.y * size.y - size.y * 0.5 - 0.1, 0.0);
	vec3 side = vec3(sign(d.x) * room.x * 0.5, d.y > 0.0 ? room.y - 1.45 : -1.35, room.z);
	vec3 t3 = (side - p) / max(abs(d), vec3(1e-4)) * sign(d);
	t3 = abs(t3);
	float t = min(t3.x, min(t3.y, t3.z));
	vec3 hit = p + d * t;
	vec3 wall = mix(vec3(0.62, 0.58, 0.50), vec3(0.45, 0.50, 0.52), hash(seed + 0.7));
	vec3 inside = t == t3.y ? (d.y > 0.0 ? vec3(0.30, 0.22, 0.16) : vec3(0.60)) : wall;
	// Light falls in through the window and dies away towards the back.
	float lit = exp(-hit.z * 0.75) * (0.55 + 0.45 * smoothstep(-1.2, 1.2, hit.y));
	// Something stands against the back wall.
	if (t == t3.z) {
		vec2 q = vec2(hit.x + (hash(seed + 1.1) - 0.5) * 1.5, hit.y);
		float thing = step(abs(q.x), 0.5 + 0.4 * hash(seed + 1.7)) * step(0.45 - 1.1 * hash(seed + 2.1), q.y);
		inside = mix(inside, vec3(0.16, 0.10, 0.06), thing);
	}
	vec3 outer = baked_light(UV2);
	vec3 glow = inside * lit * outer * 0.55;

	// Net curtains hang in folds just behind the pane.
	vec3 cloth_at = p + d * (0.10 / max(d.z, 0.15));
	float c = cloth_at.x / size.x + 0.5;
	float drawn = COLOR.a;
	float cover = drawn > 0.98 ? 1.0 : step(c, drawn * 0.5) + step(1.0 - drawn * 0.5, c);
	float fold = 0.72 + 0.28 * sin(cloth_at.x * 58.0 + 3.0 * sin(cloth_at.x * 9.0 + seed * 20.0));
	vec3 cloth = mix(vec3(0.74, 0.72, 0.66), vec3(0.58, 0.50, 0.38), step(0.75, hash(seed + 3.3))) * fold;
	glow = mix(glow, cloth * outer * 0.55, clamp(cover, 0.0, 1.0) * 0.90);

	float dust = 0.02 + 0.05 * texture(town_noise, UV * 0.7 + seed).g;
	ALBEDO = vec3(dust);
	EMISSION = glow;
	ROUGHNESS = 0.045 + dust * 0.6;
	SPECULAR = 0.62;
	// Old panes are not quite flat.
	vec4 w = texture(town_noise, UV * vec2(0.05, 0.07) + seed * 7.0);
	NORMAL = normalize(n + right * (w.r - 0.5) * 0.02 + down * (w.g - 0.5) * 0.02);
	IRRADIANCE = vec4(outer, 1.0);
}
