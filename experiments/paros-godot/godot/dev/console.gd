extends SceneTree
## Keeps the game open and runs small scripts on it, so that trying something costs one picture and
## not one start:
##
##   xvfb-run -a godot --path godot --rendering-driver vulkan --windowed --resolution 960x540 \
##     --fixed-fps 30 -s dev/console.gd -- <folder> windowed
##
## Every <folder>/<name>.gd that appears is run once and deleted; it holds the body of a function that
## knows `main` and `tree` and may call `await tree.go(place, camera, frames)` and `await tree.snap("name")`.

var folder := ""
var main: Node


func _initialize() -> void:
	folder = OS.get_cmdline_user_args()[0]
	_run.call_deferred()


func _run() -> void:
	main = (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(main)
	while not main.game.is_inside_tree() or main.player == null:
		await process_frame
	print("loaded in %d ms, window %s mode %d" % [Time.get_ticks_msec(), root.size, root.mode])
	main.game.begin()
	main.hud.fade_to(0.0, 0.0)
	# Nothing moves and nothing is drawn while no script waits.
	RenderingServer.render_loop_enabled = false
	while true:
		for file in DirAccess.get_files_at(folder):
			if file.ends_with(".gd"):
				await _do(folder.path_join(file))
		OS.delay_msec(100)
		await process_frame


func _do(path: String) -> void:
	var body := FileAccess.get_file_as_string(path)
	DirAccess.remove_absolute(path)
	if body.strip_edges() == "quit":
		quit()
		return
	var script := GDScript.new()
	script.source_code = "extends RefCounted\nfunc run(tree, main):\n" + body.indent("\t") + "\n\tpass\n"
	if script.reload() != OK:
		print("did not understand ", path.get_file())
		return
	RenderingServer.render_loop_enabled = true
	await script.new().run(self, main)
	RenderingServer.render_loop_enabled = false
	print("done ", path.get_file())


## Put the player somewhere: x, y, the height to land under; camera: degrees, radians down.
func go(place: Array, camera: Array, frames := 3) -> void:
	main.game.interact()
	main.game.teleport(place[0], place[1], place[2])
	main.eye.aim(deg_to_rad(camera[0]), camera[1])
	RenderingServer.render_loop_enabled = false # the walk there need not be drawn
	for k in 12:
		await process_frame
	RenderingServer.render_loop_enabled = true
	for k in frames:
		await process_frame


func snap(name: String) -> void:
	var start := Time.get_ticks_msec()
	await process_frame
	await RenderingServer.frame_post_draw
	root.get_texture().get_image().save_jpg(folder.path_join(name + ".jpg"), 0.92)
	print("%s: %d ms, %s" % [name, Time.get_ticks_msec() - start, main.game.player_position()])
