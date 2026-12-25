# Bridge test slice 20_flip.py: H and V flip an entity as the game does (LuaEntity.flip, FP1): the direction
# reflected (V: 8 - d, H: 16 - d), the entity mirrored where its prototype mirrors (use_mirroring), a storage
# tank's 0 and 4 swapped, and a machine without a recipe not flipped at all (the message). One upd a flip.
# Single-player with a player: a flip through the bridge then has the player in it, as in the game (the game's
# window raises on_player_flipped_entity for it, too).
fresh_world(multiplayer=False)
F.make_player(spawn("character", 0.5, 0.5, force="player"))
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(45.5), "y": fixed(30.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(10)
take()


def id_of(name):
    return lua.eval('function(n) return package.loaded["scripts.registry"].entity_id(n) end')(name)


def flip(e, vertical):
    """One flip (V when `vertical`, else H) of `e` as the client sends it; the messages it caused."""
    send({"t": "flip", "u": e.unit_number, "p": id_of(e.name), "x": fixed(e.position.x), "y": fixed(e.position.y),
          "v": 1 if vertical else 0})
    tick(2)
    return take()


def upds(msgs, e):
    return [m["e"] for m in of_type(msgs, "upd") if m["e"][0] == e.unit_number]


def extra(rec):
    return rec[5] if len(rec) > 5 else {}


# An inserter facing east: V keeps it east (4 and 12 stay) and toggles the mirroring; H turns it to the
# opposite (east to west) and toggles the mirroring back.
ins = spawn("inserter", 40.5, 30.5, force="player", direction=4)
msgs = flip(ins, True)
check(ins.direction == 4 and ins.mirroring is True and len(upds(msgs, ins)) == 1 and extra(upds(msgs, ins)[0]).get("mr") == 1,
      f"V on an east inserter: east stays, mirrored, one upd with mr: dir {ins.direction}, {upds(msgs, ins)}")
msgs = flip(ins, False)
check(ins.direction == 12 and ins.mirroring is False and len(upds(msgs, ins)) == 1 and "mr" not in extra(upds(msgs, ins)[0]),
      f"H on it: west, mirrored back, one upd with no mr: dir {ins.direction}, {upds(msgs, ins)}")

# A drill (use_mirroring too): V turns a north drill to south and mirrors it.
drill = spawn("electric-mining-drill", 50.5, 30.5, force="player", direction=0)
msgs = flip(drill, True)
check(drill.direction == 8 and drill.mirroring is True and len(upds(msgs, drill)) == 1,
      f"V on a north drill: south, mirrored, one upd: dir {drill.direction}, mirrored {drill.mirroring}")

# A belt turns (north to south, V; H keeps south) and never mirrors: no mr.
belt = spawn("transport-belt", 42.5, 30.5, force="player", direction=0)
msgs = flip(belt, True)
check(belt.direction == 8 and belt.mirroring is False and len(upds(msgs, belt)) == 1 and "mr" not in extra(upds(msgs, belt)[0]),
      f"V on a belt: it turns, no mirror, one upd with no mr: dir {belt.direction}, {upds(msgs, belt)}")
msgs = flip(belt, False)
check(belt.direction == 8 and belt.mirroring is False, f"H on a belt facing south: it stays south: dir {belt.direction}")

# An assembling machine without a recipe can't be flipped: nothing changes, the message says so.
asm = spawn("assembling-machine-1", 46.5, 30.5, force="player", direction=0)
msgs = flip(asm, True)
check(asm.direction == 0 and asm.mirroring is False and not upds(msgs, asm) and "This can't be flipped" in [m["text"] for m in of_type(msgs, "msg")],
      f"V on an assembler without a recipe: nothing changes, the message: {[m['text'] for m in of_type(msgs, 'msg')]}")

# A chemical plant without a recipe flips and mirrors (no fluid-recipe rule on its prototype): V, one upd with mr.
chem = spawn("chemical-plant", 44.5, 20.5, force="player", direction=0)
msgs = flip(chem, True)
check(chem.direction == 8 and chem.mirroring is True and len(upds(msgs, chem)) == 1 and extra(upds(msgs, chem)[0]).get("mr") == 1,
      f"V on a chemical plant without a recipe: south, mirrored, one upd with mr: dir {chem.direction}, {upds(msgs, chem)}")

# Its ghost does too.
chem_ghost = spawn("entity-ghost", 50.5, 20.5, force="player", inner_name="chemical-plant", direction=0)
chem_ok = chem_ghost.flip(lua.table_from({"horizontal": False}))
check(chem_ok is True and chem_ghost.direction == 8 and chem_ghost.mirroring is True,
      f"V on a chemical plant's ghost: it turns south and mirrors: {chem_ok}, dir {chem_ghost.direction}")

# A storage tank: 0 and 4 swap, for V and H alike, and it never mirrors.
tank = spawn("storage-tank", 56.5, 30.5, force="player", direction=0)
msgs = flip(tank, False)
check(tank.direction == 4 and tank.mirroring is False and len(upds(msgs, tank)) == 1,
      f"H on a north storage tank: east, not mirrored, one upd: dir {tank.direction}")
msgs = flip(tank, True)
check(tank.direction == 0 and tank.mirroring is False, f"V on it again: north again: dir {tank.direction}")

# A ghost flips as the entity it stands for: an inserter ghost facing north turns south and mirrors (V).
ghost = spawn("entity-ghost", 60.5, 30.5, force="player", inner_name="inserter", direction=0)
ghost_ok = ghost.flip(lua.table_from({"horizontal": False}))
check(ghost_ok is True and ghost.direction == 8 and ghost.mirroring is True,
      f"V on an inserter's ghost: it turns south and mirrors: {ghost_ok}, dir {ghost.direction}")

# A connected underground pair, flipped through the bridge (V): the pair turns together, so both ends are sent
# once each, with the new direction, and the entrance is an exit now (and the exit an entrance).
ug_in = spawn("underground-belt", 36.5, 46.5, force="player", direction=0, type="input")
ug_out = spawn("underground-belt", 36.5, 42.5, force="player", direction=0, type="output")
F.pair_undergrounds(ug_in, ug_out)
msgs = flip(ug_in, True)
check(ug_in.direction == 8 and ug_out.direction == 8 and ug_in.belt_to_ground_type == "output"
      and ug_out.belt_to_ground_type == "input" and len(upds(msgs, ug_in)) == 1 and len(upds(msgs, ug_out)) == 1
      and upds(msgs, ug_in)[0][4] == 8 and upds(msgs, ug_out)[0][4] == 8
      and extra(upds(msgs, ug_in)[0]).get("u") == "o" and extra(upds(msgs, ug_out)[0]).get("u") == "i",
      f"a connected pair flipped through the bridge: both ends turn, one upd each, u swapped: {upds(msgs, ug_in)} {upds(msgs, ug_out)}")

# The same pair flipped in the game's window (the exit's end, by the player): its other end is sent too.
# (The player is passed from Lua: a Python proxy of it isn't a player in the call's table.)
lua.eval("function(e) return e.flip({horizontal = false, by_player = F.player}) end")(ug_out)
tick(2)
msgs = take()
check(ug_in.direction == 0 and ug_out.direction == 0 and len(upds(msgs, ug_in)) == 1 and len(upds(msgs, ug_out)) == 1
      and upds(msgs, ug_in)[0][4] == 0 and upds(msgs, ug_out)[0][4] == 0,
      f"a pair flipped in the game's window: both ends sent once, with the new direction: {upds(msgs, ug_in)} {upds(msgs, ug_out)}")

# A building of another force is refused: nothing changes, and the message says whose it is.
other = spawn("transport-belt", 30.5, 30.5, force="enemy", direction=0)
msgs = flip(other, True)
check(other.direction == 0 and not upds(msgs, other) and "That belongs to another force" in [m["text"] for m in of_type(msgs, "msg")],
      f"a building of another force is refused: {[m['text'] for m in of_type(msgs, 'msg')]}")


# Ghosts have unit 0 on the wire, so their records are found by position.
def at(msgs, x, y):
    return [m["e"] for m in of_type(msgs, "upd") if m["e"][2] == fixed(x) and m["e"][3] == fixed(y)]


def ghost_ug(x, y, kind):
    return spawn("entity-ghost", x, y, force="player", inner_name="underground-belt", direction=0, type=kind)


# A ghost pair (both ends ghosts) flipped in the game's window (the player's flip of the exit ghost): it turns
# together, both ends sent once each, with the new direction, the entrance and exit swapped, and their u.
gp_in = ghost_ug(20.5, 46.5, "input")
gp_out = ghost_ug(20.5, 42.5, "output")
F.pair_undergrounds(gp_in, gp_out)
lua.eval("function(e) return e.flip({horizontal = false, by_player = F.player}) end")(gp_out)
tick(2)
msgs = take()
a, b = at(msgs, 20.5, 46.5), at(msgs, 20.5, 42.5)
check(gp_in.direction == 8 and gp_out.direction == 8 and gp_in.belt_to_ground_type == "output"
      and gp_out.belt_to_ground_type == "input" and len(a) == 1 and len(b) == 1 and a[0][4] == 8 and b[0][4] == 8
      and extra(a[0]).get("u") == "o" and extra(b[0]).get("u") == "i",
      f"a ghost pair flipped in the game's window: both ends sent once, turned, u swapped: {a} {b}")

# A ghost pair rotated in the game's window (the entrance ghost): the same turn, both ends sent once each.
gr_in = ghost_ug(24.5, 46.5, "input")
gr_out = ghost_ug(24.5, 42.5, "output")
F.pair_undergrounds(gr_in, gr_out)
lua.eval("function(e) return e.rotate({by_player = F.player}) end")(gr_in)
tick(2)
msgs = take()
a, b = at(msgs, 24.5, 46.5), at(msgs, 24.5, 42.5)
check(gr_in.direction == 8 and gr_out.direction == 8 and gr_in.belt_to_ground_type == "output"
      and gr_out.belt_to_ground_type == "input" and len(a) == 1 and len(b) == 1 and a[0][4] == 8 and b[0][4] == 8
      and extra(a[0]).get("u") == "o" and extra(b[0]).get("u") == "i",
      f"a ghost pair rotated: both ends sent once, turned, u swapped: {a} {b}")

# A ghost joined to a real underground, the ghost end flipped in the game's window: the real end is sent too.
gm_out = ghost_ug(12.5, 42.5, "output")
rm_in = spawn("underground-belt", 12.5, 46.5, force="player", direction=0, type="input")
F.pair_undergrounds(gm_out, rm_in)
lua.eval("function(e) return e.flip({horizontal = false, by_player = F.player}) end")(gm_out)
tick(2)
msgs = take()
a, b = at(msgs, 12.5, 46.5), at(msgs, 12.5, 42.5)
check(rm_in.direction == 8 and gm_out.direction == 8 and rm_in.belt_to_ground_type == "output"
      and gm_out.belt_to_ground_type == "input" and len(a) == 1 and len(b) == 1 and a[0][4] == 8 and b[0][4] == 8
      and extra(a[0]).get("u") == "o" and extra(b[0]).get("u") == "i",
      f"a ghost joined to a real underground, the ghost end flipped: both ends sent once, u swapped: {a} {b}")
