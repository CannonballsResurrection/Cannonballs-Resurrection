extends Node
# Touch input. OURS: the 2002 game has a mouse and a keyboard and no touch
# code, so nothing in this file is a port.
#
# The rule of this file: a finger does only what the mouse and the keyboard
# already do. It adds no control to the screen and the HUD does not change.
#
# - A tap on a button, a menu or a list is the game's own mouse click. The
#   engine makes that click from the first finger on the screen (project
#   setting input_devices/pointing/emulate_mouse_from_touch, on by default),
#   and menu_scene.gd and hud_scene.gd read it as they read a mouse click.
# - A match has no button for the arrow keys and the space bar
#   (game_controller.gd key_down). A finger on the island does their work:
#     drag  holds the arrow keys of the drag direction, measured from the
#           point where the finger went down. The cannon turns and tilts at
#           the game's own key rates for as long as the finger stays there.
#     tap   is the space bar: one tap starts the power bar, the next tap
#           fires, with the power that the bar had when the finger went down.
#   A second finger that taps while the first one aims is the space bar too.
#   The black bars beside the view count as island: a thumb can rest there.
# - The game's two text lines (the Your Name bar and the chat line) get the
#   on-screen keyboard. Only a web page can open that keyboard, so the host
#   page owns it (shell/shell.html TextEntry). This file tells the page where
#   the text line is, and types what the page sends.
#
# Every key goes in through the entry points that a real key uses:
# GameController.key_down / key_up and MenuScene.key_down.
#
# This node must be an earlier child of boot.gd than the menu and the HUD.
# The tree gives _unhandled_input to later nodes first. menu_scene.gd and
# hud_scene.gd each have one, and each marks a click that it took as handled.
# Thus a click that reaches this node is one that no menu and no HUD control
# took.

# project.godot viewport: the 800x600 view of the 2002 game
const VIEW := Rect2(0, 0, 800, 600)

# A finger that stays this near to its first point did not drag. In page
# pixels (CSS px), because the size of a fingertip does not change with the
# size of the view.
const DEAD_ZONE_PAGE_PX := 14.0
# A press longer than this is not a tap, so a thumb that rests on the screen
# and then goes away does not fire. The systems call a press a long press
# after 0.5 s (iOS: UILongPressGestureRecognizer minimumPressDuration) and
# after 0.4 s (Android: ViewConfiguration DEFAULT_LONG_PRESS_TIMEOUT). The
# game reads the time when it gets each touch, which can be one frame late,
# so the limit is the larger value and 0.1 s more: a frame at 10 frames per
# second.
const TAP_SECONDS := 0.6
# A drag holds the keys of both axes when the smaller part of the drag is at
# least this fraction of the larger part. Below that, a drag to the right
# with some drift does not tilt the barrel.
const DIAGONAL := 0.5

# Parts of the HUD where a tap that hits no control does nothing. Its controls
# are small on a phone, and a tap that misses one must not fire the cannon.
# The numbers are those of hud_scene.gd (frame: snapshots uitest-game.png).
# Above this line: the menu bar, the power bar and the weapon button
# (WEAPON_RECT ends at y 83).
const HUD_TOP := 90.0
# PopUp(5, 320, 295, "Chat"), 256 high, and the small PopUp(5, 486, 295, 88)
const CHAT_PANEL := Rect2(5, 320, 295, 256)
const CHAT_PANEL_SMALL := Rect2(5, 486, 295, 88)
# The chat line: Button_Bar(770,5,587), drawn 24 high at center (390, 587).
# The box is the strip of the view from the top of that bar down.
const CHAT_LINE := Rect2(5, 574, 770, 26)
# "Press 'C' to Chat" starts at x 14 and is 137 wide: the part of the strip
# where a tap is the 'C' key.
const CHAT_HINT := Rect2(5, 574, 190, 26)
# The Your Name row: the "Name:" label at (232, 290) and the 320x26 text bar
# at center (440, 290), with room for a fingertip above and below.
const NAME_LINE := Rect2(196, 271, 410, 38)

# The page sends the whole text of its input. A line of the game holds far
# less than this (a name: 12 characters, a chat line: 750 px of 18 px type).
const TEXT_LIMIT := 200

enum Kind {
	NONE,    # a finger on a menu, on the HUD, or outside a match
	FIELD,   # the first finger on the island: a tap or a drag
	EXTRA,   # one more finger while a FIELD finger is down
}

var _boot                    # boot.gd: its `game` and `menu`

var _fingers := {}           # finger index -> { kind, start, t0, aim, moved, power }
# The engine's mouse click for the finger that just went down:
# 0 none, 1 made, 2 made and no menu or HUD control took it.
var _click := 0
var _held := {}              # arrow keycode -> true while this node holds it
var _held_game: GameController = null

var _host = null             # the page's CannonballsHost (Web build)
var _page_calls: Array = []  # the callbacks that the page holds
var _published: Array = []   # the text line as the page last got it


func _init(boot) -> void:
	_boot = boot


func _ready() -> void:
	if OS.has_feature("web"):
		_connect_page()


func _process(_dt: float) -> void:
	if not _held.is_empty() and _boot.game != _held_game:
		_held.clear()   # the match ended under a finger: its keys went with it
	_publish(false)


func _hud():
	var game: GameController = _boot.game
	return game.hud if game != null else null


# MARK: - Fingers

func _input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		if event.device == InputEvent.DEVICE_ID_EMULATION and event.pressed \
				and event.button_index == MOUSE_BUTTON_LEFT:
			_click = 1
	elif event is InputEventScreenTouch:
		if event.pressed:
			_finger_down(event.index, event.position)
		else:
			_finger_up(event.index, event.canceled)
	elif event is InputEventScreenDrag:
		_finger_move(event.index, event.position)
	elif event is InputEventMouseMotion and _field_finger() != -1:
		# A finger on the island is not the mouse on a menu title: the HUD's
		# rollover (hud_scene.gd hover) does not get this move.
		get_viewport().set_input_as_handled()


func _unhandled_input(event: InputEvent) -> void:
	if _click == 1 and event is InputEventMouseButton and event.pressed \
			and event.device == InputEvent.DEVICE_ID_EMULATION \
			and event.button_index == MOUSE_BUTTON_LEFT:
		_click = 2


## The engine sends the mouse click of a finger first and the touch itself
## directly after (Input::_parse_input_event_impl), so `_click` is that
## finger's click and its fate is known here.
func _finger_down(index: int, at: Vector2) -> void:
	var kind := Kind.NONE
	if _click != 0:
		if _click == 2 and _on_island(at):
			kind = Kind.FIELD
		_click = 0
	elif _field_finger() != -1 and _on_island(at):
		kind = Kind.EXTRA   # the engine makes no click for a second finger
	if kind != Kind.NONE and _hud().chatting:
		# The chat line is open and the finger is not on it. The page closes
		# the keyboard at this touch, and the entry ends as it does at Esc
		# (hud_scene.gd chat_key_down). The touch does nothing more.
		_hud().chat_key_down(_key_event(KEY_ESCAPE, true))
		kind = Kind.NONE
	# A tap is known only when the finger goes up, and the power bar moves in
	# that time. The shot uses the level that the bar had at this touch.
	var cannon = _boot.game.controlled_cannon if _boot.game != null else null
	var power := -1.0
	if kind != Kind.NONE and cannon != null and cannon.power_bar_active:
		power = cannon.power_level
	_fingers[index] = {"kind": kind, "start": at, "t0": Time.get_ticks_msec(),
			"aim": false, "moved": false, "power": power}


func _finger_move(index: int, at: Vector2) -> void:
	var finger = _fingers.get(index)
	if finger == null or finger.kind == Kind.NONE:
		return
	var drag: Vector2 = at - finger.start
	var dead := _dead_zone()
	if drag.length() > dead:
		finger.moved = true
	if finger.kind != Kind.FIELD:
		return
	if finger.moved:
		finger.aim = true   # from here to its end this touch is a drag
	if finger.aim:
		var along := absf(drag.x)
		var across := absf(drag.y)
		var turn := along > dead and along >= across * DIAGONAL
		var tilt := across > dead and across >= along * DIAGONAL
		_hold(KEY_LEFT, turn and drag.x < 0.0)
		_hold(KEY_RIGHT, turn and drag.x > 0.0)
		_hold(KEY_UP, tilt and drag.y < 0.0)
		_hold(KEY_DOWN, tilt and drag.y > 0.0)


func _finger_up(index: int, canceled: bool) -> void:
	var finger = _fingers.get(index)
	if finger == null:
		return
	_fingers.erase(index)
	if finger.kind == Kind.NONE:
		return
	if finger.kind == Kind.FIELD and finger.aim:
		for keycode in [KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN]:
			_hold(keycode, false)
		return
	var seconds := (Time.get_ticks_msec() - int(finger.t0)) / 1000.0
	if not canceled and not finger.moved and seconds <= TAP_SECONDS and _on_island(finger.start):
		var cannon = _boot.game.controlled_cannon if _boot.game != null else null
		if finger.power >= 0.0 and cannon != null and cannon.power_bar_active:
			cannon.power_level = finger.power
		_game_key(KEY_SPACE, true)
		_game_key(KEY_SPACE, false)


func _field_finger() -> int:
	for index in _fingers:
		if _fingers[index].kind == Kind.FIELD:
			return index
	return -1


## True for a point where a finger aims and fires: a match runs, and the
## point is on no part of the HUD.
func _on_island(at: Vector2) -> bool:
	var hud = _hud()
	if hud == null or hud.results_shown:
		return false
	if not VIEW.has_point(at):
		return true   # a black bar beside the view
	if at.y < HUD_TOP or at.y >= CHAT_LINE.position.y:
		return false
	return not (CHAT_PANEL_SMALL if hud.chat_minimized else CHAT_PANEL).has_point(at)


## DEAD_ZONE_PAGE_PX in pixels of the view.
func _dead_zone() -> float:
	var window := Vector2(DisplayServer.window_get_size())
	# window pixels for each view pixel (project.godot: stretch aspect "keep")
	var per_view := minf(window.x / VIEW.size.x, window.y / VIEW.size.y)
	if per_view <= 0.0:
		return DEAD_ZONE_PAGE_PX
	# window pixels for each page pixel: the browser's devicePixelRatio
	var per_page := maxf(DisplayServer.screen_get_scale(), 1.0)
	return DEAD_ZONE_PAGE_PX * per_page / per_view


# MARK: - Keys

func _key_event(keycode: Key, pressed: bool, unicode: int = 0) -> InputEventKey:
	var e := InputEventKey.new()
	e.keycode = keycode
	e.pressed = pressed
	e.unicode = unicode
	return e


## One key, through the entry point that boot.gd and menu_scene.gd give a
## real key (their _unhandled_input).
func _game_key(keycode: Key, pressed: bool, unicode: int = 0) -> void:
	var e := _key_event(keycode, pressed, unicode)
	var game: GameController = _boot.game
	if game != null:
		if pressed:
			if not IrisTransition.is_running():   # as in boot.gd _unhandled_input
				game.key_down(e)
		else:
			game.key_up(e)
	elif _boot.menu != null and pressed:
		_boot.menu.key_down(e)


func _hold(keycode: Key, down: bool) -> void:
	if down == _held.has(keycode):
		return
	if down:
		_held[keycode] = true
		_held_game = _boot.game
	else:
		_held.erase(keycode)
	_game_key(keycode, down)


# MARK: - The text line and the page's keyboard

## The text line that the game shows at this moment, or {} for none.
## `active` is true when keys go into the line. The chat line is active
## after its 'C' key (hud_scene.gd begin_chat_entry).
func _text_line() -> Dictionary:
	var hud = _hud()
	if hud != null:
		if hud.results_shown:
			return {}
		if hud.chatting:
			# the entry text has no public name in hud_scene.gd
			return {"id": "chat", "box": CHAT_LINE, "active": true, "text": hud._chat_message}
		return {"id": "chat", "box": CHAT_HINT, "active": false, "text": ""}
	var menu: MenuScene = _boot.menu
	if menu != null and menu.screen == MenuScene.Screen.NAME_ENTRY:
		return {"id": "name", "box": NAME_LINE, "active": true, "text": menu.player_name}
	return {}


func _connect_page() -> void:
	_host = JavaScriptBridge.get_interface("CannonballsHost")
	if _host == null:
		return
	_page_calls = [JavaScriptBridge.create_callback(_page_focus),
			JavaScriptBridge.create_callback(_page_text),
			JavaScriptBridge.create_callback(_page_key)]
	_host.connectTextEntry(_page_calls[0], _page_calls[1], _page_calls[2])


## Tells the page where the text line is and what it holds. `always` is for
## the answer to a call from the page: the page waits for it.
func _publish(always: bool) -> void:
	if _host == null:
		return
	var line := _text_line()
	var now: Array = [] if line.is_empty() else [line.id, line.box, line.active, line.text]
	if now == _published and not always:
		return
	_published = now
	if line.is_empty():
		_host.setTextField("", 0, 0, 0, 0, false, "")
	else:
		var box: Rect2 = line.box
		_host.setTextField(line.id, box.position.x, box.position.y, box.size.x, box.size.y,
				line.active, line.text)


## The page: a finger tapped the text line `id`. A chat line that waits for
## its 'C' key gets that key (HUD.java:501, game_controller.gd key_down).
func _page_focus(args: Array) -> void:
	var line := _text_line()
	if not line.is_empty() and line.id == str(args[0]) and line.id == "chat" and not line.active:
		_game_key(KEY_C, true)
		_game_key(KEY_C, false)
	_publish(true)


## The page: its input holds `value` for the line `id`. The game types the
## difference from its own text: Backspace back to the first character that
## differs, then the new characters. The line's own rules decide what stays
## (a name: letters and digits, 12 at most; a chat line: Chat.java:50).
func _page_text(args: Array) -> void:
	var line := _text_line()
	if not line.is_empty() and line.id == str(args[0]) and line.active:
		var value := str(args[1]).left(TEXT_LIMIT)
		var have: String = line.text
		var same := 0
		while same < have.length() and same < value.length() and have[same] == value[same]:
			same += 1
		for i in have.length() - same:
			_game_key(KEY_BACKSPACE, true)
		for i in range(same, value.length()):
			_game_key(KEY_NONE, true, value.unicode_at(i))
	_publish(true)


## The page: the Enter key or the Esc key of its keyboard, for the line `id`.
## The line is open at this moment, so Esc closes the line and nothing else
## (Esc with no chat line leaves the match: game_controller.gd key_down).
func _page_key(args: Array) -> void:
	var line := _text_line()
	if not line.is_empty() and line.id == str(args[0]) and line.active:
		match str(args[1]):
			"Enter":
				_game_key(KEY_ENTER, true)
			"Escape":
				_game_key(KEY_ESCAPE, true)
	_publish(true)
