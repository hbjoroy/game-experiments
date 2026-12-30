extends SceneTree
# Smoke test of the extension: open the town, begin, get out of bed and walk.
func _init() -> void:
	var read := func(p: String) -> String: return FileAccess.get_file_as_string(p)
	var game := ParosGame.new()
	var wrong := game.open_town(read.call("res://data/town.json"), read.call("res://data/neighbourhood.json"), read.call("res://data/home.json"), 7)
	print("open_town: '", wrong, "'")
	game.effect.connect(func(e: String) -> void: print("effect ", e))
	game.begin()
	print(game.player_position(), " ", game.player_motion())
	game.interact()
	for i in 200: game.advance(1.0 / 60.0)
	print(game.player_position(), " ", game.player_motion(), " indoors=", game.indoors())
	print(game.view().left(400))
	game.free()
	quit()
