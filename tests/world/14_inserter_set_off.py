# Bridge test slice 14_inserter_set_off.py: set-off events (`ie` kind 7, inserters.lua) for a client whose hello says `so`.
# Each hand is held at its pickup (the fake's inserters have no targets); the test changes what it holds on the ticks it wants.
fresh_world()
iid = lua.eval('function(n) return package.loaded["scripts.registry"].item_id(n) end')("iron-plate")
# (No `z`: delta-coded `ie` lists would need decoding first.)
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "ie": 1, "so": 1})
send({"t": "focus", "x": fixed(30.5), "y": fixed(30.5), "r": 32})
# (A waiting hand is checked every tick, so each change is seen on its tick; the default would be a few ticks later.)
F.commands["f3d-ih"](lua.table_from({"name": "f3d-ih", "parameter": "idle 1"}))
HOME = (30.0, 30.2)  # where each hand is held (its pickup)
MOVED_TO = (30.1, 30.2)


def hand_inserter(x):
    """An inserter at (x, 30.5) with a bulk hand (cap 4), its hand at HOME and empty."""
    e = spawn("inserter", x, 30.5, force="player", direction=4)
    e.inserter_target_pickup_count = 4
    F.set_hand(e, HOME[0], HOME[1], None)
    # (The fake's spawn raises no build event: the build is raised here, as a script's would be, so the chunk is searched again.)
    F["raise"]("script_raised_built", lua.table_from({"entity": e}))
    return e


def hold(e, n, pos=HOME):
    """The hand at pos holding n iron plates (none for 0)."""
    F.set_hand(e, pos[0], pos[1], "iron-plate" if n else None)
    if n:
        e.held_stack.count = n


def sets(msgs, unit, kind):
    """The distinct records of a kind for a unit in the `ie` messages (each goes in several), by tick."""
    out = set()
    for m in of_type(msgs, "ie"):
        l = m["l"]
        for i in range(0, len(l), 9):
            if l[i + 1] == unit and l[i] == kind:
                out.add(tuple(l[i:i + 9]))
    return [list(r) for r in sorted(out, key=lambda r: r[2])]


def run_plan(plan, ticks):
    """Runs `ticks` ticks; plan maps a tick (counted from the start: the first tick after it is 1) to a function
    applied before that tick. Returns the game tick the run started at."""
    start = int(lua.eval("game.tick"))
    for _ in range(ticks):
        rel = int(lua.eval("game.tick")) - start + 1
        if rel in plan:
            plan[rel]()
        tick(1)
    return start


# A bulk-style inserter (cap 4) at 30.5: its count goes 1, 2, 3, 4 on ticks 10, 12, 14, 16 (a pick on each, one
# set-off to the drop at 16). B at 31.5: 1 then 2 on ticks 10 and 12, then its hand moves on tick 20: one set-off
# at 18 (its last check that found the hand still) from the tick-12 position. C at 32.5: 1 and 2 on ticks 10 and
# 12, then nothing: its collect times out, one set-off at 12 (its last pick) from there.
A = hand_inserter(30.5)
B = hand_inserter(31.5)
C = hand_inserter(32.5)
tick(120)  # (each first seen, and its first swing done: waiting at its pickup)
take()
u_a, u_b, u_c = A.unit_number, B.unit_number, C.unit_number
plan = {
    10: lambda: (hold(A, 1), hold(B, 1), hold(C, 1)),
    12: lambda: (hold(A, 2), hold(B, 2), hold(C, 2)),
    14: lambda: hold(A, 3),
    16: lambda: hold(A, 4),
    20: lambda: hold(B, 2, MOVED_TO),
}
start = run_plan(plan, 40)
msgs = take()
a_picks = sets(msgs, u_a, 1)
a_offs = sets(msgs, u_a, 7)
check([r[2] - start for r in a_picks] == [10, 12, 14, 16] and [r[3] for r in a_picks] == [1, 2, 3, 4],
      f"set-off: a bulk hand sends a pick each tick it takes one: {[(r[2] - start, r[3]) for r in a_picks]}")
check(len(a_offs) == 1 and a_offs[0][2] - start == 16 and a_offs[0][5] == 1 and a_offs[0][3] == 4 and a_offs[0][4] == iid,
      f"set-off: one set-off to the drop at its last pick, with the count and item: {a_offs}")
check(a_offs and a_offs[0][6:8] == [fixed(HOME[0]), fixed(HOME[1])] and a_offs[0][8] == 0,
      f"set-off: where the hand was at the set-off: {a_offs[:1]}")
b_offs = sets(msgs, u_b, 7)
check(len(b_offs) == 1 and 16 <= b_offs[0][2] - start <= 18 and b_offs[0][5] == 1 and b_offs[0][3] == 2 and b_offs[0][4] == iid,
      f"set-off: a hand that moves on at tick 20 sets off at its last check that found it still (18 or earlier): {b_offs}")
check(b_offs and b_offs[0][6:8] == [fixed(HOME[0]), fixed(HOME[1])],
      f"set-off: the set-off's position is where the hand was at its last pick (tick 12): {b_offs[:1]}")
c_offs = sets(msgs, u_c, 7)
check(len(c_offs) == 1 and c_offs[0][2] - start == 12 and c_offs[0][5] == 1 and c_offs[0][3] == 2,
      f"set-off: a collect that times out sets off at its last pick (tick 12): {c_offs}")
check(len(sets(msgs, u_c, 1)) == 2, f"set-off: the picks are sent as before: {sets(msgs, u_c, 1)}")

# Without `so` in the hello (the same client: the hello updates its flags), no set-off at all, the picks still come.
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "ie": 1})
tick(2)
take()
D = hand_inserter(33.5)
tick(120)
take()
u_d = D.unit_number
start = run_plan({10: lambda: hold(D, 1), 12: lambda: hold(D, 2), 14: lambda: hold(D, 3), 16: lambda: hold(D, 4)}, 40)
msgs = take()
check(not any(m["l"][i] == 7 for m in of_type(msgs, "ie") for i in range(0, len(m["l"]), 9)),
      "set-off: no kind 7 at all for a hello without `so`")
check([r[2] - start for r in sets(msgs, u_d, 1)] == [10, 12, 14, 16],
      f"set-off: without `so` the picks still come, each as it happens: {sets(msgs, u_d, 1)}")
