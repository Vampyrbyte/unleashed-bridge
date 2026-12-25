# Bridge test slice 18_mirror.py: an entity flipped (H / V, `mirroring`) carries mr = 1 in its record (FL3), built
# mirrored or flipped later; an unflipped one carries none, and a flip sends its upd.
fresh_world()
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(30.5), "y": fixed(30.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})  # the chunks the machines below are in
tick(10)  # the handshake and the chunks go out over a few ticks
take()
ASM_ID = lua.eval('function(n) return package.loaded["scripts.registry"].entity_id(n) end')("assembling-machine-1")
INS_ID = lua.eval('function(n) return package.loaded["scripts.registry"].entity_id(n) end')("inserter")


def mr_of(rec):
    """The record's extra as a Python dict (empty when it has none)."""
    py = to_py(rec)
    return py[5] if isinstance(py, list) and len(py) > 5 else {}


asm_m = spawn("assembling-machine-1", 30.5, 30.5, force="player", mirror=True)
F["raise"]("script_raised_built", lua.table_from({"entity": asm_m}))
tick(2)
added = [m["e"] for m in of_type(take(), "add") if m["e"][0] == asm_m.unit_number]
check(added and added[0][5].get("mr") == 1, f"FL3: a machine built mirrored is sent with mr = 1: {added}")
check(mr_of(g.package.loaded["scripts.world"].record(asm_m)).get("mr") == 1,
      "FL3: and its record (world.record) carries mr = 1")

# An inserter, not a machine: the machine never mirrors (its prototype's use_mirroring is absent), an inserter does.
asm_u = spawn("inserter", 40.5, 30.5, force="player", direction=4)
check("mr" not in mr_of(g.package.loaded["scripts.world"].record(asm_u)),
      "FL3: an unflipped machine's record has no mr")

# A flip (H) sends the machine's upd with mr; flipping it back sends one without.
send({"t": "flip", "u": asm_u.unit_number, "p": INS_ID, "x": fixed(40.5), "y": fixed(30.5), "v": 0})
tick(2)
upd = [m["e"] for m in of_type(take(), "upd") if m["e"][0] == asm_u.unit_number]
check(asm_u.mirroring is True and upd and upd[-1][5].get("mr") == 1,
      f"FL3: a flip sends the entity's upd, with mr = 1: {upd}")
send({"t": "flip", "u": asm_u.unit_number, "p": INS_ID, "x": fixed(40.5), "y": fixed(30.5), "v": 0})
tick(2)
upd = [m["e"] for m in of_type(take(), "upd") if m["e"][0] == asm_u.unit_number]
check(asm_u.mirroring is False and upd and "mr" not in (upd[-1][5] if len(upd[-1]) > 5 else {}),
      f"FL3: flipping back sends an upd with no mr: {upd}")

# A ghost built mirrored (the bridge's build command with ghost and m) is sent with mr = 1 as well.
F.charted["1,1"] = True  # a ghost needs a charted area (map.check_charted)
send({"t": "build", "item": "assembling-machine-1", "x": fixed(50.5), "y": fixed(50.5), "d": 0, "ghost": 1, "m": 1})
tick(3)
ghosts = [m["e"] for m in of_type(take(), "add") if len(m["e"]) > 5 and m["e"][5].get("gh") == ASM_ID]
check(ghosts and ghosts[0][5].get("mr") == 1, f"FL3: a ghost built mirrored is sent with mr = 1: {ghosts}")
