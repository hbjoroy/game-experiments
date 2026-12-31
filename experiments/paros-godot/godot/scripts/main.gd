extends Node3D
## The game as Godot shows it: feeds input to the rules (ParosGame, Rust) and draws what they say.

## Where the opening pictures are taken from: from, to (x east, y north, z up), looking at.
const SHOTS := [
	[[352.0, 243.0, 3.4], [362.0, 246.0, 4.2], [386.0, 190.0, 6.0]],
	[[346.0, 128.0, 27.0], [366.0, 118.0, 30.0], [396.0, 210.0, 3.0]],
	[[404.0, 156.5, 5.2], [398.0, 161.5, 5.4], [374.0, 184.0, 5.5]],
]
const SHOT_SECONDS := 16.0
const EXPOSURE := {"out": 0.56, "in": 2.2}
const MOTION_CREDIT := " · People move with data obtained from mocap.cs.cmu.edu, created with funding from NSF EIA-0196217"
const HIPS_TO_FEET := 0.9
const STROLL_NEAR := 135.0 ## people farther from home than this are in the rules but never seen

var game := ParosGame.new()
var light := Daylight.new()
var town := TownScene.new()
var sea := Sea.new()
var eye := ChaseCamera.new()
var hud := Hud.new()
var sound := Sounds.new()
var player: Person
var folk := {} ## index in the rules -> {node, facing}
var people: Array = []

var _data := {}
var _shot_time := 0.0
var _strolling := false
var _mouse := Vector2.ZERO
var _leaving := false
var _step_up := 0.0
var _evening := false
var _measured := 0
var _spent := 0.0
var _arguments := {}


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		var parts := a.trim_prefix("--").split("=", true, 1)
		_arguments[parts[0]] = parts[1] if parts.size() > 1 else ""
	Options.restore()
	Controls.register()
	if not _arguments.has("windowed"):
		Options.apply_window()
	hud.layer = 10
	add_child(hud)
	await get_tree().process_frame
	await get_tree().process_frame
	_load()


func _load() -> void:
	for part: String in ["town", "neighbourhood", "home"]:
		_data[part] = FileAccess.get_file_as_string("res://data/%s.json" % part)
	add_child(game)
	var wrong := game.open_town(_data["town"], _data["neighbourhood"], _data["home"], Time.get_ticks_usec() % 0x7fffffff)
	if wrong != "":
		OS.alert(wrong, "Paros")
		get_tree().quit(1)
		return
	game.effect.connect(func(json: String) -> void: _effect(JSON.parse_string(json)))

	add_child(light)
	light.shine("day")
	add_child(town)
	town.build()
	add_child(sea)
	add_child(sound)
	add_child(eye)
	eye.make_current()

	var world: Dictionary = JSON.parse_string(_data["town"])
	var around: Dictionary = JSON.parse_string(_data["neighbourhood"])
	var home: Dictionary = JSON.parse_string(_data["home"])
	people = world["people"] + around["people"]
	for i in people.size():
		people[i]["near"] = i >= (world["people"] as Array).size()
	hud.people = people
	hud.places = world["places"]
	hud.credit(world["attribution"] + MOTION_CREDIT)
	_populate(Vector2(home["door"]["pos"][0], home["door"]["pos"][1]))
	_become()
	eye.aim(home["bed"]["look"], 0.2)

	hud.started.connect(_begin)
	hud.chosen.connect(func(i: int) -> void: game.choose(i))
	hud.option_changed.connect(_options_changed)
	hud.player_changed.connect(func() -> void:
		_become()
		Options.store())
	Options.apply(get_viewport(), light)
	hud.show_title(true)
	hud.fade_to(0.0, 1.6)
	if _arguments.has("picture"):
		_take_picture()
	if _arguments.has("play"):
		hud.fade_to(0.0, 0.0)
		game.begin()
		if _arguments.has("at"):
			var at: PackedStringArray = _arguments["at"].split(",")
			game.teleport(float(at[0]), float(at[1]), float(at[2]) if at.size() > 2 else 1000.0)
		if _arguments.has("view"):
			var v: PackedStringArray = _arguments["view"].split(",")
			eye.aim(deg_to_rad(float(v[0])), float(v[1]))


## `Paros.exe -- --picture=C:/out.png --after=120`: a picture of the game after so many frames, then the
## end. For testing an exported game where nobody looks at the screen.
func _take_picture() -> void:
	for k in int(_arguments.get("after", "60")):
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var went_well := get_viewport().get_texture().get_image().save_png(_arguments["picture"])
	print("picture %s: %s, %s, %d frames a second" % [_arguments["picture"], error_string(went_well), RenderingServer.get_video_adapter_name(), Engine.get_frames_per_second()])
	get_tree().quit(0 if went_well == OK else 1)


func _begin() -> void:
	if _leaving:
		return
	_leaving = true
	await hud.fade_to(1.0, 0.7).finished
	game.begin()
	hud.fade_to(0.0, 1.8)
	_leaving = false


func _populate(home: Vector2) -> void:
	for i in people.size():
		var p: Dictionary = people[i]
		var at := Vector2(p["pos"][0], p["pos"][1])
		if at.distance_to(home) > STROLL_NEAR or not ResourceLoader.exists("res://models/people/%s.glb" % p["id"]):
			continue
		var node := Person.new()
		node.setup(p["id"], float(p["look"]["height"]), ParosGame.body_scale())
		add_child(node)
		node.position = Vector3(at.x, game.ground_height(at.x, at.y), -at.y)
		node.rotation.y = float(p["facing"])
		folk[i] = {"node": node, "facing": float(p["facing"])}


func _become() -> void:
	if player != null:
		player.queue_free()
	player = Person.new()
	player.setup(Options.player, 0.0, ParosGame.body_scale())
	add_child(player)


func _options_changed() -> void:
	Options.store()
	Options.apply(get_viewport(), light)
	Options.apply_window()


# --- input --------------------------------------------------------------------------------------------------


func _input(event: InputEvent) -> void:
	Controls.notice(event)
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_mouse += (event as InputEventMouseMotion).screen_relative
	if event.is_echo() or not game.is_inside_tree():
		return
	if event.is_action_pressed("menu"):
		if not hud.dismiss():
			hud.toggle_menu()
		get_viewport().set_input_as_handled()
		return
	if hud.paused() or hud.title_open():
		return
	if event.is_action_pressed("notebook"):
		hud.toggle_page()
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("use"):
		if not hud.wants_mouse():
			game.interact()
	elif event.is_action_pressed("jump"):
		if not hud.wants_mouse():
			game.jump()
	elif event.is_action_pressed("let_go"):
		if hud.wants_mouse():
			_walk_off()
		game.let_go()
	elif event.is_action_pressed("stroll"):
		_strolling = not _strolling
	elif event.is_action_pressed("nearer") and not hud.wants_mouse():
		eye.step_back(0.88)
	elif event.is_action_pressed("farther") and not hud.wants_mouse():
		eye.step_back(1.0 / 0.88)
	elif event is InputEventKey and event.is_pressed():
		var n := int((event as InputEventKey).physical_keycode) - KEY_1
		if n >= 0 and n < 9:
			game.choose(n)


## Leave the choices without choosing: the rules close them when you walk away.
func _walk_off() -> void:
	game.steer(Vector2(0.0, -1.0), eye.yaw, "Walk")
	game.steer(Vector2.ZERO, eye.yaw, "Walk")


# --- every frame ----------------------------------------------------------------------------------------------


func _process(delta: float) -> void:
	if not game.is_inside_tree() or player == null:
		return
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if hud.wants_mouse() else Input.MOUSE_MODE_CAPTURED
	_measure(delta)
	if hud.paused():
		return
	if game.exploring():
		_play(delta)
	else:
		_drift(delta)
	hud.render(JSON.parse_string(game.view()))


func _play(delta: float) -> void:
	var turn := _mouse * 0.0022 + Controls.turn() * delta
	_mouse = Vector2.ZERO
	eye.look(turn * Options.sensitivity * Vector2(1.0, -1.0 if Options.invert else 1.0))
	var push := Controls.push()
	if Controls.pad and hud.wants_mouse():
		push = Vector2.ZERO # the stick is picking an answer
	var pace := "Sprint" if Input.is_action_pressed("sprint") else "Walk" if _strolling or push.length() < 0.55 else "Run"
	game.steer(push, eye.yaw, pace)
	game.advance(delta)

	var motion := game.player_motion()
	var feet := game.player_position()
	var talking := _talking()
	player.position = feet + Vector3.UP * _lift(feet, motion, delta) + _in_bed(motion)
	player.rotation.y = game.player_heading()
	player.speaking = false
	player.show_motion("Talking" if talking >= 0 else motion, game.player_speed(), game.motion_progress(), delta)
	_animate_folk(talking, feet, delta)

	var inside := game.indoors()
	var shot := "Bed" if motion == "Lying" else "Room" if inside else "Open"
	eye.follow(player.position, shot, ParosGame.body_scale(), delta)
	player.visible = eye.shows_person()
	if town.bed_clothes != null:
		town.bed_clothes.visible = motion == "Lying"
	light.expose(EXPOSURE["in" if inside else "out"], delta)
	sound.hear(player.position, motion, game.player_speed(), inside, delta)


## The rules say where a sleeper's feet are, the model lies by its hips.
func _in_bed(motion: String) -> Vector3:
	var still := 1.0 if motion == "Lying" else 1.0 - smoothstep(0.0, 0.7, game.motion_progress()) if motion == "GettingUp" else 0.0
	return -Vector3(cos(game.player_heading()), 0.0, -sin(game.player_heading())) * HIPS_TO_FEET * ParosGame.body_scale() * still


## The rules walk on the plain ground; kerbs, steps and mats are only drawn. Stand on what is drawn.
func _lift(feet: Vector3, motion: String, delta: float) -> float:
	var up := 0.0
	if motion in ["Idle", "Walk", "Run", "Sprint"]:
		var ray := PhysicsRayQueryParameters3D.create(feet + Vector3.UP * 0.32, feet - Vector3.UP * 0.12)
		var hit := get_world_3d().direct_space_state.intersect_ray(ray)
		if not hit.is_empty() and (hit["normal"] as Vector3).y > 0.6:
			up = (hit["position"] as Vector3).y - feet.y
	_step_up = lerpf(_step_up, up, 1.0 - exp(-delta * 16.0))
	return _step_up


func _talking() -> int:
	var view: Dictionary = JSON.parse_string(game.view())
	var activity: Dictionary = view["phase"]["activity"]
	return int(activity["person"]) if activity["kind"] == "Talking" else -1


func _animate_folk(talking: int, feet: Vector3, delta: float) -> void:
	for i: int in folk:
		var node: Person = folk[i]["node"]
		var to := feet - node.position
		var near := to.length()
		node.visible = near < 140.0
		if not node.visible:
			continue
		var wanted: float = atan2(-to.z, to.x) if i == talking else folk[i]["facing"]
		node.rotation.y = lerp_angle(node.rotation.y, wanted, 1.0 - exp(-delta * 5.0))
		node.look_at_point = feet + Vector3.UP * 1.55 * ParosGame.body_scale() if near < 5.0 else Vector3.INF
		node.show_motion("Talking" if i == talking else "Idle", 0.0, 0.0, delta)
	player.look_at_point = (folk[talking]["node"] as Person).position + Vector3.UP * 1.5 * ParosGame.body_scale() if folk.has(talking) else Vector3.INF


## The opening: slow camera moves round the harbour, one after another.
func _drift(delta: float) -> void:
	player.visible = false
	_shot_time += delta
	var n := int(_shot_time / SHOT_SECONDS) % SHOTS.size()
	var t := fmod(_shot_time, SHOT_SECONDS) / SHOT_SECONDS
	var shot: Array = SHOTS[n]
	var place := func(a: Array) -> Vector3: return Vector3(a[0], a[2], -a[1])
	eye.fov = 48.0
	eye.position = (place.call(shot[0]) as Vector3).lerp(place.call(shot[1]), t)
	eye.look_at(place.call(shot[2]))
	light.expose(EXPOSURE["out"], delta)
	for i: int in folk:
		(folk[i]["node"] as Person).show_motion("Idle", 0.0, 0.0, delta)
	if not _leaving:
		var edge := minf(t, 1.0 - t) * SHOT_SECONDS
		if edge < 0.6 and _shot_time > 2.0:
			hud.fade_to(1.0 - edge / 0.6, 0.0)
	sound.hear(eye.position, "Idle", 0.0, false, delta)


func _effect(e: Dictionary) -> void:
	if e["kind"] == "EveningFell" and not _evening:
		_evening = true
		await hud.fade_to(1.0, 0.6).finished
		light.shine("evening")
		Options.apply(get_viewport(), light)
		hud.fade_to(0.0, 2.0)
	hud.effect(e)
	sound.effect(e)


## Until the player picks a quality: watch how long the first pictures take and step down while they
## take too long for thirty a second.
func _measure(delta: float) -> void:
	if Options.quality != "" or _arguments.has("windowed"):
		return
	_measured += 1
	if _measured <= 90:
		return
	_spent += delta
	if _measured < 210:
		return
	var mean := _spent / 120.0
	var now := Options.guess()
	Options.quality = Options.one_lower(now) if mean > 1.0 / 32.0 else now
	Options.apply(get_viewport(), light)
	Options.store()
