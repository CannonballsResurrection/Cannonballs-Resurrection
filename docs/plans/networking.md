# Multiplayer for the web build: research

Status: research only, no code. Written 2026-12-19.

This document replaces the memo of July 2026. That memo planned the work for the
Swift port, which is in `archive/`. The git history of this file has the text of
that memo.

Each statement about the 2002 game cites `source/*.java`, the single source of
truth of this project. A design item with no 2002 counterpart has the mark OURS.

## Summary

- The one-file build can play online. A browser gives a page WebRTC and
  WebSocket client connections, and the Godot web export supports the two.
- A page cannot accept an inbound connection. Thus a third party is necessary
  for the first contact, or the players must move a code between their devices
  by hand.
- The July memo called the 2002 model host-authoritative. The source shows a
  different model. Each machine decides the results of its own cannon and of the
  bots that it owns, and it sends those results to all players. The host decides
  the setup of the match. After the start it runs the bots and has no other
  special task.
- The recommended sync model is a port of the 2002 model, code for code. Each
  in-game code maps to a function that the port has. A new session object is
  necessary for the join and start codes.
- The recommended transport is one interface with replaceable parts. The first
  online part is a WebRTC mesh with borrowed signaling. A relay that the project
  operates comes after that, and only if measurements show that it is necessary.
- The web adds a problem that 2002 did not have. The game stops when its tab is
  hidden, and the 2002 rules remove a player who is silent for 25 seconds.
- Tests on 2026-12-19 passed in the headless Chromium, Firefox and WebKit
  engines. Two pages, opened as local files, joined a room through public relays
  in 1.2 to 2.0 seconds and then passed a message.
- The first decision is the audience: friends who share a link, or strangers who
  find open games.

## What changed since the July memo

| Topic | July 2026 memo | This document |
| --- | --- | --- |
| Software | A Swift app for macOS and a Godot port for Windows | One HTML file from the Godot web export. The native ports are in `archive/`. |
| Sync model | "Host-authoritative" | Each owner decides its own results. See "Who decides what". |
| Packet codes | "34 opcodes" | `Global.java:33-65` names 33 codes. 30 are in use, and one small packet contains the aim. |
| Port 8000 | The port of the game session | `HostPort` (`Network.java:127`) is the port of the lobby server. The constructor sets it from `LobbyHostPort` (`Main.java:50`, default 4000). The source does not contain the port of the game session. |
| First transport | A WebSocket relay | Borrowed signaling and WebRTC. A relay is the fallback. |
| Client code | Swift files | `web/src/*.gd` and the page script in `web/shell/shell.html` |

## Limits of the one-file build

1. The game is one file. `Cannonballs.html` (38.7 MB) contains the engine and
   all assets. The same bytes run as the hosted page, as the installed app, and
   as a local file (`file://`). Network code and its libraries must be in that
   file.
2. A page can connect out, and it cannot listen. The Godot manual says of the
   web export: "Currently, only HTTP client, HTTP requests, WebSocket (client)
   and WebRTC are supported." In 2002 a joiner connected to the IP address of
   the host (`Network.java:1129`). A browser cannot do that.
3. The game stops when the player cannot see it. The Godot manual says: "The
   project will be paused by the browser when the tab is no longer the active
   tab in the user's browser." It adds: "This can cause networked games to
   disconnect if the user switches tabs for a long duration." During the stuck
   turn work of December 2026, Chrome also drew no frames for a window that was
   fully behind other windows.
4. The project operates no server. The site is a static host. A route with a
   server adds an account with a host, upkeep, and a possible cost.
5. Copies of previous builds stay in use. A downloaded file does not update. The
   installed app updates when the player loads it again. Thus two players can
   have different builds.
6. A local file can do this work. In the three headless engines, a `file://`
   page was a secure context with `crypto.subtle`. It made WebRTC connections,
   and it kept data in `localStorage` and IndexedDB after a reload. All local
   files shared that storage: a second file in a different folder read the
   values of the first.
7. Phones can play, because the build has touch input. A phone browser is
   expected to stop a background page sooner than a desktop browser does. This
   was not tested.

## The 2002 network code

### Three services

The 2002 game used three services. All three are gone.

1. Accounts and the leaderboard were plain HTTP requests to two web services
   (`UMSPath` and `LBPath`, `Network.java:134-135`). The password went in the
   query string (`VerifyUser`, `Network.java:398-409`). The client reported its
   own statistics (`updateStats`, `Network.java:160-167`), so the leaderboard
   trusted each client.
2. The lobby was a WildTangent client library (`com.wildtangent.dmmp`). The
   server address came from the `LOBBY` launch parameter (`Main.java:562-567`).
   The lobby had rooms, a user list, room chat with a word filter and a mute by
   name (`Network.java:796-815`), and a list of open games. An open game was one
   text line: the local IP address of the host, the host name, the map, the
   player count, the turn time, the respawns and the team count
   (`Menu_Lobby_Screen.java:95`). The lobby added the public IP address of the
   host (`Network.java:692`).
3. The game session was a native library (`wildtangent.webdrivermp`). The host
   called `hostSession` (`Network.java:629`), and a joiner called
   `connectToSession` with the IP address of the host and the value 20000, which
   is probably a timeout in milliseconds (`Network.java:1129`). The help page of
   the game told players to open TCP port 47624 and TCP and UDP ports 2300 to
   2400, and it named DirectPlay (`shared/Resources/HELP/network.htm`). The
   native library is not in the source.

A single player match used the same code. `startSinglePlayer` opened the same
lobby menu (`Menu_Main_Screen.java:140-144`), and `createNewMatch` hosted a
session and did not add the game to the lobby (`Network.java:627-660`). Thus a
2002 single player match was a hosted session with one human in slot 0 and bots
in the other slots.

### The session is a broadcast bus

There are two packet types. `Packet` has a code, a player id, a name string, 10
numbers and one flag (`Packet.java`). `PacketSmall` has a player id and two
short integers (`PacketSmall.java`).

- Each `Packet` goes to all players with the guaranteed flag. The send call
  always has 0 as its second argument and 1 as its third
  (`Network.java:1272-1289`). The native library is not in the source, so the
  definition of those arguments is an inference from the method names and from
  the handlers.
- No packet has one receiver. When a packet is for one player, it contains the
  name of that player, and each machine compares the name with its own (codes 11
  and 15).
- The aim of each cannon goes in a `PacketSmall` with no guarantee: the third
  argument of the send call is 0 (`Network.java:899-917`). Each machine sends
  its aim at intervals of 0.2 seconds, as two angles multiplied by 100
  (`Cannon.java:137-146`).
- A sender frequently gives its own packet to the local handler after the send
  (for example `Network.java:446-447`). The handlers skip a game action when the
  id in the packet is the local player.
- Each machine has its own random generator with no seed (`Main.java:436`). No
  rule of the 2002 game uses equal random numbers on two machines.

### Who decides what

| Fact | Decided by | Codes | Source |
| --- | --- | --- | --- |
| Slots, names, teams, colors, options, map | The host, before the start | 11, 15, 17, 0 | `Network.java:322-357`, `831-867` |
| Start positions, chests, wind, first player | The host, one time | 1, 18 | `Game_Loop.java:13-94`, `526-529` |
| Aim and fire | The owner of the cannon. For a bot, the owner of the bot. | small packet, 3 | `Cannon.java:137-146`, `1578-1604` |
| Results of a shot: crater, molehill, groove, barrel put down, prop destroyed, chest opened, direct hit | The machine where the shot has `Local` set, which is the machine of the shooter | 5, 6, 20, 21, 26, 19, 7 | `Weapon.java:1172` and each `if (this.Local)` block, for example `Weapon.java:530-541` and `1044-1054` |
| Death in water, death from a barrel | The machine of the victim, or of the owner of the bot | 7 | `Cannon.java:1222-1232`, `Prop.java:345-353` |
| End of a turn | The machine of the current player, or of the owner of the bot | 4 | `Cannon.java:286-292`, `Timer.java:48-54` |
| Cash, respawn position, teleport | The owner of the cannon | 24, 23, 25 | `Cannon.java:1374-1381`, `118-130`, `1028-1032` |
| A player is gone | Each machine that hears no aim packet from that player for 25 seconds | 7 | `Cannon.java:1614-1629` |
| Forfeit | The player | 7 | `HUD.java:491-498`, `Network.java:1191-1198` |

A shot is a good example of this model. The shooter sends code 3 with the
direction, the angles, the power and the weapon. Each other machine starts its
own copy of the shot with `Local` set to false (`remoteClientFire`,
`Cannon.java:260-281`). The copy flies and draws its effects, and it changes no
game state. The crater, the hit and the end of the turn come after that, as
packets from the machine of the shooter.

### Join and start

1. The host calls `createNewMatch`. It hosts the session, takes slot 0 and adds
   the game to the lobby (`Network.java:627-660`).
2. A joiner connects and sends code 29 with its name (`Network.java:1126-1157`).
3. The host finds the first free slot. If there is a slot and no player has the
   same name, the host sends code 11 with the name, the slot and the team. If
   not, the host sends code 15 with the name (`receiveJoin`,
   `Network.java:322-357`). The name is the key of a player.
4. The joiner sees code 11 with its own name, keeps the slot and the team, and
   answers with code 12 (`Packet_Manager.java:180-189`). The host records the
   check-in (`Packet_Manager.java:31`).
5. In the lobby the host sends the player list as code 17 lines
   (`Menu_Lobby_Screen.java:1768-1771`). A joiner confirms with code 27, changes
   team with code 28 and color with code 32. A joiner who leaves sends code 16,
   and the host then moves the players of the subsequent slots down one slot
   (`Packet_Manager.java:35-87`). The host can remove one player with code 15
   (`Menu_Lobby_Screen.java:886-892`) or all players with code 14
   (`Network.java:1070-1075`). The host adds bots on its own machine (`addBot`,
   `Network.java:1102-1118`).
6. The host starts the match with code 0: the map id, the cannon count, the
   chest count and the four match options (`postGameBeginEvent`,
   `Network.java:831-867`).
7. Each machine loads the island from its own files by the map id. The props
   come from the map data (`Island.java:756`), so they are equal on all
   machines. During the load each machine sends code 31 one time each second
   (`Game_Loop.java:40-47`, `582-598`).
8. The host puts the cannons and chests in position and selects the first player
   at random. It sends code 1 for each cannon, code 18 for each chest, and then
   code 10 (`broadcastMasterBegin`, `Game_Loop.java:51-94`). Code 1 also
   contains the wind, which stays the same for the full match, and the owner of
   each bot, which is the host. The host sends this data again at intervals of 4
   seconds until all players sent code 10 (`Game_Loop.java:341-352`).
9. A joiner that has all the start data sends code 10
   (`Game_Loop.java:566-578`). A joiner that gets no ping from the host for 60
   seconds leaves (`Game_Loop.java:601-608`, `Packet_Manager.java:516-519`).
10. Each machine waits until each cannon sent code 10 or is silent for 60
    seconds. Then the first turn starts (`clientMasterSync`,
    `Game_Loop.java:192-330`).

### Bots and a host that leaves

Bot logic runs only on the machine that owns the bot (`Cannon.java:371-382`).
When the owner goes out of the match, each machine gives the bots to a human who
is active (`passBotsToNextPlayer`, `Game_Loop.java:612-625`, called from
`Cannon.java:1103`).

After the start, the host has only two tasks in the packet handler. It rejects a
late join with code 15, and it answers code 13, which no code sends
(`Packet_Manager.java:115-131`). The game code thus lets a match continue after
the host goes out. The session options of the native library are not in the
source, so this is an inference from the game code.

### Rules for a silent player

- An aim packet resets a clock for its sender (`Cannon.java:1277-1278`). When
  the clock of a human reaches 25 seconds, the machine sends code 7 with the
  value -3 for that player, and all machines remove the cannon
  (`Cannon.java:1614-1629`, `Packet_Manager.java:365-380`). The aim packets are
  thus also the heartbeat.
- A machine that receives no packet at all for 20 seconds shows "Connection
  Lost!" and ends its match, if more than one human is in the match
  (`Packet_Manager.java:547-561`).
- A removed player cannot come back. After the start the host rejects each join
  (`Network.java:350-356`).

### Packet codes

The names come from `Global.java:33-65`. "PM" is `Packet_Manager.java`.

| Code | Name in the source | Sender | Effect on a receiver | Handler | Send sites |
| --- | --- | --- | --- | --- | --- |
| 0 | `BEGIN_GAME` | Host | Make cannons and chests from the options | PM 133 | `Network.java:866` |
| 1 | `BROADCAST_BEGIN_LOCATION` | Host | Set the start data of one cannon, and the wind | PM 191 | `Game_Loop.java:74`, PM 128 |
| 3 | `FIRE` | Owner | Start a display copy of the shot | PM 206 | `Cannon.java:1604` |
| 4 | `SWITCH_TURN` | Current player | Go to the next player | PM 210 | `Cannon.java:292`, `Timer.java:52`, PM 252, 275, 300, 331, 361, 389 |
| 5 | `CRATER` | Shooter | Lower the terrain | PM 216 | `Weapon.java:541`, `656`, `741`, `886`, `1013` |
| 6 | `MOLEHILL` | Shooter or owner | Lift the terrain | PM 224 | `Weapon.java:494`, `602`, `Cannon.java:364` |
| 7 | `DEATH` | Shooter, victim or any machine. The first value gives the cause: 1 hit, -1 forfeit, -2 water, -3 silent, -10 barrel. | Kill the cannon, show the message, give cash to the killer, examine the win condition | PM 232 | `Weapon.java:1054`, `1116`, `Cannon.java:1230`, `1626`, `Prop.java:353`, `HUD.java:497`, `923`, `Network.java:1197` |
| 9 | `ORIENT_CANNON` | Not used as a `Packet`. The aim goes as a `PacketSmall`. | Turn the remote cannon | PM 533 | `Cannon.java:144` |
| 10 | `GAME_SETUP_COMPLETE` | Each machine | Record that the setup of the sender is complete | PM 513 | `Game_Loop.java:93`, `577` |
| 11 | `ASSIGN_ID` | Host | The named joiner keeps the slot and the team | PM 180 | `Network.java:339`, PM 60 |
| 12 | `CONFIRM_ID` | Joiner | The host records the check-in | PM 31 | PM 189 |
| 13 | `REREQUEST_BEGIN_LOCATION` | No send site | The host sends code 1 again | PM 118 | None |
| 14 | `REJECT_ALL_CLIENTS` | Host | All joiners leave | PM 154 | `Network.java:1074` |
| 15 | `REJECT_THIS_CLIENT` | Host | The named joiner leaves | PM 166 | `Network.java:347`, `355`, `839`, `Menu_Lobby_Screen.java:892` |
| 16 | `REMOVE_FROM_JOIN_LIST` | Joiner | The host makes the slot free | PM 35 | `Menu_Lobby_Screen.java:1225` |
| 17 | `RECEIVE_PLAYER_LIST` | Host | Show one line of the player list | PM 178 | `Menu_Lobby_Screen.java:1771` |
| 18 | `BROADCAST_CHEST_LOCATION` | Host | Set one chest | PM 193 | `Game_Loop.java:86` |
| 19 | `DESTROY_CHEST` | Shooter | Remove the chest, or move it when the flag is set | PM 451 | `Chest.java:65`, `74` |
| 20 | `X_SHOT` | Shooter | Cut a groove between two points | PM 459 | `Weapon.java:135` |
| 21 | `TNT` | Shooter | Add a barrel | PM 463 | `Weapon.java:951` |
| 22 | `INGAME_CHAT` | Any player | Show the line. Team lines go to all machines, and the receiver hides the lines of other teams. | PM 197 | `Chat.java:110`, `214` |
| 23 | `RESPAWN` | Owner | Move the cannon to its new position | PM 481 | `Cannon.java:130`, `1051` |
| 24 | `UPDATE_CASH` | Owner | Set the cash of the sender | PM 486 | `Cannon.java:1380` |
| 25 | `TELEPORT` | Owner | Move the cannon with the effect | PM 494 | `Cannon.java:1032`, `1157` |
| 26 | `DESTROY_PROP` | Shooter | Destroy one prop by its index | PM 500 | `Weapon.java:1087`, `1158` |
| 27 | `CONFIRM_GAME` | Joiner | The host records the confirmation. The sender writes its value to `Z2`, and the handler reads `Var2`. | PM 88 | `Network.java:1312` |
| 28 | `SWAP_TEAM` | Joiner | The host changes the team, and keeps two teams with members | PM 92 | `Network.java:446` |
| 29 | `NOTIFY_JOIN` | Joiner | The host gives a slot or rejects | PM 29, 115 | `Network.java:1153` |
| 30 | `SWITCH_TURNDISCONNECT` | No send site | No handler | None | None |
| 31 | `KEEPCLIENTALIVE` | Each machine during the load | Reset the load clock of the sender | PM 516 | `Game_Loop.java:46`, `361`, `587`, `598` |
| 32 | `SWAP_COLOR` | Joiner | The host changes the color | PM 111 | `Network.java:473` |
| 33 | `HIDE_WEAPON` | Shooter | Hide the display copy of the shot | PM 504 | `Weapon.java:368` |
| 34 | `AUTOTIMEOUT` | A joiner that leaves during the load | Record the sender as timed out | PM 525 | `Network.java:1204` |

### What the 2002 code does not have

- No check of a packet before use. The handler uses the id as an array index
  (`Packet_Manager.java:205`), and it takes the dimensions of a crater from the
  packet (`Packet_Manager.java:216-223`).
- No check of the sender. Code 4 from any other player moves the turn
  (`Packet_Manager.java:210-213`). A chat line contains the name of its speaker
  as text (`Chat.java:102`).
- No repair. If two machines disagree on the terrain, they stay different until
  the match ends.
- A removed player cannot come back, and there is no pause.
- No version in a packet.
- No encryption in the game code.

## The web port today

- The port has no network code. A click on an online button of the menu shows
  the text "The 2002 online services are gone - Single Player works!"
  (`web/src/ui/menu_scene.gd`).
- A match is one object, `GameController`, with one human in slot 0 and bots in
  the other slots. Each 2002 result is one function: `launch`,
  `projectile_died`, `switch_players`, `kill`, `collect_chest`, `destroy_prop`
  and `plant_tnt` in `web/src/game_controller.gd`, `crater`, `molehill` and
  `groove` in `web/src/terrain.gd`, and `fire`, `place` and `player_teleport` in
  `web/src/cannon.gd`.
- A shot has no `Local` flag. `web/src/projectile.gd` applies each result where
  it flies.
- The controls and the HUD follow "the first human" (`local_human` and
  `controlled_cannon` in `web/src/game_controller.gd`). `begin_turn` has a
  branch for more than one human.
- The terrain is 96 by 96 heights in a 32-bit array (`target` in
  `web/src/terrain.gd`), which is 36,864 bytes.
- The game steps by frame time, in 1 to 5 steps for each frame (`update` in
  `web/src/game_controller.gd`), as the 2002 game did. One global random
  generator supplies the game logic and the effects, in more than 190 lines of
  code.
- The port has no teams. `docs/plans/team-play.md` has that plan, and it names
  files of the Swift port.
- The page script has a bridge between the page and the game (`CannonballsHost`
  in `web/shell/shell.html`).

## Design

### Sync model

| Model | Data on the network | Result for this project |
| --- | --- | --- |
| A. The 2002 model | Inputs for display, and results as facts from their owner | It is the source model. Equal arithmetic on two machines is not necessary. With a slow network a result only comes after a longer time. A player can send incorrect results for their own cannon. |
| B. One authority | Inputs to one machine, and state from it | It stops incorrect results. A state stream from a host is necessary, or a copy of the game on a server. The match ends when the authority goes out. It has no 2002 counterpart. |
| C. Lockstep | Inputs only | It has the minimum traffic. Equal inputs must give equal results on each device. A fixed step and one seeded generator for game logic only are necessary. The port steps by frame time, as 2002 did. |

Model A is the recommendation. It follows the source, and each in-game code has
a function in the port. A turn game also tolerates a result that comes one
second after the shot. The trust that the model puts in each player is correct
for friends.

One fact makes model C easier. All players have the same WebAssembly code, so
equal arithmetic is easier here than between two native ports. This was not
tested.

These additions to model A are necessary. All are OURS.

1. A check of each packet before use. See "Hostile input and incorrect results".
2. A digest of the game state at each turn switch: a hash of the terrain target
   heights, the cannon positions, the cash, the chests and the props. The
   machines compare digests. On a difference, the machine of the current player
   sends a snapshot. The sequence of two packets from two senders can be
   different between machines, and `molehill` clamps its result, so a different
   sequence can give different heights.
3. A snapshot of the full match state, for the repair and for a player who comes
   back. The terrain part is 36,864 bytes before compression.
4. A protocol number in the first message.
5. An "away" state. See "Away, lost and back".

The wire format is OURS. Positions must travel as 64-bit numbers, because
GDScript holds 64-bit numbers and a 32-bit copy gives the receivers a different
crater position than the sender has.

### Transport interface

The game talks to one small interface (OURS), and each route below is one
implementation of it.

- `join(room, name)` and `leave()`
- `send(bytes, reliable)`, to all members of the room
- `poll()`, which gives the received messages with the id of their sender
- `members()`, with a state for each member: present, away or lost

The interface must keep the sequence of the reliable messages of one sender. It
must give the id of the sender itself, so that a packet cannot claim a different
sender. One sequence for all senders is not necessary, because the digest finds
the cases where the sequence was important.

### Transport routes

| Route | First contact | Path of the game data | Server of the project | State |
| --- | --- | --- | --- | --- |
| a. One device | None | None | No | OURS mode with no network |
| b. Codes by hand | The players copy one offer and one answer | WebRTC, direct | No | Test passed on one machine |
| c. Borrowed signaling | Public relays, through the Trystero library | WebRTC mesh, direct | No | Test passed on one machine |
| d. Public relays transmit the game | The same relays | The relays | No | Not tested |
| e. Relay of the project | A WebSocket relay | The relay | Yes | Not tested |

**Route a** is a second human on the same device. The 2002 game has no such
mode, so it is OURS. The "Human" selection in the player slots of the menu is
necessary, and no network code. The game has no secret data on the screen, so
the players can share one display. It is the only route that is sure to work
with no internet. Route b can work on one local network with no internet, which
was not tested with two devices.

**Route b** makes a WebRTC connection from two text strings. In the test, an
offer was 715 to 1,109 characters and an answer was 714 to 1,108 characters.
Compression made an offer 474 to 594 bytes. The channel opened in 0.3 to 0.5
seconds, with the two pages on one machine. Only the host must trade strings
with each joiner, because the host can then send the strings between the
joiners. On one local network no third party is necessary. For internet play a
STUN server is necessary, and public ones are free. The procedure is slow for
the players: the answer must go back to the host through a chat application or a
QR code. This route is the reserve for a time when the public relays do not
work.

**Route c** uses [Trystero](https://github.com/dmotz/trystero) (MIT license,
release 0.27.0 on 2026-11-11). The library finds the other players through
public relays, and then the game data goes direct between the browsers.

- The default is the public Nostr relay network. The library has 30 relay
  addresses and connects to 5 at a time. It can also use public MQTT brokers,
  BitTorrent trackers, or a relay that the project operates.
- The library encrypts the signaling data. A room password derives the key, so
  the relay operators cannot read the handshake or join the room.
- Each user has a key pair, and the library keeps it in IndexedDB. A room can
  have a maximum number of users.
- In the test, two local files joined a room with a password in 1.2 to 2.0
  seconds and sent a message. Each pair of the three engines also passed.
- The library documentation estimates that a TURN relay is necessary for 10 to
  15 percent of connections. The library gives the error code
  `peer-connect-failed` when a pair cannot connect, and it can use a TURN
  service. This project has no measurement of that rate.
- The library documentation gives a size of approximately 46 kB after Brotli
  compression.
- A mesh of 8 players has 28 connections, 7 for each player.

PeerJS is a known alternative. Its last release was 1.5.5 on 2025-06-07,
approximately 18 months before this document, so it was not examined.

**Route d** sends the game packets through the same public relays, encrypted
with a key from the room code. WebRTC is not necessary, so the route works where
WebRTC is blocked. The aim packets must become less frequent, because 8 players
send 40 each second at the 2002 rate. The limits of the public relays are not
known. If this route is necessary, it is the fallback for one pair that cannot
connect.

**Route e** is a relay of the project, for example a Cloudflare Worker with one
Durable Object for each room. It gives one sequence for all packets, the id of
each sender, a list of open games, a location for the last snapshot, and no IP
address of one player on the device of another. It costs an account and upkeep,
and it has a quota. On the free plan, the published limits are 100,000 requests
and 13,000 GB-s of duration each day, and 20 incoming WebSocket messages count
as one request.

- An object is billed for 128 MB. 13,000 GB-s is thus 101,562 seconds, or
  approximately 28 hours of open rooms each day while messages flow.
- A room of 8 players at the 2002 aim rate sends 144,000 messages each hour,
  which is 7,200 requests. The request limit is thus approximately 14 hours of
  such rooms each day.
- A TURN service has the same property as a relay. The Cloudflare price is $0.05
  for each GB after a free 1,000 GB, and the credentials come from a server that
  holds a secret key.

All routes with a third party can share one safety measure. The page reads a
small file from the project site that contains the relay addresses, and it uses
the addresses in the build if the file does not come. GitHub Pages sends the
header `access-control-allow-origin: *`, so a local file can read it. The
project can then change relays with no new build.

### Where the network code runs

The transport and the heartbeat run in the page script. The session logic and
the packet code run in GDScript, which reads a queue of received messages one
time each frame through `CannonballsHost`.

The cause is the pause. The engine stops in a hidden tab, and the page script
continues to get network data. MDN says that tabs with WebSocket or WebRTC
connections "go unthrottled in order to avoid closing these connections timing
out". Chrome documents that a hidden page with an open `RTCDataChannel` has its
timers examined one time each second, and not one time each minute.

The Godot web export has its own WebRTC classes. They are not the
recommendation, because the engine loop is necessary for them, and because
Trystero is a page library. The Godot RPC layer is also not the recommendation.
Explicit packet codes keep a direct map to the source.

### Rooms, invites and names

- A room code is a random string (OURS) with two parts: one for the room name
  and one for the room password. A relay sees a hash of the room name, so the
  password must not come from the same characters. The length is an open item: a
  link can hold a long code, and a typed code must be short.
- An invite is the address of the hosted page with the code after `#`. The
  browser does not send that part to the web server. The shell reads options
  after `#`. A local file has no address to share, so its join screen accepts a
  typed code.
- A player types a name in the menu, as today. The id from the transport is the
  key of a player (OURS). The 2002 rule stays: the host rejects a second player
  with the same name.
- The host screen is the settings screen of today, with the joiners in the
  slots. The joiner screen shows the player list from code 17.
- A directory is necessary for a list of open games for strangers. Route e gives
  one. A shared room on the public relays can give one with less control.
- The 2002 accounts and leaderboard are not in the plan. The 2002 leaderboard
  trusted the numbers of each client. Model B or C is necessary for a ranking.

### Away, lost and back

A member has one of three states (OURS): present, away (the page is hidden and
its heartbeat arrives) or lost (no heartbeat).

1. When the page becomes hidden, the page script sends "away" immediately. Then
   it sends a heartbeat at an interval of some seconds. When the page shows
   again, it sends "back".
2. The other machines do not start the 25 second rule for an away player. This
   is different from 2002, where a silent player is removed.
3. In 2002 the turn clock runs on the machine of the current player
   (`Timer.java:48-54`), and that machine is the one that stopped. If the
   current player is away for longer than a grace time, the present player with
   the lowest number sends the turn switch for them. Code 30 has a name for this
   and no use in the source.
4. A shot in flight waits for its owner. The copies on the other machines change
   no state.
5. A lost player gets the 2002 rule: after 25 seconds a machine sends code 7
   with -3. In a mesh, one bad connection between two players can remove a
   player that all other players continue to hear. A protection against this is
   an open item.
6. A player who comes back before the removal gets a snapshot and keeps the
   slot. The key pair of the transport identifies the player after a reload. A
   player who comes back after the removal can see the match as a spectator.

### Builds that do not match

The first message contains a protocol number and the build date (OURS). The
protocol number changes when a packet changes, or when code changes that the
digest uses. Two builds with the same protocol number can play.

When the numbers are different, the player with the older build sees what to do:
reload the page, or download the new file. The installed app gets the new page
at its next load.

### Hostile input and incorrect results

Each message from the network is data from a stranger, also in a room of
friends. These rules are OURS.

1. Decode with a fixed layout. Do not use a decoder that can make objects or run
   code.
2. Examine each field against the 2002 tables: the player id, the weapon index,
   the prop and chest index, and the sizes of a crater or molehill, which must
   be a pair that the source uses.
3. Examine the sender. The slot comes from the transport id. Shot results are
   permitted only from the current player or from the owner of the current bot.
   A death in water or from a barrel is permitted only from the owner of the
   victim. The loopback tests must record each 2002 path before these rules go
   on.
4. Set limits for the rate and the size of messages, and for the length of a
   name and of a chat line.
5. Get the speaker of a chat line from the slot of the sender.

Model A lets a changed client send incorrect results for its own cannon, for
example a hit or a cash value. Each unchanged client has data to compare. It
flies its own copy of each shot, and it can calculate the cash of each player
from the events that it sees. A difference larger than a tolerance can show a
message. Measurements are necessary for the tolerance, because the copies step
by frame time. These checks are sufficient for friends. Model B or C is
necessary for a ranking between strangers.

### Privacy

- A direct WebRTC connection shows the IP address of each player to the other
  players in the room. The 2002 game did the same: the lobby gave the IP address
  of the host to each joiner (`Network.java:690-692`).
- The public relays see the IP address of each player and a hashed room topic.
  They do not see the handshake or the game data.
- A relay or a TURN service hides the addresses between players. Its operator
  then sees them.
- The game asks for no account. The only personal data is the name that the
  player types.
- A mute and a word filter are necessary for text from strangers. The 2002 lobby
  had the two (`Network.java:807-808`).

## Sequence of work

Each step can ship alone.

1. Do the tests of the next section. They cost hours, and their results can
   change this plan.
2. Make the session core, the packet code and a loopback transport in GDScript.
   A `--nettest` option runs 2 to 8 sessions in one process, with bots in the
   role of remote humans, so that each 2002 code goes through the loopback. The
   port must get a `Local` flag on a shot, an owner for each bot, and controls
   that follow one local slot. The single player match then runs through the
   session object, as it did in 2002.
3. Add route a, if the owner wants the mode. Step 2 is not necessary for it.
4. Add the page transport with route c, the screens to make and to join a room,
   the room code, the invite link and the away state. This step is for friends.
   The build shows, on the device, the connect time and the pairs that do not
   connect. It sends no report.
5. Read the counts. Then select: a TURN service, route d, or route e.
6. For strangers, add the list of open games, the mute, the filter and the
   checks of results.

Team play (`docs/plans/team-play.md`) is a different task. Online play can ship
with the team option at "NA".

## Tests before a build

1. Two different networks, for example a home network and a phone hotspot. Count
   the pairs that connect with STUN only, for desktop and phone, in Chrome,
   Firefox and Safari. A small test page that a phone can open is necessary for
   this.
2. A hidden tab and a locked phone. Record if the channel stays open, if the
   heartbeat arrives, how long the browser keeps the page, and what occurs when
   the player comes back.
3. Safari itself on macOS and iOS, for each item above. The headless WebKit
   engine is not Safari.
4. One room on the public relays for one hour. Record each closed connection and
   each rate limit.
5. The library in the one-file build. Record the size and the load time.
6. The storage of a local file after the browser stops and starts again, in the
   browsers that players use. The key pair of a player is there.

## Verification of a build

- The loopback suite: each code goes through, the digests are equal at each turn
  switch, and a recorded packet stream gives the same final state.
- A `net` mode in `web/tools/web_uitest.py`: two headless pages and a relay on
  the test machine, so that the tests use no public network.
- A soak run: bots in two pages for many matches, with no digest difference and
  no stuck turn. The stuck turn fault of December 2026 occurred in 1 of 54
  matches, so a small number of matches does not show such a fault.
- A fuzz run: random bytes and out-of-range fields into the decoder cause no
  exception and no state change.
- All of the above in Chromium, Firefox and WebKit.

## Facts checked on 2026-12-19

| Fact | Source |
| --- | --- |
| The web export supports only HTTP, WebSocket client and WebRTC. The browser pauses the project in a tab that is not active. | [Godot manual, Exporting for the Web](https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html) |
| The WebRTC classes "are available automatically in HTML5", and a plugin is necessary on native platforms. | [Godot manual, WebRTC](https://docs.godotengine.org/en/stable/tutorials/networking/webrtc.html) |
| Background tabs get no animation frames and slower timers. Tabs with WebSocket or WebRTC connections do not get the timer budget limit. | [MDN, Page Visibility API](https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API) |
| A hidden page with an open `RTCDataChannel` has timers one time each second. Without WebRTC, after 5 minutes hidden, a chain of timers runs one time each minute. | [Chrome for Developers, timer throttling in Chrome 88](https://developer.chrome.com/blog/timer-throttling-in-chrome-88) |
| Trystero: release 0.27.0 on 2026-11-11, MIT license, relay strategies, encryption, identity, TURN option, size, and the 10 to 15 percent estimate | [README](https://github.com/dmotz/trystero), [signaling](https://github.com/dmotz/trystero/blob/main/docs/signaling.md), [identity](https://github.com/dmotz/trystero/blob/main/docs/identity.md), [troubleshooting](https://github.com/dmotz/trystero/blob/main/docs/troubleshooting.md) |
| Durable Objects limits of the free plan, and the 20 to 1 rule for WebSocket messages | [Cloudflare, Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/) |
| TURN price, the free 1,000 GB, and the free STUN service | [Cloudflare, Realtime TURN FAQ](https://developers.cloudflare.com/realtime/turn/faq/) |
| GitHub Pages sends `access-control-allow-origin: *`. | Response headers of a GitHub Pages site |
| Two local files connect with one offer and one answer in Chromium, Firefox and WebKit. | Test: headless engines of Playwright, two pages on one machine, with and without a STUN server |
| Trystero 0.27.0 works from two local files, in each engine and in each pair of engines. | Test: the same engines, default public relays, a room password |
| `localStorage` and IndexedDB of a local file stay after a reload, and all local files share them. `BroadcastChannel` between local files works in Chromium and Firefox, and not in WebKit. | Test: the same engines |

These tests used one machine on one network. They show that the software path
works. They show nothing about two networks, about phones, or about Safari
itself.

## Facts not checked

- The rate of pairs that cannot connect with STUN only.
- Safari itself on macOS and iOS, and all phone browsers.
- What a browser does to the page and its connections when the tab is hidden or
  the phone is locked.
- The limits and the lifetime of the public relays.
- The size and the load time of the library in the one-file build.
- The time from a reload to a playable match, which sets the time limit to come
  back.
- If equal WebAssembly code gives equal game results on two devices.
- If a QR code is practical for an offer.
- The session options of the 2002 native library, which the source does not
  contain.

## Open decisions

1. The first audience: friends who share a link, or strangers who find open
   games. The recommendation is friends, because route c then has no server and
   no checks of results.
2. Route a, the second human on one device. It is OURS and cheap. Decide if it
   ships, and if it ships before the online work.
3. The away rule. The plan above keeps an away player in the match. The strict
   2002 rule removes a player who is silent for 25 seconds.
4. The grace time for an away player on their turn, and the time limit to come
   back.
5. Third parties. Route c uses public relays that the project does not control.
   Route e uses an account that the project must keep.
6. Chat between strangers: with a filter and a mute, or not at all at first.
7. The location of the test page for the tests on two networks.
