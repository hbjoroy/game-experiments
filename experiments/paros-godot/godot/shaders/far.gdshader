shader_type spatial;
render_mode specular_schlick_ggx;
#include "town.gdshaderinc"

// The town beyond the baked area: the same colours as stucco.gdshader, lit by the open sky with a
// guess at what neighbours take away and give back.
uniform vec3 palette[11] : source_color;

void fragment() {
	int index = clamp(int(COLOR.r * 16.0 + 0.5), 0, 10);
	vec4 cloud = texture(town_noise, UV * 0.06);
	vec3 c = palette[index] * (0.90 + 0.14 * cloud.r);
	float above = COLOR.g * 12.0;
	c *= mix(vec3(0.80, 0.76, 0.70), vec3(1.0), smoothstep(0.0, 1.4, above));
	vec3 up = (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz;
	float sky = 0.5 + 0.5 * dot(NORMAL, up);
	float open = mix(0.45, 1.0, smoothstep(0.0, 5.0, above));
	vec3 light = light_scale.x * vec3(0.38, 0.53, 0.79) * mix(0.55 * open, 1.0, sky) + light_scale.y * vec3(0.30, 0.25, 0.19) * (1.0 - sky) * open;
	ALBEDO = c;
	ROUGHNESS = 0.9;
	SPECULAR = 0.3;
	IRRADIANCE = vec4(light, 1.0);
}
