class_name Options
extends RefCounted
## What the player chose in the menu, kept in user://options.cfg, and what each picture quality means.

const PATH := "user://options.cfg"
const QUALITIES: Array[String] = ["Low", "Medium", "High", "Ultra"]
const PLAYERS: Array[String] = ["player-a", "player-b", "player-c", "player-d"]

static var quality := "" ## empty until measured or chosen
static var sensitivity := 1.0
static var invert := false
static var fullscreen := true
static var volume := 0.8
static var player := PLAYERS[0]


static func restore() -> void:
	var file := ConfigFile.new()
	if file.load(PATH) != OK:
		return
	quality = file.get_value("picture", "quality", quality)
	fullscreen = file.get_value("picture", "fullscreen", fullscreen)
	sensitivity = file.get_value("play", "sensitivity", sensitivity)
	invert = file.get_value("play", "invert", invert)
	volume = file.get_value("play", "volume", volume)
	player = file.get_value("play", "player", player)
	if quality not in QUALITIES:
		quality = ""
	if player not in PLAYERS:
		player = PLAYERS[0]


static func store() -> void:
	var file := ConfigFile.new()
	file.set_value("picture", "quality", quality)
	file.set_value("picture", "fullscreen", fullscreen)
	file.set_value("play", "sensitivity", sensitivity)
	file.set_value("play", "invert", invert)
	file.set_value("play", "volume", volume)
	file.set_value("play", "player", player)
	file.save(PATH)


## A first guess, before anything has been measured: a graphics chip that shares its memory with the
## processor (every Windows on Arm laptop) starts at Medium.
static func guess() -> String:
	return "High" if RenderingServer.get_video_adapter_type() == RenderingDevice.DEVICE_TYPE_DISCRETE_GPU else "Medium"


static func one_lower(than: String) -> String:
	return QUALITIES[maxi(QUALITIES.find(than) - 1, 0)]


static func apply(view: Viewport, light: Daylight) -> void:
	var wanted := quality if quality != "" else guess()
	var level := QUALITIES.find(wanted)
	view.scaling_3d_mode = Viewport.SCALING_3D_MODE_FSR2 if level > 0 else Viewport.SCALING_3D_MODE_FSR
	view.scaling_3d_scale = [0.6, 0.67, 0.8, 1.0][level]
	view.screen_space_aa = Viewport.SCREEN_SPACE_AA_SMAA if level == 0 else Viewport.SCREEN_SPACE_AA_DISABLED
	view.fsr_sharpness = 0.4
	view.texture_mipmap_bias = [0.0, -0.3, -0.2, 0.0][level]
	view.mesh_lod_threshold = [2.5, 1.5, 1.0, 0.7][level]
	RenderingServer.directional_shadow_atlas_set_size([2048, 4096, 4096, 8192][level], true)
	RenderingServer.directional_soft_shadow_filter_set_quality([
		RenderingServer.SHADOW_QUALITY_SOFT_VERY_LOW, RenderingServer.SHADOW_QUALITY_SOFT_LOW,
		RenderingServer.SHADOW_QUALITY_SOFT_MEDIUM, RenderingServer.SHADOW_QUALITY_SOFT_HIGH][level])
	light.sun.directional_shadow_max_distance = [90.0, 130.0, 190.0, 260.0][level]
	light.air.environment.ssao_enabled = level > 0
	RenderingServer.environment_set_ssao_quality(
		[RenderingServer.ENV_SSAO_QUALITY_VERY_LOW, RenderingServer.ENV_SSAO_QUALITY_LOW, RenderingServer.ENV_SSAO_QUALITY_MEDIUM, RenderingServer.ENV_SSAO_QUALITY_HIGH][level],
		level < 3, 0.5, 2, 50.0, 300.0)


static func apply_window() -> void:
	if DisplayServer.get_name() == "headless":
		return
	DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN if fullscreen else DisplayServer.WINDOW_MODE_WINDOWED)
	AudioServer.set_bus_volume_db(0, linear_to_db(maxf(volume, 0.0001)))
