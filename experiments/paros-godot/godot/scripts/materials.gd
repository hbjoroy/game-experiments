class_name Materials
## Gives meshes from .glb files their look: a surface called Foo gets res://materials/Foo.tres.

const FOLDER := "res://materials/"


static func dress(mesh: Mesh) -> Mesh:
	for k in mesh.get_surface_count():
		var found := of(_surface_name(mesh, k))
		if found:
			mesh.surface_set_material(k, found)
	return mesh


static func of(surface: String) -> Material:
	var path := FOLDER + surface + ".tres"
	return load(path) if surface != "" and ResourceLoader.exists(path) else null


static func _surface_name(mesh: Mesh, k: int) -> String:
	var own := mesh.surface_get_material(k)
	if own and own.resource_name != "":
		return own.resource_name.get_slice(".", 0)
	return (mesh as ArrayMesh).surface_get_name(k) if mesh is ArrayMesh else ""


## The meshes in a model with where they sit in it: [[Mesh, Transform3D], ...].
static func meshes_of(path: String) -> Array:
	var scene := (load(path) as PackedScene).instantiate()
	var out := []
	for node: MeshInstance3D in scene.find_children("*", "MeshInstance3D", true, false):
		var at := node.transform
		var up := node.get_parent()
		while up is Node3D and up != scene:
			at = (up as Node3D).transform * at
			up = up.get_parent()
		out.append([dress(node.mesh), at])
	scene.free()
	return out
