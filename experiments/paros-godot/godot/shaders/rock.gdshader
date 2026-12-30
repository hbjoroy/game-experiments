shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// The breakwater's stones: scanned rock from three sides, lit by the open sky (COLOR.a: how open a
// point of the heap lies), wet and overgrown at the waterline. COLOR.rgb is the stone's own tone.
uniform sampler2D col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm : filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 tint : source_color = vec3(1.0);
uniform float tile = 0.4;
uniform float relief = 1.0;

void fragment() {
	vec3 w = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 n = mat3(INV_VIEW_MATRIX) * NORMAL;
	vec3 k = pow(abs(n), vec3(6.0));
	k /= k.x + k.y + k.z;
	vec2 a = w.zy * tile, b = w.xz * tile, d = w.xy * tile;
	vec3 c = texture(col, a).rgb * k.x + texture(col, b).rgb * k.y + texture(col, d).rgb * k.z;
	vec3 o = texture(orm, a).rgb * k.x + texture(orm, b).rgb * k.y + texture(orm, d).rgb * k.z;
	vec2 uv = k.y > max(k.x, k.z) ? b : k.x > k.z ? a : d;
	vec2 slope = slope_of(texture(nor, uv).xyz) * relief;
	c *= tint * COLOR.rgb;
	c *= mix(0.8, 1.12, smoothstep(-0.2, 0.9, n.y)); // bleached by the sun on top
	vec4 cloud = texture(town_noise, w.xz * 0.21);
	float wet = smoothstep(0.42, 0.12, w.y + (cloud.r - 0.5) * 0.3);
	float weed = smoothstep(0.16, -0.05, w.y + (cloud.g - 0.5) * 0.3);
	c = mix(c, c * vec3(0.40, 0.41, 0.38), wet);
	c = mix(c, vec3(0.050, 0.056, 0.018) * (0.5 + cloud.b), weed * 0.85);
	ALBEDO = c;
	ROUGHNESS = mix(clamp(o.g, 0.4, 1.0), 0.25, wet);
	SPECULAR = 0.4;
	NORMAL = bend_normal(NORMAL, VERTEX, uv, slope);
	float up = 0.5 + 0.5 * n.y;
	IRRADIANCE = vec4((light_scale.x * vec3(0.36, 0.50, 0.75) * up + light_scale.y * vec3(0.30, 0.25, 0.18) * (1.0 - up)) * COLOR.a * COLOR.a, 1.0);
	AO = COLOR.a;
	AO_LIGHT_AFFECT = 0.35;
}
