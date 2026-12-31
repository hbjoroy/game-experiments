class_name ChaseCamera
extends Camera3D
## Over the shoulder of whoever walks: turned by mouse or stick, pulled in when a wall comes between,
## closer and wider indoors.

## reach (metres back), lens (degrees), height looked at on a full-size person, how far to the side the person stands
const FRAMING := {
	"Open": {"reach": 3.6, "lens": 58.0, "height": 1.52, "side": 0.38, "ease": 14.0},
	# In a room at the eyes, not the shoulders: lower down the furniture gets in the way.
	"Room": {"reach": 1.9, "lens": 68.0, "height": 1.66, "side": 0.18, "ease": 5.0},
	"Bed": {"reach": 2.1, "lens": 66.0, "height": 0.35, "side": 0.0, "ease": 5.0},
}
const BODY := 0.16 ## the camera's own radius
const CLOSEST := 0.25
const TOO_CLOSE := 0.7 ## nearer than this the person is a dark blur in front of the lens: not drawn
const LOOK := Vector2(-0.45, 1.25) ## how far up and down, radians

var yaw := 0.0
var pitch := 0.2
var zoom := 1.0

var _focus := Vector3.ZERO
var _back := 3.6
var _side := 0.38
var _started := false
var _ball := SphereShape3D.new()


func _init() -> void:
	near = 0.07
	far = 9000.0
	fov = 58.0
	_ball.radius = BODY


func look(turn: Vector2) -> void:
	yaw = wrapf(yaw - turn.x, -PI, PI)
	pitch = clampf(pitch + turn.y, LOOK.x, LOOK.y)


func aim(to_yaw: float, to_pitch: float) -> void:
	yaw = to_yaw
	pitch = clampf(to_pitch, LOOK.x, LOOK.y)
	_started = false


func step_back(share: float) -> void:
	zoom = clampf(zoom * share, 0.45, 2.6)


func shows_person() -> bool:
	return _back > TOO_CLOSE


func follow(feet: Vector3, shot: String, body_scale: float, delta: float) -> void:
	var framing: Dictionary = FRAMING[shot]
	var head := feet + Vector3.UP * float(framing["height"]) * body_scale
	var reach: float = framing["reach"] * (zoom if shot == "Open" else minf(zoom, 1.0))
	if not _started:
		_started = true
		_focus = head
		_back = reach
		_side = framing["side"]
		fov = framing["lens"]
	# Across the ground the camera keeps up at once; steps and landings it takes softly.
	var ease_: float = framing["ease"]
	_focus.x = lerpf(_focus.x, head.x, 1.0 - exp(-delta * ease_ * 2.0))
	_focus.z = lerpf(_focus.z, head.z, 1.0 - exp(-delta * ease_ * 2.0))
	_focus.y = lerpf(_focus.y, head.y, 1.0 - exp(-delta * ease_ * 0.8))
	fov = lerpf(fov, framing["lens"], 1.0 - exp(-delta * 4.0))
	basis = Basis.from_euler(Vector3(-pitch, yaw - PI / 2.0, 0.0))

	# First sideways over the shoulder, then back: each as far as there is room.
	_side = lerpf(_side, float(framing["side"]), 1.0 - exp(-delta * 3.0))
	var side := basis.x * _side
	side *= _room(_focus, side)
	var from := _focus + side
	var free := reach * _room(from, basis.z * reach)
	free = maxf(free, CLOSEST)
	_back = free if free < _back else lerpf(_back, free, 1.0 - exp(-delta * 3.0))
	position = from + basis.z * _back


## The share of a movement the camera can make before it touches something.
func _room(from: Vector3, by: Vector3) -> float:
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = _ball
	query.transform = Transform3D(Basis.IDENTITY, from)
	query.motion = by
	return get_world_3d().direct_space_state.cast_motion(query)[0]
