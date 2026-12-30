shader_type spatial;
render_mode blend_premul_alpha, cull_disabled, depth_draw_never, specular_schlick_ggx;

// Car windows and lamp covers: dark, slightly see-through, with full-strength reflections (premultiplied
// alpha), a black printed border and dust everywhere but where the wipers reach.
//
// COLOR: r = black border (frit), g = clear lamp cover, b = privacy tint, or fluted glass when g is 1.
// UV (with V as in Blender): metres. On a windscreen x = across from the middle (left positive), y = up the glass from its foot; other panes have y > 5.

instance uniform float dust : hint_range(0.0, 1.0), instance_index(1) = 0.45;

uniform vec3 glass_colour : source_color = vec3(0.035, 0.05, 0.045);
uniform vec3 dust_colour : source_color = vec3(0.70, 0.62, 0.50);
uniform float shade : hint_range(0.0, 1.0) = 0.58;

varying vec3 at;
varying vec3 facing;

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

// 1 where the blade turning about `pivot` has wiped
float wiped(vec2 p, vec2 pivot, float inner, float outer) {
	vec2 d = p - pivot;
	float r = length(d);
	float a = atan(d.y, -d.x);
	return smoothstep(inner - 0.01, inner + 0.01, r) * smoothstep(outer + 0.004, outer - 0.004, r) * smoothstep(0.03, 0.06, a) * smoothstep(1.72, 1.69, a);
}

void vertex() {
	at = VERTEX;
	facing = NORMAL;
}

void fragment() {
	vec4 tone = clamp(COLOR, 0.0, 1.0); // at the edge of a sliver MSAA shoots far past the corners' colours
	float frit = tone.r;
	float lamp = tone.g;
	float tint = tone.b * (1.0 - lamp);
	float fresnel = pow(1.0 - clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0), 5.0);
	float alpha = mix(mix(shade, 0.88, tint), 0.10, lamp);
	alpha = max(alpha + (1.0 - alpha) * fresnel, frit);
	vec2 p = at.xy * 1.0 + at.zz * 0.7;
	float lie = 0.03 + 0.10 * noise2(p * 7.0) + 0.05 * noise2(p * 40.0) + 0.10 * clamp(facing.y, 0.0, 1.0);
	vec2 pane = vec2(UV.x, 1.0 - UV.y); // glTF turns V upside down
	if (pane.y < 5.0) {
		float clean = max(wiped(pane, vec2(0.52, -0.03), 0.10, 0.60), wiped(pane, vec2(-0.06, -0.03), 0.10, 0.56));
		lie = mix(lie + 0.10, 0.02, clean);
	}
	lie *= 0.7 * dust * (1.0 - 0.6 * lamp);
	if (!FRONT_FACING) {
		// the far window, seen from inside through the near one: only its tint
		ALBEDO = vec3(0.0);
		SPECULAR = 0.0;
		ROUGHNESS = 1.0;
		ALPHA = max(alpha * 0.5, frit);
	} else {
		if (lamp > 0.5 && tone.b > 0.5) {
			NORMAL = normalize(NORMAL + (VIEW_MATRIX * MODEL_MATRIX * vec4(0.0, 0.0, sin(UV.x * 520.0) * 0.16, 0.0)).xyz);
		}
		ALBEDO = mix(glass_colour * alpha * (1.0 - lamp) * (1.0 - frit), dust_colour, lie);
		ROUGHNESS = mix(0.08, 0.6, lie);
		SPECULAR = 0.6;
		ALPHA = alpha + (1.0 - alpha) * lie;
	}
	PREMUL_ALPHA_FACTOR = 1.0;
}
