shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
#include "town.gdshaderinc"

// Car paint with a clear coat, metallic flakes and Greek summer dust. With `painted` off the same
// shader draws the plastics, rubber and wheels, whose colour is the vertex colour (assets/scripts/blender_vehicles.py).
//
// COLOR: r = open to the sky (painted) or rgb = colour (not painted); a = how much dust can settle
// (0 indoors and in gaps, which are darker too).
// Per instance, the same names and indices in every car_*.gdshader, so one call sets all surfaces:
//   set_instance_shader_parameter("paint_colour" | "dust" | "metallic_flake" | "wear", value)

instance uniform vec3 paint_colour : instance_index(0) = vec3(0.75, 0.75, 0.73); // linear
instance uniform float dust : hint_range(0.0, 1.0), instance_index(1) = 0.45;
instance uniform float metallic_flake : hint_range(0.0, 1.0), instance_index(2) = 0.0;
instance uniform float wear : hint_range(0.0, 1.0), instance_index(3) = 0.2;

uniform bool painted = true;
uniform vec3 tint : source_color = vec3(1.0);
uniform float base_roughness : hint_range(0.0, 1.0) = 0.42;
uniform float base_metallic : hint_range(0.0, 1.0) = 0.0;
uniform float coat : hint_range(0.0, 1.0) = 1.0;
uniform float grain : hint_range(0.0, 1.0) = 0.0;
uniform vec3 dust_colour : source_color = vec3(0.70, 0.62, 0.50);
uniform float dust_share : hint_range(0.0, 2.0) = 1.0;

varying vec3 at;
varying vec3 up_side;
varying float own;

float hash13(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.zyx + 31.32);
	return fract((p.x + p.y) * p.z);
}

float noise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	vec4 a = vec4(hash13(i), hash13(i + vec3(1, 0, 0)), hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)));
	vec4 b = vec4(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)));
	vec4 c = mix(a, b, f.z);
	vec2 d = mix(c.xz, c.yw, f.x);
	return mix(d.x, d.y, f.y);
}

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	at = VERTEX;
	up_side = NORMAL;
	own = fract(sin(dot(NODE_POSITION_WORLD.xz, vec2(12.9898, 78.233))) * 43758.5453);
}

// How much dust lies here, 0..1: on level faces, thrown up behind the wheels and on the tail, and in
// a thin film everywhere, broken up by noise and by the streaks of the last wash.
float dust_here(vec3 p, vec3 n) {
	vec3 q = p + own * 17.0;
	float cloud = noise3(q * 3.1) * 0.6 + noise3(q * 9.0) * 0.3 + noise3(q * 31.0) * 0.1;
	float streak = noise3(vec3(q.x * 26.0, q.y * 1.6, q.z * 26.0));
	float level = pow(clamp(n.y, 0.0, 1.0), 1.7);
	float low = smoothstep(0.85, 0.22, p.y) * (1.0 - level);
	float back = smoothstep(-1.2, -2.0, p.x) * smoothstep(0.2, -0.6, n.x) * smoothstep(1.35, 0.5, p.y);
	float film = 0.05 + 0.42 * level * (0.45 + 0.9 * cloud) + 0.40 * low * low * (0.25 + 1.2 * cloud) + 0.30 * back * (0.3 + cloud);
	film *= mix(1.0, 0.55 + 0.8 * streak, (1.0 - level) * 0.7);
	return clamp(film, 0.0, 1.0);
}

void fragment() {
	vec4 tone = clamp(COLOR, 0.0, 1.0); // at the edge of a sliver MSAA shoots far past the corners' colours
	vec3 n = normalize(up_side + vec3(0.0, 1e-4, 0.0));
	float lie = clamp(dust * dust_share * tone.a * dust_here(at, n) * 1.25, 0.0, 0.9);
	float open = painted ? tone.r : mix(0.35, 1.0, tone.a); // what dust cannot reach, the sky hardly reaches
	vec3 base = painted ? paint_colour : tone.rgb * tint;
	float rough = base_roughness;
	float metal = base_metallic;
	float gloss = coat;
	if (painted) {
		// flakes: tiny facets that catch the light near by and blend into a sheen farther away
		vec3 cell = floor(at * 900.0);
		float near = clamp(1.0 - length(fwidth(at)) * 700.0, 0.0, 1.0);
		float facet = mix(0.5, hash13(cell), near);
		float facing = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
		base *= mix(1.0, mix(0.62, 1.12, facing) * (0.8 + 0.4 * facet), metallic_flake);
		metal = metallic_flake * 0.55;
		rough = mix(rough, 0.34 + 0.16 * facet, metallic_flake);
		// sun-tired lacquer on the roof and bonnet of an older car
		float tired = wear * smoothstep(0.55, 0.95, n.y) * smoothstep(0.35, 0.75, noise3(at * 2.3 + own * 9.0));
		gloss *= 1.0 - 0.8 * tired;
		base = mix(base, base * 0.82 + vec3(0.10), tired * 0.7);
	} else if (grain > 0.0) {
		rough = clamp(rough + (noise3(at * 420.0) - 0.5) * 0.25 * grain, 0.05, 1.0);
	}
	ALBEDO = mix(base, dust_colour * (0.88 + 0.2 * noise3(at * 60.0)), lie) * mix(0.15, 1.0, open);
	ROUGHNESS = mix(rough, 0.92, lie);
	METALLIC = metal * (1.0 - lie);
	SPECULAR = mix(0.5, 0.25, lie);
	CLEARCOAT = gloss * (1.0 - 0.9 * lie) * open;
	CLEARCOAT_ROUGHNESS = mix(0.22 + 0.08 * wear, 0.6, sqrt(lie)); // sharper, the sun's glint overflows the frame buffer
	AO = open;
	AO_LIGHT_AFFECT = 0.5;
	if (!FRONT_FACING) {
		// the back of a panel: grey lining on the pillars and the roof, seen through the glass; black below
		ALBEDO = mix(vec3(0.012), vec3(0.16, 0.155, 0.145), painted ? smoothstep(0.8, 0.95, at.y) : 0.0);
		ROUGHNESS = 0.85;
		METALLIC = 0.0;
		SPECULAR = 0.2;
		CLEARCOAT = 0.0;
		AO = 0.4;
	}
	// the town's baked light, in place of the open sky everywhere
	IRRADIANCE = vec4(open_air_light(world_pos, normalize(mat3(INV_VIEW_MATRIX) * NORMAL)), 1.0);
}
