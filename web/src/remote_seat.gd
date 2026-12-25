extends Node
# OURS: no 2002 counterpart in this form. The 2002 game put a person at each
# cannon of a session through its lobby network (Network.java), and that
# network is gone. This node lets outside programs hold the seats of bots in
# a single player match, over one WebSocket that the page opens.
#
# Start: the page argument `--seat` (Cannonballs.html#--seat), or
# `--seat=ws://host:port/path`. Without the argument this node does not
# exist and the page opens no socket. bin/cannonballs-seat is the far end:
# it serves the page, and its address is the default one.
#
# Each claim has a name, and the far end can hold several claims, one seat
# for each. A claimed seat can do what a player at a cannon can do: turn the
# barrel, pick a weapon, fire with a power level, use a defensive item off
# its turn, and write a chat line. The far end reads what a player sees: the
# island, the cannons, the wind, the chests, the shots and the chat. The
# screen gets no new control, and a match with no far end plays as before.
#
# A held seat stays a bot cannon in every rule of the game (bot_type keeps
# its value), so the keys of the person at the page never drive it. Its
# BotState has `remote` set, which stops the bot's own decisions
# (bot_ai.gd). The barrel turns with the bot's slew, at the same
# MaxSpinSpeed, to the angles that the far end gives.
#
# Messages are JSON text. Each message about a seat names its claim. From the
# far end:
#   {"t":"claim","name":"Crew","seat":-1,"keep":false}   -1: the first free bot seat.
#      keep: the cannon keeps the name that the lobby gave it, and the claim
#      name only identifies the claim.
#   {"t":"release","name":"Crew"}
#   {"t":"aim","name":"Crew","az":deg,"elev":deg}
#   {"t":"shoot","name":"Crew","id":n,"az":deg,"elev":deg,"power":0..1,"weapon":0..11}
#   {"t":"say","name":"Crew","text":"..."}
#   {"t":"terrain"}
# To the far end: "hello", "state" (4 times a second in a match, with
# `seats` = claim name -> seat), "terrain", and "event" with `e` = match,
# claimed, released, refused, fired, turn, impact, kill, chest, over, chat.
#
# If the socket closes, each seat goes back to its bot, so a match never
# waits for a far end that left.

const PROTOCOL := 2
const DEFAULT_URL := "ws://127.0.0.1:5066/seat"
const STATE_SECONDS := 0.25
const MENU_STATE_SECONDS := 1.0
const RETRY_SECONDS := 2.0
const NAME_LENGTH := 12
const CHAT_LENGTH := 120

var boot = null                  # boot.gd
var url := DEFAULT_URL

var _socket: WebSocketPeer = null
var _open := false
var _retry := 0.0
var _state_clock := 0.0

var _game = null                 # the match that this node last saw
var _chat_seen := 0

# The claims of the far end: name -> {"seat": the seat it asks for (-1:
# any), "keep": the cannon keeps its lobby name}. They hold from match to
# match, in the order of arrival.
var _claims := {}

var seats := {}                  # claim name -> the cannon it holds in this match
var _bot_names := {}             # cannon index -> the name that the lobby gave it
var _shots := {}                 # claim name -> its "shoot" message in progress
var _lobby_names := {}           # cannon index -> the lobby's name, from prepare()


func _init(p_boot, p_url: String) -> void:
	boot = p_boot
	if not p_url.is_empty():
		url = p_url
	elif OS.has_feature("web"):
		# The page of bin/cannonballs-seat: the socket is on its own address.
		var host = JavaScriptBridge.eval("window.location.host", true)
		var secure = JavaScriptBridge.eval("window.location.protocol === 'https:'", true)
		if host is String and not host.is_empty():
			url = ("wss://" if secure else "ws://") + host + "/seat"


# MARK: - Lobby path

## boot.gd calls this before it makes the match. The claims that are already
## there take their seats here, so the bots of those seats never think or
## speak.
func prepare(opts) -> void:
	if not _open:
		return
	var taken := {}
	_lobby_names = {}
	for claim_name in _claims:
		var index := _pick_config(opts.players, int(_claims[claim_name]["seat"]), taken)
		if index < 0:
			continue
		taken[index] = true
		var config = opts.players[index]
		_lobby_names[index] = config.name
		if not _claims[claim_name]["keep"]:
			config.name = claim_name
		config.remote = true


## The lobby configs of a match, for _pick_config: each cannon has bot_type.
func _configs_of(g) -> Array:
	return g.players


func _pick_config(configs: Array, want: int, taken: Dictionary) -> int:
	if want >= 0 and want < configs.size() and configs[want].bot_type > 0 and not taken.has(want):
		return want
	for i in configs.size():
		if configs[i].bot_type > 0 and not taken.has(i):
			return i
	return -1


# MARK: - Frame

func _process(dt: float) -> void:
	_run_socket(dt)
	var g = boot.game
	if g != _game:
		_new_match(g)
	if not _open:
		return
	if _game != null:
		_read_chat()
		for claim_name in _shots.keys():
			_drive_shot(claim_name)
	_state_clock -= dt
	if _state_clock <= 0.0:
		_state_clock = STATE_SECONDS if _game != null else MENU_STATE_SECONDS
		_send(_state())


func _new_match(g) -> void:
	_game = g
	seats = {}
	_bot_names = {}
	_shots = {}
	_chat_seen = 0
	if g == null:
		_send({"t": "event", "e": "match", "mode": "menu"})
		return
	g.observer = self
	if g.hud != null:
		_chat_seen = g.hud.chat_total
	for c in g.players:
		if c.bot.remote:
			_bot_names[c.index] = _lobby_names.get(c.index, G.BOT_NAMES[0])
	# The claims that prepare() seated, in the same order and with the same
	# rule (a kept name does not identify the claim).
	var taken := {}
	for claim_name in _claims:
		var index := _pick_config(_configs_of(g), int(_claims[claim_name]["seat"]), taken)
		if index >= 0 and g.players[index].bot.remote:
			taken[index] = true
			seats[claim_name] = index
	if _open:
		for claim_name in _claims:
			if not seats.has(claim_name):
				_claim_now(claim_name)
	_send({"t": "event", "e": "match", "mode": "game", "seats": seats})
	_state_clock = 0.0


# MARK: - Socket

func _run_socket(dt: float) -> void:
	if _socket == null:
		_retry -= dt
		if _retry > 0.0:
			return
		_retry = RETRY_SECONDS
		_socket = WebSocketPeer.new()
		_socket.outbound_buffer_size = 1 << 20   # one terrain message is 60 kB
		if _socket.connect_to_url(url) != OK:
			_socket = null
		return
	_socket.poll()
	match _socket.get_ready_state():
		WebSocketPeer.STATE_OPEN:
			if not _open:
				_open = true
				_send({"t": "hello", "protocol": PROTOCOL})
				_state_clock = 0.0
			while _socket != null and _socket.get_available_packet_count() > 0:
				var text := _socket.get_packet().get_string_from_utf8()
				var message = JSON.parse_string(text)
				if message is Dictionary:
					_receive(message)
		WebSocketPeer.STATE_CLOSED:
			_socket = null
			_retry = RETRY_SECONDS
			if _open:
				_open = false
				for claim_name in _claims.keys():
					_release_now(claim_name)
				_claims = {}


func _send(message: Dictionary) -> void:
	if _open and _socket != null:
		_socket.send_text(JSON.stringify(message))


func _event(kind: String, data: Dictionary = {}) -> void:
	var message := {"t": "event", "e": kind}
	message.merge(data)
	_send(message)


# MARK: - Messages from the far end

func _receive(m: Dictionary) -> void:
	var kind := str(m.get("t", ""))
	if kind == "terrain":
		_send_terrain()
		return
	var claim_name := _clean(str(m.get("name", "Crew")), NAME_LENGTH)
	if claim_name.is_empty():
		claim_name = "Crew"
	match kind:
		"claim":
			_claims[claim_name] = {"seat": int(m.get("seat", -1)), "keep": bool(m.get("keep", false))}
			if _game != null and not seats.has(claim_name):
				_claim_now(claim_name)
			elif _game == null:
				_event("claimed", {"name": claim_name, "seat": -1})
		"release":
			_claims.erase(claim_name)
			_release_now(claim_name)
		"aim":
			var c = _cannon(claim_name)
			if c != null:
				_set_aim(c, float(m.get("az", c.spin_angle)), float(m.get("elev", c.elevation_deg)))
		"shoot":
			_begin_shot(claim_name, m)
		"say":
			var c = _cannon(claim_name)
			var text := _clean(str(m.get("text", "")), CHAT_LENGTH)
			if c != null and not text.is_empty() and _game.hud != null:
				_game.hud.bot_chat(c.name, text)


## The printable ASCII that the game's font sheets hold. The backtick is out:
## it changes the font sheet in a chat line (hud_scene.gd bot_chat).
func _clean(text: String, limit: int) -> String:
	var out := ""
	for i in text.length():
		var code := text.unicode_at(i)
		if code >= 32 and code < 127 and code != 96:
			out += char(code)
	return out.strip_edges().substr(0, limit)


func _cannon(claim_name: String):
	if _game == null or not seats.has(claim_name):
		return null
	return _game.players[seats[claim_name]]


# MARK: - Claim and release

func _claim_now(claim_name: String) -> void:
	var held := {}
	for n in seats:
		held[seats[n]] = true
	var want := int(_claims[claim_name]["seat"])
	var index := -1
	if want >= 0 and want < _game.players.size() and not held.has(want):
		var wanted = _game.players[want]
		if wanted.is_bot and wanted.active:
			index = want
	if index < 0:
		for c in _game.players:
			if c.is_bot and c.active and not held.has(c.index):
				index = c.index
				break
	if index < 0:
		_event("refused", {"name": claim_name, "what": "claim", "why": "no free bot seat is in the match"})
		return
	var c = _game.players[index]
	seats[claim_name] = index
	_bot_names[index] = c.name
	if not _claims[claim_name]["keep"]:
		c.name = claim_name
	c.bot.remote = true
	c.bot.have_solution = false      # the barrel stays where it is
	c.power_bar_active = false
	_names_changed()
	_event("claimed", {"name": claim_name, "seat": index})


func _release_now(claim_name: String) -> void:
	var c = _cannon(claim_name)
	seats.erase(claim_name)
	_shots.erase(claim_name)
	if c == null:
		return
	c.bot.remote = false
	c.name = _bot_names.get(c.index, c.name)
	_names_changed()
	# The bot takes the turn that it finds (the 2002 host did the same for a
	# client that left, with a bot in its place).
	if _game.current_player_index == c.index and not c.has_fired_this_turn \
			and c.active and not _game.game_over:
		c.bot.begin_turn(c, _game)
	_event("released", {"name": claim_name, "seat": c.index})


func _names_changed() -> void:
	if _game.hud != null:
		_game.hud._rebuild_name_tags()
		_game.hud.refresh_dynamic()


# MARK: - Aim and fire

## The player's range: 30 degrees down to 60 degrees up (cannon.gd
## spin_input: MIN_TILT_ANGLE, MAX_TILT_ANGLE).
func _set_aim(c, az: float, elev: float) -> void:
	c.bot.solution_azimuth = fposmod(az, 360.0)
	c.bot.solution_elev = clampf(elev, -G.MIN_TILT_ANGLE, G.MAX_TILT_ANGLE)
	c.bot.have_solution = true


func _refuse(claim_name: String, m: Dictionary, why: String) -> void:
	_event("refused", {"name": claim_name, "what": "shoot", "id": m.get("id", 0), "why": why})


## The same refusals as the space bar (cannon.gd trigger_fire).
func _why_not(c, w: int) -> String:
	if _game.game_over:
		return "the match is over"
	if not c.active:
		return "the cannon is out of the match"
	if c.dying:
		return "the cannon waits for its respawn"
	var on_turn: bool = _game.current_player_index == c.index
	if not on_turn and G.WEAPON_OFFENSIVE[w]:
		return "Only Defensive Items Can Be Used On Your Off Turn!"
	if on_turn and (c.has_fired_this_turn or _game.waiting_timer != null):
		return "the shot of this turn is spent"
	if c.cash < G.WEAPON_COSTS[w]:
		return "Not Enough Gold For That Weapon!"
	return ""


func _begin_shot(claim_name: String, m: Dictionary) -> void:
	var c = _cannon(claim_name)
	if c == null:
		_refuse(claim_name, m, "no seat is held")
		return
	if _shots.has(claim_name):
		_refuse(claim_name, m, "a shot is in progress")
		return
	var w := int(m.get("weapon", 0))
	if w < 0 or w >= G.WEAPON_NAMES.size():
		_refuse(claim_name, m, "no such weapon")
		return
	var why := _why_not(c, w)
	if not why.is_empty():
		_refuse(claim_name, m, why)
		return
	c.weapon_index = w
	c.bot.solution_power = clampf(float(m.get("power", 0.5)), 0.0, 1.0)
	_set_aim(c, float(m.get("az", c.spin_angle)), float(m.get("elev", c.elevation_deg)))
	_shots[claim_name] = m


## Fires when the barrel is at the angles of the shot.
func _drive_shot(claim_name: String) -> void:
	var m: Dictionary = _shots[claim_name]
	var c = _cannon(claim_name)
	if c == null:
		_shots.erase(claim_name)
		return
	var w: int = c.weapon_index
	var why := _why_not(c, w)
	if not why.is_empty():
		_shots.erase(claim_name)
		_refuse(claim_name, m, why)
		return
	var az_delta := fposmod(c.bot.solution_azimuth - c.spin_angle + 180.0, 360.0) - 180.0
	var tilt_delta: float = -c.bot.solution_elev - c.active_tilt
	if absf(az_delta) > 0.001 or absf(tilt_delta) > 0.001:
		return
	_shots.erase(claim_name)
	var on_turn: bool = _game.current_player_index == c.index
	var cash_before: int = c.cash
	var from: Vector3 = c.muzzle_position
	if G.WEAPON_IS_PROJECTILE[w]:
		c.fire(c.bot.solution_power)
	else:
		c.trigger_fire()             # Tower and Teleport have no shot
		if c.cash == cash_before and G.WEAPON_COSTS[w] > 0:
			_refuse(claim_name, m, "Can't Use Tower On Object!")
			return
	_event("fired", {
		"name": claim_name, "id": m.get("id", 0), "seat": c.index, "weapon": w, "on_turn": on_turn,
		"az": _r(c.spin_angle), "elev": _r(c.elevation_deg),
		"power": _r(c.bot.solution_power, 0.001), "from": _v(from),
		"instant": not G.WEAPON_IS_PROJECTILE[w], "at": _v(c.position),
	})


# MARK: - What the match tells this node (game_controller.gd `observer`)

func game_event(kind: String, data: Dictionary) -> void:
	if data.get("at") is Array:
		var at: Array = data["at"]
		data["at"] = [_r(at[0]), _r(at[1]), _r(at[2])]
	_event(kind, data)


func _read_chat() -> void:
	var hud = _game.hud
	if hud == null or hud.chat_total == _chat_seen:
		return
	var fresh: int = mini(hud.chat_total - _chat_seen, hud._chat_messages.size())
	_chat_seen = hud.chat_total
	for i in range(hud._chat_messages.size() - fresh, hud._chat_messages.size()):
		var parts: Array = []
		for segment in hud._chat_messages[i]:
			parts.append(str(segment[0]))
		_event("chat", {"text": " ".join(parts)})


# MARK: - State

static func _r(value: float, step := 0.01) -> float:
	return snappedf(value, step)


static func _v(p: Vector3) -> Array:
	return [_r(p.x), _r(p.y), _r(p.z)]


func _state() -> Dictionary:
	if _game == null:
		var menu_state := {"t": "state", "mode": "menu", "claims": _claims.keys()}
		if boot.menu != null:
			menu_state["screen"] = MenuScene.Screen.keys()[boot.menu.screen]
		return menu_state
	var g = _game
	var players: Array = []
	for c in g.players:
		players.append({
			"seat": c.index, "name": c.name, "color": c.color_index,
			"bot": c.bot_type, "remote": c.bot.remote,
			"active": c.active, "dying": c.dying,
			"at": _v(c.position), "az": _r(c.spin_angle), "elev": _r(c.elevation_deg),
			"cash": c.cash, "kills": c.kills, "deaths": c.deaths,
			"lives": maxi(0, g.options.max_respawns - c.respawns_used),
			"weapon": c.weapon_index, "fired": c.has_fired_this_turn,
		})
	var chests: Array = []
	for chest in g.chests:
		if chest.alive:
			chests.append(_v(chest.position))
	var props: Array = []
	for prop in g.world.props:
		if prop.alive:
			props.append({"name": prop.spec.name, "at": _v(prop.position),
					"radius": prop.spec.radius, "height": prop.spec.height,
					"explosive": prop.spec.explosive})
	var shots: Array = []
	for p in g.projectiles:
		shots.append({"seat": p.owner.index, "weapon": p.type, "at": _v(p.position)})
	return {
		"t": "state", "mode": "game", "seats": seats, "time": _r(g.game_time),
		"map": g.world.map.name, "size": _r(Terrain.world_size()),
		# The push on a shot in flight, units per second squared (projectile.gd)
		"wind": {"dir": _r(g.wind_direction), "mph": g.wind_velocity,
				"x": _r(g.wind.x), "z": _r(g.wind.z)},
		"turn": g.current_player_index, "waiting": g.waiting_timer != null,
		"hot_seat": _r(g.hot_seat_remaining), "over": g.game_over,
		"winner": g.winner_index if g.winner_index != null else -1,
		"players": players, "chests": chests, "props": props, "shots": shots,
	}


func _send_terrain() -> void:
	if _game == null:
		return
	var heights: Array = []
	for h in _game.world.terrain.current:
		heights.append(_r(h, 0.1))
	_send({"t": "terrain", "grid": Terrain.GRID, "scale": Terrain.VERTEX_SCALE,
			"heights": heights})
