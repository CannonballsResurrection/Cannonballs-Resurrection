extends CanvasLayer
# The cutlass pointer, drawn by the game. Port of the pointer members of
# Camera.java (:32-35, updateMouse :67-73, hideMouse :204-209, showMouse
# :360-367) and of WT_Stage.hideRealPointer / showRealPointer (:34-36,
# :114-116).
#
# The 2002 game does not hand its pointer art to the system. It hides the
# system pointer over its view (Main.java:189) and draws MENUS/POINTER
# (Global_Media.java:104) as a drop that it moves at each mouse event
# (IO.java:499-516). The Web build does the same. Chromium drops a CSS cursor
# image and shows its own arrow wherever the image is not fully inside the
# visual viewport (EventHandler::SelectCursor, `frame_rect.Contains`), and the
# 64x64 art crosses the lower and the right edge 62 px before the blade tip
# does.
#
# Godot conversions:
# - The drop is one Sprite2D that shows and hides. The source removes the drop
#   and adds a new one (the hideMouse + showMouse pair in each screen's
#   show()), which puts the pointer in front of the drops that the screen just
#   added. This layer is in front of every other layer, so the order never
#   needs that repair.
# - Solved convention: WTDrop.setPosition(x, y) puts the TOP-LEFT pixel of the
#   drop at view pixel (x, y), y down. Probe: Button_Flat draws its rollover
#   bitmap with Drop.setPosition(X, Y) and hit-tests X..X+width, Y..Y+height
#   (Button_Flat.java:31, :46-51, :78). The art agrees: the blade tip is pixel
#   (0,0) of MENUS/POINTER.
# - OURS: the view is letterboxed in the page (project.godot aspect "keep")
#   and the bars belong to the same canvas. The source has no rule for a mouse
#   outside the view, because its view fills the whole 800x600 surface
#   (Camera.java:216). Here the system pointer shows over the bars and the
#   cutlass keeps its last position, as a drop does when no mouse event
#   arrives.
# - OURS: a finger is not a mouse. The engine makes a mouse click from each
#   touch, and the source would draw the cutlass at the point of the last tap
#   and leave it there. On a touch screen the cutlass shows only after a real
#   mouse moves, and a touch puts it away again (_input).

# project.godot viewport: the 800x600 view of the 2002 game
const VIEW := Rect2(0, 0, 800, 600)
# The stretch transform is float32 math. It can put a mouse that is exactly on
# pixel 200 at 199.99998, and int() would then take pixel 199.
const PIXEL_GUARD := Vector2(0.001, 0.001)

var mouse_visible := false   # Camera.MouseVisible
var mouse_x := 0             # Camera.MouseX
var mouse_y := 0             # Camera.MouseY

var _drop: Sprite2D          # Camera.Pointer
var _cursor_state := 1       # Wt.setMouseCursorState: 0 hides the system pointer
var _over_bars := false
var _touch := false          # OURS: the pointer input is a finger
var _fingers := 0            # OURS: fingers on the screen


func _init() -> void:
	# A front drop (addDrop(image, true), Camera.java:362) draws over the 3D
	# scene, and the iris is a 3D model on the camera (Menu_Manager.java:
	# 435-436). So the pointer is in front of IrisTransition's layer 100.
	layer = 101
	_drop = Sprite2D.new()
	_drop.texture = HUDArt.texture("pointer.png")
	_drop.centered = false
	# the filter of every 2D sprite in the port (menu_scene.gd _sprite)
	_drop.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_drop.visible = false
	add_child(_drop)
	# OURS: with a touch screen the first input can be a finger, and until
	# then nobody knows. A mouse shows itself at its first event.
	_touch = DisplayServer.is_touchscreen_available()


## OURS: true when the cutlass is on the screen (boot.gd --probe).
func is_drawn() -> bool:
	return _drop.visible


## Camera.updateMouse (Camera.java:67-73)
func update_mouse(x: int, y: int) -> void:
	mouse_x = x
	mouse_y = y
	if mouse_visible:
		_drop.position = Vector2(x, y)


## Camera.hideMouse (Camera.java:204-209)
func hide_mouse() -> void:
	if mouse_visible:
		_drop.visible = false
		mouse_visible = false


## Camera.showMouse (Camera.java:360-367)
func show_mouse() -> void:
	if not mouse_visible:
		_drop.position = Vector2(mouse_x, mouse_y)
		_drop.visible = not _touch   # OURS: no cutlass for a finger
		mouse_visible = true


## WT_Stage.hideRealPointer (WT_Stage.java:34-36)
func hide_real_pointer() -> void:
	_cursor_state = 0
	_apply_cursor_state()


## WT_Stage.showRealPointer (WT_Stage.java:114-116)
func show_real_pointer() -> void:
	_cursor_state = 1
	_apply_cursor_state()


func _apply_cursor_state() -> void:
	if _cursor_state == 0 and not _over_bars:
		Input.mouse_mode = Input.MOUSE_MODE_HIDDEN
	else:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


## IO.onMouseEvent (IO.java:499-516): every mouse event moves the pointer.
## _input runs before the menu and HUD handlers (_unhandled_input), so a
## handled click still moves it. getWTX / getWTY are ints.
func _input(event: InputEvent) -> void:
	if event is InputEventScreenTouch:
		_fingers = maxi(0, _fingers + (1 if event.pressed else -1))
		return
	if not event is InputEventMouse:
		return
	# OURS: the engine's mouse events for a finger. Its click has the
	# emulation device. In a browser a finger that moves also gives plain
	# mouse moves (the engine reads `pointermove`), which a finger on the
	# screen tells from the moves of a mouse.
	var touch: bool = event.device == InputEvent.DEVICE_ID_EMULATION or _fingers > 0
	if touch != _touch:
		_touch = touch
		_drop.visible = mouse_visible and not _touch
	if touch:
		return
	var at: Vector2 = event.position + PIXEL_GUARD
	var over_bars := not VIEW.has_point(at)
	if over_bars != _over_bars:
		_over_bars = over_bars
		_apply_cursor_state()
	if not over_bars:
		update_mouse(int(at.x), int(at.y))
