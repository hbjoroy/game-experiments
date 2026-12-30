extends SceneTree
## Pictures of the town without playing it, for judging the looks (software rendering will do):
##
##   xvfb-run -a godot --path godot --rendering-driver vulkan --resolution 1280x720 -s dev/shots.gd -- <folder> [name ...]

# Where the eye is (x east, y north, z up), where it looks (degrees counter-clockwise from east, degrees up), and the lens.
const VIEWS := {
	"home": [383.5, 163.0, 4.4, 32.0, 6.0, 62.0],
	"street": [385.5, 175.2, 4.2, -44.0, 3.0, 62.0],
	"crossing": [410.5, 149.8, 4.6, 135.0, 2.0, 65.0],
	"harbour": [372.0, 222.0, 2.8, 150.0, 2.0, 70.0],
	"quay": [352.0, 236.5, 2.9, 35.0, 1.0, 70.0],
	"square": [335.0, 197.0, 2.8, -60.0, 4.0, 68.0],
	"terrace": [398.5, 168.6, 10.9, 118.0, -4.0, 70.0],
	"lot": [414.0, 196.0, 4.3, 215.0, 4.0, 68.0],
	"above": [350.0, 120.0, 48.0, 48.0, -32.0, 60.0],
	"over": [430.0, 250.0, 60.0, 235.0, -38.0, 60.0],
	"kiosk": [332.0, 190.5, 2.5, 212.0, 2.0, 60.0],
	"wall": [388.6, 171.8, 4.2, 40.0, 4.0, 60.0],
}

var folder := "user://"
var names: Array = []


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	folder = args[0] if args.size() > 0 else folder
	names = args.slice(1) if args.size() > 1 else VIEWS.keys()
	_run.call_deferred()


func _run() -> void:
	var start := Time.get_ticks_msec()
	var light := Daylight.new()
	root.add_child(light)
	light.shine("day")
	if OS.has_environment("DRAFT"):
		RenderingServer.directional_shadow_atlas_set_size(2048, true)
		light.sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	var town := TownScene.new()
	root.add_child(town)
	town.build()
	var sea := Sea.new()
	root.add_child(sea)
	var eye := Camera3D.new()
	eye.near = 0.08
	eye.far = 9000.0
	root.add_child(eye)
	eye.make_current()
	print("built in %d ms" % (Time.get_ticks_msec() - start))
	for n: String in names:
		var v: Array = VIEWS[n]
		eye.position = Vector3(v[0], v[2], -v[1])
		eye.rotation = Vector3(deg_to_rad(v[4]), deg_to_rad(v[3] - 90.0), 0)
		eye.fov = v[5]
		# Two frames: the first compiles what the view needs. Drawing is dear on a software renderer.
		for k in 2:
			await process_frame
		await RenderingServer.frame_post_draw
		var picture := root.get_texture().get_image()
		picture.save_jpg(folder.path_join(n + ".jpg"), 0.92)
		var info := func(what: int) -> int: return int(RenderingServer.get_rendering_info(what))
		print("%s: %d ms, %d k triangles, %d draws" % [n, Time.get_ticks_msec() - start, info.call(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME) / 1000, info.call(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)])
	quit()
