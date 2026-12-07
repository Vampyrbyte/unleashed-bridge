# Bridge test slice 15_pole_probe.py: `pole_wires` (pole_probe.lua) answers with the copper wires a pole of the item would make.
# The fake's pole ghosts get copper wires to real poles in reach (test-only, fake_factorio.lua's get_wire_connector).
fresh_world()
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
pole_a = spawn("small-electric-pole", 20.5, 20.5, force="player")
pole_b = spawn("small-electric-pole", 27.5, 20.5, force="player")
F.connect(pole_a, pole_b, g.defines.wire_type.copper)


def ghosts():
    return list(F.surface.find_entities_filtered(lua.table_from({"type": "entity-ghost"})).values())


def probe(item, x, y, i):
    """Sends pole_wires for a cursor at (x, y) tiles and returns the last pwr reply (or None)."""
    send({"t": "pole_wires", "item": item, "x": fixed(x), "y": fixed(y), "i": i})
    tick(2)
    replies = of_type(take(), "pwr")
    return replies[-1] if replies else None


# A cursor at (23.7, 20.2) snaps to the tile centre (23.5, 20.5) for a 1x1 pole, with reach to both poles.
send({"t": "pole_wires", "item": "small-electric-pole", "x": fixed(23.7), "y": fixed(20.2), "i": 7})
tick(2)
msgs = take()
replies = of_type(msgs, "pwr")
check(len(replies) == 1, f"pole_wires: one pwr reply for a pole: {replies}")
r = replies[0] if replies else {}
check(r.get("i") == 7 and r.get("x") == fixed(23.5) and r.get("y") == fixed(20.5),
      f"pole_wires: the request's id and the snapped position in 1/256 tiles: {r}")
check(isinstance(r.get("w"), list) and set(r.get("w", [])) == {pole_a.unit_number, pole_b.unit_number},
      f"pole_wires: w holds the unit numbers of the poles it would wire to: {r.get('w')} vs {pole_a.unit_number}, {pole_b.unit_number}")
check(ghosts() == [], f"pole_wires: no ghost is left on the surface: {[e.name for e in ghosts()]}")
check(not any(m.get("text", "").startswith("Can't") for m in of_type(msgs, "msg")), "pole_wires: no error message for a pole")
check(len(pole_a.get_wire_connector(g.defines.wire_connector_id.pole_copper, False).connections) == 1,
      "pole_wires: the real poles' own wires are unchanged")

# A 2x2 pole (big-electric-pole) snaps to a tile corner: (23.7, 20.2) becomes (24.0, 20.0).
r = probe("big-electric-pole", 23.7, 20.2, 7)
check(r is not None and r.get("x") == fixed(24.0) and r.get("y") == fixed(20.0),
      f"pole_wires: an even-sized pole snaps to a tile corner: {r}")
check(r is not None and set(r.get("w", [])) == {pole_a.unit_number, pole_b.unit_number} and ghosts() == [],
      f"pole_wires: the 2x2 pole's wires are read and its ghost is destroyed: {r}")

# A spot with no poles in reach: w is empty, and the ghost made to read it is gone.
r = probe("small-electric-pole", 44.5, 44.5, 8)
check(r is not None and r.get("i") == 8 and r.get("w") == [], f"pole_wires: no poles in reach gives an empty w: {r}")
check(ghosts() == [], "pole_wires: the ghost of an unwired spot is destroyed too")

# The request id is clamped: a non-number gives 0, a huge one 2^31-1.
r = probe("small-electric-pole", 44.5, 44.5, "abc")
check(r is not None and r.get("i") == 0, f"pole_wires: a non-number id gives 0: {r}")
r = probe("small-electric-pole", 44.5, 44.5, 1e12)
check(r is not None and r.get("i") == 2147483647, f"pole_wires: a huge id is clamped to 2^31-1: {r}")

# A blocked spot (a chest where the pole would stand, far from any pole): w is empty, no ghost is left, the chest stays.
chest = spawn("wooden-chest", 40.5, 40.5, force="player")
r = probe("small-electric-pole", 40.5, 40.5, 9)
check(r is not None and r.get("w") == [], f"pole_wires: a blocked spot gives an empty w: {r}")
check(ghosts() == [] and chest.valid, "pole_wires: a blocked spot leaves no ghost and keeps the chest")

# A pole ghost already at the spot is read, not replaced: it stays valid and is the only ghost.
existing_ghost = spawn("entity-ghost", 30.5, 20.5, force="player", inner_name="small-electric-pole")
r = probe("small-electric-pole", 30.5, 20.5, 10)
check(r is not None and r.get("w") == [pole_b.unit_number], f"pole_wires: an existing ghost's wires are listed: {r}")
check(existing_ghost.valid and len(ghosts()) == 1 and ghosts()[0].position.x == 30.5,
      f"pole_wires: an existing ghost at the spot is left in place: {[e.name for e in ghosts()]}")

# A real pole already at the spot is read and untouched; its own copper wire is listed.
real = spawn("small-electric-pole", 34.5, 20.5, force="player")
F.connect(real, pole_b, g.defines.wire_type.copper)
r = probe("small-electric-pole", 34.5, 20.5, 11)
check(r is not None and r.get("w") == [pole_b.unit_number], f"pole_wires: an existing pole's own wires are listed: {r}")
check(real.valid and len(ghosts()) == 1 and ghosts()[0].position.x == 30.5,
      "pole_wires: an existing real pole at the spot is untouched and no ghost is made")

# A non-pole item gets no reply.
send({"t": "pole_wires", "item": "wooden-chest", "x": fixed(23.5), "y": fixed(20.5), "i": 12})
tick(2)
check(of_type(take(), "pwr") == [], "pole_wires: a non-pole item gets no reply")
