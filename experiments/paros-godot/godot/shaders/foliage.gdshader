shader_type spatial;
// Leaf cards of all vegetation. Two-sided; the vertex normals point out of the crown, so a crown is
// lit as one volume and the normal map only adds the leaves. For the vertex colours see
// vegetation.gdshaderinc. Edges use alpha to coverage, so the game needs MSAA (4x is best, 2x works).
// Godot does that only in its transparent pass; `depth_prepass_alpha` keeps shadows and lays down the
// depth of the solid leaf parts first (so hidden leaves are not shaded), `depth_draw_always` the edges.
render_mode cull_disabled, alpha_to_coverage, depth_prepass_alpha, depth_draw_always;

#include "vegetation.gdshaderinc"

/// Colour (sRGB) with the leaf outline in alpha.
uniform sampler2D albedo_map : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
/// Leaf normals (OpenGL).
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap, repeat_disable;
/// Red: occlusion inside the twig, green: roughness, blue: how much light passes (1 leaf, 0 wood).
uniform sampler2D orm_map : hint_default_white, filter_linear_mipmap, repeat_disable;
/// Multiplies the colour.
uniform vec3 tint : source_color = vec3(1.0);
/// Random change of brightness from twig to twig.
uniform float variation : hint_range(0.0, 0.5) = 0.12;
/// Colour of the light that shines through a leaf, relative to its own colour.
uniform vec3 through_tint = vec3(1.35, 1.3, 0.45);
/// Strength of the light that shines through.
uniform float through : hint_range(0.0, 2.0) = 0.75;
/// How far light reaches round the crown: 0 hard, 1 very soft.
uniform float wrap : hint_range(0.0, 1.0) = 0.35;
/// How strongly the single leaves show in the light.
uniform float normal_depth : hint_range(0.0, 2.0) = 0.8;
/// Strength of the waxy shine.
uniform float shine : hint_range(0.0, 1.0) = 0.2;
/// Multiplies the roughness map.
uniform float roughness_scale : hint_range(0.0, 2.0) = 1.0;
/// Where the leaf's edge lies in alpha.
uniform float alpha_cut : hint_range(0.0, 1.0) = 0.45;
/// 1: far twigs become see-through like real ones (needs MSAA), 0: they stay hard cut-outs.
uniform float soft_far : hint_range(0.0, 1.0) = 1.0;
/// Makes up for the thinning of far leaves, per mip level.
uniform float far_fill : hint_range(0.0, 1.0) = 0.1;
/// Darkness inside the crown (from the vertex colour and the occlusion map).
uniform float occlusion : hint_range(0.0, 1.0) = 0.9;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 offset = wind_offset(world_pos, COLOR, TIME);
	world_pos += offset;
	VERTEX += to_model(offset, MODEL_MATRIX);
}

void fragment() {
	vec4 leaf = texture(albedo_map, UV);
	vec3 orm = texture(orm_map, UV).rgb;
	float mip = max(textureQueryLod(albedo_map, UV).y, 0.0);
	// Near: a sharp edge one pixel wide. Far, where one texel covers many leaves: alpha is the share of
	// the pixel they fill, with a little noise so that cards behind each other fill different samples.
	float alpha = leaf.a * (1.0 + mip * far_fill);
	float soft = IN_SHADOW_PASS ? 0.0 : soft_far * smoothstep(0.0, 1.6, mip);
	float edge = mix(max(fwidth(alpha), 0.001), 1.0, soft);
	alpha = (alpha - alpha_cut) / edge + mix(0.5, alpha_cut, soft);
	alpha += (fract(52.9829189 * fract(dot(FRAGCOORD.xy + COLOR.a * 97.0, vec2(0.06711056, 0.00583715)))) - 0.5) * 0.35 * soft * smoothstep(0.08, 0.35, leaf.a);
	// A card seen from its edge would show as a hard line: fade it out.
	float facing = abs(dot(normalize(cross(dFdx(VERTEX), dFdy(VERTEX))), VIEW));
	alpha = clamp(alpha * smoothstep(0.02, 0.2, facing), 0.0, 1.0);
	ALPHA = IN_SHADOW_PASS ? step(0.5, alpha) : alpha;

	// Godot turns the normal of back faces round; crown normals must stay as they are.
	vec3 n = FRONT_FACING ? NORMAL : -NORMAL;
	vec3 detail = texture(normal_map, UV).xyz * 2.0 - 1.0;
	detail.z = sqrt(max(1.0 - dot(detail.xy, detail.xy), 0.0));
	NORMAL = normalize((TANGENT * detail.x + BINORMAL * detail.y) * normal_depth + n * max(detail.z, 0.35));

	ALBEDO = leaf.rgb * tint * (1.0 + variation * (COLOR.a * 2.0 - 1.0));
	ROUGHNESS = clamp(orm.g * roughness_scale + mip * 0.1, 0.05, 1.0); // far leaves point everywhere: no glints
	SPECULAR = shine;
	BACKLIGHT = vec3(orm.b * through) * through_tint;
	AO = mix(1.0, orm.r * COLOR.b, occlusion);
	AO_LIGHT_AFFECT = 0.35;
	IRRADIANCE = vec4(ambient_light(world_pos, normalize(mat3(INV_VIEW_MATRIX) * NORMAL)), 1.0);
}

void light() {
	vec3 sun = LIGHT_COLOR * ATTENUATION;
	float nl = dot(NORMAL, LIGHT);
	float lit = clamp((nl + wrap) / ((1.0 + wrap) * (1.0 + wrap)), 0.0, 1.0);
	// Light through the leaf: a soft part on the far side and a glow when looking toward the sun.
	float glow = pow(clamp(dot(-LIGHT, VIEW), 0.0, 1.0), 4.0);
	vec3 passed = BACKLIGHT * (0.3 * clamp(0.6 - nl, 0.0, 1.0) + 0.7 * glow);
	DIFFUSE_LIGHT += sun * (vec3(lit) + passed) / PI;

	float a = ROUGHNESS * ROUGHNESS;
	float nh = clamp(dot(NORMAL, normalize(LIGHT + VIEW)), 0.0, 1.0);
	float d = nh * nh * (a * a - 1.0) + 1.0;
	SPECULAR_LIGHT += sun * SPECULAR_AMOUNT * 0.006 * clamp(nl, 0.0, 1.0) * a * a / (PI * d * d) / max(a, 0.15);
}
