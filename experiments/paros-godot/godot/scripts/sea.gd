class_name Sea
extends MeshInstance3D
## The water: one plane at sea level that follows nothing and ends beyond the horizon's haze.


func _init() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2(16000, 16000)
	mesh = plane
	material_override = load("res://materials/Sea.tres")
	position = Vector3(300, 0, -200)
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	gi_mode = GeometryInstance3D.GI_MODE_DISABLED
