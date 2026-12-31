shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// The ground of the focus area. UV: metres from the window's south-west corner. Two maps say how
// much of each surface lies at a point; the scans' own heights decide where one ends and the next
// begins, so gravel fills the cracks of concrete instead of fading into it.
uniform sampler2D map_a : filter_linear_mipmap, repeat_disable; // asphalt, concrete, quay, crazy paving
uniform sampler2D map_b : filter_linear_mipmap, repeat_disable; // tiles, dirt, gravel, dry grass
uniform sampler2D map_wear : filter_linear_mipmap, repeat_disable; // wear, patches, dirt by walls, oil
uniform float window = 350.0;

uniform sampler2D col0 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor0 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm0 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col1 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor1 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm1 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col2 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor2 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm2 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col3 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor3 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm3 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col4 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor4 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm4 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col5 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor5 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm5 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col6 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor6 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm6 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col7 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor7 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm7 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D col8 : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor8 : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm8 : filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 tint[9]; // rgb multiplies the scan's colour, a = repeats per metre

struct Layer {
	vec3 colour;
	vec2 slope;
	vec3 orm;
	float weight;
};

void lay(inout Layer top, sampler2D col, sampler2D nor, sampler2D orm, vec4 look, vec2 uv, vec2 dx, vec2 dy, float amount) {
	if (amount < 0.02) {
		return;
	}
	vec2 p = uv * look.a;
	vec3 o = textureGrad(orm, p, dx * look.a, dy * look.a).rgb;
	float w = amount * (0.35 + o.b); // the higher stone wins
	float k = smoothstep(-0.12, 0.12, w - top.weight);
	top.colour = mix(top.colour, textureGrad(col, p, dx * look.a, dy * look.a).rgb * look.rgb, k);
	top.slope = mix(top.slope, slope_of(textureGrad(nor, p, dx * look.a, dy * look.a).xyz), k);
	top.orm = mix(top.orm, o, k);
	top.weight = max(top.weight, w);
}

void fragment() {
	vec2 map = vec2(UV.x, window - UV.y) / window;
	vec2 dx = dFdx(UV), dy = dFdy(UV);
	vec4 far = texture(town_noise, UV * 0.021);
	vec4 near = texture(town_noise, UV * 0.17);
	vec2 wobble = (near.rg - 0.5) * 0.35 / window; // borders wander by a hand's breadth
	vec4 a = texture(map_a, map + wobble);
	vec4 b = texture(map_b, map + wobble);
	vec4 wear = texture(map_wear, map);

	Layer top = Layer(vec3(0.0), vec2(0.0), vec3(1.0, 0.9, 0.5), 0.0);
	float rest = clamp(1.0 - dot(a, vec4(1.0)) - dot(b, vec4(1.0)), 0.0, 1.0);
	lay(top, col8, nor8, orm8, tint[8], UV, dx, dy, rest);
	lay(top, col7, nor7, orm7, tint[7], UV, dx, dy, b.a);
	lay(top, col5, nor5, orm5, tint[5], UV, dx, dy, b.g);
	lay(top, col6, nor6, orm6, tint[6], UV, dx, dy, b.b);
	lay(top, col0, nor0, orm0, tint[0], UV, dx, dy, a.r);
	lay(top, col1, nor1, orm1, tint[1], UV, dx, dy, a.g);
	lay(top, col2, nor2, orm2, tint[2], UV, dx, dy, a.b);
	lay(top, col4, nor4, orm4, tint[4], UV, dx, dy, b.r);
	lay(top, col3, nor3, orm3, tint[3], UV, dx, dy, a.a);

	vec3 colour = top.colour;
	float hard = clamp(a.r + a.g + a.b + a.a + b.r + rest, 0.0, 1.0);
	// Years: sun-bleached and dark areas metres across, repairs, dust blown to the edges, oil.
	colour *= mix(0.80, 1.16, wear.r) * mix(0.93, 1.07, far.r);
	float patched = (wear.g - 0.502) * 2.0 * clamp(a.r + a.g, 0.0, 1.0);
	colour *= 1.0 + patched * 0.55;
	vec3 dust = vec3(0.46, 0.38, 0.29);
	float dusty = clamp(wear.b * 1.1 - 0.15 + (near.g - 0.5) * 0.5, 0.0, 1.0) * 0.55 * hard;
	colour = mix(colour, dust * mix(0.6, 1.0, top.orm.b), dusty * smoothstep(0.75, 0.25, top.orm.b + (near.a - 0.5) * 0.4));
	float oil = wear.a * clamp(a.r + a.g + a.b + rest, 0.0, 1.0);
	colour *= 1.0 - 0.62 * oil;

	ALBEDO = colour;
	ROUGHNESS = clamp(top.orm.g - 0.30 * oil - 0.08 * a.r, 0.2, 1.0);
	SPECULAR = 0.4;
	NORMAL = bend_normal(NORMAL, VERTEX, UV, vec2(top.slope.x, top.slope.y) * 1.1);
	IRRADIANCE = vec4(baked_light(UV2) * mix(1.0, top.orm.r, 0.7), 1.0);
	AO = mix(1.0, top.orm.r, 0.5);
	AO_LIGHT_AFFECT = 0.35;
}
