# Bridge test slice 19_respawn.py --- a death in single-player: the game's respawn, asked by the client ------
# A single-player player who dies with our client connected (one that says `rs`) is made a spectator
# (puppet.lua, on_pre_player_died), and the game's own respawn countdown runs as a safety net: the
# client's Respawn button sets it to 1, so the game respawns the player at once. `dead` says left 0 all
# the while. The corpse is the player's. Without a client, or with one that has no button, the game's
# own window is left alone.
fresh_world(multiplayer=False)
sp_char = spawn("character", 0.5, 0.5, force="player")
F.make_player(sp_char)
lua.execute("""
function F_characters(surface)
  local n = 0
  for _, e in ipairs(surface.entities) do
    if e.valid and e.type == "character" then n = n + 1 end
  end
  return n
end
""")
CHARACTER = g.defines.controllers.character
GHOST = g.defines.controllers.ghost
SPECTATOR = g.defines.controllers.spectator
EDITOR = g.defines.controllers.editor
DEAD_EVERY = 30  # `dead` is repeated this often
FALLEN_TICKS = 36000


def die(entity):
    """The death as the game raises it: on_pre_player_died, on_entity_died, then the character goes."""
    F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
    F["raise"]("on_entity_died", lua.table_from({"entity": entity}))
    entity.destroy()


def logged_refusals():
    return [p for p in F.printed.values() if "refused ticks_to_respawn" in str(p)]


# Without a client: nothing changes, the game's own window stays.
F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
check(g.storage.f3d_fallen is None and F.player.controller_type == CHARACTER,
      "no client: on_pre_player_died changes nothing (the game shows its own window)")

send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "pn": "player", "rs": 1})
tick(4)
take()
check(g.storage.f3d.puppet is not None and g.storage.f3d.puppet.unit_number == sp_char.unit_number,
      "single-player: the client plays the player's character")
tick(3)
check(not of_type(take(), "dead"), "a living character says nothing dead")

# --- the death: the countdown is there on the tick after it, `dead` says left 0 -----------------------
sp_char.teleport(lua.table_from({"x": 30, "y": 30}))
die(sp_char)
msgs = take()
tick(1)
msgs += take()
dead = of_type(msgs, "dead")
check(dead and dead[0]["left"] == 0 and dead[0]["x"] == fixed(30) and dead[0]["y"] == fixed(30),
      f"a death with the client: dead on the next tick, left 0, where it died: {dead[:1]}")
check(F.player.character is None and F.player.ticks_to_respawn == FALLEN_TICKS and F.player.controller_type == GHOST,
      f"the countdown runs on the tick after the death (10 minutes), the controller is ghost: {F.player.ticks_to_respawn}")
check(g.storage.f3d_fallen and g.storage.f3d_fallen.index == 1, f"the death is kept for the respawn: {g.storage.f3d_fallen}")
check(g.storage.f3d.respawn is None, "the bridge makes no character of its own (its own respawn timer stays unset)")

# However long it takes, the bridge doesn't make a character for a player who is down, and says it is dead.
# The client says hello every second (as the real one does), so it stays connected.
seen_dead = []
for _ in range(20):
    send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "pn": "player", "rs": 1})
    tick(60)
    seen_dead += of_type(take(), "dead")
check(seen_dead and all(d["left"] == 0 for d in seen_dead) and not (g.storage.f3d.puppet and g.storage.f3d.puppet.valid)
      and g.storage.f3d.respawn is None and F.player.character is None and g.F_characters(F.surface) == 0,
      f"waiting: no character made by the bridge in 1200 ticks, always left 0: {seen_dead[:1]}")

# --- the client's Respawn: the countdown is cut to 1, two presses ask once -------------------------
asks_before = F.respawn_asks or 0
send({"t": "respawn"})
send({"t": "respawn"})  # a second press finds the countdown at 1 already, and writes nothing
tick(2)
msgs = take()
new = F.player.character
check(new is not None and new.valid and new.unit_number != sp_char.unit_number
      and new.position.x == 0 and new.position.y == 0,
      f"respawn: the game gives the player a new character at the force's spawn: {new}")
check((F.respawn_asks or 0) - asks_before == 1, f"respawn: asked of the game once, not per press: {(F.respawn_asks or 0) - asks_before}")
welcome = of_type(msgs, "welcome")
check(welcome and welcome[-1]["u"] == new.unit_number and welcome[-1]["x"] == 0,
      f"respawn: a new welcome names the new character: {welcome[-1:]}")
check(g.storage.f3d_fallen is None and g.storage.f3d.puppet.unit_number == new.unit_number,
      "respawn: the spectator's record is cleared, and the client plays the new character")
check(not of_type(msgs, "dead"), "respawn: nothing dead once the character is back")

# --- a refused write is logged once per death, however often it fails; the next press works ---------
# Refused from before the death: the safety net's write fails on every tick, and two presses fail too.
F.refuse_respawn_writes = True
die(new)
tick(3)
take()
send({"t": "respawn"})
send({"t": "respawn"})
tick(3)
take()
check(F.player.character is None and g.storage.f3d_fallen is not None and len(logged_refusals()) == 1,
      f"refused writes (the net on every tick, two presses): nothing happens, logged once: {len(logged_refusals())}")
F.refuse_respawn_writes = False
send({"t": "respawn"})
tick(2)
take()
check(F.player.character is not None and F.player.character.valid and g.storage.f3d_fallen is None,
      "the next press asks again, and the respawn works")
new = F.player.character

# --- another controller (an editor, say) while down: nothing is written, the countdown comes back as a
# spectator again ---------------------------------------------------------------------------------
die(new)
F.force_controller(EDITOR)
writes_before = F.respawn_asks or 0
tick(3)
send({"t": "respawn"})
tick(2)
take()
check(F.player.ticks_to_respawn is None and (F.respawn_asks or 0) == writes_before and F.player.character is None
      and g.storage.f3d_fallen is not None,
      "in an editor: no countdown is written, a press writes nothing, and the record waits")
F.force_controller(SPECTATOR)
tick(1)
take()
check(F.player.ticks_to_respawn == FALLEN_TICKS and F.player.controller_type == GHOST,
      f"back as a spectator: the countdown comes ({F.player.ticks_to_respawn}), the controller is ghost")
send({"t": "respawn"})
tick(2)
take()
new = F.player.character
check(new is not None and new.valid and g.storage.f3d_fallen is None, "and the respawn works from there")

# --- the remote view open while down: still down underneath, so the button works --------------------
die(new)
tick(1)
take()
F.remote_view(True)
tick(DEAD_EVERY)
waits = [m for m in take() if m["t"] == "dead"]
check(waits and all(m["left"] == 0 for m in waits), f"in the remote view: `left` stays 0 ({waits})")
send({"t": "respawn"})
tick(2)
F.remote_view(False)
take()
new = F.player.character
check(new is not None and new.valid and g.storage.f3d_fallen is None, "in the remote view: the button respawns")

# --- a second death: the corpse is the player's ----------------------------------------------------
new.teleport(lua.table_from({"x": 20, "y": 20}))
die(new)
corpse = spawn("character-corpse", 20.5, 20.5)
far = spawn("character-corpse", 26.5, 26.5)
F["raise"]("on_post_entity_died", lua.table_from({
    "prototype": g.prototypes.entity["character"], "position": lua.table_from({"x": 20.4, "y": 20.4}),
    "surface_index": 1, "corpses": lua.table_from([])}))
check(corpse.character_corpse_player_index == 1,
      f"the corpse is the player's (its index is {corpse.character_corpse_player_index})")
check(far.character_corpse_player_index == 65536, "a corpse further than 2 tiles away is left as it was")
tick(1)
take()
send({"t": "respawn"})
tick(2)
take()
check(F.player.character is not None and g.storage.f3d_fallen is None, "the second respawn works too")

# --- a client that goes away while dead: the player respawns without it ----------------------------
new = F.player.character
die(new)
tick(1)
take()
send({"t": "bye"})
tick(4)
check(g.storage.f3d.client is None and g.storage.f3d_fallen is None and F.player.character is not None
      and F.player.character.valid and F.player.character.unit_number != new.unit_number,
      "a client gone while dead: the bridge asks for the respawn, and the player has a character again")

# --- the countdown runs out by itself: one respawn, with the client saying hello and never pressing ---
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "pn": "player", "rs": 1})
tick(4)
take()
alone = F.player.character
asks_before = F.respawn_asks or 0
alone.teleport(lua.table_from({"x": 15, "y": 15}))
die(alone)
tick(1)
take()
for _ in range(FALLEN_TICKS // 300):
    send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "pn": "player", "rs": 1})
    tick(300)
    take()
check(F.player.character is not None and F.player.character.valid and F.player.character.unit_number != alone.unit_number
      and g.storage.f3d_fallen is None and (F.respawn_asks or 0) - asks_before == 1,
      f"the countdown runs out by itself: one respawn, one write of the countdown: {(F.respawn_asks or 0) - asks_before}")

# --- a second surface: a client that connects while dead gets that surface and the place ----------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "pn": "player", "rs": 1})
tick(4)
take()
surf2 = F.make_surface(2, "vulcanus")
alive = F.player.character
alive.teleport(lua.table_from({"x": 30, "y": 30}), surf2)
die(alive)
tick(1)
take()
# A new session (another Zenith on the same port) takes the seat: it gets a welcome, as a connect does.
send({"t": "hello", "v": 1, "sid": "s-again", "w": 1, "pn": "player", "rs": 1})
tick(40)  # the handshake's stages a tick, then the per-tick steps (dead among them)
msgs = take()
welcome = of_type(msgs, "welcome")
dead = of_type(msgs, "dead")
check(welcome and welcome[-1]["si"] == 2 and welcome[-1]["u"] == 0,
      f"dead on a second surface: the welcome is that surface, with no character: {welcome[-1:]}")
check(dead and dead[-1]["left"] == 0 and dead[-1]["x"] == fixed(30) and dead[-1]["y"] == fixed(30),
      f"dead on a second surface: dead with the place: {dead[-1:]}")
send({"t": "respawn"})
tick(2)
take()
check(F.player.character is not None and g.storage.f3d_fallen is None, "and it respawns from the client's button")

# --- the multiplayer game is as before -----------------------------------------------------------
fresh_world(multiplayer=True)
mp_char = spawn("character", 0.5, 0.5, force="player")
F.make_player(mp_char)
send({"t": "hello", "v": 1, "sid": "s2", "w": 1, "rs": 1})
tick(4)
take()
F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
check(g.storage.f3d_fallen is None and g.storage.f3d.puppet is not None,
      "multiplayer (with rs): on_pre_player_died does nothing; the character stays the bridge's to play")

# --- the game refuses the spectator: its own window, as before ------------------------------------
fresh_world(multiplayer=False)
ref_char = spawn("character", 0.5, 0.5, force="player")
F.make_player(ref_char)
send({"t": "hello", "v": 1, "sid": "s3", "w": 1, "pn": "player", "rs": 1})
tick(4)
take()
F.refuse_spectator = True
F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
check(g.storage.f3d_fallen is None and F.player.controller_type == CHARACTER,
      "set_controller refused: nothing is kept, the player stays a character (the game's window)")
F.refuse_spectator = False

# --- a client with no Respawn button (no `rs`): the game's window, as before ---------------------
fresh_world(multiplayer=False)
nb_char = spawn("character", 0.5, 0.5, force="player")
F.make_player(nb_char)
send({"t": "hello", "v": 1, "sid": "s4", "w": 1, "pn": "player"})
tick(4)
take()
nb_char.teleport(lua.table_from({"x": 30, "y": 30}))
F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
check(g.storage.f3d_fallen is None and F.player.controller_type == CHARACTER and g.storage.f3d.client.rs is False,
      "a client without rs: dying changes nothing (the game's window stays)")
F["raise"]("on_entity_died", lua.table_from({"entity": nb_char}))
nb_char.destroy()
tick(3)
check(g.storage.f3d_fallen is None and not (g.storage.f3d.puppet and g.storage.f3d.puppet.valid),
      "a client without rs: nothing is kept for a respawn, and the bridge makes no character")

# --- a spectator whose client is replaced by one with no Respawn button: the player respawns ------
fresh_world(multiplayer=False)
rp_char = spawn("character", 0.5, 0.5, force="player")
F.make_player(rp_char)
send({"t": "hello", "v": 1, "sid": "s5", "w": 1, "pn": "player", "rs": 1})
tick(4)
take()
rp_char.teleport(lua.table_from({"x": 30, "y": 30}))
F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
F["raise"]("on_entity_died", lua.table_from({"entity": rp_char}))
rp_char.destroy()
tick(1)
check(g.storage.f3d_fallen is not None and F.player.character is None, "with rs: the death waits for the Respawn button")
send({"t": "hello", "v": 1, "sid": "s6", "w": 1, "pn": "player"})
tick(3)
check(g.storage.f3d.client.sid == "s6" and g.storage.f3d_fallen is None and F.player.character is not None
      and F.player.character.valid, "replaced by a client with no rs: the player respawns")

# --- the client says goodbye between the death and its first tick: one respawn, none asked by a button -
fresh_world(multiplayer=False)
bye_char = spawn("character", 0.5, 0.5, force="player")
F.make_player(bye_char)
lua.execute("""
function F_characters(surface)
  local n = 0
  for _, e in ipairs(surface.entities) do
    if e.valid and e.type == "character" then n = n + 1 end
  end
  return n
end
""")
send({"t": "hello", "v": 1, "sid": "s7", "w": 1, "pn": "player", "rs": 1})
tick(4)
take()
bye_char.teleport(lua.table_from({"x": 30, "y": 30}))
die(bye_char)
send({"t": "bye"})
tick(2)  # the first tick asks, and the game respawns on the next
take()
check(g.storage.f3d.client is None and g.storage.f3d_fallen is None, "goodbye before the first tick: the record is gone")
new = F.player.character
check(new is not None and new.valid and new.unit_number != bye_char.unit_number and g.F_characters(F.surface) == 1,
      f"goodbye before the first tick: one respawn, one character: {g.F_characters(F.surface)}")
tick(FALLEN_TICKS)  # with no client nothing else runs: the countdown has run out by now
check(F.player.character.unit_number == new.unit_number and g.F_characters(F.surface) == 1,
      "and no second respawn comes when the countdown would have run out")
