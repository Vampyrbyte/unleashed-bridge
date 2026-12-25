# Bridge test slice 20_flip.py: H and V flip an entity as the game does (LuaEntity.flip, FP1): the direction
# reflected (V: 8 - d, H: 16 - d), the entity mirrored where its prototype mirrors (use_mirroring), a storage
# tank's 0 and 4 swapped, and a machine without a recipe not flipped at all (the message). One upd a flip.
fresh_world()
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

# A storage tank: 0 and 4 swap, for V and H alike, and it never mirrors.
tank = spawn("storage-tank", 56.5, 30.5, force="player", direction=0)
msgs = flip(tank, False)
check(tank.direction == 4 and tank.mirroring is False and len(upds(msgs, tank)) == 1,
      f"H on a north storage tank: east, not mirrored, one upd: dir {tank.direction}")
msgs = flip(tank, True)
check(tank.direction == 0 and tank.mirroring is False, f"V on it again: north again: dir {tank.direction}")
