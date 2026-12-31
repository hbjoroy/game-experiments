class_name Hud
extends CanvasLayer
## Everything written on the screen: title, prompt, talk, choices, notebook, the evening's score and
## the menu. The words of the day come from the rules; only the wrapping is made here.

signal chosen(index: int)
signal started
signal option_changed
signal player_changed

const INK := Color(0.055, 0.085, 0.12, 0.80)
const CREAM := Color(0.97, 0.95, 0.90)
const SOFT := Color(0.97, 0.95, 0.90, 0.66)
const SUN := Color(0.98, 0.78, 0.36)
const REGARD := {"Stranger": "a stranger", "Acquainted": "an acquaintance", "Friend": "a friend"}
const DISH_TOAST := {
	"Swordfish": ["Swordfish", "A thick steak, a wedge of lemon. Fine. A little dry."],
	"RedMullet": ["Barbounia", "Six small red mullet, crisp from the pan, eaten with your fingers."],
	"Salad": ["A Greek salad", "Tomatoes that taste of tomato, and a carafe of cold house wine."],
}

var people: Array = []
var places: Array = []

var _fading: Tween
var _root := Control.new()
var _fade := ColorRect.new()
var _title := Control.new()
var _start := Label.new()
var _who := Label.new()
var _loading := Label.new()
var _errand := PanelContainer.new()
var _purse := Label.new()
var _objective := Label.new()
var _prompt := PanelContainer.new()
var _prompt_key := Label.new()
var _prompt_text := Label.new()
var _talk := PanelContainer.new()
var _talk_who := Label.new()
var _talk_role := Label.new()
var _talk_line := Label.new()
var _talk_next := Label.new()
var _choices := PanelContainer.new()
var _choice_list := VBoxContainer.new()
var _toasts := VBoxContainer.new()
var _page := PanelContainer.new()
var _page_text := RichTextLabel.new()
var _card := PanelContainer.new()
var _card_box := VBoxContainer.new()
var _menu := PanelContainer.new()
var _menu_box := VBoxContainer.new()
var _attribution := Label.new()

var _regular: Font
var _strong: Font
var _display: Font
var _choice_key := ""
var _unannounced: Array = []
var _summary_seen := false
var _day := {}
var _explore := {}


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_regular = _font(["commissioner-latin-400", "commissioner-greek-400", "commissioner-latin-ext-400"])
	_strong = _font(["commissioner-latin-600", "commissioner-greek-600", "commissioner-latin-ext-600"])
	_display = _font(["gfs-didot-latin-400", "gfs-didot-greek-400"])
	_root.theme = _look()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(_root)
	_fade.color = Color.BLACK
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_put(_fade, Control.PRESET_FULL_RECT)
	_build_title()
	_build_errand()
	_build_prompt()
	_build_talk()
	_build_choices()
	_build_toasts()
	_build_page()
	_build_card()
	_build_menu()
	_loading.text = "Walking down to Parikia…"
	_loading.add_theme_font_size_override("font_size", 28)
	_put(_loading, Control.PRESET_CENTER)


# --- what the game tells it --------------------------------------------------------------------------------


func show_title(open: bool) -> void:
	_loading.visible = false
	_title.visible = open


func title_open() -> bool:
	return _title.visible


## 0 clear, 1 black.
func fade_to(amount: float, seconds: float) -> Tween:
	if _fading != null:
		_fading.kill() # else the older one goes on beside this one
	_fading = create_tween()
	_fading.tween_property(_fade, "color:a", amount, seconds)
	return _fading


## True while something is open that the mouse is needed for.
func wants_mouse() -> bool:
	return _title.visible or _choices.visible or _card.visible or _menu.visible or _page.visible


func paused() -> bool:
	return _menu.visible


func toggle_menu() -> void:
	_menu.visible = not _menu.visible
	_page.visible = false
	if _menu.visible:
		_fill_menu()


func toggle_page() -> void:
	_page.visible = not _page.visible and not _explore.is_empty()
	if _page.visible:
		_page_text.text = _notebook()


## Close whatever lies on top; false when nothing did.
func dismiss() -> bool:
	for panel: Control in [_menu, _card, _page]:
		if panel.visible:
			panel.visible = false
			return true
	return false


func render(view: Dictionary) -> void:
	var phase: Dictionary = view["phase"]
	var out: bool = phase["kind"] == "Exploring"
	_errand.visible = out and not _title.visible
	if not out:
		return
	_explore = phase
	_day = view["day"]
	_purse.text = euros(int(_day["purse"]))
	_objective.text = _day["objective"]
	_render_prompt(view["prompt"])
	_render_talk(phase["activity"], view["speech"])
	_render_choices()
	for note: Dictionary in _day["notebook"]:
		if note["fact"] in _unannounced:
			_unannounced.erase(note["fact"])
			toast("In your notebook: %s" % note["title"], note["text"])
	if _day["summary"] != null and not _summary_seen:
		_summary_seen = true
		_show_summary(_day["summary"])


func effect(e: Dictionary) -> void:
	match e["kind"]:
		"Started":
			_title.visible = false
		"Discovered":
			var place: Dictionary = places[e["place"]]
			toast("%s · %s" % [place["name"], place["nameEl"]], place["blurb"])
		"ConversationEnded":
			toast(people[e["person"]]["name"], "now thinks of you as %s." % REGARD[e["familiarity"]])
		"Learned":
			_unannounced.append(e["fact"])
		"Paid":
			toast("Paid %s" % euros(int(e["amount"])), "")
		"CannotAfford":
			toast("Not enough money", "You count your coins twice. No.")
		"TookBottles":
			toast("Empty bottles", "A crate of six, rattling as you walk.")
		"GotWater":
			if e["source"] == "Filtered":
				toast("Six full bottles", "Cold, and it tastes of nothing at all. Fifty cents.")
			else:
				toast("A six-pack of water", "Nine kilos of plastic, cutting into your fingers.")
		"EveningFell":
			toast("Evening", "Water in the kitchen. The afternoon goes by in the shade; now the light turns gold.")
		"Ate":
			var words: Array = DISH_TOAST[e["dish"]]
			toast(words[0], words[1])
		"TurnedBack":
			toast("Not today", "The rest of the town is for another day. Everything you need is around the house.")


func toast(heading: String, body: String) -> void:
	var box := PanelContainer.new()
	var column := VBoxContainer.new()
	box.add_child(column)
	column.add_child(_label(heading, 21, CREAM, _strong))
	if body != "":
		var text := _label(body, 18, SOFT)
		text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		text.custom_minimum_size.x = 380
		column.add_child(text)
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.modulate.a = 0.0
	_toasts.add_child(box)
	var t := box.create_tween()
	t.tween_property(box, "modulate:a", 1.0, 0.25)
	t.tween_interval(6.0)
	t.tween_property(box, "modulate:a", 0.0, 0.8)
	t.tween_callback(box.queue_free)


static func euros(cents: int) -> String:
	return "%d,%02d €" % [cents / 100, cents % 100]


# --- drawing it -------------------------------------------------------------------------------------------


func _render_prompt(prompt: Dictionary) -> void:
	var words := ""
	match prompt["kind"]:
		"GetUp":
			words = "Get up"
		"Talk":
			words = "Talk to %s" % people[prompt["person"]]["name"]
		"Use":
			words = String(prompt["name"]).capitalize() if String(prompt["name"]).length() < 4 else _sentence(prompt["name"])
	_prompt.visible = words != "" and not wants_mouse()
	_prompt_text.text = words
	_prompt_key.text = Controls.label("use")


func _render_talk(activity: Dictionary, speech: Variant) -> void:
	_talk.visible = activity["kind"] == "Talking" and speech != null
	if _talk.visible:
		var person: Dictionary = people[activity["person"]]
		_talk_who.text = person["name"]
		_talk_role.text = person["role"]
		_talk_line.text = speech
		_talk_next.text = "%s  continue    ·    walk away to leave" % Controls.label("use")


func _render_choices() -> void:
	var options: Array = _day["options"]
	var key := str(_day["heading"], options)
	if key == _choice_key:
		return
	_choice_key = key
	_choices.visible = not options.is_empty()
	for child in _choice_list.get_children():
		child.queue_free()
	if options.is_empty():
		return
	_choice_list.add_child(_label(_day["heading"], 24, CREAM, _strong))
	for i in options.size():
		var o: Dictionary = options[i]
		var b := Button.new()
		b.text = "%d    %s" % [i + 1, o["label"]] + ("      %s" % euros(int(o["cost"])) if int(o["cost"]) > 0 else "")
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.pressed.connect(func() -> void: chosen.emit(i))
		_choice_list.add_child(b)
		if i == 0 and Controls.pad:
			b.grab_focus.call_deferred()
	_choice_list.add_child(_label("Walk away to leave", 17, SOFT))


func _show_summary(s: Dictionary) -> void:
	for child in _card_box.get_children():
		child.queue_free()
	_card_box.add_child(_label("Evening on the terrace", 44, CREAM, _display))
	_card_box.add_child(Stars.new(int(s["stars"])))
	for line: Dictionary in s["lines"]:
		_card_box.add_child(_label(("+  " if line["star"] else "·  ") + String(line["text"]), 21, CREAM if line["star"] else SOFT))
	_card_box.add_child(_label("The day cost %s." % euros(int(s["spent"])), 21, SOFT))
	var end := _label("Tomorrow you will know a little more. The town is still yours to wander tonight.", 19, SOFT)
	end.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_card_box.add_child(end)
	var b := Button.new()
	b.text = "Good night"
	b.pressed.connect(func() -> void: _card.visible = false)
	_card_box.add_child(b)
	_card.visible = true
	b.grab_focus.call_deferred()


func _notebook() -> String:
	var t := "[font_size=42]Notebook[/font_size]\n\n"
	var notes: Array = _day["notebook"]
	if notes.is_empty():
		t += "Nothing yet. People tell you things, if you talk to them.\n"
	for n: Dictionary in notes:
		t += "[b]%s[/b]\n%s\n\n" % [n["title"], n["text"]]
	if _day["summary"] != null:
		t += "\n[font_size=30]Last evening[/font_size]\n%d of 5. The day cost %s.\n" % [int(_day["summary"]["stars"]), euros(int(_day["summary"]["spent"]))]
	t += "\n[font_size=30]People[/font_size]\n"
	for i in people.size():
		var regard: String = _explore["familiarity"][i]
		if regard != "Stranger" or people[i].get("near", false):
			t += "[b]%s[/b], %s. %s.\n" % [people[i]["name"], people[i]["role"], _sentence(REGARD[regard])]
	var seen: Array = _explore["journal"]
	if not seen.is_empty():
		t += "\n[font_size=30]Places[/font_size]\n"
		for i: float in seen:
			t += "[b]%s[/b] · %s\n" % [places[int(i)]["name"], places[int(i)]["nameEl"]]
	return t


func _fill_menu() -> void:
	for child in _menu_box.get_children():
		child.queue_free()
	_menu_box.add_child(_label("Parikia", 44, CREAM, _display))
	var back := Button.new()
	back.text = "Back to the street"
	back.pressed.connect(toggle_menu)
	_menu_box.add_child(back)
	var now := Options.quality if Options.quality != "" else Options.guess()
	_menu_box.add_child(_picker("Picture", Options.QUALITIES, Options.QUALITIES.find(now), func(i: int) -> void: Options.quality = Options.QUALITIES[i]))
	_menu_box.add_child(_picker("Window", ["Window", "Full screen"], int(Options.fullscreen), func(i: int) -> void: Options.fullscreen = i == 1))
	_menu_box.add_child(_picker("Look up", ["Normal", "Inverted"], int(Options.invert), func(i: int) -> void: Options.invert = i == 1))
	_menu_box.add_child(_slider("Look speed", Options.sensitivity, 0.3, 2.5, func(v: float) -> void: Options.sensitivity = v))
	_menu_box.add_child(_slider("Sound", Options.volume, 0.0, 1.0, func(v: float) -> void: Options.volume = v))
	var quit := Button.new()
	quit.text = "Quit"
	quit.pressed.connect(func() -> void: get_tree().quit())
	_menu_box.add_child(quit)
	back.grab_focus.call_deferred()


func _picker(name_: String, values: Array, at: int, change: Callable) -> Control:
	var row := HBoxContainer.new()
	var l := _label(name_, 21, SOFT)
	l.custom_minimum_size.x = 170
	row.add_child(l)
	var o := OptionButton.new()
	for v: String in values:
		o.add_item(v)
	o.select(at)
	o.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	o.item_selected.connect(func(i: int) -> void:
		change.call(i)
		option_changed.emit())
	row.add_child(o)
	return row


func _slider(name_: String, at: float, low: float, high: float, change: Callable) -> Control:
	var row := HBoxContainer.new()
	var l := _label(name_, 21, SOFT)
	l.custom_minimum_size.x = 170
	row.add_child(l)
	var s := HSlider.new()
	s.min_value = low
	s.max_value = high
	s.step = 0.05
	s.value = at
	s.custom_minimum_size = Vector2(260, 34)
	s.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s.value_changed.connect(func(v: float) -> void:
		change.call(v)
		option_changed.emit())
	row.add_child(s)
	return row


# --- building it ------------------------------------------------------------------------------------------


func _build_title() -> void:
	_title.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_put(_title, Control.PRESET_FULL_RECT)
	var shade := TextureRect.new()
	var ramp := GradientTexture2D.new()
	ramp.gradient = Gradient.new()
	ramp.gradient.set_color(0, Color(0.02, 0.05, 0.09, 0.62))
	ramp.gradient.set_color(1, Color(0.02, 0.05, 0.09, 0.0))
	ramp.fill_to = Vector2(0.62, 0.0)
	shade.texture = ramp
	shade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	shade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_title.add_child(shade)
	var column := VBoxContainer.new()
	column.set_anchors_and_offsets_preset(Control.PRESET_CENTER_LEFT)
	column.position = Vector2(120, -250)
	column.add_theme_constant_override("separation", 10)
	_title.add_child(column)
	column.add_child(_label("Παροικιά", 34, SUN, _display))
	column.add_child(_label("Parikia", 128, CREAM, _display))
	column.add_child(_label("Paros · a summer morning", 26, SOFT))
	column.add_child(_gap(34))
	var begin := Button.new()
	begin.text = "Wake up"
	begin.custom_minimum_size = Vector2(320, 60)
	begin.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	begin.pressed.connect(func() -> void: started.emit())
	column.add_child(begin)
	begin.grab_focus.call_deferred()
	var who := HBoxContainer.new()
	who.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	column.add_child(who)
	for step: int in [-1, 1]:
		var b := Button.new()
		b.text = "‹" if step < 0 else "›"
		b.custom_minimum_size = Vector2(52, 48)
		b.pressed.connect(_other_player.bind(step))
		if step > 0:
			_who.custom_minimum_size.x = 208
			_who.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			_who.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
			_who.size_flags_vertical = Control.SIZE_EXPAND_FILL
			who.add_child(_who)
		who.add_child(b)
	_other_player(0)
	column.add_child(_gap(30))
	var help := RichTextLabel.new()
	help.bbcode_enabled = true
	help.fit_content = true
	help.scroll_active = false
	help.custom_minimum_size.x = 640
	help.mouse_filter = Control.MOUSE_FILTER_IGNORE
	help.add_theme_color_override("default_color", SOFT)
	help.add_theme_font_size_override("normal_font_size", 19)
	help.add_theme_font_size_override("bold_font_size", 19)
	help.text = "[b]WASD[/b] move   [b]Mouse[/b] look   [b]E[/b] talk, use   [b]C[/b] stroll or jog\n[b]Shift[/b] run free: climb walls, leap roofs   [b]Space[/b] jump   [b]X[/b] let go\n[b]J[/b] notebook   [b]Esc[/b] menu   A gamepad works too."
	column.add_child(help)
	_attribution.text = ""
	_attribution.add_theme_font_size_override("font_size", 13)
	_attribution.add_theme_color_override("font_color", Color(1, 1, 1, 0.9))
	_attribution.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.55)) # the ground behind it is bright
	_attribution.add_theme_constant_override("outline_size", 5)
	_attribution.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_attribution.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	_attribution.offset_left = 120
	_attribution.offset_right = -120
	_attribution.offset_top = -64
	_attribution.offset_bottom = -20
	_title.add_child(_attribution)
	_title.visible = false


func credit(text: String) -> void:
	_attribution.text = text


func _other_player(step: int) -> void:
	var at := posmod(Options.PLAYERS.find(Options.player) + step, Options.PLAYERS.size())
	Options.player = Options.PLAYERS[at]
	_who.text = "Visitor %d of %d" % [at + 1, Options.PLAYERS.size()]
	if step != 0:
		player_changed.emit()


func _build_errand() -> void:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 18)
	_errand.add_child(row)
	_purse.add_theme_font_override("font", _strong)
	_purse.add_theme_color_override("font_color", SUN)
	row.add_child(_purse)
	_objective.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_objective.custom_minimum_size.x = 440
	row.add_child(_objective)
	_put(_errand, Control.PRESET_TOP_LEFT, Vector2(36, 32))
	_errand.visible = false


func _build_prompt() -> void:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 14)
	_prompt.add_child(row)
	var cap := PanelContainer.new()
	var box := StyleBoxFlat.new()
	box.bg_color = CREAM
	box.set_corner_radius_all(6)
	box.content_margin_left = 11
	box.content_margin_right = 11
	cap.add_theme_stylebox_override("panel", box)
	_prompt_key.add_theme_font_override("font", _strong)
	_prompt_key.add_theme_color_override("font_color", Color(0.06, 0.09, 0.13))
	cap.add_child(_prompt_key)
	row.add_child(cap)
	row.add_child(_prompt_text)
	_put(_prompt, Control.PRESET_CENTER_BOTTOM, Vector2(0, -120))
	_prompt.visible = false


func _build_talk() -> void:
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 4)
	_talk.add_child(column)
	_talk_who.add_theme_font_override("font", _strong)
	_talk_who.add_theme_font_size_override("font_size", 25)
	_talk_role.add_theme_color_override("font_color", SOFT)
	_talk_role.add_theme_font_size_override("font_size", 18)
	_talk_line.add_theme_font_size_override("font_size", 27)
	_talk_line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_talk_line.custom_minimum_size = Vector2(860, 78)
	_talk_next.add_theme_color_override("font_color", SOFT)
	_talk_next.add_theme_font_size_override("font_size", 17)
	for part: Control in [_talk_who, _talk_role, _gap(6), _talk_line, _talk_next]:
		column.add_child(part)
	_put(_talk, Control.PRESET_CENTER_BOTTOM, Vector2(0, -60))
	_talk.visible = false


func _build_choices() -> void:
	_choices.add_child(_choice_list)
	_choice_list.custom_minimum_size.x = 560
	_choice_list.add_theme_constant_override("separation", 8)
	_put(_choices, Control.PRESET_CENTER_BOTTOM, Vector2(0, -90))
	_choices.visible = false


func _build_toasts() -> void:
	_toasts.add_theme_constant_override("separation", 10)
	_toasts.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_put(_toasts, Control.PRESET_TOP_RIGHT, Vector2(-36, 32))


func _build_page() -> void:
	_page_text.bbcode_enabled = true
	_page_text.custom_minimum_size = Vector2(720, 760)
	_page_text.add_theme_font_size_override("normal_font_size", 21)
	_page_text.add_theme_font_size_override("bold_font_size", 21)
	_page.add_child(_page_text)
	_put(_page, Control.PRESET_CENTER)
	_page.visible = false


func _build_card() -> void:
	_card.add_child(_card_box)
	_card_box.custom_minimum_size.x = 640
	_card_box.add_theme_constant_override("separation", 12)
	_put(_card, Control.PRESET_CENTER)
	_card.visible = false


func _build_menu() -> void:
	_menu.add_child(_menu_box)
	_menu_box.custom_minimum_size.x = 520
	_menu_box.add_theme_constant_override("separation", 14)
	_put(_menu, Control.PRESET_CENTER)
	_menu.visible = false


func _put(what: Control, preset: Control.LayoutPreset, by := Vector2.ZERO) -> void:
	_root.add_child(what)
	what.set_anchors_and_offsets_preset(preset)
	what.offset_left += by.x
	what.offset_right += by.x
	what.offset_top += by.y
	what.offset_bottom += by.y
	what.grow_horizontal = {Control.PRESET_TOP_LEFT: Control.GROW_DIRECTION_END, Control.PRESET_TOP_RIGHT: Control.GROW_DIRECTION_BEGIN}.get(preset, Control.GROW_DIRECTION_BOTH)
	what.grow_vertical = {Control.PRESET_CENTER_BOTTOM: Control.GROW_DIRECTION_BEGIN, Control.PRESET_TOP_LEFT: Control.GROW_DIRECTION_END, Control.PRESET_TOP_RIGHT: Control.GROW_DIRECTION_END}.get(preset, Control.GROW_DIRECTION_BOTH)


func _label(text: String, size: int, colour := CREAM, font: Font = null) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", colour)
	if font != null:
		l.add_theme_font_override("font", font)
	return l


func _gap(height: float) -> Control:
	var c := Control.new()
	c.custom_minimum_size.y = height
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return c


static func _sentence(s: String) -> String:
	return s.substr(0, 1).to_upper() + s.substr(1)


static func _font(files: Array) -> Font:
	var fonts: Array = files.map(func(f: String) -> Font: return load("res://fonts/%s-normal.woff2" % f))
	var first := FontVariation.new()
	first.base_font = fonts[0]
	first.fallbacks = Array(fonts.slice(1), TYPE_OBJECT, "Font", null)
	return first


func _look() -> Theme:
	var t := Theme.new()
	t.default_font = _regular
	t.default_font_size = 22
	t.set_color("font_color", "Label", CREAM)
	t.set_font("bold_font", "RichTextLabel", _strong)
	t.set_font("normal_font", "RichTextLabel", _regular)
	t.set_color("default_color", "RichTextLabel", CREAM)
	var panel := StyleBoxFlat.new()
	panel.bg_color = INK
	panel.set_corner_radius_all(10)
	panel.content_margin_left = 22
	panel.content_margin_right = 22
	panel.content_margin_top = 14
	panel.content_margin_bottom = 15
	t.set_stylebox("panel", "PanelContainer", panel)
	for state: Array in [["normal", 0.09], ["hover", 0.20], ["pressed", 0.28], ["focus", 0.0], ["disabled", 0.03]]:
		var b := StyleBoxFlat.new()
		b.bg_color = Color(1, 1, 1, state[1])
		b.set_corner_radius_all(7)
		b.content_margin_left = 18
		b.content_margin_right = 18
		b.content_margin_top = 9
		b.content_margin_bottom = 9
		if state[0] == "focus":
			b.draw_center = false
			b.set_border_width_all(2)
			b.border_color = SUN
		for kind: String in ["Button", "OptionButton"]:
			t.set_stylebox(state[0], kind, b)
	for kind: String in ["Button", "OptionButton"]:
		t.set_color("font_color", kind, CREAM)
		t.set_color("font_hover_color", kind, Color.WHITE)
		t.set_color("font_focus_color", kind, Color.WHITE)
	return t


## Five stars, so many of them lit.
class Stars:
	extends Control
	var lit := 0

	func _init(count: int) -> void:
		lit = count
		custom_minimum_size = Vector2(300, 56)

	func _draw() -> void:
		for i in 5:
			var points := PackedVector2Array()
			for k in 10:
				var r := 24.0 if k % 2 == 0 else 10.0
				points.append(Vector2(28 + i * 58, 28) + Vector2.from_angle(-PI / 2 + k * PI / 5) * r)
			draw_colored_polygon(points, SUN if i < lit else Color(1, 1, 1, 0.16))
