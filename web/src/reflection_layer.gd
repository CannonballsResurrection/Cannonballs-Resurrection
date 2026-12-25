class_name ReflectionLayer
extends RefCounted
# The reflection layer of a decoded model material.
#
# Source data: the `taMg` material chunk in the actor file (.wsad) of
# SPIKEBALL, MORTAR and BOUNCEBALL holds two layers. Layer 0 is the model's
# own bitmap with the mesh UVs. Layer 1 is the bitmap `breflection`, with
# texture coordinate generation 9 and layer type 4:
#   WTTEXCOORDGENMETHOD_REFLECTION = 9   (WTConstants.java:181)
#   WTLAYERTYPE_ADD = 4                  (WTConstants.java:173)
# The game code builds the same kind of layer for the cannon barrel
# (Cannon.java:1511-1516: setTexture(1, Reflection), setLayerType(1, 4),
# setLayerSource(1, 2), setTextureCoordGenMethod(1, 11)).
# model.json lists the two bitmaps of the material, so a model has this layer
# when its manifest names a reflection bitmap (the name test that
# model_library.gd uses to find the diffuse bitmap).
#
# OURS (an interpolation): the engine code that makes the coordinates is in
# WDENGINE.dll, and nobody decoded it. This file uses the sphere map of the
# fixed-function pipelines of that time. With r the reflection vector in
# camera space:
#   m = 2 * sqrt(r.x^2 + r.y^2 + (r.z + 1)^2)
#   s = r.x / m + 0.5,  t = r.y / m + 0.5
# The engine calculated texture coordinates for each vertex, so the shader
# does the same. Genesis3D, the engine that WebDriver comes from, has this map
# from the camera-space normal (puppet.c gePuppet_SetSphereMapUV:
# u = n.x / 2 + 0.5). The two agree for a model at the center of the view.
# The image is upright: +t is up in the view and v is down in the bitmap.
#
# Godot conversions:
# - The layer is a second pass (`next_pass`) with additive blend, so layer 0
#   stays the StandardMaterial3D that the loaders make. The software
#   rasterizer reads that material and does not draw this layer.
# - gl_compatibility blends in gamma space, as the 2002 engine did (PORTING.md),
#   so base + layer is the sum of the two bitmap values.

const SHADER_CODE := """
shader_type spatial;
render_mode blend_add, unshaded, depth_draw_never, cull_back, shadows_disabled, fog_disabled;

uniform sampler2D reflection : source_color, filter_linear_mipmap, repeat_disable;

varying vec2 sphere_uv;

void vertex() {
	vec3 n = normalize((MODELVIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 e = normalize((MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz);
	vec3 r = reflect(e, n);
	float m = 2.0 * sqrt(r.x * r.x + r.y * r.y + (r.z + 1.0) * (r.z + 1.0));
	sphere_uv = vec2(r.x / m + 0.5, 0.5 - r.y / m);
}

void fragment() {
	ALBEDO = texture(reflection, sphere_uv).rgb;
}
"""

static var _shader: Shader = null
static var _layers := {}   # model name -> ShaderMaterial, or null (no layer)


## The name of the reflection bitmap in MODELS/<name>/model.json, or "".
static func bitmap_name(model_name: String) -> String:
	var data := Assets.data("MODELS/%s/model.json" % model_name)
	if data.is_empty():
		return ""
	var manifest = JSON.parse_string(data.get_string_from_utf8())
	if not (manifest is Dictionary) or not (manifest.get("parts") is Array):
		return ""
	for part in manifest["parts"]:
		if not (part is Dictionary) or not (part.get("textures") is Array):
			continue
		for t in part["textures"]:
			if "reflection" in String(t).to_lower():
				return String(t)
	return ""


## The layer material of a model, or null when its material has no such layer.
static func layer_for(model_name: String) -> ShaderMaterial:
	if _layers.has(model_name):
		return _layers[model_name]
	var layer: ShaderMaterial = null
	var bitmap := bitmap_name(model_name)
	if not bitmap.is_empty():
		var img := Assets.image("MODELS/%s/textures/%s" % [model_name, bitmap])
		if img != null:
			img = img.duplicate()
			img.generate_mipmaps()
			if _shader == null:
				_shader = Shader.new()
				_shader.code = SHADER_CODE
			layer = ShaderMaterial.new()
			layer.shader = _shader
			layer.set_shader_parameter("reflection", ImageTexture.create_from_image(img))
	_layers[model_name] = layer
	return layer


## Put the layer on every surface material below `root`. A second call does
## nothing more: the loaders share one material between copies of a model.
static func apply(root: Node, model_name: String) -> void:
	var layer := layer_for(model_name)
	if layer == null or root == null:
		return
	var stack: Array = [root]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is MeshInstance3D:
			var mi: MeshInstance3D = n
			var mats: Array = []
			if mi.material_override != null:
				mats.append(mi.material_override)
			if mi.mesh != null:
				for s in mi.mesh.get_surface_count():
					var m := mi.mesh.surface_get_material(s)
					if m != null:
						mats.append(m)
			for m in mats:
				if m is BaseMaterial3D and (m as BaseMaterial3D).next_pass == null:
					(m as BaseMaterial3D).next_pass = layer
		for child in n.get_children():
			stack.push_back(child)
