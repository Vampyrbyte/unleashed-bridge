# Bridge test slice 25_area_tools.py (AT0): the bridge's part of dragging out an area. `paste` takes `bm` (the build
# mode: a click, Shift+click or Ctrl+Shift+click; forced without it) and `m` (a copy flipped east-west). `copy` without
# `bp` leaves out vehicles and rolling stock (a car of the player is neither copied nor marked). `clip` carries the
# extra object of an entry (quality, underground output, mirror, no direction), the footprint `s` and the floor tiles
# `tl`. `cut` marks what was copied and nothing else (a copied ghost is removed at once), and undo takes the marks off.
fresh_world()
for cx in range(5):  # a ghost and a paste need a charted area (map.check_charted): the grid of pastes below
    for cy in range(5):
        F.charted[f"{cx},{cy}"] = True
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(2)
# This session's prototype ids (its own protos, not slice 01's world).
session_protos = [rec for m in of_type(take(), "protos") for rec in m["l"]]
names = {rec[0]: rec[1] for rec in session_protos}
eid = {rec[1]: rec[0] for rec in session_protos}
puppet = g.storage.f3d.puppet
puppet.teleport(lua.table_from({"x": 0.0, "y": 0.0}))


def copy_area(x1, y1, x2, y2, cut=0):
    """A copy of the area (no bp), returns the clip message it answers with."""
    send({"t": "copy", "x1": fixed(x1), "y1": fixed(y1), "x2": fixed(x2), "y2": fixed(y2), "cut": cut, "bp": 0})
    tick(2)
    return of_type(take(), "clip")[-1]


def ghosts_named(name):
    return [e for e in F.surface.entities.values() if e.valid and e.name == "entity-ghost" and e.ghost_name == name]


# The build mode of a paste: 0 normal, 1 forced, 2 super-forced; without bm forced.
spawn("wooden-chest", 2.5, 2.5, force="player")
copy_area(2, 2, 3, 3)
modes = {}
for i, bm in enumerate([0, 1, 2, None]):
    F.last_build_mode = None
    cmd = {"t": "paste", "x": fixed(24.5), "y": fixed(20.5 + 2 * i), "d": 0}
    if bm is not None:
        cmd["bm"] = bm
    send(cmd)
    tick(2)
    modes[bm] = F.last_build_mode
    take()
check(modes[0] == g.defines.build_mode.normal and modes[1] == g.defines.build_mode.forced
      and modes[2] == g.defines.build_mode.superforced and modes[None] == g.defines.build_mode.forced,
      f"paste's bm 0, 1, 2 arrive as normal, forced, super-forced; none as forced: {modes}")

# A flipped paste (m: 1) mirrors the copy east-west: an inserter facing east comes out facing west, at the same place.
spawn("inserter", 11.5, 11.5, force="player", direction=4)
copy_area(10, 10, 13, 13)
send({"t": "paste", "x": fixed(20.5), "y": fixed(26.5), "d": 0, "m": 1})
tick(2)
take()
send({"t": "paste", "x": fixed(20.5), "y": fixed(30.5), "d": 0})
tick(2)
take()
ins = sorted((e.position.y, e.direction) for e in ghosts_named("inserter"))
check(ins == [(26.5, 12), (30.5, 4)], f"a flipped paste faces the inserter west, the plain one east: {ins}")

# The footprint `s`: one building, two side by side, and one turned east whose sides differ.
spawn("assembling-machine-1", 40.5, 40.5, force="player")
c = copy_area(39, 39, 42, 42)
check(c["s"] == [3, 3] and len(c["l"]) == 1 and "tl" not in c, f"one 3 by 3 building: s [3, 3], no tl: {c}")
spawn("assembling-machine-1", 50.5, 40.5, force="player")
spawn("assembling-machine-1", 53.5, 40.5, force="player")
c = copy_area(49, 39, 55, 42)
check(c["s"] == [6, 3] and len(c["l"]) == 2, f"two buildings side by side: s [6, 3]: {c}")
spawn("boiler", 60.0, 40.5, force="player", direction=4)
c = copy_area(58, 38, 62, 43)
check(c["s"] == [2, 3] and len(c["l"]) == 1, f"a boiler turned east is 2 wide and 3 high: s [2, 3]: {c}")

# Floor tiles alone: the footprint is theirs, one tile each; their middles are half a tile past their corners.
F.surface.set_tile(70, 70, "concrete")
F.surface.set_tile(71, 70, "concrete")
c = copy_area(70, 70, 72, 71)
check(c["l"] == [] and c["s"] == [2, 1] and sorted(c["tl"]) == [["concrete", -128, 0], ["concrete", 128, 0]],
      f"floor alone: no entities, s [2, 1], tl at the tiles' middles: {c}")

# Extras of an entry: a rare building, an underground's output end, a mirrored machine and a chest (no direction).
spawn("assembling-machine-1", 80.5, 80.5, force="player", quality="rare")
spawn("underground-belt", 83.5, 80.5, force="player", type="output")
spawn("assembling-machine-1", 86.5, 80.5, force="player", mirror=True)
spawn("wooden-chest", 89.5, 80.5, force="player")
c = copy_area(79, 79, 91, 82)
extras = sorted(json.dumps(e[4], sort_keys=True) for e in c["l"] if len(e) == 5)
expected = sorted(json.dumps(x, sort_keys=True) for x in [{"q": "rare"}, {"u": "o"}, {"mr": 1}, {"nd": 1}])
check(len(c["l"]) == 4 and extras == expected, f"extras: rare q, underground u, mirror mr, chest nd: {c['l']}")

# Vehicles: a car of the player is neither copied nor marked by a cut; a tree in the cut area is not marked either.
car = spawn("car", 95.5, 95.5, force="player")
tree = spawn("tree-01", 96.5, 95.5, force="neutral")
chest_c = spawn("wooden-chest", 97.5, 96.5, force="player")
c = copy_area(94, 94, 99, 98)
# The chest is the one entry with no direction (`nd`); the car and the tree are not in the copy.
check(len(c["l"]) == 1 and c["l"][0][4] == {"nd": 1}, f"a copy leaves out the car and the tree: {c['l']}")
c = copy_area(94, 94, 99, 98, cut=1)
check(F.decon_marks[car] is None and F.decon_marks[tree] is None and F.decon_marks[chest_c] is True,
      "a cut marks the chest, not the car or the tree")

# A cut removes a copied ghost at once and sends its del.
# A ghost the bridge built (a `build` with ghost, out of reach is fine): the tracker knows it, so its del is sent.
send({"t": "build", "item": "wooden-chest", "x": fixed(28.5), "y": fixed(28.5), "d": 0, "ghost": 1})
tick(2)
take()
ghost = [e for e in F.surface.entities.values() if e.valid and e.name == "entity-ghost"
         and e.position.x == 28.5 and e.position.y == 28.5][0]
ghost_u = ghost.unit_number
send({"t": "copy", "x1": fixed(27), "y1": fixed(27), "x2": fixed(30), "y2": fixed(30), "cut": 1, "bp": 0})
tick(2)
msgs = take()
check(not ghost.valid and any(d["u"] == ghost_u for d in of_type(msgs, "del")),
      f"a cut over a ghost removes it and sends its del: {of_type(msgs, 'del')}")

# Undo of a cut takes its marks off and leaves the one that was there before.
old = spawn("wooden-chest", 110.5, 110.5, force="player")
old.order_deconstruction("player")
new = spawn("wooden-chest", 111.5, 110.5, force="player")
send({"t": "copy", "x1": fixed(109), "y1": fixed(109), "x2": fixed(112), "y2": fixed(111), "cut": 1, "bp": 0})
tick(2)
msgs = take()
hist = [m for m in of_type(msgs, "hist") if m.get("what") == "deconstruction"]
check(F.decon_marks[new] is True and F.decon_marks[old] is True and hist,
      f"a cut marks the new chest and remembers it: {hist}")
if hist:
    send({"t": "undo", "h": hist[-1]["h"]})
    tick(2)
    take()
    check(F.decon_marks[new] is None and F.decon_marks[old] is True,
          "undo takes the cut's mark off and keeps the one that was there before")

# Nothing copied: the clip is empty and has no footprint.
c = copy_area(-30, -30, -29, -29)
check(c["l"] == [] and "s" not in c and "tl" not in c, f"an empty area's clip is empty: {c}")

# An empty copy leaves the clipboard as it was: the chest copied before is still what Ctrl+V pastes.
spawn("wooden-chest", 2.5, 2.5, force="player")
copy_area(2, 2, 3, 3)
before = len(ghosts_named("wooden-chest"))
copy_area(-30, -30, -29, -29)
send({"t": "paste", "x": fixed(28.5), "y": fixed(4.5), "d": 0})
tick(2)
take()
check(len(ghosts_named("wooden-chest")) == before + 1,
      "an empty copy, then paste: the copy from before is pasted (the clipboard kept)")

# A large copy: 2,500 floor tiles come in three parts (1,000, 1,000 and 500 rows), in order, `s` in the first.
for x in range(200, 250):
    for y in range(200, 250):
        F.surface.set_tile(x, y, "concrete")
send({"t": "copy", "x1": fixed(200), "y1": fixed(200), "x2": fixed(250), "y2": fixed(250), "cut": 0, "bp": 0})
tick(6)
parts = of_type(take(), "clip")
check([p.get("p") for p in parts] == [1, 2, 3] and all(p.get("n") == 3 for p in parts),
      f"2,500 rows come in three parts, numbered: {[(p.get('p'), p.get('n')) for p in parts]}")
check([len(p.get("tl", [])) for p in parts] == [1000, 1000, 500] and all(p["l"] == [] for p in parts),
      f"the parts hold 1,000, 1,000 and 500 tiles: {[len(p.get('tl', [])) for p in parts]}")
check(parts and parts[0].get("s") == [50, 50] and all("s" not in p for p in parts[1:]),
      "s is in the first part only")

# 1,500 tiles of a 25-letter tile name come in 1,000 and 500: the row limit ends the first part. The 30,000 bytes
# of names are a bound for longer names; tile names of 25 letters make 25,000 bytes in 1,000 rows, so it isn't reached.
for x in range(500, 530):
    for y in range(500, 550):
        F.surface.set_tile(x, y, "space-platform-foundation")
send({"t": "copy", "x1": fixed(500), "y1": fixed(500), "x2": fixed(530), "y2": fixed(550), "cut": 0, "bp": 0})
tick(6)
parts = of_type(take(), "clip")
check([len(p.get("tl", [])) for p in parts] == [1000, 500] and [p.get("p") for p in parts] == [1, 2],
      f"1,500 tiles come in parts of 1,000 and 500: {[len(p.get('tl', [])) for p in parts]}")

# The copies of each shape, made once: their clip is read with this session's names.
shapes = {}
areas = {}
for label, spawns, area in [
    ("one", [("assembling-machine-1", 300.5, 300.5, {})], (297, 297, 304, 304)),
    ("two", [("assembling-machine-1", 310.5, 320.5, {}), ("assembling-machine-1", 313.5, 320.5, {})], (307, 317, 317, 324)),
    ("boiler", [("boiler", 400.0, 340.5, {"direction": 4})], (397, 337, 403, 344)),
    ("mixed", [("wooden-chest", 420.5, 360.5, {}), ("assembling-machine-1", 423.5, 360.5, {})], (417, 357, 427, 364)),
]:
    for name, x, y, extra in spawns:
        spawn(name, x, y, force="player", **extra)
    shapes[label] = copy_area(*area)
    areas[label] = area
check(shapes["mixed"]["s"] == [5, 3] and sorted(names[e[0]] for e in shapes["mixed"]["l"])
      == ["assembling-machine-1", "wooden-chest"], f"a mixed copy's ids are this session's names: {shapes['mixed']}")


def snap(v, size):
    """The client's snap: the middle of an odd size on a tile's middle, an even one on the nearest corner."""
    return math.floor(v) + 0.5 if size % 2 else math.floor(v + 0.5)


def turned_offsets(clip, d, flip):
    """Each entry's offset from the paste's place, as the client's turned says: flipped first, then d / 4 quarter turns."""
    out = []
    for e in clip["l"]:
        x, y = e[1] / 256, e[2] / 256
        if flip:
            x = -x
        for _ in range(d // 4):
            x, y = -y, x
        out.append((names[e[0]], x, y))
    return out


# Each shape pasted turned four ways, flipped or not: every ghost stands at the paste's place plus its offset.
for row, label in enumerate(["one", "two", "boiler", "mixed"]):
    col = 0
    for d in (0, 4, 8, 12):
        for flip in (False, True):
            # A paste brings the clipboard back, so this shape is copied again first.
            clip = copy_area(*areas[label])
            w, h = clip["s"][::-1] if d % 8 == 4 else clip["s"]
            cursor = (40 + 14 * col + 0.3, 40 + 14 * row + 0.7)
            at = (snap(cursor[0], w), snap(cursor[1], h))
            send({"t": "paste", "x": fixed(at[0]), "y": fixed(at[1]), "d": d, **({"m": 1} if flip else {})})
            tick(2)
            take()
            expect = sorted((n, round(at[0] + x, 4), round(at[1] + y, 4)) for n, x, y in turned_offsets(clip, d, flip))
            got = sorted((e.ghost_name, round(e.position.x, 4), round(e.position.y, 4))
                         for e in F.surface.entities.values()
                         if e.valid and e.name == "entity-ghost" and abs(e.position.x - at[0]) < 6.5
                         and abs(e.position.y - at[1]) < 6.5)
            check(got == expect, f"{label} turned {d}, flipped {flip}: ghosts at the paste's place plus offsets: {got} / {expect}")
            col += 1

# Flips by prototype: a drill and a chemical plant are mirrored, an assembling machine isn't; a tank with two
# directions swaps north and east when flipped.
spawn("electric-mining-drill", 300.5, 380.5, force="player")
spawn("chemical-plant", 320.5, 380.5, force="player")
spawn("assembling-machine-1", 340.5, 380.5, force="player")
spawn("storage-tank", 360.5, 380.5, force="player", direction=0)
for area, cursor in [((297, 377, 304, 384), 40.5), ((317, 377, 324, 384), 54.5),
                     ((337, 377, 344, 384), 68.5), ((357, 377, 364, 384), 82.5)]:
    copy_area(*area)
    send({"t": "paste", "x": fixed(cursor), "y": fixed(110.5), "d": 0, "m": 1})
    tick(2)
    take()
mirror_of = {e.ghost_name: e for e in F.surface.entities.values()
             if e.valid and e.name == "entity-ghost" and e.position.y == 110.5}
check(mirror_of["electric-mining-drill"].mirroring and mirror_of["chemical-plant"].mirroring
      and not mirror_of["assembling-machine-1"].mirroring,
      "a flipped drill and chemical plant are mirrored, an assembling machine isn't")
check(mirror_of["storage-tank"].direction == 4, f"a flipped tank swaps north and east: {mirror_of['storage-tank'].direction}")

# Floor alone: a cut marks the floor and removes the own floor ghosts on it. Beside a building it does neither.
# (In the subscribed chunk 0, 0: the bridge sends the del of a ghost there.)
F.surface.set_tile(26, 26, "concrete")
floor_ghost = spawn("tile-ghost", 27.5, 26.5, force="player", inner_name="concrete")
send({"t": "copy", "x1": fixed(25), "y1": fixed(25), "x2": fixed(29), "y2": fixed(28), "cut": 1, "bp": 0})
tick(2)
floor_msgs = take()
check(F.surface.tile_marks["26,26"] is True and not floor_ghost.valid,
      "a cut of floor marks the floor and removes the own floor ghost on its place")
check(len(of_type(floor_msgs, "del")) >= 1, f"the floor ghost's removal sends its del: {of_type(floor_msgs, 'del')}")
spawn("wooden-chest", 21.5, 21.5, force="player")
beside_ghost = spawn("tile-ghost", 23.5, 21.5, force="player", inner_name="concrete")
send({"t": "copy", "x1": fixed(20), "y1": fixed(20), "x2": fixed(24), "y2": fixed(23), "cut": 1, "bp": 0})
tick(2)
take()
check(beside_ghost.valid and F.surface.tile_marks["23,21"] is None,
      "beside a building a cut marks no floor and removes no floor ghost")
