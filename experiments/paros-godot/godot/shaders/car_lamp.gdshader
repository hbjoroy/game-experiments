shader_type spatial;
#include "town.gdshaderinc"

// Tail lamps, indicators and bulbs: coloured plastic (COLOR.rgb) over small prisms, under a hard gloss.
// UV: metres on the lamp.

instance uniform float dust : hint_range(0.0, 1.0), instance_index(1) = 0.45;

uniform float prism : hint_range(0.002, 0.03) = 0.009;
uniform vec3 dust_colour : source_color = vec3(0.70, 0.62, 0.50);

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec4 tone = clamp(COLOR, 0.0, 1.0); // at the edge of a sliver MSAA shoots far past the corners' colours
	vec2 cell = UV / prism;
	float fine = clamp(1.4 - length(fwidth(cell)), 0.0, 1.0);
	vec2 f = abs(fract(cell) - 0.5) * 2.0;
	float ridge = max(f.x, f.y);
	float glint = mix(0.72, 0.45 + 0.75 * (1.0 - ridge), fine);
	float deep = 0.75 + 0.35 * pow(clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.0);
	float lie = dust * 0.16 * tone.a;
	ALBEDO = mix(tone.rgb * glint * deep, dust_colour, lie);
	EMISSION = tone.rgb * tone.rgb * glint * 0.10;
	ROUGHNESS = 0.25;
	CLEARCOAT = 1.0 - lie;
	CLEARCOAT_ROUGHNESS = 0.22 + lie; // sharper, the sun's glint overflows the frame buffer
	// the town's baked light, in place of the open sky everywhere
	IRRADIANCE = vec4(open_air_light(world_pos, normalize(mat3(INV_VIEW_MATRIX) * NORMAL)), 1.0);
}
