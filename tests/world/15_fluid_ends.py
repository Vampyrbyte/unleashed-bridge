# Bridge test slice 15_fluid_ends.py: a machine's record says which of its pipe connections are joined (fk) and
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
