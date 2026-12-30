class_name Daylight
extends Node3D
## The sun, the sky, the air and the camera's film. All light numbers come from the photograph of a
## sky the town was baked with (data/light_<time>.json, assets/scripts/blender_light.py).

const HAZE := {"day": Color(0.62, 0.74, 0.90), "evening": Color(0.86, 0.70, 0.58)}

var sun := DirectionalLight3D.new()
var air := WorldEnvironment.new()


func shine(time: String) -> void:
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/light_%s.json" % time))
	var beam := Vector3(data["beam"][0], data["beam"][1], data["beam"][2])
	var top := maxf(beam.x, maxf(beam.y, beam.z))
	var towards := Vector3(data["sun"][0], data["sun"][1], data["sun"][2]).normalized()
	for what: String in ["light", "home"]:
		for kind: String in ["sky", "sun"]:
			var path := "res://textures/%s_%s_%s.webp" % [what, time, kind]
			if ResourceLoader.exists(path):
				RenderingServer.global_shader_parameter_set("%s_%s" % [what, kind], load(path))
		var scales: Dictionary = data["scales"]
		RenderingServer.global_shader_parameter_set(what + "_scale", Vector4(scales.get(what + "_sky", 0.0), scales.get(what + "_sun", 0.0), top / PI, 0.0))

	var home: Array = data["home_air"]
	RenderingServer.global_shader_parameter_set("home_air", Vector4(home[0], home[1], home[2], 0.0))

	sun.look_at_from_position(towards * 100.0, Vector3.ZERO)
	sun.light_color = Color(beam.x / top, beam.y / top, beam.z / top).linear_to_srgb()
	sun.light_energy = top / PI
	# A sun with a width (0.55) gives softer far shadows, but speckles every wall it grazes, and costs
	# four times as much.
	sun.light_angular_distance = 0.0
	sun.shadow_enabled = true
	sun.shadow_bias = 0.07
	sun.shadow_normal_bias = 2.0
	sun.shadow_blur = 1.2
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	sun.directional_shadow_max_distance = 190.0
	sun.directional_shadow_split_1 = 0.05
	sun.directional_shadow_split_2 = 0.14
	sun.directional_shadow_split_3 = 0.38
	sun.directional_shadow_blend_splits = true
	sun.directional_shadow_fade_start = 0.9

	var e := Environment.new()
	var picture := ShaderMaterial.new()
	picture.shader = load("res://shaders/sky.gdshader")
	picture.set_shader_parameter("picture", load("res://textures/sky_%s.webp" % time))
	picture.set_shader_parameter("top", data["sky_top"])
	picture.set_shader_parameter("beam", beam)
	picture.set_shader_parameter("towards_sun", towards)
	e.sky = Sky.new()
	e.sky.sky_material = picture
	e.sky.radiance_size = Sky.RADIANCE_SIZE_256
	e.background_mode = Environment.BG_SKY
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	e.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	e.tonemap_mode = Environment.TONE_MAPPER_AGX
	e.tonemap_exposure = 0.56
	e.ssao_enabled = true
	e.ssao_radius = 0.7
	e.ssao_intensity = 1.6
	e.ssao_power = 1.4
	e.ssao_light_affect = 0.0
	e.glow_enabled = true
	e.glow_intensity = 0.35
	e.glow_bloom = 0.02
	e.glow_hdr_threshold = 1.6
	e.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	e.fog_enabled = true
	e.fog_light_color = HAZE[time]
	e.fog_light_energy = 0.55
	e.fog_sun_scatter = 0.12
	e.fog_density = 0.00016
	e.fog_aerial_perspective = 0.5
	e.fog_sky_affect = 0.0
	e.adjustment_enabled = true
	e.adjustment_contrast = 1.06
	e.adjustment_saturation = 1.14
	air.environment = e
	if not sun.is_inside_tree():
		add_child(sun)
		add_child(air)


## The eye getting used to the light of a room or a street.
func expose(wanted: float, delta: float) -> void:
	air.environment.tonemap_exposure = lerpf(air.environment.tonemap_exposure, wanted, 1.0 - exp(-delta * 1.8))
