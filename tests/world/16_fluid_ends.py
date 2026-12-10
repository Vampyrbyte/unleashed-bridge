# Bridge test slice 16_fluid_ends.py: a machine's record says which of its pipe connections are joined (fk) and
# which are open (fo), offsets from its position in 1/256 tiles (FL1).
fresh_world()
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(30.5), "y": fixed(30.5), "r": 32})
tick(5)  # the handshake goes out over a few ticks
take()
asm = spawn("assembling-machine-1", 30.5, 30.5, force="player")
F.set_fluid(asm, 2, None)  # two fluid storages, as a recipe that takes and makes fluid has
ax, ay = asm.position.x, asm.position.y
joined_pipe = spawn("pipe", ax + 1, ay + 2, force="player")  # below the machine's east connection: joined
F.fluid_conns[asm] = lua.table_from({
    1: {"filter": "water", "conns": [{"connection_type": "normal", "flow_direction": "input",
                                      "position": {"x": ax + 1, "y": ay + 1},
                                      "target_position": {"x": ax + 1, "y": ay + 2}, "target": joined_pipe}]},
    2: {"filter": "steam", "conns": [{"connection_type": "normal", "flow_direction": "output",
                                      "position": {"x": ax - 1, "y": ay},
                                      "target_position": {"x": ax - 2, "y": ay}}]},  # open: no target
}, recursive=True)
rec = to_py(g.package.loaded["scripts.world"].record(asm))
check(isinstance(rec, list) and len(rec) > 5 and rec[5].get("fk") == [fixed(1), fixed(2)]
      and rec[5].get("fo") == [fixed(-2), 0],
      f"FL1: a machine's record has its joined connection's offset (fk) and its open one's (fo): {rec}")

# (Not checked here: a pipe built beside a machine re-sends the machine. The fake's area search matches
# entities by their centre, and a pipe beside a machine is too far from its centre to find it.)

# A machine whose only connection is underground has no normal ends: no fk or fo at all.
asm_u = spawn("assembling-machine-1", 40.5, 30.5, force="player")
F.set_fluid(asm_u, 1, None)
F.fluid_conns[asm_u] = lua.table_from({
    1: {"filter": "water", "conns": [{"connection_type": "underground", "flow_direction": "input",
                                      "position": {"x": 40.5, "y": 30.5},
                                      "target_position": {"x": 40.5, "y": 30.5}}]},
}, recursive=True)
rec_u = to_py(g.package.loaded["scripts.world"].record(asm_u))
check(not (isinstance(rec_u, list) and len(rec_u) > 5 and ("fk" in rec_u[5] or "fo" in rec_u[5])),
      f"FL1: a machine with only underground connections has no fk or fo: {rec_u}")

# A plain pipe keeps pc only, never fk or fo.
pipe_plain = spawn("pipe", 60.5, 30.5, force="player")
rec_pp = to_py(g.package.loaded["scripts.world"].record(pipe_plain))
extra_pp = rec_pp[5] if isinstance(rec_pp, list) and len(rec_pp) > 5 else {}
check("fk" not in extra_pp and "fo" not in extra_pp,
      f"PC1: a plain pipe's record has no fk or fo (pc only): {rec_pp}")


def ptg_extra(ptg_entity):
    rec = to_py(g.package.loaded["scripts.world"].record(ptg_entity))
    return rec[5] if isinstance(rec, list) and len(rec) > 5 else {}


# A lone pipe to ground facing north: its open normal end is the north neighbour, besides pc.
ptg = spawn("pipe-to-ground", 50.5, 30.5, force="player", direction=0)
px, py = ptg.position.x, ptg.position.y
F.fluid_conns[ptg] = lua.table_from({
    1: {"conns": [{"connection_type": "normal", "flow_direction": "input-output",
                   "position": {"x": px, "y": py}, "target_position": {"x": px, "y": py - 1}},
                  {"connection_type": "underground", "flow_direction": "input-output",
                   "position": {"x": px, "y": py}, "target_position": {"x": px, "y": py}}]},
}, recursive=True)
extra_a = ptg_extra(ptg)
check("pc" in extra_a and extra_a.get("fo") == [0, fixed(-1)] and "fk" not in extra_a,
      f"PC1: a lone pipe to ground has pc and fo at its north neighbour: {extra_a}")

# With a pipe on its north neighbour the end is joined: fk there, no fo.
north_pipe = spawn("pipe", px, py - 1, force="player")
F.fluid_conns[ptg] = lua.table_from({
    1: {"conns": [{"connection_type": "normal", "flow_direction": "input-output",
                   "position": {"x": px, "y": py}, "target_position": {"x": px, "y": py - 1},
                   "target": north_pipe}]},
}, recursive=True)
extra_b = ptg_extra(ptg)
check("pc" in extra_b and extra_b.get("fk") == [0, fixed(-1)] and "fo" not in extra_b,
      f"PC1: a pipe to ground joined to a pipe has fk there and no fo: {extra_b}")
