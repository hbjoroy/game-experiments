extends SceneTree
## Plays the whole first day by the rules, without a picture: up, water from the machine, dinner, the terrace.
## Fails (exit code 1) if the day cannot be finished.
##
##   godot --headless --path godot -s dev/day.gd

const STEPS := [
	["up", null],
	["talk", "katerina"],
	["home", "TakeBottles"],
	["kiosk", "FillBottles"],
	["home", "StoreWater"],
	["talk", "rena"],
	["dinner", "vangelis"],
	["talk", "rena"],
	["home", "EndDay"],
]

var game := ParosGame.new()
var people: Array = []
var home := Vector2.ZERO
var kiosk := Vector2.ZERO
var heard: Array[String] = []


func _initialize() -> void:
	_run.call_deferred()


func _run() -> void:
	var read := func(name: String) -> String: return FileAccess.get_file_as_string("res://data/%s.json" % name)
	root.add_child(game)
	var wrong := game.open_town(read.call("town"), read.call("neighbourhood"), read.call("home"), 7)
	if wrong != "":
		_end("the town did not open: " + wrong)
		return
	game.effect.connect(func(json: String) -> void: heard.append(JSON.parse_string(json)["kind"]))
	var town: Dictionary = JSON.parse_string(read.call("town"))
	var around: Dictionary = JSON.parse_string(read.call("neighbourhood"))
	var door: Dictionary = JSON.parse_string(read.call("home"))["door"]
	people = town["people"] + around["people"]
	home = Vector2(door["pos"][0], door["pos"][1])
	kiosk = Vector2(around["kiosk"]["pos"][0], around["kiosk"]["pos"][1])
	game.begin()
	_wait(0.5)
	for step: Array in STEPS:
		var trouble := _take(step[0], step[1])
		var view := _view()
		print("%-7s %-12s %s | %s" % [step[0], step[1] if step[1] else "", view["day"]["objective"], ", ".join(heard)])
		heard.clear()
		if trouble != "":
			_end("%s: %s" % [step, trouble])
			return
	_end("" if _view()["day"]["summary"] != null else "the day did not end")


func _take(what: String, which: Variant) -> String:
	match what:
		"up":
			game.interact()
			_wait(3.0)
			return "" if game.player_motion() == "Idle" else "still " + game.player_motion()
		"talk":
			_go_to(_place_of(which), 1.6)
			return _talk()
		"dinner":
			_go_to(_place_of(which), 1.6)
			return _choose("Order")
		"home":
			_go_to(home, 0.6)
			return _choose(which)
		"kiosk":
			_go_to(kiosk, 1.4)
			return _choose(which)
	return "unknown step"


func _talk() -> String:
	for k in 12:
		game.interact()
		_wait(0.3)
		if _view()["phase"]["activity"]["kind"] != "Talking":
			return "" if k > 0 else "nobody answered"
	return "the talk never ended"


## Take the first choice of the wanted kind, talking until it is offered.
func _choose(kind: String) -> String:
	for k in 12:
		var offered: Array = _view()["day"]["options"]
		for i in offered.size():
			if offered[i]["choice"]["kind"] == kind:
				game.choose(i)
				_wait(0.3)
				return ""
		if not offered.is_empty():
			return "not among " + str(offered)
		game.interact()
		_wait(0.3)
	return "nothing was offered"


func _place_of(id: String) -> Vector2:
	for p: Dictionary in people:
		if p["id"] == id:
			return Vector2(p["pos"][0], p["pos"][1])
	return Vector2.ZERO


## Beside a place: the side you can stand on.
func _go_to(at: Vector2, off: float) -> void:
	for k in 8:
		var to := at + Vector2.from_angle(k * TAU / 8.0) * off
		game.teleport(to.x, to.y, 6.0)
		_wait(0.6)
		if _view()["prompt"]["kind"] != "Nothing":
			return


func _wait(seconds: float) -> void:
	for k in int(seconds * 60.0):
		game.advance(1.0 / 60.0)


func _view() -> Dictionary:
	return JSON.parse_string(game.view())


func _end(trouble: String) -> void:
	print("the day can be played to its end" if trouble == "" else "FAILED " + trouble)
	quit(0 if trouble == "" else 1)
