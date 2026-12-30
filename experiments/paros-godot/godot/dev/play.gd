extends SceneTree
## Plays the real game for a moment at chosen places and takes pictures of what the player would see:
##
##   xvfb-run -a godot --path godot --rendering-driver vulkan --windowed --resolution 1280x720 \
##     --fixed-fps 30 -s dev/play.gd -- <folder> [name ...] [windowed]
##
## Settings from outside: QUALITY=Low|Medium|High, SIZE=<width of the picture>.

# place (x, y, and the height to land under), camera (degrees, radians down), what is held, for how many frames
const SCENES := {
	"title": [],
	"bed": [null, null, [], 4],
	"up": [null, [-120.0, 0.12], ["use"], 60],
	"bedroom": [[401.6, 171.4, 8.0], [30.0, 0.15], [], 14],
	"living": [[395.6, 170.9, 8.0], [-150.0, 0.12], [], 14],
	"kitchen": [[397.4, 169.4, 8.0], [-60.0, 0.12], [], 14],
	"walk": [[386.5, 173.6, 6.0], [135.0, 0.10], ["forward"], 24],
	"run": [[372.0, 224.0, 5.0], [20.0, 0.12], ["forward", "sprint"], 20],
	"quayside": [[384.0, 243.0, 4.0], [70.0, 0.08], ["forward"], 14],
	"neighbour": [[402.0, 168.0, 6.0], [38.0, 0.06], [], 14],
	"taverna": [[343.0, 188.0, 4.0], [100.0, 0.10], [], 14],
	"machine": [[326.6, 188.0, 4.0], [218.0, 0.10], [], 14],
	"terrace": [[398.5, 170.5, 20.0], [110.0, 0.18], [], 14],
	"climb": [[388.3, 172.2, 6.0], [46.0, 0.0], ["forward", "sprint"], 14],
}

var folder := "user://"
var names: Array = []


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	args.erase("windowed")
	folder = args[0] if args.size() > 0 else folder
	names = args.slice(1) if args.size() > 1 else SCENES.keys()
	_run.call_deferred()


func _run() -> void:
	var main := (load("res://main.tscn") as PackedScene).instantiate()
	root.add_child(main)
	while not main.game.is_inside_tree() or main.player == null:
		await process_frame
	Options.quality = OS.get_environment("QUALITY") if OS.has_environment("QUALITY") else "Medium"
	Options.apply(root, main.light)
	if OS.has_environment("SIZE"):
		root.size = Vector2i(OS.get_environment("SIZE").to_int(), roundi(OS.get_environment("SIZE").to_int() * 0.5625))
	print("loaded in %d ms" % Time.get_ticks_msec())
	for n: String in names:
		var s: Array = SCENES[n]
		if s.is_empty():
			main._shot_time = 5.0
			main.hud.fade_to(0.0, 0.0)
			await _frames(5)
		else:
			if not main.game.exploring():
				main.game.begin()
			main.hud.fade_to(0.0, 0.0)
			if s[0] != null:
				main.game.interact()
				main.game.teleport(s[0][0], s[0][1], s[0][2])
			if s[1] != null:
				main.eye.aim(deg_to_rad(s[1][0]), s[1][1])
			for action: String in s[2]:
				if action == "use":
					main.game.interact()
				else:
					Input.action_press(action)
			await _frames(s[3])
			for action: String in s[2]:
				if action != "use":
					Input.action_release(action)
		await RenderingServer.frame_post_draw
		root.get_texture().get_image().save_jpg(folder.path_join(n + ".jpg"), 0.92)
		var view: Dictionary = JSON.parse_string(main.game.view())
		print("%s: %d ms, %s at %s, prompt %s, objective %s" % [n, Time.get_ticks_msec(), main.game.player_motion(), main.game.player_position(), view["prompt"], view["day"]["objective"] if view["day"] != null else "-"])
	quit()


func _frames(count: int) -> void:
	for k in count:
		await process_frame
