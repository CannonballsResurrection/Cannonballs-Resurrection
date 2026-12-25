extends SceneTree
# Probe for Prop.reground: per map, how many <ONGROUND> props start at Y <= 2,
# then lower the ground under one prop and check that it follows and sinks.
func _initialize() -> void:
	var maps = MapCatalog.maps
	for m in maps:
		var world := World.new(m)
		var low := 0
		var grounded := 0
		for p in world.props:
			if p.spec.on_ground:
				grounded += 1
				var th: float = world.terrain.height(p.position.x, p.position.z)
				if th <= 2.0 or absf(th - p.position.y) > 0.5:
					low += 1
					print("  low/off-ground: %s at %s, terrain %.1f" % [p.spec.name, p.position, th])
		print("%s: props %d, on ground %d, at Y <= 2 at the start: %d" % [m.name, world.props.size(), grounded, low])
		var pick = null
		for p in world.props:
			if p.spec.on_ground and p.position.y > 12.0:
				pick = p
				break
		if pick != null:
			var y0: float = pick.position.y
			world.terrain.crater(pick.position.x, pick.position.z, 5, 30)
			for i in 200:
				world.terrain.update(0.05)
			var sunk1: Array = world.reground_props()
			var y1: float = pick.position.y
			var ok_follow := absf(y1 - world.terrain.height(pick.position.x, pick.position.z)) < 0.01 and y1 < y0 - 3.0
			for k in 40:
				world.terrain.crater(pick.position.x, pick.position.z, 10, 30)
			for i in 2000:
				world.terrain.update(0.05)
			var sunk2: Array = world.reground_props()
			print("  %s: y %.1f -> %.1f follow=%s sunk_early=%s sunk_late=%s up=%s" % [pick.spec.name, y0, y1, ok_follow, sunk1.has(pick), sunk2.has(pick), pick.node.transform.basis.y])
		world.root.free()
	quit()
