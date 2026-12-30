extends SceneTree
# Dev picture of the parked vehicles (or boats): a row of them under a sun and a sky, with the real
# materials and different paint and dust.
#   xvfb-run -a godot --path godot --rendering-driver vulkan --resolution 1280x720 -s dev/vehicles.gd -- \
#       [out=/path/prefix] [group=vehicles|boats] [names=hatch_a,suv] [az=35] [dist=7] [height=1.65] [aim=0.7] [fov=50] [gap=2.5] [dust=0.5] [paint=2] [lod=1] [light=own|game]
# It saves <out>.png and quits. `az` is the camera's angle from the front of the row, in degrees.

# linear colours, as the town sets them
const PAINTS: Array[Color] = [Color(0.78, 0.78, 0.76), Color(0.42, 0.43, 0.44), Color(0.02, 0.06, 0.20), Color(0.28, 0.02, 0.018), Color(0.75, 0.74, 0.69), Color(0.015, 0.015, 0.017), Color(0.10, 0.15, 0.22), Color(0.36, 0.30, 0.20)]
const FLAKE: Array[float] = [0.0, 0.9, 0.7, 0.0, 0.0, 0.6, 0.8, 0.0]

var options := {"out": "user://dev", "group": "vehicles", "names": "", "az": "35", "dist": "7", "height": "1.65", "aim": "0.7", "fov": "50", "gap": "2.5", "dust": "", "turn": "0", "sun": "40", "paint": "0", "lod": "1", "light": "own"}
var frames := 0


func _init() -> void:
	for a in OS.get_cmdline_user_args():
		var pair := a.split("=")
		if pair.size() == 2:
			options[pair[0]] = pair[1]
	var world := Node3D.new()
	root.add_child(world)
	light(world)
	ground(world)
	row(world)
	camera(world)


func light(world: Node3D) -> void:
	if options.light == "game": # the town's own sun and sky, scripts/daylight.gd
		var day: Node3D = load("res://scripts/daylight.gd").new()
		world.add_child(day)
		day.shine("day")
		return
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-42, float(options.sun) + float(options.az), 0)
	sun.light_energy = 2.6
	sun.light_color = Color(1.0, 0.95, 0.87)
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 40.0
	world.add_child(sun)
	var sky_look := ProceduralSkyMaterial.new()
	sky_look.sky_top_color = Color(0.16, 0.33, 0.62)
	sky_look.sky_horizon_color = Color(0.62, 0.72, 0.82)
	sky_look.ground_horizon_color = Color(0.55, 0.53, 0.48)
	sky_look.ground_bottom_color = Color(0.28, 0.26, 0.23)
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = Sky.new()
	env.sky.sky_material = sky_look
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 1.0
	var holder := WorldEnvironment.new()
	holder.environment = env
	world.add_child(holder)


func ground(world: Node3D) -> void:
	var look := StandardMaterial3D.new()
	look.albedo_texture = load("res://textures/asphalt_col.webp")
	look.normal_enabled = true
	look.normal_texture = load("res://textures/asphalt_nor.webp")
	look.uv1_scale = Vector3(60, 60, 60)
	look.roughness = 0.9
	var plane := PlaneMesh.new()
	plane.size = Vector2(160, 160)
	plane.material = look
	if options.group == "boats":
		plane.material = water()
	slab(world, plane, Vector3.ZERO)
	if options.group == "vehicles":
		var white := StandardMaterial3D.new()
		white.albedo_color = Color(0.82, 0.81, 0.77)
		var behind := -signf(cos(deg_to_rad(float(options.az))))
		for wall: Array in [[Vector3(7 * behind, 1.6, 0), Vector3(0.4, 3.2, 40)], [Vector3(-14 * behind, 2.5, -6), Vector3(0.4, 5, 14)], [Vector3(2 * behind, 2, -22), Vector3(12, 4, 0.4)]]:
			var box := BoxMesh.new()
			box.size = wall[1]
			box.material = white
			slab(world, box, wall[0])


func water() -> Material:
	var look := StandardMaterial3D.new()
	look.albedo_color = Color(0.02, 0.075, 0.085, 0.86)
	look.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	look.roughness = 0.08
	var waves := NoiseTexture2D.new()
	waves.seamless = true
	waves.as_normal_map = true
	waves.bump_strength = 2.0
	waves.noise = FastNoiseLite.new()
	look.normal_enabled = true
	look.normal_texture = waves
	look.normal_scale = 0.35
	look.uv1_scale = Vector3(40, 40, 40)
	return look


func slab(world: Node3D, mesh: Mesh, at: Vector3) -> void:
	var node := MeshInstance3D.new()
	node.mesh = mesh
	node.position = at
	world.add_child(node)


func row(world: Node3D) -> void:
	var folder := "res://models/%s/" % options.group
	var names: Array = Array(options.names.split(",")) if options.names != "" else models(folder)
	for i in names.size():
		var scene: Node3D = (load(folder + names[i] + ".glb") as PackedScene).instantiate()
		world.add_child(scene)
		scene.position = Vector3(0, 0, (i - (names.size() - 1) / 2.0) * float(options.gap))
		scene.rotation_degrees.y = float(options.turn)
		for node in scene.find_children("*", "MeshInstance3D", true, false):
			dress(node, i + int(options.paint))


func models(folder: String) -> Array:
	return Array(DirAccess.get_files_at(folder)).filter(func(f: String) -> bool: return f.ends_with(".glb")).map(func(f: String) -> String: return f.get_basename())


func dress(node: MeshInstance3D, i: int) -> void:
	for s in node.mesh.get_surface_count():
		var name := node.mesh.surface_get_material(s).resource_name
		node.set_surface_override_material(s, load("res://materials/%s.tres" % name))
	var c := PAINTS[i % PAINTS.size()]
	node.set_instance_shader_parameter("paint_colour", Vector3(c.r, c.g, c.b))
	node.lod_bias = float(options.lod)
	node.set_instance_shader_parameter("metallic_flake", FLAKE[i % FLAKE.size()])
	node.set_instance_shader_parameter("dust", float(options.dust) if options.dust != "" else [0.35, 0.6, 0.25, 0.5, 0.8, 0.4, 0.55, 0.9][i % 8])
	node.set_instance_shader_parameter("wear", [0.1, 0.3, 0.2, 0.7, 0.8, 0.2, 0.4, 0.9][i % 8])


func camera(world: Node3D) -> void:
	var eye := Camera3D.new()
	var a := deg_to_rad(float(options.az))
	var d := float(options.dist)
	world.add_child(eye)
	eye.fov = float(options.fov) * 0.62
	eye.look_at_from_position(Vector3(d * cos(a), float(options.height), -d * sin(a)), Vector3(0, float(options.aim), 0))
	root.msaa_3d = Viewport.MSAA_4X


func _process(_delta: float) -> bool:
	frames += 1
	if frames < 4:
		return false
	root.get_texture().get_image().save_png(options.out + ".png")
	return true
