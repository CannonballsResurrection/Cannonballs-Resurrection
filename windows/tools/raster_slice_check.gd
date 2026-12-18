extends SceneTree
# Regression check for the no-thread software rasterizer path (the Web export).
# It proves that a frame filled in slices is the same picture, byte for byte,
# as a frame filled in one pass. Run:
#   godot --headless --audio-driver Dummy --path windows --script tools/raster_slice_check.gd
# Exit code 0 = all frames identical and the control frame different.
#
# Per scene (two maps, two cameras each) it makes four frames:
#   reference  SceneRasterizer.rasterize(): SoftRaster.draw() per draw call
#   live       SceneRasterizer.Live._update_sliced(), the function the Web
#              build runs, driven here with Live._threaded = false
#   single     draw_begin() + draw_resume() with a deadline in the past, so
#              each draw_resume() call draws exactly one triangle
#   control    the reference minus its largest draw call. This frame MUST
#              differ: it shows that the byte comparison can fail.

const SIZE := Vector2i(640, 480)   # GameViewController.swift:274

var _failures := 0


func _init() -> void:
	process_frame.connect(_run, CONNECT_ONE_SHOT)


func _run() -> void:
	var maps := MapCatalog.maps
	if maps.is_empty():
		printerr("no maps")
		quit(1)
		return
	for map_index in [0, maps.size() - 1]:
		var world := World.new(maps[map_index])
		root.add_child(world.root)
		world.update(0.01)   # warm terrain, like main.swift:108 (--rasterscene)
		var cam := Camera3D.new()
		cam.far = 4000
		cam.fov = 55
		root.add_child(cam)
		var c := world.center()
		# the two framings of tools/raster_probe.gd
		var framings := [
			[c + Vector3(0, 250, -400), c],
			[Vector3(c.x - 280, 190, c.z + 340), Vector3(c.x, 18, c.z)],
		]
		for i in framings.size():
			cam.look_at_from_position(framings[i][0], framings[i][1], Vector3.UP)
			_check_scene("%s camera %d" % [world.map.dir_name, i], world, cam)
		root.remove_child(cam)
		cam.free()
		root.remove_child(world.root)
		world.root.free()
	if _failures == 0:
		print("slice check OK")
	else:
		printerr("slice check FAILED: %d" % _failures)
	quit(1 if _failures > 0 else 0)


func _check_scene(label: String, world: World, cam: Camera3D) -> void:
	var s := SceneRasterizer.settings(world.map)
	var snap := SceneRasterizer.snapshot(world.root, cam, SIZE)
	var reference := SceneRasterizer.rasterize(snap, s).rgba8(s.sky_bottom, s.gamma)

	# live: the Web build's own function
	var live := SceneRasterizer.Live.new()
	root.add_child(live)
	live.attach(world, cam)
	live._threaded = false
	live.set_enabled(true)
	var updates := 0
	while not live._layer.visible and updates < 100000:
		live.update(0.016)
		updates += 1
	var live_image := live._texture.get_image() if live._texture != null else null
	var live_bytes := live_image.get_data() if live_image != null else PackedByteArray()
	root.remove_child(live)
	live.free()

	# single: one triangle per draw_resume() call
	var raster := SoftRaster.new(snap.size.x, snap.size.y)
	raster.clear_sky(s.sky_top, s.sky_bottom)
	var resumes := 0
	var triangles := 0
	var largest := 0
	for i in snap.calls.size():
		var call := snap.calls[i] as SceneRasterizer.DrawCall
		triangles += call.mesh.indices.size() / 3
		if call.mesh.indices.size() > (snap.calls[largest] as SceneRasterizer.DrawCall).mesh.indices.size():
			largest = i
		var state := raster.draw_begin(call.mesh.positions, call.mesh.normals, call.mesh.uvs,
				call.mesh.indices, call.mat.texture, call.mvp, call.nrm,
				s.light, s.fog, call.mat.tint, call.mat.unlit)
		resumes += 1
		while not raster.draw_resume(state, 1):   # 1 usec: a deadline in the past
			resumes += 1
	var single := raster.rgba8(s.sky_bottom, s.gamma)

	# control: the reference minus its largest draw call
	var control_raster := SoftRaster.new(snap.size.x, snap.size.y)
	control_raster.clear_sky(s.sky_top, s.sky_bottom)
	for i in snap.calls.size():
		if i == largest:
			continue
		var call := snap.calls[i] as SceneRasterizer.DrawCall
		control_raster.draw(call.mesh.positions, call.mesh.normals, call.mesh.uvs,
				call.mesh.indices, call.mat.texture, call.mvp, call.nrm,
				s.light, s.fog, call.mat.tint, call.mat.unlit)
	var control := control_raster.rgba8(s.sky_bottom, s.gamma)

	var live_ok := live_bytes == reference
	var single_ok := single == reference
	var control_ok := control != reference
	print("%-22s %3d draw calls, %5d triangles | live %s in %d updates | single %s in %d resumes | control %s" % [
			label, snap.calls.size(), triangles,
			"identical" if live_ok else "DIFFERENT (%d bytes vs %d)" % [live_bytes.size(), reference.size()], updates,
			"identical" if single_ok else "DIFFERENT", resumes,
			"differs (correct)" if control_ok else "IDENTICAL (the comparison cannot fail)"])
	if not live_ok:
		_failures += 1
	if not single_ok:
		_failures += 1
	if not control_ok:
		_failures += 1
