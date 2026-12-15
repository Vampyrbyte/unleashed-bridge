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
MOVED_TO = (30.5, 30.2)  # half a tile on: a move (more than 64/256)
CREEP_1 = (30.125, 30.2)  # an eighth of a tile on: no move
CREEP_2 = (30.25, 30.2)
DROP_POS = (34.5, 31.7)  # where E's hand is when it empties onto its belt


def hand_inserter(x, drop_belt=None, y=30.5, home=HOME, pickup=None):
    """An inserter at (x, y) with a bulk hand (cap 4), its hand at home and empty; drops on drop_belt if given.
    With pickup (a point), its pickup position is that point and its drop is 3 tiles west (no belt there)."""
    e = spawn("inserter", x, y, force="player", direction=4)
    e.inserter_target_pickup_count = 4
    if drop_belt is not None:
        e.drop_target = drop_belt
    if pickup is not None:
        e.pickup_position = lua.table_from({"x": pickup[0], "y": pickup[1]})
        e.drop_position = lua.table_from({"x": x - 3, "y": y})
    F.set_hand(e, home[0], home[1], None)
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
# 12, then nothing: its collect times out, one set-off at 12 (its last pick) from there. E at 34.5 drops onto a
# belt: it fills 1-4 as A does, then (its hand at the drop from tick 110, when it gets there) empties 3, 2, 1, 0 on
# ticks 110-122 (4 apart: a drop is seen by the next check, 2 ticks on): one set-off to the pickup (c 2) at the last drop.
belt_e = spawn("transport-belt", 34.5, 31.5, force="player", direction=4)
A = hand_inserter(30.5)
B = hand_inserter(31.5)
C = hand_inserter(32.5)
E = hand_inserter(34.5, drop_belt=belt_e)
G = hand_inserter(36.5)
tick(120)  # (each first seen, and its first swing done: waiting at its pickup)
take()
u_a, u_b, u_c, u_e = A.unit_number, B.unit_number, C.unit_number, E.unit_number
plan = {
    10: lambda: (hold(A, 1), hold(B, 1), hold(C, 1), hold(E, 1)),
    12: lambda: (hold(A, 2), hold(B, 2), hold(C, 2), hold(E, 2)),
    14: lambda: (hold(A, 3), hold(E, 3)),
    16: lambda: (hold(A, 4), hold(E, 4)),
    20: lambda: hold(B, 2, MOVED_TO),
    110: lambda: hold(E, 3, DROP_POS),
    114: lambda: hold(E, 2, DROP_POS),
    118: lambda: hold(E, 1, DROP_POS),
    122: lambda: hold(E, 0, DROP_POS),
}
start = run_plan(plan, 130)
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
# (The tick is worked back from where the hand is now: on the fake that is the detection tick, 20. It is at or
# after the last check that found the hand still (tick 18) and at most the detection tick.)
check(len(b_offs) == 1 and 18 <= b_offs[0][2] - start <= 20 and b_offs[0][5] == 1 and b_offs[0][3] == 2 and b_offs[0][4] == iid,
      f"set-off: a hand that moves on at tick 20 sets off at or after its last check that found it still (tick 18) and at most at detection (tick 20): {b_offs}")
check(b_offs and b_offs[0][6:8] == [fixed(HOME[0]), fixed(HOME[1])],
      f"set-off: the set-off's position is where the hand was at its last pick (tick 12): {b_offs[:1]}")
c_offs = sets(msgs, u_c, 7)
check(len(c_offs) == 1 and c_offs[0][2] - start == 12 and c_offs[0][5] == 1 and c_offs[0][3] == 2,
      f"set-off: a collect that times out sets off at its last pick (tick 12): {c_offs}")
check(len(sets(msgs, u_c, 1)) == 2, f"set-off: the picks are sent as before: {sets(msgs, u_c, 1)}")
e_drops = sets(msgs, u_e, 2)
e_offs = sets(msgs, u_e, 7)
check([r[3] for r in e_drops] == [3, 2, 1, 0] and e_drops[-1][2] - start >= 122 and e_drops[0][2] - start >= 110,
      f"set-off: a hand emptying onto a belt sends a drop each time (remaining 3, 2, 1, 0): {[(r[2] - start, r[3]) for r in e_drops]}")
check([(r[2] - start, r[5]) for r in e_offs] == [(16, 1), (e_drops[-1][2] - start, 2)],
      f"set-off: exactly one set-off to the pickup (c 2) at the last drop, and the one to the drop at the fill: {e_offs}")

# A hand first seen holding part of a stack (2 of a cap 4) goes on into a collect: no set-off while it goes on, and
# one when the collect ends (its timeout, at the tick of its first sight, the last pick it made).
S = hand_inserter(35.5)
u_s = S.unit_number
hold(S, 2)
got = []
for _ in range(60):
    tick(1)
    got += take()
    if sets(got, u_s, 4):
        break
s_sight = sets(got, u_s, 4)[0][2]
check(not sets(got, u_s, 7), f"set-off: a hand first seen holding part of a stack sends no set-off at first sight: {sets(got, u_s, 7)}")
tick(10)
got = take()
check(not sets(got, u_s, 7), "set-off: none while its collect goes on (10 ticks after first sight)")
tick(40)
got = take()
s_offs = sets(got, u_s, 7)
check(len(s_offs) == 1 and s_offs[0][2] == s_sight and s_offs[0][3] == 2 and s_offs[0][5] == 1,
      f"set-off: when its collect ends, one set-off at its first sight (tick {s_sight}): {s_offs}")

# A hand creeping an eighth of a tile between its picks (and after the last) sets off by neither the move (more than
# 64/256 from where it picked) nor, within 20 ticks, its timeout.
u_g = G.unit_number
start = run_plan({10: lambda: hold(G, 1), 11: lambda: hold(G, 1, CREEP_1), 12: lambda: hold(G, 2, CREEP_1),
                  15: lambda: hold(G, 2, CREEP_2)}, 20)
got = take()
check(not sets(got, u_g, 7), f"set-off: a hand creeping an eighth of a tile between picks sets off by neither: {sets(got, u_g, 7)}")
check([r[2] - start for r in sets(got, u_g, 1)] == [10, 12], f"set-off: its picks are sent as they happen: {sets(got, u_g, 1)}")

# A hand with a known pickup position is taken as having left only when it is past its pickup tile's drop-side edge
# (0.5 from the tile's centre, the drop is 3 tiles west) by more than 1/8 tile, and its collect has no timeout. All
# three pick at PICK (the pickup position, a tile's centre) and have their drops due west of it.
PICK = (30.5, 30.5)
ALONG = (30.5, 31.3)  # across the line from the centre: no move towards the drop
TOWARDS = (29.7, 31.3)  # 0.8 towards the drop: past the edge by 0.3
K_AWAY = (30.9, 30.5)  # 0.4 away from the drop
EDGE = (30.0, 30.5)  # a pick at the drop-side edge (0.5 from the centre): not past it
K_TOWARDS = (29.75, 30.5)  # 0.75 towards the drop: past the edge by 0.25
J_TOWARDS = (29.8, 30.5)  # 0.7 towards the drop: past the edge by 0.2
# H chases along the belt out of its tile, then leaves towards the drop: one set-off at 18 (its last check still
# collecting), from ALONG. J waits long at its pickup, then leaves at 60: one set-off at 58, not ended by a timeout.
# K moves away from the drop, then picks at the drop-side edge (not left, IS4's 1/4 rule would have left here), then
# leaves at 40: one set-off at 38, from its pick at EDGE.
H = hand_inserter(27.5, y=30.5, home=PICK, pickup=PICK)
J = hand_inserter(26.5, y=30.5, home=PICK, pickup=PICK)
K = hand_inserter(25.5, y=30.5, home=PICK, pickup=PICK)
u_h, u_j, u_k = H.unit_number, J.unit_number, K.unit_number
tick(120)
take()
start = run_plan({
    10: lambda: (hold(H, 1, PICK), hold(J, 1, PICK), hold(K, 1, PICK)),
    12: lambda: (hold(H, 1, ALONG), hold(J, 2, PICK), hold(K, 2, PICK)),
    14: lambda: hold(H, 2, ALONG),
    20: lambda: (hold(H, 2, TOWARDS), hold(K, 2, K_AWAY)),
    30: lambda: hold(K, 3, EDGE),
    40: lambda: hold(K, 3, K_TOWARDS),
    60: lambda: hold(J, 2, J_TOWARDS),
}, 80)
msgs = take()
h_offs = sets(msgs, u_h, 7)
check(len(h_offs) == 1 and 18 <= h_offs[0][2] - start <= 19 and h_offs[0][3] == 2 and h_offs[0][5] == 1 and h_offs[0][4] == iid,
      f"set-off: a hand that chases out of its tile then moves past the drop-side edge sets off at or after its last check still collecting (tick 18) and at most at detection (tick 19): {h_offs}")
check(h_offs and h_offs[0][6:8] == [fixed(ALONG[0]), fixed(ALONG[1])],
      f"set-off: H's set-off is where it was at its last pick (ALONG): {h_offs[:1]}")
j_offs = sets(msgs, u_j, 7)
check(len(j_offs) == 1 and 58 <= j_offs[0][2] - start <= 60 and j_offs[0][3] == 2 and j_offs[0][5] == 1 and j_offs[0][4] == iid,
      f"set-off: a hand that waits long, then moves past the drop-side edge, sets off at or after its last check (tick 58) and at most at detection (tick 60): {j_offs}")
check(j_offs and j_offs[0][6:8] == [fixed(PICK[0]), fixed(PICK[1])],
      f"set-off: J's set-off is at its last pick (PICK): {j_offs[:1]}")
k_offs = sets(msgs, u_k, 7)
check(len(k_offs) == 1 and k_offs[0][2] - start == 38 and k_offs[0][3] == 3 and k_offs[0][5] == 1 and k_offs[0][4] == iid,
      f"set-off: a hand that moves away, then picks at the drop-side edge, sets off at tick 38 with 3 held (its last check still collecting): {k_offs}")
check(k_offs and k_offs[0][6:8] == [fixed(EDGE[0]), fixed(EDGE[1])],
      f"set-off: K's set-off is at its last pick (EDGE): {k_offs[:1]}")
# Every leg is probed 2 ticks after it starts, or on the next tick when its set-off was found later: H, J and
# K each have a probe (kind 4, belt 1) within 4 ticks after their set-off tick.
for name, unit, off in (("H", u_h, 18), ("J", u_j, 58), ("K", u_k, 38)):
    probes = [r[2] - start for r in sets(msgs, unit, 4) if r[8] == 1]
    check(any(off + 1 <= t <= off + 4 for t in probes),
          f"probe: {name}'s leg from its set-off at {off} is probed 1-4 ticks in: {probes}")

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

# Creep (for a client whose hello says `cv`). Each hand here has its pickup at HOME, 3 tiles east of its drop, so a
# move east is never a set-off. Picks land on even plan ticks and moves on odd ones, so each check (every 2 ticks
# from a pick) reads the moved hand. C1-C4 are 1/8 tile apart along the belt.
C1 = (30.125, 30.2)
C2 = (30.1875, 30.2)
C3 = (30.25, 30.2)
C4 = (30.3125, 30.2)
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "ie": 1, "so": 1, "cv": 1})
tick(2)
take()

# a. A creep, then a pick that leaves the hand resting: c = 2 at the check after the first pick (the hand crept 1/16
# tile in 2 ticks), c = 1 with the next pick (same velocity), and nothing at the check after it (still creeping).
K8 = hand_inserter(29.5, pickup=HOME)
tick(120)
take()
u_k8 = K8.unit_number
start = run_plan({10: lambda: hold(K8, 1, C1), 11: lambda: hold(K8, 1, C2), 16: lambda: hold(K8, 2, C3),
                  17: lambda: hold(K8, 2, C4)}, 30)
msgs = take()
k8_picks = sets(msgs, u_k8, 1)
k8_creeps = sets(msgs, u_k8, 8)
check([r[2] - start for r in k8_picks] == [10, 16], f"creep: the picks come as they happen: {k8_picks}")
v_creep = int(0.0625 / 2 * 65536 + 0.5)
check([(r[2] - start, r[3], r[4], r[5]) for r in k8_creeps] == [(12, v_creep, 0, 2), (16, v_creep, 0, 1)],
      f"creep: c = 2 at the check after the first pick, then c = 1 with the next pick, both at the creep's velocity: {k8_creeps}")

# b. A hand that goes back to its pickup after each pick: no kind 8 at all.
K8B = hand_inserter(24.5, pickup=HOME)
tick(120)
take()
u_k8b = K8B.unit_number
start = run_plan({10: lambda: hold(K8B, 1, C1), 11: lambda: hold(K8B, 1, HOME), 16: lambda: hold(K8B, 2, C1),
                  17: lambda: hold(K8B, 2, HOME)}, 30)
msgs = take()
check([r[2] - start for r in sets(msgs, u_k8b, 1)] == [10, 16], f"goes back: both picks come: {sets(msgs, u_k8b, 1)}")
check(not sets(msgs, u_k8b, 8), f"goes back: no kind 8 for a hand that returns to its pickup: {sets(msgs, u_k8b, 8)}")

# c. A creep, then a hand that goes back: c = 2 at 12 (creeping), c = 1 with the pick at 16 (creep velocity), then
# c = 2 at 18 with velocity (0, 0): the check finds the hand back at its pickup, which differs from the pick's c = 1.
K8C = hand_inserter(23.5, pickup=HOME)
tick(120)
take()
u_k8c = K8C.unit_number
start = run_plan({10: lambda: hold(K8C, 1, C1), 11: lambda: hold(K8C, 1, C2), 16: lambda: hold(K8C, 2, C3),
                  17: lambda: hold(K8C, 2, HOME)}, 30)
msgs = take()
k8c_creeps = sets(msgs, u_k8c, 8)
check([(r[2] - start, r[3], r[4], r[5]) for r in k8c_creeps] == [(12, v_creep, 0, 2), (16, v_creep, 0, 1), (18, 0, 0, 2)],
      f"creep then back: c = 2 creeping at 12, c = 1 with the pick at 16, c = 2 going back at 18: {k8c_creeps}")
check(len(k8c_creeps) == 3 and k8c_creeps[2][6] == fixed(HOME[0]),
      f"creep then back: the going-back record has the hand at its pickup: {k8c_creeps[-1:]}")

# No creep without `cv`: the same plan on another hand, with a hello that says `so` but not `cv`.
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "ie": 1, "so": 1})
tick(2)
take()
K9 = hand_inserter(28.5)
tick(120)
take()
u_k9 = K9.unit_number
start = run_plan({10: lambda: hold(K9, 1), 14: lambda: hold(K9, 2, CREEP_2)}, 30)
msgs = take()
check(len(sets(msgs, u_k9, 1)) == 2, f"no creep: the picks still come without `cv`: {sets(msgs, u_k9, 1)}")
check(not sets(msgs, u_k9, 8), f"no creep: no kind 8 without `cv`: {sets(msgs, u_k9, 8)}")

# Set-off position: a hand takes a plate at HOME, moves an eighth of a tile (still) and then half a tile on (left). Its
# set-off is where it was at the last check that found it still (CREEP_1), not at its last pick.
P = hand_inserter(31.5, y=27.5)
tick(120)
take()
u_p = P.unit_number
start = run_plan({10: lambda: hold(P, 1), 11: lambda: hold(P, 1, CREEP_1), 13: lambda: hold(P, 1, MOVED_TO)}, 30)
msgs = take()
p_offs = sets(msgs, u_p, 7)
check(len(p_offs) == 1 and p_offs[0][3] == 1 and p_offs[0][5] == 1,
      f"set-off position: one set-off to the drop with 1 held: {p_offs}")
check(p_offs and p_offs[0][6:8] == [fixed(CREEP_1[0]), fixed(CREEP_1[1])],
      f"set-off position: at the last still check's position (CREEP_1), not the pick (HOME): {p_offs[:1]}")
# (On the fake the still checks come every 2 ticks, so the last one that found it still is tick 12 and the
# detection is tick 14.)
check(p_offs and 12 <= p_offs[0][2] - start <= 14,
      f"set-off tick: at or after the last still check (tick 12) and at most the detection (tick 14): {p_offs[:1]}")
