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
check(pole_a.get_wire_connector(g.defines.wire_connector_id.pole_copper, False).connections
      and len(pole_a.get_wire_connector(g.defines.wire_connector_id.pole_copper, False).connections) == 1,
      "pole_wires: the real poles' own wires are unchanged")

# A spot out of the others' reach: a pole at 40.5 is wired to nothing there, so w is empty.
send({"t": "pole_wires", "item": "small-electric-pole", "x": fixed(40.5), "y": fixed(40.5), "i": 8})
tick(2)
msgs = take()
r = (of_type(msgs, "pwr") or [{}])[-1]
check(r.get("i") == 8 and r.get("w") == [], f"pole_wires: no poles in reach gives an empty w: {r}")
check(ghosts() == [], "pole_wires: the ghost of an unwired spot is destroyed too")

# A non-pole item gets no reply.
send({"t": "pole_wires", "item": "iron-chest", "x": fixed(23.5), "y": fixed(20.5), "i": 9})
tick(2)
check(of_type(take(), "pwr") == [], "pole_wires: a non-pole item gets no reply")
