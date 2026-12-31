shader_type spatial;
render_mode specular_schlick_ggx, cull_disabled;
#include "town.gdshaderinc"

// A scanned surface with metres as UV, tinted by COLOR.rgb: marble, tiles, wood, reed, kerbs, quay.
uniform sampler2D col : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D nor : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm : filter_linear_mipmap_anisotropic, repeat_enable;
uniform float painted = 1.0; // 0: COLOR is not a colour here but the plaster's numbers (stucco.gdshader)
uniform float tile = 0.5; // repeats per metre
uniform float relief = 1.0;
uniform float rough = 1.0; // multiplies the scan's
uniform vec3 tint : source_color = vec3(1.0);
uniform float grey : hint_range(0.0, 1.0) = 0.0; // how much of the scan's own colour to drop
uniform float dirt : hint_range(0.0, 1.0) = 0.3;
uniform float glow_through : hint_range(0.0, 1.0) = 0.0; // canvas and reed let some sun through
uniform float waterline = -100.0; // below this height (world y) it is wet and grown over
uniform bool turned = false; // the scan's grain runs along V

void fragment() {
	vec2 uv = (turned ? UV.yx : UV) * tile;
	vec3 c = texture(col, uv).rgb;
	vec3 o = texture(orm, uv).rgb;
	vec2 slope = slope_of(texture(nor, uv).xyz) * relief;
	vec4 cloud = texture(town_noise, UV * 0.13);
	vec4 fine = texture(town_noise, UV * 0.61);
	c = mix(c, vec3(dot(c, vec3(0.3, 0.6, 0.1))), grey) * tint * mix(vec3(1.0), COLOR.rgb, painted);
	c *= 1.0 - dirt * (0.55 * smoothstep(0.45, 0.95, cloud.r) + 0.35 * smoothstep(0.5, 1.0, fine.g));
	float r = clamp(o.g * rough, 0.05, 1.0);
	float y = (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).y;
	if (waterline > -50.0) {
		float wet = smoothstep(waterline + 0.35, waterline + 0.05, y + (fine.r - 0.5) * 0.22);
		float weed = smoothstep(waterline + 0.10, waterline - 0.12, y + (cloud.g - 0.5) * 0.30);
		c = mix(c, c * vec3(0.42, 0.43, 0.40), wet);
		c = mix(c, vec3(0.045, 0.055, 0.018) * (0.5 + fine.g), weed * 0.85);
		r = mix(r, 0.28, wet);
	}
	ALBEDO = c;
	ROUGHNESS = r;
	SPECULAR = 0.45;
	NORMAL = bend_normal(FRONT_FACING ? NORMAL : -NORMAL, VERTEX, UV, FRONT_FACING ? slope : -slope);
	if (glow_through > 0.0) {
		BACKLIGHT = c * glow_through;
	}
	IRRADIANCE = vec4(baked_light(UV2) * mix(1.0, o.r, 0.6), 1.0);
	AO = mix(1.0, o.r, 0.5);
	AO_LIGHT_AFFECT = 0.3;
}
