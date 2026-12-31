extends SceneTree
## Which part of the picture brings a graphics driver down? Draws one thing after another and names each
## before it is drawn, so the last name written is the one to look at:
##
##   godot --path godot --windowed --resolution 320x180 -s dev/parts.gd [-- cube | materials | people | town ...]

const ALL := ["cube", "sky", "materials", "people", "sea", "town"]

var stage := Node3D.new()


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var wanted := OS.get_cmdline_user_args()
	wanted.erase("windowed")
	root.add_child(stage)
	var eye := Camera3D.new()
	eye.position = Vector3(0.0, 1.5, 4.0)
	stage.add_child(eye)
	eye.make_current()
	for part: String in wanted if not wanted.is_empty() else ALL:
		await call("_" + part)
	printerr("parts: all drawn on ", RenderingServer.get_video_adapter_name())
	quit()


## Name it (on the unbuffered stream: a crash loses the other), draw it, take it away again.
func _draw_it(name_: String, thing: Node3D, keep := false) -> void:
	printerr("parts: ", name_)
	stage.add_child(thing)
	for k in 4:
		await process_frame
	await RenderingServer.frame_post_draw
	if not keep:
		thing.queue_free()
		await process_frame


func _cube() -> void:
	var box := MeshInstance3D.new()
	box.mesh = BoxMesh.new()
	await _draw_it("cube", box)


func _sky() -> void:
	var light := Daylight.new()
	printerr("parts: sky and sun")
	stage.add_child(light)
	light.shine("day")
	await _draw_it("sky, sun and a cube", MeshInstance3D.new())
	for quality: String in ["Low", "Medium", "High"]:
		Options.quality = quality
		Options.apply(root, light)
		var box := MeshInstance3D.new()
		box.mesh = BoxMesh.new()
		await _draw_it("quality " + quality, box)


func _materials() -> void:
	for file in ResourceLoader.list_directory("res://materials"):
		if file.ends_with(".tres"):
			var ball := MeshInstance3D.new()
			ball.mesh = SphereMesh.new()
			ball.material_override = load("res://materials/" + file)
			await _draw_it("material " + file.get_basename(), ball)


func _people() -> void:
	for file in ResourceLoader.list_directory("res://models/people"):
		if file.ends_with(".glb") and file != "motion.glb": # the movements, no body
			var person := Person.new()
			person.setup(file.get_basename(), 1.75)
			await _draw_it("person " + file.get_basename(), person)


func _sea() -> void:
	await _draw_it("sea", Sea.new(), true)


func _town() -> void:
	var town := TownScene.new()
	town.build()
	await _draw_it("town", town, true)
