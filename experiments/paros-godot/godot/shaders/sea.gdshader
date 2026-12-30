shader_type spatial;
render_mode specular_schlick_ggx, depth_draw_always;
#include "town.gdshaderinc"

// The harbour: clear water over a pale bed near the quay, blue where it is deep.
uniform sampler2D waves : filter_linear_mipmap_anisotropic, repeat_enable; // slope xy, height
uniform sampler2D depth_texture : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D screen_texture : hint_screen_texture, repeat_disable, filter_linear_mipmap;
uniform vec3 absorb = vec3(0.62, 0.115, 0.085); // per metre
uniform vec3 scatter : source_color = vec3(0.012, 0.115, 0.135);
uniform float chop = 0.115;

varying vec3 world;

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

vec3 behind(vec2 uv, mat4 inv_projection) {
	float d = textureLod(depth_texture, uv, 0.0).r;
	vec4 p = inv_projection * vec4(uv * 2.0 - 1.0, d, 1.0);
	return p.xyz / p.w;
}

void fragment() {
	vec2 p = world.xz;
	float away = length(VERTEX);
	vec2 s1 = texture(waves, p / 11.0 + vec2(0.021, -0.016) * TIME).xy - 0.502;
	vec2 s2 = texture(waves, (p.yx * vec2(1.0, -1.0)) / 4.3 + vec2(-0.034, 0.029) * TIME).xy - 0.502;
	vec2 s3 = texture(waves, p / 37.0 + vec2(0.008, -0.007) * TIME).xy - 0.502;
	float calm = mix(0.55, 1.25, texture(town_noise, p / 190.0 + TIME * 0.0006).r); // cat's-paws
	vec2 slope = (s1 + s2 * 0.6 + s3 * 0.9) * 2.0 * chop * calm;
	slope *= mix(1.0, 0.45, smoothstep(40.0, 400.0, away)); // what the eye can no longer tell apart...
	vec3 n = normalize(vec3(-slope.x, 1.0, slope.y));
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);

	vec3 bed = behind(SCREEN_UV, INV_PROJECTION_MATRIX);
	float thick = max(VERTEX.z - bed.z, 0.0) / max(-normalize(VERTEX).z, 0.05);
	vec2 bent = SCREEN_UV + slope * vec2(0.55, -0.55) * clamp(thick * 0.5, 0.0, 1.0) / max(1.0, away * 0.12);
	vec3 bed2 = behind(bent, INV_PROJECTION_MATRIX);
	if (bed2.z > VERTEX.z) {
		bent = SCREEN_UV; // that ray would have met something above the water
	} else {
		thick = max(VERTEX.z - bed2.z, 0.0) / max(-normalize(VERTEX).z, 0.05);
	}
	vec3 under = textureLod(screen_texture, bent, 0.0).rgb;
	// Light goes down to the bed and back up along the view.
	vec3 through = exp(-absorb * thick * 1.35);
	vec3 light = light_scale.x * vec3(0.38, 0.53, 0.79) + vec3(1.0, 0.94, 0.85) * light_scale.z * 0.55;
	vec3 body = scatter * light * (1.0 - exp(-thick * 0.55));
	float fresnel = 0.02 + 0.98 * pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 5.0);

	// A thin lace of foam where water meets stone.
	float edge = smoothstep(0.22, 0.0, thick) * smoothstep(0.45, 0.75, texture(town_noise, p * 0.8 + slope).g + 0.25 * sin(TIME * 0.7 + p.x));

	ALBEDO = vec3(edge * 0.6);
	EMISSION = (under * through + body) * (1.0 - fresnel) * (1.0 - edge * 0.6);
	ROUGHNESS = mix(0.05, 0.22, smoothstep(20.0, 500.0, away)); // ...becomes roughness instead
	SPECULAR = 0.5;
	METALLIC = 0.0;
}
