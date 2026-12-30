class_name TownScene
extends Node3D
## Everything that stands still: the built chunks (town/town.tscn) and the models placed among them
## (data/placements.json, written by assets/scripts/build_town.py).

const CELL := 32.0
## How far each kind of thing is drawn, in metres; what is not listed is always drawn.
const REACH := {
	"grass_tuft_a": 55.0, "grass_tuft_b": 55.0, "weeds": 45.0, "pot_a": 80.0, "pot_b": 80.0, "pot_c": 80.0,
	"bougainvillea_wall": 160.0, "bougainvillea_bush": 160.0, "shrub_a": 140.0, "shrub_b": 140.0, "oleander": 140.0,
}
const HOME := Vector3(384.0, 5.0, -180.0)
const SOLID := 125.0
## Cars, boats and plants drop to their simpler shapes sooner than walls do: they are the most triangles, each drawn again for every shadow.
const SIMPLER := 0.5
const NO_SHADOW := ["grass_tuft_a", "grass_tuft_b", "weeds"]

var placements := {}
var bed_clothes: Node3D ## over the sleeper; gone once they are up


func build() -> void:
	placements = JSON.parse_string(FileAccess.get_file_as_string("res://data/placements.json"))
	var light: Array = placements["light"]
	RenderingServer.global_shader_parameter_set("light_ground", Vector4(light[0], light[1], light[2], light[3]))
	var built := (load("res://town/town.tscn") as PackedScene).instantiate()
	add_child(built)
	for node: MeshInstance3D in built.get_children():
		if _solid(node):
			_solidify(node)
		# Walls without thickness let the sun in at the corners: their backs give shade too.
		if node.name == "home_inside" or node.name.ends_with("_body") and node.get_aabb().has_point(Vector3(398.0, 7.0, -170.0)):
			node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_DOUBLE_SIDED
		if node.name in ["ground_ground", "ground_beyond", "ground_quay"]:
			node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bed_clothes = built.get_node_or_null("home_cover")
	for model: String in placements["groups"]:
		var path := "res://models/%s.glb" % model
		if not ResourceLoader.exists(path):
			continue
		var items: Array = placements["groups"][model]
		if model.begins_with("vehicles/") or model.begins_with("boats/"):
			_stand_alone(path, model, items)
		else:
			_plant(path, model.get_file(), items)


## What the camera bumps into and feet stand on: the ground, and the houses you can get near. The
## rules have their own walls; this is only for the eye.
func _solid(node: MeshInstance3D) -> bool:
	if node.name in ["ground_ground", "ground_quay", "home_inside"]:
		return true
	return String(node.name).begins_with("near_") and String(node.name).ends_with("_body") and _apart(node.get_aabb()) < SOLID


func _apart(box: AABB) -> float:
	var near := HOME.clamp(box.position, box.end)
	return Vector2(near.x - HOME.x, near.z - HOME.z).length()


func _solidify(node: MeshInstance3D) -> void:
	var body := StaticBody3D.new()
	var shape := CollisionShape3D.new()
	shape.shape = node.mesh.create_trimesh_shape()
	(shape.shape as ConcavePolygonShape3D).backface_collision = true
	body.add_child(shape)
	node.add_child(body)


static func where(item: Array) -> Transform3D:
	var basis := Basis(Vector3.UP, item[3]) * Basis.from_scale(Vector3(item[4], item[6], item[5]))
	return Transform3D(basis, Vector3(item[0], item[2], -item[1]))


## Cars and boats: a node each, so every one can have its own colour and level of detail.
func _stand_alone(path: String, model: String, items: Array) -> void:
	var parts := Materials.meshes_of(path)
	for item: Array in items:
		for part: Array in parts:
			var node := MeshInstance3D.new()
			node.mesh = part[0]
			node.transform = where(item) * (part[1] as Transform3D)
			node.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
			node.lod_bias = SIMPLER
			node.set_instance_shader_parameter("paint_colour", Vector3(item[7], item[8], item[9]))
			node.set_instance_shader_parameter("dust", 0.25 + 0.6 * float(item[10]))
			if model.begins_with("vehicles/"):
				var paint := Color(item[7], item[8], item[9])
				node.set_instance_shader_parameter("metallic_flake", 0.0 if paint.get_luminance() > 0.5 or paint.s > 0.8 else 0.8)
				node.set_instance_shader_parameter("wear", 0.1 + 0.5 * fmod(float(item[10]) * 7.3, 1.0))
			if model.begins_with("boats/"):
				node.set_meta("boat", item)
				node.add_to_group("boats")
			add_child(node)


## Plants: one MultiMesh per model and 32 m cell, so far cells drop to a lower level of detail.
func _plant(path: String, name_: String, items: Array) -> void:
	var cells := {}
	for item: Array in items:
		var key := Vector2i(floori(float(item[0]) / CELL), floori(float(item[1]) / CELL))
		if not cells.has(key):
			cells[key] = []
		cells[key].append(item)
	for part: Array in Materials.meshes_of(path):
		for key: Vector2i in cells:
			var own: Array = cells[key]
			var centre := Vector3((key.x + 0.5) * CELL, own[0][2], -(key.y + 0.5) * CELL)
			var many := MultiMesh.new()
			many.transform_format = MultiMesh.TRANSFORM_3D
			many.mesh = part[0]
			many.instance_count = own.size()
			for k in own.size():
				var at := where(own[k]) * (part[1] as Transform3D)
				at.origin -= centre
				many.set_instance_transform(k, at)
			var node := MultiMeshInstance3D.new()
			node.multimesh = many
			node.position = centre
			node.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
			node.lod_bias = SIMPLER
			if REACH.has(name_):
				node.visibility_range_end = REACH[name_]
				node.visibility_range_end_margin = 4.0
			if name_ in NO_SHADOW:
				node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(node)
