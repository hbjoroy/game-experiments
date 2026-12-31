class_name Person
extends Node3D
## A person: body, clothes, and how they move. Presentation only; what the person does is decided
## by the rules, which say it each frame through [method show_motion].
##
## The origin is between the feet on the ground and the person faces +x, so `rotation.y` is the
## rules' heading. When swimming the origin is 1.25 m (times the body scale) under the water; when lying it is on the
## mattress under the hips, with the feet towards +x.
##
## The clips (models/people/motion.glb, see docs/people.md) hold local rotations that fit every body.
## Each frame the wanted clips are read and mixed into `_goal`, eased from what was shown before,
## and given what no clip can know: lean, gaze, contact with the ground, swinging skirts, blinking.

const FOLDER := "res://models/people/"
const SIDES: Array[String] = ["l", "r"]
const FINGERS: Array[String] = ["index", "middle", "ring", "pinky", "thumb"]
const SKIRT := 8
## The driven bones, parents first (DRIVEN in assets/scripts/people_rig.py). The first six are the trunk.
const DRIVEN: Array[String] = [
	"pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head",
	"clavicle_l", "upperarm_l", "lowerarm_l", "hand_l", "thigh_l", "calf_l", "foot_l", "ball_l",
	"clavicle_r", "upperarm_r", "lowerarm_r", "hand_r", "thigh_r", "calf_r", "foot_r", "ball_r",
]
const PELVIS := 0
const NECK := 4
const HEAD := 5
const THIGH: Array[int] = [10, 18]

const WALK := 1.6
const RUN := 3.9
const SPRINT := 6.6
const JUMP_SPEED := 5.8 ## straight up, as the rules jump: turns the speed of a fall into a moment of the clip
const GRAVITY := 18.0
## Metres swum in one full stroke.
const CRAWL := 2.1
const BREAST := 1.5
## Seconds to ease into a motion from any other.
const EASE: Dictionary[String, float] = {
	"Ground": 0.28, "Airborne": 0.14, "Climbing": 0.2, "Mantling": 0.1, "Swimming": 0.5,
	"Lying": 0.6, "GettingUp": 0.25, "Talking": 0.45,
}
## How far the fingers close in each motion: 0 open, 1 a fist.
const GRIP: Dictionary[String, float] = {
	"Ground": 0.3, "Airborne": 0.2, "Climbing": 0.32, "Mantling": 0.1, "Swimming": 0.04,
	"Lying": 0.25, "GettingUp": 0.2, "Talking": 0.22,
}

## Where to look (global), or `Vector3.INF` to look ahead.
var look_at_point := Vector3.INF
## Whether the mouth moves while Talking: set to false while the other one speaks.
var speaking := true

## The light from around, against what `open_air_light` finds here (it knows the rooms of the home): for
## other dark places.
var surroundings := 1.0:
	set(value):
		if not is_equal_approx(value, surroundings):
			surroundings = value
			for material in _materials:
				material.set_shader_parameter("surroundings", value)

static var _clips: Dictionary[String, Clip] = {}
static var _clip_leg := 1.0
static var _looks: Dictionary = {}

var _skeleton: Skeleton3D
var _face: MeshInstance3D
var _shapes: Dictionary[String, int] = {}
var _materials: Array[ShaderMaterial] = [] ## held here so that they outlive the meshes when freed
var _bone := PackedInt32Array()
var _rest: Array[Quaternion] = []
var _rest_at: Array[Vector3] = []
var _heel: Array[Vector3] = [] ## the back and front of the soles, from the ankle
var _ball: Array[Vector3] = []
var _hip_to_feet := 1.0 ## this body's legs against those the clips were made on
var _size := 1.0
var _wears_skirt := false
var _random := RandomNumberGenerator.new()

# What is shown, per driven bone, and what still remains of the pose before the last change.
var _goal: Array[Quaternion] = []
var _shown: Array[Quaternion] = []
var _left: Array[Quaternion] = []
var _goal_pelvis := Vector3.ZERO
var _shown_pelvis := Vector3.ZERO
var _left_pelvis := Vector3.ZERO
var _ease_time := 1.0
var _ease_length := 1.0

var _mode := ""
var _mode_time := 0.0
var _phase := 0.0 ## of the gait, climb or stroke: 0..1
var _idle_time := 0.0
var _talk_clip := "talk"
var _talk_time := 0.0
var _leaping := false
var _prone := 0.0 ## 0 treading water upright, 1 swimming flat
var _crawl := 0.0 ## 0 breaststroke, 1 crawl
var _dip := 0.0
var _dip_speed := 0.0
var _fall_speed := 0.0
var _pace := 0.0 ## the speed the legs show: follows the real one, within a step

var _last_at := Vector3.INF
var _last_heading := 0.0
var _last_speed := 0.0
var _velocity_y := 0.0
var _lean := Vector2.ZERO ## x: into the turn (roll), y: into the acceleration (pitch)
var _gaze := Vector2.ZERO ## yaw and pitch of the head away from the clip's
var _grip := -1.0
var _glance := Vector2.ZERO
var _glance_in := 0.0
var _blink_in := 2.0
var _blink := 1.0
var _mouth := 0.0
var _mouth_goal := 0.0
var _syllable_in := 0.0
var _swing: Array[Vector2] = [] ## each skirt chain: angle and speed, upper
var _swing_low: Array[Vector2] = []


## One animation, with the tracks of the driven bones looked up once.
class Clip:
	var animation: Animation
	var seconds := 1.0
	var stride := 1.0
	var turns := PackedInt32Array()
	var place := -1

	func _init(from: Animation, about: Dictionary) -> void:
		animation = from
		seconds = from.length
		stride = about.get("stride", 1.0)
		animation.loop_mode = Animation.LOOP_LINEAR if about["loop"] else Animation.LOOP_NONE
		turns.resize(DRIVEN.size())
		turns.fill(-1)
		for track in animation.get_track_count():
			var bone := String(animation.track_get_path(track).get_concatenated_subnames())
			if animation.track_get_type(track) == Animation.TYPE_ROTATION_3D:
				turns[DRIVEN.find(bone)] = track
			elif animation.track_get_type(track) == Animation.TYPE_POSITION_3D and bone == "pelvis":
				place = track


## Load the person `id` (a file in models/people/) and stand them up, `height` metres tall (0: as tall
## as they were made), all of that times `share` (the rules' body_scale).
func setup(id: String, height: float, share := 1.0) -> void:
	_load_shared()
	_random.seed = hash(id)
	for child in get_children():
		child.free() # at once: its meshes must not outlive the materials that _dress lets go of
	var model: Node3D = (load(FOLDER + id + ".glb") as PackedScene).instantiate()
	add_child(model)
	var about: Dictionary = _looks[id]
	_size = share * (height / float(about["height"]) if height > 0.0 else 1.0)
	model.scale = Vector3.ONE * _size
	_hip_to_feet = float(about["leg"]) / _clip_leg
	_skeleton = model.find_children("*", "Skeleton3D")[0]
	_wears_skirt = _dress(model, about["surfaces"])
	_find_bones()
	_mode = ""
	_ease_time = 1.0
	_ease_length = 0.001
	_last_at = Vector3.INF
	_idle_time = _random.randf() * 10.0
	_phase = _random.randf()
	show_motion("Idle", 0.0, 0.0, 0.0)


## Show the body `delta` seconds later, doing `motion`: Idle, Walk, Run, Sprint, Airborne, Climbing,
## Mantling, Swimming, Lying, GettingUp or Talking. `speed` is over the ground in m/s (for a climb,
## along the wall; 0 to have it taken from how the node moves), `progress` 0..1 how far Mantling
## and GettingUp have come.
func show_motion(motion: String, speed: float, progress: float, delta: float) -> void:
	if _skeleton == null:
		return
	_measure(speed, delta)
	var mode := "Ground" if motion in ["Idle", "Walk", "Run", "Sprint"] else motion
	if mode != _mode:
		_change(mode, speed)
	_mode_time += delta
	match mode:
		"Ground":
			_walk_or_stand(speed, delta)
		"Airborne":
			_fly()
		"Climbing":
			_climb(speed, delta)
		"Mantling":
			_read(_clips["mantle"], progress * _clips["mantle"].seconds, 1.0)
		"GettingUp":
			_read(_clips["get_up"], progress * _clips["get_up"].seconds, 1.0)
		"Swimming":
			_swim(speed, delta)
		"Lying":
			_idle_time += delta
			_read(_clips["lie"], _idle_time, 1.0)
		"Talking":
			_talk(delta)
	_goal_pelvis *= _hip_to_feet if mode != "Swimming" else 1.0
	_settle(delta)
	_apply(mode, delta)
	_animate_face(mode, progress, delta)


# --- loading ---------------------------------------------------------------------------------------


static func _load_shared() -> void:
	if not _clips.is_empty():
		return
	_looks = (load(FOLDER + "looks.json") as JSON).data
	var facts: Dictionary = (load(FOLDER + "motion.json") as JSON).data
	_clip_leg = facts["leg"]
	var library: AnimationLibrary = load(FOLDER + "motion.glb")
	for name: String in facts["clips"]:
		_clips[name] = Clip.new(library.get_animation(name), facts["clips"][name])


## Give every surface its material; returns whether something hangs from the skirt bones.
func _dress(model: Node3D, looks: Dictionary) -> bool:
	var skirt := false
	var made: Dictionary[String, ShaderMaterial] = {}
	_materials.clear()
	for node: MeshInstance3D in model.find_children("*", "MeshInstance3D"):
		# Bones carry the mesh far from its rest pose (a swimmer lies flat): bounds that always hold.
		node.custom_aabb = AABB(Vector3(-1.5, -0.6, -1.5), Vector3(3.0, 3.2, 3.0))
		node.gi_mode = GeometryInstance3D.GI_MODE_DYNAMIC
		for surface in node.mesh.get_surface_count():
			var role: String = node.mesh.surface_get_material(surface).resource_name
			if not made.has(role):
				made[role] = _material(role, looks)
				made[role].set_shader_parameter("surroundings", surroundings)
				_materials.append(made[role])
			node.set_surface_override_material(surface, made[role])
			skirt = skirt or role == "Dress" or (role == "Bottom" and String(looks[role]["texture"]).contains("skirt"))
		if node.name == "Face":
			_face = node
			for i in node.get_blend_shape_count():
				_shapes[String((node.mesh as ArrayMesh).get_blend_shape_name(i))] = i
	return skirt


static func _material(role: String, looks: Dictionary) -> ShaderMaterial:
	var kind: String = {"Skin": "Skin", "Eyes": "Eyes", "Brows": "Face", "Hair": "Hair"}.get(role, "Cloth")
	var material: ShaderMaterial = (load("res://materials/Person%s.tres" % kind) as ShaderMaterial).duplicate()
	var look: Dictionary = looks[role]
	var texture := FOLDER + "textures/" + String(look["texture"])
	material.set_shader_parameter("colour_map", load(texture + "_col.webp"))
	var colour := Color(String(look.get("colour", "#ffffff")))
	match kind:
		"Skin":
			material.set_shader_parameter("tone", colour)
			if look.has("beard"):
				material.set_shader_parameter("beard", Color(String(look["beard"])))
			material.set_shader_parameter("scalp", Color(String((looks["Hair"] as Dictionary).get("colour", "#2a211b"))))
		"Hair":
			material.set_shader_parameter("dye", colour)
		"Cloth":
			material.set_shader_parameter("dye", colour)
			material.set_shader_parameter("metres", float(look["metres"]))
			if ResourceLoader.exists(texture + "_nor.webp"):
				material.set_shader_parameter("normal_map", load(texture + "_nor.webp"))
				material.set_shader_parameter("own_normal", 1.0)
			if role == "Shoes":
				material.set_shader_parameter("base_roughness", 0.6)
				material.set_shader_parameter("folds", 0.0)
				material.set_shader_parameter("weave", 0.0)
			else:
				# Light summer cloth lets a little sun through.
				material.set_shader_parameter("thin", 0.10 * colour.get_luminance())
	return material


func _find_bones() -> void:
	_bone.resize(DRIVEN.size())
	for list: Array in [_rest, _goal, _shown, _left]:
		list.resize(DRIVEN.size())
		list.fill(Quaternion.IDENTITY)
	_rest_at.resize(DRIVEN.size())
	for i in DRIVEN.size():
		_bone[i] = _skeleton.find_bone(DRIVEN[i])
		_rest[i] = _skeleton.get_bone_rest(_bone[i]).basis.get_rotation_quaternion()
		_rest_at[i] = _skeleton.get_bone_rest(_bone[i]).origin
		_goal[i] = _rest[i]
		_shown[i] = _rest[i]
	_heel.clear()
	_ball.clear()
	for s in SIDES:
		var ankle := _skeleton.get_bone_global_rest(_skeleton.find_bone("foot_" + s)).origin
		var ball := _skeleton.get_bone_global_rest(_skeleton.find_bone("ball_" + s)).origin
		_heel.append(Vector3(-0.052, -ankle.y, 0.0))
		_ball.append(Vector3(ball.x - ankle.x, -ankle.y, ball.z - ankle.z))
	_swing.resize(SKIRT)
	_swing.fill(Vector2.ZERO)
	_swing_low.resize(SKIRT)
	_swing_low.fill(Vector2.ZERO)
	_grip = -1.0


# --- reading clips -----------------------------------------------------------------------------------


## Mix the clip's pose at `time` into the goal: `share` 1 replaces what is there. With `standing` the
## hips and legs are left as they are.
func _read(clip: Clip, time: float, share: float, standing := false) -> void:
	if share <= 0.001:
		return
	var animation := clip.animation
	var at := fposmod(time, clip.seconds) if animation.loop_mode == Animation.LOOP_LINEAR else clampf(time, 0.0, clip.seconds)
	var turns := clip.turns
	var place := animation.position_track_interpolate(clip.place, at)
	if standing:
		for i in turns.size():
			if i != PELVIS and (i < THIGH[0] or (i > THIGH[0] + 3 and i < THIGH[1])):
				_goal[i] = _goal[i].slerp(animation.rotation_track_interpolate(turns[i], at), share)
		return
	if share >= 0.999:
		for i in turns.size():
			_goal[i] = animation.rotation_track_interpolate(turns[i], at)
		_goal_pelvis = place
		return
	for i in turns.size():
		_goal[i] = _goal[i].slerp(animation.rotation_track_interpolate(turns[i], at), share)
	_goal_pelvis = _goal_pelvis.lerp(place, share)


func _measure(speed: float, delta: float) -> void:
	if delta <= 0.0:
		return
	var here := global_position if is_inside_tree() else position
	var heading := rotation.y
	if _last_at.is_finite() and here.distance_to(_last_at) < 2.0:
		_velocity_y = lerpf(_velocity_y, (here.y - _last_at.y) / delta, 1.0 - exp(-delta * 30.0))
		var turning := angle_difference(_last_heading, heading) / delta
		var push := (speed - _last_speed) / delta
		var on_foot := 1.0 if _mode == "Ground" else 0.0
		var goal := Vector2(clampf(speed * turning / 9.8 * 0.55, -0.24, 0.24), clampf(push / 9.8 * 0.35, -0.16, 0.16)) * on_foot
		_lean = _lean.lerp(goal, 1.0 - exp(-delta * 7.0))
	_last_at = here
	_last_heading = heading
	_last_speed = speed


func _change(mode: String, speed: float) -> void:
	var before := _mode
	_mode = mode
	_mode_time = 0.0
	if before == "Airborne":
		_dip_speed = -clampf(-_velocity_y, 1.5, 9.0) * 0.32
	if mode == "Swimming":
		_prone = 0.0
		_crawl = 0.0
	if mode == "Airborne":
		_leaping = speed > 2.2
		_fall_speed = _velocity_y
	if mode == "Ground" and before != "Airborne":
		_pace = speed
	if before == "" or mode == "Lying": # the day starts in bed: nobody is seen lying down
		_ease_time = _ease_length
		_left_pelvis = Vector3.ZERO
		return
	_ease_length = EASE.get(mode, 0.3)
	if before == "GettingUp" or before == "Mantling":
		_ease_length = 0.3
	_ease_time = 0.0
	for i in _shown.size():
		_left[i] = Quaternion.IDENTITY
	_left_pelvis = Vector3.INF # filled in by _settle, once the new goal is known


func _walk_or_stand(speed: float, delta: float) -> void:
	_pace = lerpf(_pace, speed, 1.0 - exp(-delta * 9.0))
	_idle_time += delta
	var walk := _clips["walk"]
	var jog := _clips["jog"]
	var sprint := _clips["sprint"]
	var legs := _hip_to_feet * _size
	# How much of each gait: a walk below 2 m/s, a jog from 3, a sprint towards 6.6.
	var going := sqrt(clampf(_pace / 1.25, 0.0, 1.0))
	var running := smoothstep(2.0, 3.0, _pace)
	var fast := smoothstep(RUN + 0.3, SPRINT - 0.3, _pace)
	var stride := lerpf(walk.stride, lerpf(jog.stride, sprint.stride, fast), running) * maxf(going, 0.25) * legs
	_phase = fposmod(_phase + speed / stride * delta, 1.0)
	if going < 0.999:
		_read(_clips["idle"], _idle_time, 1.0)
	if running < 0.999:
		_read(walk, _phase * walk.seconds, going)
	if running > 0.001:
		_read(jog, _phase * jog.seconds, running if fast < 0.999 else 0.0)
		_read(sprint, _phase * sprint.seconds, running * fast)


func _fly() -> void:
	var clip := _clips["leap"] if _leaping else _clips["jump"]
	# Where on the arc: from the speed upwards, or from the clock when the node is not moved.
	var moving := absf(_velocity_y) > 0.01
	var up := _velocity_y if moving else JUMP_SPEED - GRAVITY * _mode_time
	var arc := clampf((JUMP_SPEED - up) / (2.0 * JUMP_SPEED), 0.0, 1.0)
	_read(clip, arc * clip.seconds, 1.0)
	# A long fall: arms out and moving, for balance.
	var falling := smoothstep(7.0, 11.0, -up)
	if falling > 0.0:
		for side in 2:
			var arm := 7 + side * 8
			var out := 1.0 if side == 0 else -1.0
			var beat := sin(_mode_time * 9.0 + side * 1.9)
			_goal[arm] = _goal[arm].slerp(Quaternion(Vector3.RIGHT, out * (1.15 + 0.2 * beat)) * _goal[arm], falling * 0.8)


func _climb(speed: float, delta: float) -> void:
	var clip := _clips["climb"]
	var rate := _velocity_y if speed <= 0.01 else speed
	_phase = fposmod(_phase + rate / (clip.stride * _hip_to_feet * _size) * delta, 1.0)
	_read(clip, _phase * clip.seconds, 1.0)


func _swim(speed: float, delta: float) -> void:
	_pace = lerpf(_pace, speed, 1.0 - exp(-delta * 4.0))
	_idle_time += delta
	# Lying down in the water and coming up again take most of a second.
	_prone = move_toward(_prone, 1.0 if speed > 0.25 else 0.0, delta * 1.4)
	_crawl = move_toward(_crawl, 1.0 if speed > 1.05 else 0.0, delta * 1.2)
	var crawling := smoothstep(0.0, 1.0, _crawl)
	_phase = fposmod(_phase + maxf(_pace, 0.35) / lerpf(BREAST, CRAWL, crawling) * delta, 1.0)
	_read(_clips["tread"], _idle_time, 1.0)
	_read(_clips["breast"], _phase * _clips["breast"].seconds, smoothstep(0.0, 1.0, _prone))
	_read(_clips["swim"], _phase * _clips["swim"].seconds, crawling * smoothstep(0.3, 1.0, _prone))


func _talk(delta: float) -> void:
	_talk_time += delta
	_idle_time += delta
	if _talk_time >= _clips[_talk_clip].seconds:
		var others: Array[String] = ["talk", "talk_2", "talk_3"]
		others.erase(_talk_clip)
		_talk_clip = others[_random.randi() % 2]
		_talk_time = 0.0
		_ease_length = 0.5
		_ease_time = 0.0
		_left_pelvis = Vector3.INF
	# The actors walked about while they told their stories: only the upper body is theirs.
	_read(_clips["idle"], _idle_time, 1.0)
	_read(_clips[_talk_clip], _talk_time, 1.0, true)


# --- from the goal to the bones ------------------------------------------------------------------------


## Ease from the pose shown when the motion changed: its difference to the goal fades out, so that
## the new motion plays at full life from its first frame.
func _settle(delta: float) -> void:
	if not _left_pelvis.is_finite():
		for i in _goal.size():
			_left[i] = _shown[i] * _goal[i].inverse()
		_left_pelvis = _shown_pelvis - _goal_pelvis
	_ease_time += delta
	var k := clampf(_ease_time / _ease_length, 0.0, 1.0)
	var left := 1.0 - k * k * k * (k * (k * 6.0 - 15.0) + 10.0)
	if left <= 0.0:
		for i in _goal.size():
			_shown[i] = _goal[i]
		_shown_pelvis = _goal_pelvis
		return
	for i in _goal.size():
		_shown[i] = Quaternion.IDENTITY.slerp(_left[i], left) * _goal[i]
	_shown_pelvis = _goal_pelvis + _left_pelvis * left


func _apply(mode: String, delta: float) -> void:
	var on_foot := mode == "Ground" or mode == "Talking"
	_dip_speed += (-_dip * 190.0 - _dip_speed * 20.0) * delta
	_dip = clampf(_dip + _dip_speed * delta, -0.32, 0.06)
	var pelvis := _shown_pelvis
	var turns: Array[Quaternion] = _shown.duplicate()
	if on_foot:
		pelvis.y -= _off_ground(turns, pelvis)
	pelvis.y += _dip * _hip_to_feet
	if absf(_dip) > 0.002 and on_foot:
		_keep_feet(turns, pelvis)
	_look(turns, mode, delta)
	for i in turns.size():
		_skeleton.set_bone_pose_rotation(_bone[i], turns[i])
	_skeleton.set_bone_pose_position(_bone[PELVIS], pelvis)
	# Lean from the ground up, about the feet.
	_skeleton.set_bone_pose_rotation(0, Quaternion(Vector3.RIGHT, -_lean.x) * Quaternion(Vector3.BACK, -_lean.y))
	_help_joints(turns)
	_close_hands(GRIP.get(mode, 0.25) + (0.35 * smoothstep(2.0, 4.0, _pace) if mode == "Ground" else 0.0), delta)
	if _wears_skirt:
		_swing_skirt(turns, mode, delta)


## How far the lowest sole is above the ground (below: negative). A mix of two clips floats or sinks a
## little; a run may leave the ground, a walk may not.
func _off_ground(turns: Array[Quaternion], pelvis: Vector3) -> float:
	var lowest := INF
	for side in 2:
		var t := THIGH[side]
		var thigh := turns[PELVIS] * turns[t]
		var shin := thigh * turns[t + 1]
		var foot := shin * turns[t + 2]
		var ankle := pelvis + turns[PELVIS] * _rest_at[t] + thigh * _rest_at[t + 1] + shin * _rest_at[t + 2]
		lowest = minf(lowest, minf((ankle + foot * _heel[side]).y, (ankle + foot * _ball[side]).y))
	return lowest if lowest < 0.0 else lowest * (1.0 - smoothstep(2.0, 3.0, _pace))


## The hips have dropped by `_dip` (a landing): bend the knees so that the feet stay where they were.
func _keep_feet(turns: Array[Quaternion], pelvis: Vector3) -> void:
	for side in 2:
		var t := THIGH[side]
		var hips := turns[PELVIS]
		var hip := pelvis + hips * _rest_at[t]
		var thigh := hips * turns[t]
		var shin := thigh * turns[t + 1]
		var foot := shin * turns[t + 2]
		var ankle := hip + thigh * _rest_at[t + 1] + shin * _rest_at[t + 2] - Vector3(0.0, _dip * _hip_to_feet, 0.0)
		var a := _rest_at[t + 1].length()
		var b := _rest_at[t + 2].length()
		var reach := ankle - hip
		var d := clampf(reach.length(), 0.2, (a + b) * 0.998)
		var along := reach.normalized()
		var hinge := thigh * Vector3.BACK
		hinge = (hinge - along * hinge.dot(along)).normalized()
		var bend := acos(clampf((a * a + d * d - b * b) / (2.0 * a * d), -1.0, 1.0))
		var thigh_along := along.rotated(hinge, bend)
		var knee := hip + thigh_along * a
		var new_thigh := _frame(thigh_along, hinge)
		var new_shin := _frame((hip + along * d - knee).normalized(), hinge)
		turns[t] = hips.inverse() * new_thigh
		turns[t + 1] = new_thigh.inverse() * new_shin
		turns[t + 2] = new_shin.inverse() * foot


static func _frame(y: Vector3, z: Vector3) -> Quaternion:
	return Basis(y.cross(z), y, z).orthonormalized().get_rotation_quaternion()


## Turn neck and head (and the eyes, for what is left) towards `look_at_point`.
func _look(turns: Array[Quaternion], mode: String, delta: float) -> void:
	var goal := Vector2.ZERO
	var chest := turns[0] * turns[1] * turns[2] * turns[3]
	var neck := chest * turns[NECK]
	if look_at_point.is_finite() and mode in ["Ground", "Talking"] and is_inside_tree():
		var eyes := _skeleton.global_transform * _skeleton.get_bone_global_pose(_bone[HEAD]).origin + Vector3.UP * 0.08
		var way := (_skeleton.global_transform.basis.orthonormalized().inverse() * (look_at_point - eyes)).normalized()
		var yaw := atan2(-way.z, way.x)
		if absf(yaw) < 2.1:
			goal = Vector2(clampf(yaw, -1.15, 1.15), clampf(asin(clampf(way.y, -1.0, 1.0)), -0.5, 0.45))
			var ahead := neck * turns[HEAD] * Vector3.RIGHT
			goal -= Vector2(atan2(-ahead.z, ahead.x), asin(clampf(ahead.y, -1.0, 1.0)) * 0.7)
	_gaze = _gaze.lerp(goal, 1.0 - exp(-delta * 6.0))
	if _gaze.length_squared() > 0.00001:
		var half := Quaternion(Vector3.UP, _gaze.x * 0.42) * Quaternion(Vector3.BACK, _gaze.y * 0.4)
		var rest := Quaternion(Vector3.UP, _gaze.x * 0.5) * Quaternion(Vector3.BACK, _gaze.y * 0.5)
		turns[NECK] = chest.inverse() * half * neck
		var tilted := half * neck * turns[HEAD]
		turns[HEAD] = (half * neck).inverse() * rest * tilted
	# The eyes: small jumps now and then, as eyes do.
	_glance_in -= delta
	if _glance_in <= 0.0:
		_glance_in = _random.randf_range(0.5, 2.6)
		_glance = Vector2(_random.randfn(0.0, 0.10), _random.randfn(0.0, 0.05))
	var eye := Quaternion(Vector3.UP, clampf(_glance.x + _gaze.x * 0.1, -0.4, 0.4)) * Quaternion(Vector3.BACK, clampf(_glance.y, -0.25, 0.25))
	for side in SIDES:
		_skeleton.set_bone_pose_rotation(_skeleton.find_bone("eye_" + side), eye)


## Turn the helper bones (people_rig.py): half-way joints, and the twist of arms spread along them.
func _help_joints(turns: Array[Quaternion]) -> void:
	for side in 2:
		var s := SIDES[side]
		var arm := 7 + side * 8
		var moved := _rest[arm].inverse() * turns[arm]
		var twist := _twist(moved)
		var swing := moved * twist.inverse()
		_pose("upperarm_half_" + s, _rest[arm] * Quaternion.IDENTITY.slerp(swing, 0.5))
		_pose("upperarm_twist_0_" + s, _rest[arm] * swing)
		_pose("upperarm_twist_1_" + s, _rest[arm] * swing * Quaternion.IDENTITY.slerp(twist, 0.5))
		_pose("lowerarm_half_" + s, _rest[arm + 1].slerp(turns[arm + 1], 0.5))
		var wrist := _twist(turns[arm + 2] * _rest[arm + 2].inverse())
		_pose("lowerarm_twist_1_" + s, Quaternion.IDENTITY.slerp(wrist, 0.5))
		_pose("lowerarm_twist_2_" + s, wrist)
		var leg := THIGH[side]
		_pose("thigh_half_" + s, _rest[leg].slerp(turns[leg], 0.5))
		_pose("calf_half_" + s, _rest[leg + 1].slerp(turns[leg + 1], 0.5))


func _pose(bone: String, turn: Quaternion) -> void:
	_skeleton.set_bone_pose_rotation(_skeleton.find_bone(bone), turn)


## The part of a rotation that is about the bone's own length (y).
static func _twist(q: Quaternion) -> Quaternion:
	var length := sqrt(q.y * q.y + q.w * q.w)
	if length < 0.0001:
		return Quaternion.IDENTITY
	var s := signf(q.w) if q.w != 0.0 else 1.0
	return Quaternion(0.0, q.y / length * s, 0.0, q.w / length * s)


func _close_hands(grip: float, delta: float) -> void:
	var next := grip if _grip < 0.0 else lerpf(_grip, grip, 1.0 - exp(-delta * 10.0))
	if absf(next - _grip) < 0.002:
		return
	_grip = next
	for s in SIDES:
		for f in FINGERS.size():
			for joint in 3:
				var bone := _skeleton.find_bone("%s_0%d_%s" % [FINGERS[f], joint + 1, s])
				var rest := _skeleton.get_bone_rest(bone).basis.get_rotation_quaternion()
				var most: float = [1.25, 1.5, 1.0][joint] if f < 4 else [0.25, 0.5, 0.7][joint]
				# The little finger closes first.
				var bend := next * most * (0.85 + 0.09 * f if f < 4 else 1.0)
				_skeleton.set_bone_pose_rotation(bone, rest * Quaternion(Vector3.BACK, bend))


## A skirt hangs from eight chains round the hips: each is pushed out by the legs, pulled down by
## its weight, and swings.
func _swing_skirt(turns: Array[Quaternion], mode: String, delta: float) -> void:
	var hips := turns[PELVIS]
	var knees: Array[Vector3] = []
	var feet: Array[Vector3] = []
	for side in 2:
		var t := THIGH[side]
		var knee := turns[t] * _rest_at[t + 1]
		knees.append(_rest_at[t] + knee)
		feet.append(_rest_at[t] + knee + turns[t] * turns[t + 1] * _rest_at[t + 2])
	var centre := (_rest_at[THIGH[0]] + _rest_at[THIGH[1]]) * 0.5
	var length := _rest_at[THIGH[0] + 1].length()
	# Straight down, seen from the hips; in the water or in bed a skirt follows the legs instead.
	var down := hips.inverse() * Vector3.DOWN if mode in ["Ground", "Talking", "Airborne", "Climbing", "Mantling"] else ((knees[0] + knees[1]) * 0.5 - centre).normalized()
	for k in SKIRT:
		var angle := TAU * k / SKIRT
		var out := Vector3(cos(angle), 0.0, sin(angle))
		var ring := Vector3(0.11 * cos(angle), 0.0, 0.15 * sin(angle))
		# The garment is made on spread legs: on its own the cloth falls closer to the body.
		var weight := down.dot(out) * 0.9 - 0.09
		var push := weight
		var hem := -INF # how far out the calves reach on this side
		for side in 2:
			var leg := knees[side] - centre
			var beside := absf(leg.dot(Vector3(-out.z, 0.0, out.x)))
			# A knee lifted high takes the cloth on both sides of it along, or it would come through between.
			var high := smoothstep(0.6, 0.9, Vector2(leg.x, leg.z).length() / length)
			var near := 1.0 - smoothstep(0.10 + 0.16 * high, 0.30 + 0.22 * high, beside)
			var clear := 0.08 + 0.06 * high
			push = maxf(push, lerpf(push, asin(clampf((leg.dot(out) + clear - ring.dot(out)) / length, -0.6, 0.98)), near))
			var foot := feet[side] - centre
			var wide := 1.0 - smoothstep(0.20, 0.46, absf(foot.dot(Vector3(-out.z, 0.0, out.x))))
			hem = maxf(hem, lerpf(-0.4, foot.dot(out) + 0.12 - ring.dot(out), wide))
		var push_low := asin(clampf((hem - length * sin(push)) / length, -0.95, 0.95))
		_swing[k] = _spring(_swing[k], push, 260.0, 20.0, delta)
		_swing_low[k] = _spring(_swing_low[k], maxf(push_low, weight - 0.3), 150.0, 13.0, delta)
		# Cloth may trail behind its own weight, but not inside a leg.
		_swing[k].x = maxf(_swing[k].x, push - 0.03)
		_swing_low[k].x = maxf(_swing_low[k].x, push_low - 0.06)
		# Turning about the tangent swings the chain outwards.
		var axis := Vector3(-out.z, 0.0, out.x)
		_pose("skirt_%d_a" % k, Quaternion(axis, _swing[k].x))
		_pose("skirt_%d_b" % k, Quaternion(axis, clampf(_swing_low[k].x - _swing[k].x, -1.2, 1.1)))


static func _spring(state: Vector2, goal: float, stiffness: float, damping: float, delta: float) -> Vector2:
	if delta <= 0.0:
		return Vector2(goal, 0.0)
	var steps := ceili(delta / 0.017)
	var dt := delta / steps
	for i in steps:
		var speed := state.y + ((goal - state.x) * stiffness - state.y * damping) * dt
		state = Vector2(state.x + speed * dt, speed)
	return state


# --- the face --------------------------------------------------------------------------------------------


func _animate_face(mode: String, progress: float, delta: float) -> void:
	if _face == null or _shapes.is_empty():
		return
	var asleep := mode == "Lying" or (mode == "GettingUp" and progress < 0.12)
	_blink_in -= delta
	if _blink_in <= 0.0:
		_blink_in = _random.randf_range(1.8, 6.0)
		_blink = 0.0
	_blink += delta / 0.17
	var lids := 1.0 if asleep else sin(PI * clampf(_blink, 0.0, 1.0))
	_shape("blink", lids)
	# Speech: a mouth that opens and closes four or five times a second, with pauses between phrases.
	var talking := mode == "Talking" and speaking
	_syllable_in -= delta
	if _syllable_in <= 0.0:
		_syllable_in = _random.randf_range(0.09, 0.19)
		_mouth_goal = _random.randf_range(0.08, 0.55) if talking and _mouth_goal < 0.07 else 0.0
		if talking and _random.randf() < 0.07:
			_syllable_in = _random.randf_range(0.35, 0.8)
	_mouth = lerpf(_mouth, _mouth_goal, 1.0 - exp(-delta * 22.0))
	_shape("jaw", _mouth * 0.7)
	_shape("smile", 0.25 if mode == "Talking" else 0.08)
	_shape("brows", clampf(_mouth * 0.5, 0.0, 0.3) if talking else 0.0)


func _shape(name: String, value: float) -> void:
	if _shapes.has(name):
		_face.set_blend_shape_value(_shapes[name], value)
