extends SceneTree
## Looks at the people: poses them under a sun and a sky and saves pictures.
##
##   xvfb-run -a godot --path godot --rendering-driver vulkan --resolution 1280x720 -s dev/people.gd -- <folder> [what ...]
##
## `what`: `stand` (everybody), `face:<id>`, `game:<id>` (as the player sees them), a sheet of eight moments of a motion from the side and
## from behind (`walk`, `jog`, `sprint`, `climb`, `mantle`, `swim`, `breast`, `tread`, `air`, `leap`,
## `lie`, `get_up`, `talk`, `idle`), each with an optional person (`walk:rena`), or `check`, which
## needs no picture (run it with --headless): how far feet slide and whether motions jump.

const EVERYBODY: Array[String] = ["player-a", "player-b", "player-c", "player-d", "katerina", "giorgos", "vangelis", "rena"]
const HEIGHTS: Dictionary[String, float] = {
	"player-a": 1.8, "player-b": 1.68, "player-c": 1.78, "player-d": 1.7,
	"katerina": 1.6, "giorgos": 1.74, "vangelis": 1.8, "rena": 1.62,
}
const STEP := 1.0 / 60.0
const MOMENTS := 8

var _camera: Camera3D
var _people: Array[Person] = []
var _props: Array[Node3D] = []
var _folder := "."


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var wanted := OS.get_cmdline_user_args()
	_folder = wanted[0] if wanted.size() > 0 else "."
	var shots: Array = wanted.slice(1) if wanted.size() > 1 else ["stand", "walk", "jog", "sprint", "climb"]
	DirAccess.make_dir_recursive_absolute(_folder)
	_light()
	for shot: String in shots:
		var name := shot.get_slice(":", 0)
		var id := shot.get_slice(":", 1) if shot.contains(":") else "player-a"
		match name:
			"check":
				_check()
			"stand":
				await _everybody()
			"face":
				await _portrait(id)
			"game":
				await _as_played(id)
			_:
				await _sheet(name, id)
		_clear()
	quit()


# --- the pictures ----------------------------------------------------------------------------------


func _everybody() -> void:
	_box(Vector3(0.0, -0.03, 0.0), Vector3(8.0, 0.06, 12.0), Color(0.62, 0.58, 0.52))
	for i in EVERYBODY.size():
		var person := _person(EVERYBODY[i])
		person.position = Vector3(0.0, 0.0, (i - 3.5) * 0.85)
		for k in 90:
			person.show_motion("Idle", 0.0, 0.0, STEP)
	await _shoot("stand_front", Vector3(9.0, 1.3, 1.5), Vector3(0.0, 0.88, 0.0), 33.0)
	await _shoot("stand_back", Vector3(-9.0, 1.6, -1.5), Vector3(0.0, 0.88, 0.0), 33.0)
	_forget_props()


func _forget_props() -> void:
	for prop in _props:
		prop.free()
	_props.clear()


func _portrait(id: String) -> void:
	var person := _person(id)
	for k in 60:
		person.show_motion("Idle", 0.0, 0.0, STEP)
	person._blink = 1.0
	person.show_motion("Idle", 0.0, 0.0, 0.0)
	var top := HEIGHTS[id]
	await _shoot("face_%s_front" % id, Vector3(1.5, top - 0.1, 0.5), Vector3(0.0, top - 0.17, 0.0), 26.0)
	await _shoot("face_%s_back" % id, Vector3(-1.9, top + 0.1, -0.9), Vector3(0.0, top - 0.35, 0.0), 40.0)


## The way the player sees them: walking, from three metres behind and a little above.
func _as_played(id: String) -> void:
	var person := _person(id)
	_perform(person, "walk", 0.1)
	_box(Vector3(0.0, -0.03, 0.0), Vector3(8.0, 0.06, 8.0), Color(0.62, 0.58, 0.52))
	await _shoot("game_%s_back" % id, Vector3(-2.9, 1.75, 0.9), Vector3(0.0, 1.0, 0.0), 45.0)
	await _shoot("game_%s_front" % id, Vector3(2.7, 1.6, -1.1), Vector3(0.0, 0.95, 0.0), 45.0)
	_forget_props()


func _sheet(name: String, id: String) -> void:
	for i in MOMENTS:
		_person(id)
	for view: String in ["side", "back"]:
		for i in MOMENTS:
			var place := Vector2((i % 4 - 1.5) * _wide(name), (3.6 if name == "mantle" else 2.3) * (1 - i / 4))
			_people[i].setup(id, HEIGHTS[id])
			_people[i].position = Vector3(place.x, place.y, 0.0) if view == "side" else Vector3(0.0, place.y, place.x)
			_perform(_people[i], name, float(i) / MOMENTS)
			_stage(name, Vector3(place.x, place.y, 0.0) if view == "side" else Vector3(0.0, place.y, place.x), _wide(name))
		var span := _wide(name) * 4.6
		var fov := rad_to_deg(2.0 * atan(maxf(6.4 if name == "mantle" else 4.7, span * 0.72) * 0.5 / 16.0))
		var middle := Vector3(0.0, 2.1, 0.0)
		var eye := Vector3(1.0, 1.2, 16.0) if view == "side" else Vector3(-16.0, 1.8, 0.8)
		await _shoot("%s_%s_%s" % [name, id, view], middle + eye, middle, fov)
		_forget_props()


func _wide(name: String) -> float:
	return 2.3 if name in ["swim", "breast", "lie", "get_up"] else 1.75 if name in ["sprint", "mantle"] else 1.4


## Bring a person to the moment `part` (0..1) of a motion, by playing up to it.
func _perform(person: Person, name: String, part: float) -> void:
	var there := person.position
	match name:
		"walk", "jog", "sprint", "climb", "swim", "breast":
			var speed: float = {"walk": 1.6, "jog": 3.9, "sprint": 6.6, "climb": 2.4, "swim": 1.5, "breast": 0.8}[name]
			var motion: String = {"walk": "Walk", "jog": "Run", "sprint": "Sprint", "climb": "Climbing"}.get(name, "Swimming")
			for k in 120:
				person.show_motion(motion, speed, 0.0, STEP)
			for k in 400:
				if absf(angle_difference(person._phase * TAU, part * TAU)) < 0.02 * TAU:
					break
				person.show_motion(motion, speed, 0.0, STEP * 0.5)
		"mantle", "get_up":
			var motion := "Mantling" if name == "mantle" else "GettingUp"
			for k in 40:
				person.show_motion("Climbing" if name == "mantle" else "Lying", 0.001, 0.0, STEP)
			var progress := part * 8.0 / 7.0
			for k in 61:
				var now := progress * k / 60.0
				if name == "get_up": # as the rules do: from the mattress to the floor beside it, turning
					var swing := smoothstep(0.25, 0.65, now)
					person.position = there + Vector3(0.0, -0.52, 1.0) * swing
					person.rotation.y = -PI / 2.0 * swing
				person.show_motion(motion, 0.0, now, STEP * 2.2)
			if name == "mantle":
				person.position += Vector3(0.77 * smoothstep(0.4, 1.0, progress) - 0.5, 1.35 * smoothstep(0.0, 0.6, progress) - 1.0, 0.0)
		"air", "leap":
			var speed := 0.0 if name == "air" else 4.0
			for k in 40:
				person.show_motion("Run" if name == "leap" else "Idle", speed, 0.0, STEP)
			var time := part * 8.0 / 7.0 * 0.80
			for k in roundi(time / STEP):
				var t := k * STEP
				var up := maxf(5.8 * t - 9.0 * t * t, 0.0)
				person.position = there + Vector3(0.0, up, 0.0)
				person.show_motion("Airborne" if t < 0.644 else "Idle", speed, 0.0, STEP)
		_:
			var motion: String = {"lie": "Lying", "talk": "Talking", "tread": "Swimming"}.get(name, "Idle")
			for k in 60 + roundi(part * 300.0):
				person.show_motion(motion, 0.0, 0.0, STEP)


## What the motion needs around it: ground under each row, a wall, a ledge, water or a bed.
func _stage(name: String, at: Vector3, wide: float) -> void:
	match name:
		"climb":
			_box(at + Vector3(0.32 + 0.05, 1.05, 0.0), Vector3(0.1, 2.25, wide * 0.6), Color(0.75, 0.72, 0.66))
		"mantle":
			_box(at + Vector3(-0.18 + 0.6, 0.35 - 0.5, 0.0), Vector3(1.2, 1.0, wide * 0.5), Color(0.75, 0.72, 0.66))
		"swim", "breast", "tread":
			_box(Vector3(at.x, at.y + 1.25, at.z), Vector3(wide * 0.96, 0.01, wide * 0.96), Color(0.1, 0.4, 0.5, 0.35))
		"lie", "get_up":
			_box(at + Vector3(-0.1, -0.1, 0.05), Vector3(2.0, 0.2, 1.0), Color(0.85, 0.85, 0.82))
		_:
			_box(Vector3(at.x, at.y - 0.03 if name not in ["air", "leap"] else (0.0 if at.y < 2.0 else 2.3) - 0.03, at.z), Vector3(wide, 0.06, wide), Color(0.62, 0.58, 0.52))


func _box(at: Vector3, size: Vector3, colour: Color) -> void:
	var box := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = size
	var material := StandardMaterial3D.new()
	material.albedo_color = colour
	material.roughness = 0.9
	if colour.a < 1.0:
		material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mesh.material = material
	box.mesh = mesh
	box.position = at
	root.add_child(box)
	_props.append(box)


func _light() -> void:
	var world := WorldEnvironment.new()
	var air := Environment.new()
	var sky := Sky.new()
	var material := ProceduralSkyMaterial.new()
	material.sky_top_color = Color(0.20, 0.38, 0.68)
	material.sky_horizon_color = Color(0.68, 0.77, 0.86)
	material.ground_horizon_color = Color(0.62, 0.60, 0.55)
	material.ground_bottom_color = Color(0.45, 0.42, 0.37)
	sky.sky_material = material
	air.background_mode = Environment.BG_SKY
	air.sky = sky
	air.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	air.tonemap_mode = Environment.TONE_MAPPER_AGX
	air.tonemap_exposure = 1.0
	air.ssao_enabled = true
	world.environment = air
	root.add_child(world)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-42.0, 55.0, 0.0)
	sun.light_energy = 1.7
	sun.light_color = Color(1.0, 0.95, 0.87)
	sun.light_angular_distance = 0.5
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 30.0
	root.add_child(sun)
	_camera = Camera3D.new()
	root.add_child(_camera)
	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(60.0, 60.0)
	var stone := StandardMaterial3D.new()
	stone.albedo_color = Color(0.55, 0.52, 0.46)
	stone.roughness = 0.95
	plane.material = stone
	ground.mesh = plane
	ground.position.y = -0.065
	root.add_child(ground)
	root.mode = Window.MODE_WINDOWED
	root.size = Vector2i(1280, 960)
	root.msaa_3d = Viewport.MSAA_4X
	RenderingServer.directional_soft_shadow_filter_set_quality(RenderingServer.SHADOW_QUALITY_SOFT_LOW)


func _shoot(name: String, eye: Vector3, at: Vector3, fov: float) -> void:
	_camera.fov = fov
	_camera.look_at_from_position(eye, at)
	var began := Time.get_ticks_msec()
	await process_frame
	await RenderingServer.frame_post_draw
	var path := _folder.path_join(name + ".png")
	root.get_texture().get_image().save_png(path)
	print("people: %s (%.0f s)" % [path, (Time.get_ticks_msec() - began) / 1000.0])


func _person(id: String) -> Person:
	var person := Person.new()
	root.add_child(person)
	person.setup(id, HEIGHTS[id])
	_people.append(person)
	return person


func _clear() -> void:
	for person in _people:
		if is_instance_valid(person):
			person.free()
	_people.clear()


# --- the numbers -----------------------------------------------------------------------------------


func _check() -> void:
	for id: String in ["player-a", "player-d", "katerina", "rena"]:
		for speed: float in [1.0, 1.6, 2.5, 3.9, 5.2, 6.6]:
			_slide(id, speed)
	_jumps()


## Walk ahead and see how far each foot moves over the ground while it carries.
func _slide(id: String, speed: float) -> void:
	var person := _person(id)
	var motion := "Walk" if speed < 2.0 else "Run" if speed < 5.0 else "Sprint"
	var skeleton := person._skeleton
	var before: Array[Vector3] = [Vector3.INF, Vector3.INF]
	var slid := 0.0
	var worst := 0.0
	var carried := 0
	var lowest := 1.0
	for k in 360:
		person.position.x += speed * STEP
		person.show_motion(motion, speed, 0.0, STEP)
		if k < 120:
			continue
		if k % 60 == 0:
			before = [Vector3.INF, Vector3.INF]
		for side in 2:
			var foot := skeleton.global_transform * skeleton.get_bone_global_pose(skeleton.find_bone("foot_" + Person.SIDES[side]))
			var ball := foot * person._ball[side]
			lowest = minf(lowest, ball.y)
			if ball.y < 0.006 and before[side].is_finite():
				var step := Vector2(ball.x - before[side].x, ball.z - before[side].z).length() / STEP
				slid += step
				worst = maxf(worst, step)
				carried += 1
			before[side] = ball if ball.y < 0.006 else Vector3.INF
	print("slide %-9s %.1f m/s: mean %.2f, worst %.2f m/s over %d frames; lowest ball %+.3f m" % [id, speed, slid / maxi(carried, 1), worst, carried, lowest])
	_clear()


## Go through a day and watch for joints that turn faster than bodies do.
func _jumps() -> void:
	var day: Array = [
		["Lying", 0.0, 60], ["GettingUp", 0.0, 132], ["Idle", 0.0, 60], ["Walk", 1.6, 90], ["Run", 3.9, 90], ["Sprint", 6.6, 90],
		["Airborne", 6.6, 39], ["Run", 3.9, 40], ["Idle", 0.0, 60], ["Airborne", 0.0, 39], ["Idle", 0.0, 60], ["Climbing", 0.0, 60],
		["Mantling", 0.0, 28], ["Idle", 0.0, 60], ["Talking", 0.0, 400], ["Swimming", 0.0, 90], ["Swimming", 1.5, 150], ["Walk", 1.6, 60],
	]
	var person := _person("player-b")
	var last: Array[Quaternion] = []
	for part: Array in day:
		var most := 0.0
		var where := ""
		for k: int in part[2]:
			person.show_motion(part[0], part[1], float(k) / part[2], STEP)
			for i in Person.DRIVEN.size():
				var now := person._skeleton.get_bone_pose_rotation(person._bone[i])
				if last.size() > i:
					var rate := rad_to_deg(last[i].angle_to(now)) / STEP
					if rate > most:
						most = rate
						where = "%s at %d" % [Person.DRIVEN[i], k]
				if last.size() <= i:
					last.append(now)
				last[i] = now
		print("fastest joint, %-10s %.1f m/s: %5.0f deg/s (%s)" % [part[0], part[1], most, where])
	_clear()
