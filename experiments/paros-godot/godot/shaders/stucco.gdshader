shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// Lime-washed walls. COLOR: palette index / 16, metres above the street / 12, metres below the
// wall's top / 6, wear. UV: metres on the wall's own plane.
uniform sampler2D plain_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D plain_nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D plain_orm : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D worn_col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D worn_nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float tile = 0.5; // repeats per metre
uniform float relief = 0.8;
uniform float worn_at = 1.0; // how readily the wash comes off
uniform float base_rough = 0.0;
uniform vec3 palette[11] : source_color;

void fragment() {
	int index = clamp(int(COLOR.r * 16.0 + 0.5), 0, 10);
	float above = COLOR.g * 12.0;
	float below = COLOR.b * 6.0;
	float wear = COLOR.a;
	vec3 world = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 place = UV + floor(world.xz / 7.0) * 0.37; // walls of the same length do not repeat each other

	vec4 cloud = texture(town_noise, place * 0.071);
	vec4 fine = texture(town_noise, place * 0.43);
	float streak = texture(town_noise, vec2(place.x * 0.21, place.y * 0.045)).b;

	vec3 a = texture(plain_col, UV * tile).rgb;
	vec3 orm = texture(plain_orm, UV * tile).rgb;
	vec2 slope = slope_of(texture(plain_nor, UV * tile).xyz) * relief;
	vec3 base = palette[index];
	// The scan gives the plaster's small lights and darks, not its colour.
	float grain = dot(a, vec3(0.333)) / max(dot(textureLod(plain_col, UV, 20.0).rgb, vec3(0.333)), 0.02);
	vec3 colour = base * mix(1.0, grain, 0.45);
	// New coats of wash laid over old ones, never quite the same.
	colour *= 1.0 - 0.10 * smoothstep(0.35, 0.7, cloud.r) * (0.4 + wear);
	colour = mix(colour, colour * vec3(1.0, 0.965, 0.90), 0.6 * smoothstep(0.4, 0.8, cloud.g));

	// Rain draws the roof's dust down from the top; the street splashes up from below.
	float run = smoothstep(0.62, 0.98, streak) * exp(-below * mix(1.6, 0.55, wear)) * (0.25 + 0.75 * wear);
	float splash = exp(-max(above, 0.0) * 3.2) * smoothstep(0.15, 0.85, fine.r * 0.6 + cloud.g * 0.5) * (0.35 + 0.65 * wear);
	float foot = exp(-max(above, 0.0) * 14.0);
	colour = mix(colour, colour * vec3(0.42, 0.38, 0.33), clamp(run * 0.75, 0.0, 0.8));
	colour = mix(colour, colour * vec3(0.60, 0.53, 0.44), clamp(splash * 0.75 + foot * 0.5, 0.0, 0.85));

	// Where damp rises the wash lets go and shows the plaster under it.
	float damp = exp(-max(above - 0.1, 0.0) * 1.7) * 0.42 + exp(-below * 4.0) * 0.12;
	float bare = smoothstep(0.0, 0.035, damp * worn_at * (0.3 + wear) + (fine.g * 0.55 + cloud.g * 0.6) * 0.55 - 0.735);
	vec3 old = texture(worn_col, UV * 0.4).rgb;
	colour = mix(colour, old * vec3(0.95, 0.92, 0.86), bare * 0.85);
	slope = mix(slope, slope_of(texture(worn_nor, UV * 0.4).xyz) * 1.4, bare);
	// The edge of the wash itself stands a millimetre proud.
	float lip = bare * (1.0 - bare) * 4.0;
	colour *= 1.0 - 0.25 * lip;

	ALBEDO = colour;
	ROUGHNESS = clamp(mix(0.82, 0.95, orm.g) + base_rough, 0.0, 1.0);
	SPECULAR = 0.35;
	NORMAL = bend_normal(NORMAL, VERTEX, UV, slope);
	IRRADIANCE = vec4(baked_light(UV2) * mix(1.0, orm.r, 0.6), 1.0);
	AO = mix(1.0, orm.r, 0.5);
	AO_LIGHT_AFFECT = 0.4;
}
