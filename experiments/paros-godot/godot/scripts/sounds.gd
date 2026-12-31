class_name Sounds
extends Node3D
## What a summer morning by the harbour sounds like, and the player's own feet. All of it is made by
## assets/scripts/make_sounds.py.

const FOLDER := "res://sounds/"
## loop: [volume dB, metres it is loud for, metres it carries, places (x east, y north, z up)]
const PLACES := {
	"sea": [-9.0, 9.0, 85.0, [[340, 254, 1], [372, 262, 1], [404, 262, 1], [308, 240, 1], [436, 262, 1]]],
	"rigging": [-19.0, 8.0, 70.0, [[352, 262, 3], [398, 276, 3]]],
	"cicadas": [-15.0, 10.0, 90.0, [[362, 140, 6], [430, 176, 6], [330, 206, 5], [402, 214, 5]]],
	"sparrows": [-20.0, 7.0, 55.0, [[392, 172, 8], [366, 176, 8], [416, 152, 8], [344, 188, 6]]],
}
const STRIDE := {"Walk": 0.74, "Run": 1.18, "Sprint": 1.65}

var _air := AudioStreamPlayer.new()
var _feet: Array[AudioStreamPlayer3D] = []
var _steps: Array = []
var _emitters: Array[AudioStreamPlayer3D] = []
var _loudness: Array[float] = []
var _once := AudioStreamPlayer.new()
var _walked := 0.0
var _last := Vector3.INF
var _foot := 0
var _shut := 0.0


func _ready() -> void:
	_air.stream = _loop("air")
	_air.volume_db = -26.0
	add_child(_air)
	_air.play()
	add_child(_once)
	for name_: String in PLACES:
		var p: Array = PLACES[name_]
		var stream := _loop(name_)
		for at: Array in p[3]:
			var s := AudioStreamPlayer3D.new()
			s.stream = stream
			s.volume_db = p[0]
			s.unit_size = p[1]
			s.max_distance = p[2]
			s.position = Vector3(at[0], at[2], -at[1])
			add_child(s)
			s.play(randf() * stream.get_length())
			_emitters.append(s)
			_loudness.append(p[0])
	for k in 6:
		_steps.append(load(FOLDER + "step_%d.wav" % k))
	for k in 2:
		var s := AudioStreamPlayer3D.new()
		s.unit_size = 3.0
		add_child(s)
		_feet.append(s)


func hear(at: Vector3, motion: String, speed: float, inside: bool, delta: float) -> void:
	# Behind walls the outdoors is quieter and duller.
	_shut = move_toward(_shut, 1.0 if inside else 0.0, delta * 1.5)
	for i in _emitters.size():
		_emitters[i].volume_db = _loudness[i] - 13.0 * _shut
		_emitters[i].attenuation_filter_cutoff_hz = lerpf(9000.0, 900.0, _shut)
	_air.volume_db = -26.0 - 12.0 * _shut
	if _last.is_finite() and STRIDE.has(motion):
		_walked += minf(Vector2(at.x - _last.x, at.z - _last.z).length(), 1.0)
		if _walked > STRIDE[motion]:
			_walked = 0.0
			_step(at, -15.0 + minf(speed, 6.0) * 1.3)
	_last = at


func effect(e: Dictionary) -> void:
	match e["kind"]:
		"Landed":
			_play("landing", -14.0 + minf(float(e["speed"]), 9.0))
		"Splashed":
			_play("splash", -5.0)
		"TookBottles", "GotWater":
			_play("bottles", -12.0)
		"Learned":
			_play("paper", -14.0)


func _step(at: Vector3, loud: float) -> void:
	_foot = 1 - _foot
	var s := _feet[_foot]
	s.stream = _steps.pick_random()
	s.pitch_scale = randf_range(0.92, 1.08)
	s.volume_db = loud + randf_range(-2.0, 1.0)
	s.position = at
	s.play()


func _play(name_: String, loud: float) -> void:
	_once.stream = load(FOLDER + name_ + ".wav")
	_once.volume_db = loud
	_once.play()


func _loop(name_: String) -> AudioStream:
	var s: AudioStreamOggVorbis = load(FOLDER + name_ + ".ogg")
	s.loop = true
	return s
