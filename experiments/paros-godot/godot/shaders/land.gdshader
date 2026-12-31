shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// Land beyond the focus area, out to the hills: COLOR.rgb by what grows there, broken up by noise at
// several scales so a hillside reads as scrub, terraces and rock.
uniform sampler2D col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;

void fragment() {
	vec2 p = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xz;
	vec4 big = texture(town_noise, p / 900.0);
	vec4 mid = texture(town_noise, p / 170.0);
	vec4 small = texture(town_noise, p / 31.0);
	float grain = dot(texture(col, p * 0.25).rgb, vec3(0.333)) / 0.30;
	vec3 c = COLOR.rgb * mix(0.72, 1.25, big.g) * mix(0.70, 1.22, mid.r) * mix(1.0, grain, 0.6);
	// Bushes: dark dots, denser in some folds of the land than in others.
	float bush = smoothstep(0.62, 0.78, small.g * 0.7 + mid.g * 0.45);
	c = mix(c, vec3(0.050, 0.060, 0.022), bush * 0.62);
	ALBEDO = c;
	ROUGHNESS = 0.95;
	SPECULAR = 0.2;
	NORMAL = bend_normal(NORMAL, VERTEX, p, slope_of(texture(nor, p * 0.03).xyz) * vec2(0.5, -0.5));
	vec3 up = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
	float sky = 0.5 + 0.5 * dot(NORMAL, up);
	IRRADIANCE = vec4(light_scale.x * vec3(0.36, 0.50, 0.75) * sky * (1.0 - 0.4 * bush) + light_scale.y * vec3(0.16, 0.12, 0.08) * (1.0 - sky), 1.0);
}
