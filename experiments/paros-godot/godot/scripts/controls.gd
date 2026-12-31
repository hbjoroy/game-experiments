class_name Controls
extends RefCounted
## Keyboard, mouse and gamepad as named actions, and which of them the player is holding right now.

## action: [keys], [mouse buttons], [pad buttons], [pad axes with sign]
const ACTIONS := {
	"left": [[KEY_A, KEY_LEFT], [], [], [[JOY_AXIS_LEFT_X, -1.0]]],
	"right": [[KEY_D, KEY_RIGHT], [], [], [[JOY_AXIS_LEFT_X, 1.0]]],
	"forward": [[KEY_W, KEY_UP], [], [], [[JOY_AXIS_LEFT_Y, -1.0]]],
	"back": [[KEY_S, KEY_DOWN], [], [], [[JOY_AXIS_LEFT_Y, 1.0]]],
	"look_left": [[], [], [], [[JOY_AXIS_RIGHT_X, -1.0]]],
	"look_right": [[], [], [], [[JOY_AXIS_RIGHT_X, 1.0]]],
	"look_up": [[], [], [], [[JOY_AXIS_RIGHT_Y, -1.0]]],
	"look_down": [[], [], [], [[JOY_AXIS_RIGHT_Y, 1.0]]],
	"sprint": [[KEY_SHIFT], [], [], [[JOY_AXIS_TRIGGER_RIGHT, 1.0]]],
	"stroll": [[KEY_C, KEY_CTRL], [], [JOY_BUTTON_LEFT_STICK], []],
	"jump": [[KEY_SPACE], [], [JOY_BUTTON_A], []],
	"use": [[KEY_E, KEY_ENTER], [], [JOY_BUTTON_X], []],
	"let_go": [[KEY_X], [], [JOY_BUTTON_B], []],
	"notebook": [[KEY_J, KEY_TAB], [], [JOY_BUTTON_Y], []],
	"menu": [[KEY_ESCAPE], [], [JOY_BUTTON_START], []],
	"nearer": [[KEY_PAGEUP], [MOUSE_BUTTON_WHEEL_UP], [JOY_BUTTON_DPAD_UP], []],
	"farther": [[KEY_PAGEDOWN], [MOUSE_BUTTON_WHEEL_DOWN], [JOY_BUTTON_DPAD_DOWN], []],
}
## What to call the button of an action on the prompt: keyboard, then gamepad.
const NAMES := {"use": ["E", "X"], "let_go": ["X", "B"], "notebook": ["J", "Y"], "menu": ["Esc", "Menu"], "jump": ["Space", "A"]}

static var pad := false ## the last thing touched was a gamepad


static func register() -> void:
	for action: String in ACTIONS:
		if InputMap.has_action(action):
			continue
		InputMap.add_action(action, 0.2)
		for key: Key in ACTIONS[action][0]:
			var e := InputEventKey.new()
			e.physical_keycode = key
			InputMap.action_add_event(action, e)
		for button: MouseButton in ACTIONS[action][1]:
			var e := InputEventMouseButton.new()
			e.button_index = button
			InputMap.action_add_event(action, e)
		for button: JoyButton in ACTIONS[action][2]:
			var e := InputEventJoypadButton.new()
			e.button_index = button
			InputMap.action_add_event(action, e)
		for axis: Array in ACTIONS[action][3]:
			var e := InputEventJoypadMotion.new()
			e.axis = axis[0]
			e.axis_value = axis[1]
			InputMap.action_add_event(action, e)


static func notice(event: InputEvent) -> void:
	if event is InputEventJoypadButton or (event is InputEventJoypadMotion and absf((event as InputEventJoypadMotion).axis_value) > 0.4):
		pad = true
	elif event is InputEventKey or event is InputEventMouse:
		pad = false


static func label(action: String) -> String:
	return NAMES[action][1 if pad else 0]


static func push() -> Vector2:
	return Input.get_vector("left", "right", "back", "forward")


## Radians a second, from the right stick; squared, so small movements are fine ones.
static func turn() -> Vector2:
	var v := Input.get_vector("look_left", "look_right", "look_up", "look_down")
	return v * v.length() * Vector2(3.0, 2.0)
