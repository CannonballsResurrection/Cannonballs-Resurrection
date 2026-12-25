extends SceneTree
# Probe: the lowest and highest point of the CHEST mesh over one "loop" hop,
# in the chest's own space (y = 0 is where the game puts the chest).
# Run: godot --headless --audio-driver Dummy --path web --script tools/chest_probe.gd
func _init() -> void:
	process_frame.connect(_run, CONNECT_ONE_SHOT)

func _meshes(n: Node, out: Array) -> void:
	if n is MeshInstance3D:
		out.append(n)
	for c in n.get_children():
		_meshes(c, out)

func _run() -> void:
	var actor := SkinnedModel.load_actor("CHEST")
	var motion := SkinnedModel.load_motion("MODELS/CHEST/loop_motion_full.json")
	root.add_child(actor.root)
	var meshes: Array = []
	_meshes(actor.root, meshes)
	var sk: Skeleton3D = actor.skeleton
	var lo := INF
	var hi := -INF
	var lo_t := 0.0
	var rest_lo := INF
	var steps := 60
	for s in steps + 1:
		var t: float = motion.duration * s / steps
		SkinnedModel.pose(actor, motion, t)
		var frame_lo := INF
		for mi in meshes:
			var skin: Skin = mi.skin
			var to_root: Transform3D = actor.root.global_transform.affine_inverse() * sk.global_transform
			for surf in mi.mesh.get_surface_count():
				var arr: Array = mi.mesh.surface_get_arrays(surf)
				var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
				var bones = arr[Mesh.ARRAY_BONES]
				var weights = arr[Mesh.ARRAY_WEIGHTS]
				var per: int = bones.size() / vs.size()
				for i in vs.size():
					var p := Vector3.ZERO
					for k in per:
						var w: float = weights[i * per + k]
						if w <= 0.0:
							continue
						var b: int = bones[i * per + k]
						var bone_idx: int = skin.get_bind_bone(b) if skin != null else b
						var bind: Transform3D = skin.get_bind_pose(b) if skin != null else Transform3D.IDENTITY
						p += w * (sk.get_bone_global_pose(bone_idx) * bind * vs[i])
					var y: float = (to_root * p).y
					frame_lo = minf(frame_lo, y)
					hi = maxf(hi, y)
		if s == 0:
			rest_lo = frame_lo
		if frame_lo < lo:
			lo = frame_lo
			lo_t = t
	print("meshes %d, cycle %.2f s: lowest point %.2f at t=%.2f, first frame lowest %.2f, highest %.2f" % [meshes.size(), motion.duration, lo, lo_t, rest_lo, hi])
	quit()
