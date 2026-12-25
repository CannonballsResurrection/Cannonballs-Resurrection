class_name Chest
extends RefCounted
# Port of archive/macos/Sources/Cannonballs/Chest.swift.
# Treasure chest (SPEC §5): contents rolled when collected.


var position: Vector3
var alive := true
var node: Node3D


func _init(p_position: Vector3) -> void:
	position = p_position
	node = Chest.make_node()
	node.position = position


## Rest height: Chest.drop() puts the chest origin 2 over the terrain at its
## center (Chest.java:223). The origin of the CHEST mesh is 2.15 over its
## base (tools/chest_probe.gd), so the base sits on the ground and the hop,
## which only goes up, never puts it under. The chest stays level: the Java
## never turns it to the slope, so on a slope one edge is in the ground and
## the other is over it. (Until 2026-12-22 the port took the highest terrain
## point of the footprint with no +2, from a wrong reading of the mask-8
## probe as a settle out of the ground: every chest sat 2 too low.)
static func rest_height(terrain: Terrain, x: float, z: float) -> float:
	return terrain.height(x, z) + 2.0


## `world` gives the mask-8 probe of Chest.drop (Chest.java:224-229): a
## standable deck over the spot holds the chest up.
func reground(terrain: Terrain, world = null) -> void:
	position.y = Chest.rest_height(terrain, position.x, position.z)
	if world != null:
		var deck = world.surface_top(position.x, 600.0, position.z, -4.0, 8)
		if deck != null and deck + 2.0 > position.y:
			position.y = deck + 2.0
	node.position = position
	# the SHADOW patch lies on the ground, 0.2 over it (Chest.java:205-218)
	var blob := node.get_node_or_null("shadow")
	if blob != null:
		blob.position.y = terrain.height(position.x, position.z) + 0.2 - position.y


static func make_node() -> Node3D:
	var root := Node3D.new()
	root.name = "chest"
	# The original chest: decoded CHEST actor with its full DECODED skeleton
	# (7 bones, matrix-palette skin from actor.wsgo) playing the original
	# "loop" hop motion — all 6 bone paths (root hop translation + lid/body
	# rotation rattle) from resources/loop.wsmo. See MOTION_FORMAT.md and
	# GEOM_MESH_FORMAT_SOLVED.md; exported by tools/wsgo_export_skinned.py.
	var actor := SkinnedModel.load_actor("CHEST")
	var motion := SkinnedModel.load_motion("MODELS/CHEST/loop_motion_full.json")
	if actor != null and motion != null:
		Props.style_cannon_materials(actor.root)   # solid, crisp — no ghosting
		# NATIVE scale: the original loads the CHEST actor unscaled (Chest.java,
		# Radius=6 collision matches the ~7.6-unit mesh). The old x7 was wrong.
		# original starts each chest at a random phase (playMotion random offset)
		SkinnedModel.animate(actor, motion, randf_range(0.0, motion.duration))
		# the owner drives Actor.update per frame (PORTING.md): the chest is
		# self-owned here, so a self-driving wrapper advances the loop
		var driver := Props.Animated.new()
		driver.tick = func(_n: Node3D, dt: float) -> void:
			actor.update(dt)
		driver.add_child(actor.root)
		root.add_child(driver)
		var blob := FXSprites.blob_shadow(5)   # original SHADOW patch (Chest.java:138)
		blob.name = "shadow"
		blob.position.y = -1.8   # on the ground: the origin is 2 over it
		root.add_child(blob)
		return root
	var model := ModelLibrary.node_for("CHEST")
	if model != null:
		# fallback: static decoded mesh + root-translation hop only
		Props.style_cannon_materials(model)
		var bob := Props.Animated.new()
		bob.add_child(model)
		root.add_child(bob)
		var data := Assets.data("MODELS/CHEST/loop_motion.json")
		if not data.is_empty():
			var j = JSON.parse_string(data.get_string_from_utf8())
			if j is Dictionary and j.get("times") is Array and j.get("height") is Array \
					and j.get("duration") is float and j["duration"] > 0 \
					and (j["times"] as Array).size() == (j["height"] as Array).size():
				var times: Array = j["times"]
				var heights: Array = j["height"]
				var duration: float = j["duration"]
				# CAKeyframeAnimation position.y, linear, repeat ∞,
				# timeOffset = random 0..duration → per-frame sampling
				var s := {"t": randf_range(0.0, duration)}
				bob.tick = func(n: Node3D, dt: float) -> void:
					s.t = fmod(s.t + dt, duration)
					n.position.y = Chest._sample_track(times, heights, s.t)
		return root
	# last-resort procedural stand-in
	var front := Props.PropGeometry.tex_material("CHEST/textures/chesto.jpg",
			[0.0, 0.0, 0.5, 0.5], false, Color(0.7, 0.14, 0.1))
	var lid_tex := Props.PropGeometry.tex_material("CHEST/textures/chesto.jpg",
			[0.0, 0.5, 0.5, 0.5], false, Color(0.85, 0.7, 0.2))
	var body_mesh := BoxMesh.new()
	body_mesh.size = Vector3(6, 3.6, 4)
	body_mesh.material = front
	var body := MeshInstance3D.new()
	body.mesh = body_mesh
	body.position = Vector3(0, 1.8, 0)
	root.add_child(body)
	var lid_mesh := BoxMesh.new()
	lid_mesh.size = Vector3(6, 1.8, 4)
	lid_mesh.material = lid_tex
	var lid := MeshInstance3D.new()
	lid.mesh = lid_mesh
	lid.position = Vector3(0, 4.2, 0)
	root.add_child(lid)
	return root


## Linear keyframe sample, clamped to the ends (CAKeyframeAnimation .linear).
static func _sample_track(times: Array, values: Array, t: float) -> float:
	if t <= times[0]:
		return values[0]
	for k in times.size() - 1:
		if times[k] <= t and t <= times[k + 1]:
			var a: float = (t - times[k]) / maxf(times[k + 1] - times[k], 1e-9)
			return (1 - a) * values[k] + a * values[k + 1]
	return values[values.size() - 1]


## Roll contents: 30% 100g, 30% 250g, 20% 500g, 10% 1000g, 5% 1500g, 5%
## teleport shooter. (The Swift's `enum Treasure { gold(Int); teleport }`
## becomes {"kind": "gold", "amount": n} or {"kind": "teleport"}.)
static func roll_treasure() -> Dictionary:
	var r := randf()
	if r < 0.30:
		return {"kind": "gold", "amount": 100}
	if r < 0.60:
		return {"kind": "gold", "amount": 250}
	if r < 0.80:
		return {"kind": "gold", "amount": 500}
	if r < 0.90:
		return {"kind": "gold", "amount": 1000}
	if r < 0.95:
		return {"kind": "gold", "amount": 1500}
	return {"kind": "teleport"}
