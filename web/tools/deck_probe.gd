extends SceneTree
# Probe for the deck rule: on Nightbridge, a point over each bridge must give
# a deck height above the terrain, and each prop over a deck must stand on it.
# Run: godot --headless --audio-driver Dummy --path web --script tools/deck_probe.gd
func _init() -> void:
	process_frame.connect(_run, CONNECT_ONE_SHOT)

func _run() -> void:
	var map = null
	for m in MapCatalog.maps:
		if m.name == "Nightbridge":
			map = m
	var world := World.new(map)
	root.add_child(world.root)
	for i in 6:
		await physics_frame
		world.update(0.016)
	var fails := 0
	var decks := 0
	for p in world.props:
		if p.spec.name != "BRIDGE":
			continue
		# sample along the bridge axis for deck points
		for t in [-30.0, -15.0, 0.0, 15.0, 30.0]:
			var d := Basis(Vector3.UP, p.yaw) * Vector3(0, 0, t)
			var x: float = p.position.x + d.x
			var z: float = p.position.z + d.z
			var top = world.surface_top(x, 4000.0, z, -4.0, 8)
			var th: float = world.terrain.height(x, z)
			print("bridge at (%.0f, %.0f) offset %+.0f: deck %s terrain %.1f" % [p.position.x, p.position.z, t, str(top), th])
			if top != null and top > th:
				decks += 1
	for p in world.props:
		if not p.alive or not p.spec.on_ground:
			continue
		var th: float = world.terrain.height(p.position.x, p.position.z)
		var top = world.surface_top(p.position.x, th + 400.0, p.position.z, th, 2, p)
		var want: float = maxf(th, top if top != null else th)
		if absf(p.position.y - want) > 0.05:
			fails += 1
		if top != null:
			print("prop %s at (%.0f, %.0f): y %.1f terrain %.1f deck %.1f" % [p.spec.name, p.position.x, p.position.z, p.position.y, th, top])
	print("deck points above terrain: %d, props off their surface: %d" % [decks, fails])
	print("PASS" if decks > 0 and fails == 0 else "FAIL")
	quit(0 if decks > 0 and fails == 0 else 1)
