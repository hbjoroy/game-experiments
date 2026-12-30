extends SceneTree
# Shows vegetation models with their real materials on a ground plane and saves pictures.
#   xvfb-run -a godot --path godot --rendering-driver vulkan --resolution 960x540 -s dev/vegetation.gd -- \
#       <out.png> <model,model,...> [distance] [eye height] [look-at height] [turn in degrees] [sun azimuth]
# Models stand side by side; the camera looks along -x with the sun from the left behind by default.

const WARM_UP := 6

var frame := 0
var out := "user://vegetation.png"

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	out = args[0] if args.size() > 0 else out
	var names := (args[1] if args.size() > 1 else "olive_a").split(",")
	var number := func(i: int, fallback: float) -> float: return float(args[i]) if args.size() > i else fallback
	var stage := Node3D.new()
	root.add_child(stage)
	root.msaa_3d = Viewport.MSAA_4X
	var x := 0.0
	var tall := 0.0
	for n in names:
		var model := place(n)
		model.rotation.y = deg_to_rad(number.call(5, 0.0))
		stage.add_child(model)
		var box := bounds(model)
		x += box.size.z * 0.5 if x > 0.0 else 0.0
		model.position = Vector3(0, 0, -x)
		x += box.size.z * 0.5 + 0.15
		tall = maxf(tall, box.size.y)
	var middle := -(x - 0.15 - bounds(stage.get_child(0)).size.z * 0.5) * 0.5 if names.size() > 1 else 0.0
	stage.add_child(ground())
	stage.add_child(sun(number.call(6, 50.0)))
	stage.add_child(sky())
	var cam := Camera3D.new()
	cam.fov = 45
	stage.add_child(cam)
	cam.position = Vector3(number.call(2, tall * 1.5), number.call(3, 1.65), middle)
	cam.look_at_from_position(cam.position, Vector3(0, number.call(4, tall * 0.5), middle))
	cam.current = true

func place(name: String) -> Node3D:
	var model: Node3D = load("res://models/vegetation/%s.glb" % name).instantiate()
	for mesh: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		for i in mesh.mesh.get_surface_count():
			var path := "res://materials/%s.tres" % mesh.mesh.surface_get_material(i).resource_name
			mesh.set_surface_override_material(i, load(path))
			print(name, " ", path.get_file(), " ", mesh.mesh.surface_get_array_index_len(i) / 3, " triangles")
	return model

func bounds(node: Node3D) -> AABB:
	var box := AABB()
	for mesh: MeshInstance3D in node.find_children("*", "MeshInstance3D", true, false):
		box = box.merge(mesh.get_aabb())
	return box

func ground() -> MeshInstance3D:
	var plane := PlaneMesh.new()
	plane.size = Vector2(120, 120)
	var look := StandardMaterial3D.new()
	look.albedo_color = Color(0.66, 0.63, 0.57)
	look.roughness = 0.95
	plane.material = look
	var out_mesh := MeshInstance3D.new()
	out_mesh.mesh = plane
	return out_mesh

func sun(azimuth: float) -> DirectionalLight3D:
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-42, azimuth, 0)
	light.light_color = Color(1.0, 0.95, 0.86)
	light.light_energy = 1.7
	light.shadow_enabled = true
	light.directional_shadow_max_distance = 60
	return light

func sky() -> WorldEnvironment:
	var node := WorldEnvironment.new()
	var env := Environment.new()
	var look := ProceduralSkyMaterial.new()
	look.sky_top_color = Color(0.2, 0.42, 0.78)
	look.sky_horizon_color = Color(0.68, 0.78, 0.88)
	look.ground_bottom_color = Color(0.5, 0.47, 0.42)
	look.ground_horizon_color = Color(0.68, 0.7, 0.7)
	env.sky = Sky.new()
	env.sky.sky_material = look
	env.background_mode = Environment.BG_SKY
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 0.9
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 1.1
	node.environment = env
	return node

func _process(_delta: float) -> bool:
	frame += 1
	if frame < WARM_UP:
		return false
	var error := root.get_texture().get_image().save_png(out)
	print("saved ", out, " ", error_string(error))
	return true
