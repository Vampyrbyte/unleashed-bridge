# Bridge test slice 19_respawn.py --- a death in single-player: the game's respawn, asked by the client ------
# A single-player player who dies with our client connected stands as a spectator (puppet.lua,
# on_pre_player_died): the game stands still, `dead` says left 0, and the client's Respawn asks the game
# for its own respawn. The corpse is the player's. Without a client the game's window is left alone.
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
SPECTATOR = g.defines.controllers.spectator
CHARACTER = g.defines.controllers.character


def die(entity):
    """The death as the game raises it: on_pre_player_died, on_entity_died, then the character goes."""
    F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
    F["raise"]("on_entity_died", lua.table_from({"entity": entity}))
    entity.destroy()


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

# --- the death: a spectator, `dead` with left 0 and the place on the next tick ------------------------
sp_char.teleport(lua.table_from({"x": 30, "y": 30}))
die(sp_char)
msgs = take()
tick(1)
msgs += take()
dead = of_type(msgs, "dead")
check(dead and dead[0]["left"] == 0 and dead[0]["x"] == fixed(30) and dead[0]["y"] == fixed(30),
      f"a death with the client: dead on the next tick, left 0, where it died: {dead[:1]}")
check(F.player.controller_type == SPECTATOR and F.player.character is None,
      "the player is a spectator with no character (the game stands still)")
check(g.storage.f3d_fallen and g.storage.f3d_fallen.index == 1 and g.storage.f3d_fallen.asked is False,
      f"the death is kept for the respawn: {g.storage.f3d_fallen}")
check(g.storage.f3d.respawn is None, "the bridge makes no character of its own (its own respawn timer stays unset)")

# However long it takes, the bridge doesn't make a character for a spectator, and says it is dead. The
# client says hello every second (as the real one does), so it stays connected.
seen_dead = []
for _ in range(20):
    send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "pn": "player", "rs": 1})
    tick(60)
    seen_dead += of_type(take(), "dead")
check(seen_dead and all(d["left"] == 0 for d in seen_dead) and g.storage.f3d.puppet is None
      and g.storage.f3d.respawn is None and F.player.character is None and g.F_characters(F.surface) == 0,
      f"waiting as a spectator: no character made by the bridge in 1200 ticks, always left 0: {seen_dead[:1]}")

# --- the client's Respawn: the game respawns the player, once --------------------------------------
asks_before = F.respawn_asks or 0
send({"t": "respawn"})
send({"t": "respawn"})  # a second press asks nothing more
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
send({"t": "hello", "v": 1, "sid": "s2", "w": 1})
tick(4)
take()
F["raise"]("on_pre_player_died", lua.table_from({"player_index": 1}))
check(g.storage.f3d_fallen is None and g.storage.f3d.puppet is not None,
      "multiplayer: on_pre_player_died does nothing; the character stays the bridge's to play")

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
