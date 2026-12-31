extends SceneTree
## Turns the meshes build_town.py left in assets/cache/town/ into compact Godot meshes and one scene.
##
##   godot --headless --path godot -s dev/build_town.gd
##
## Writes town/<name>.res (one mesh per chunk, a surface per material) and town/town.tscn.

const DETAIL_ENDS := 88.0  # metres from a chunk's middle to where its small things give way to `mid`
const THIN := ["ground_rocks", "home_inside"]
const SOURCE := "res://../assets/cache/town"
const OUT := "res://town"


func _init() -> void:
	for old in DirAccess.get_files_at(OUT):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(OUT.path_join(old)))
	var root := Node3D.new()
	root.name = "Town"
	var bytes := 0
	var names := DirAccess.get_files_at(ProjectSettings.globalize_path(SOURCE))
	for file in names:
		if not file.ends_with(".mesh"):
			continue
		var stem := file.get_basename()
		var path := OUT.path_join(stem + ".res")
		var mesh := build(stem, ProjectSettings.globalize_path(SOURCE.path_join(file)))
		if mesh.get_surface_count() == 0:
			continue
		ResourceSaver.save(mesh, path, ResourceSaver.FLAG_COMPRESS)
		bytes += FileAccess.get_file_as_bytes(path).size()
		root.add_child(instance(stem, load(path)))
	for child in root.get_children():
		child.owner = root
	var scene := PackedScene.new()
	scene.pack(root)
	ResourceSaver.save(scene, OUT.path_join("town.tscn"))
	print("%d meshes, %.1f MB" % [root.get_child_count(), bytes / 1048576.0])
	root.free()
	quit()


func instance(stem: String, mesh: Mesh) -> MeshInstance3D:
	var node := MeshInstance3D.new()
	node.name = stem
	node.mesh = mesh
	node.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	if stem.ends_with("_detail"):
		node.visibility_range_end = DETAIL_ENDS
		node.visibility_range_end_margin = 3.0
	elif stem.ends_with("_mid"):
		node.visibility_range_begin = DETAIL_ENDS
		node.visibility_range_begin_margin = 3.0
	elif stem.begins_with("home_"):
		node.visibility_range_end = 75.0
	return node


func build(stem: String, path: String) -> ArrayMesh:
	var raw := FileAccess.get_file_as_bytes(path)
	var end := raw.find(10) + 1
	var head: Dictionary = JSON.parse_string(raw.slice(0, end).get_string_from_utf8())
	var mesh := ArrayMesh.new()
	for material: String in head:
		var part := func(key: String) -> PackedByteArray:
			var at: Array = head[material][key]
			return raw.slice(end + int(at[0]), end + int(at[0]) + int(at[1]))
		var arrays := []
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX] = part.call("p").to_vector3_array()
		arrays[Mesh.ARRAY_NORMAL] = part.call("n").to_vector3_array()
		arrays[Mesh.ARRAY_TEX_UV] = part.call("t").to_vector2_array()
		arrays[Mesh.ARRAY_TEX_UV2] = part.call("l").to_vector2_array()
		arrays[Mesh.ARRAY_COLOR] = part.call("c").to_color_array()
		arrays[Mesh.ARRAY_INDEX] = part.call("i").to_int32_array()
		var flags := Mesh.ARRAY_FLAG_COMPRESS_ATTRIBUTES
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, [], {}, flags)
		var k := mesh.get_surface_count() - 1
		mesh.surface_set_name(k, material)
		mesh.surface_set_material(k, load("res://materials/%s.tres" % material))
	return thinned(mesh) if stem in THIN else mesh


## The same mesh with coarser versions of itself for far away.
func thinned(mesh: ArrayMesh) -> ArrayMesh:
	var importer := ImporterMesh.from_mesh(mesh)
	importer.generate_lods(60.0, 25.0, [])
	return importer.get_mesh()
