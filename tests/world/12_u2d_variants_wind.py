# Bridge test slice 12_u2d_variants_wind.py: a tree's and a rock's picture variation (`tv`) and a tree's colour
# (`tc`) in their records (u2d_variants.lua), and `u.wd`, the wind of the surface (u2d_wind.lua).
# --- variants -----------------------------------------------------------------------------------------
record_of = lua.eval('function(e) return package.loaded["scripts.world_chunk"].record(e) end')
tree_v = spawn("tree-01", 120.5, 120.5, graphics_variation=3, tree_color_index=2)
rock_v = spawn("rock-big", 124.5, 120.5, graphics_variation=4)
belt_v = spawn("transport-belt", 128.5, 120.5, force="player")
cliff_v = spawn("cliff", 132.5, 120.5, graphics_variation=7, cliff_orientation="north-to-south")
tree_rec = to_py(record_of(tree_v))
rock_rec = to_py(record_of(rock_v))
belt_rec = to_py(record_of(belt_v))
cliff_rec = to_py(record_of(cliff_v))
tree_x = tree_rec[5] if len(tree_rec) > 5 else {}
rock_x = rock_rec[5] if len(rock_rec) > 5 else {}
belt_x = belt_rec[5] if len(belt_rec) > 5 else {}
cliff_x = cliff_rec[5] if len(cliff_rec) > 5 else {}
check(tree_x == {"tv": 3, "tc": 2}, f"a tree's record has its variation and colour, 1-based: {tree_rec}")
check(rock_x == {"tv": 4}, f"a rock's record has its variation and no colour: {rock_rec}")
check("tv" not in belt_x and "tc" not in belt_x, f"a belt's record has neither: {belt_rec}")
check(cliff_x == {"co": "north-to-south", "tv": 7}, f"a cliff's record has its piece and its variation, 1-based: {cliff_rec}")
tree_v.destroy()
rock_v.destroy()
belt_v.destroy()
cliff_v.destroy()
take()

# --- u.wd: the wind ------------------------------------------------------------------------------------
def wind_msgs(n):
    """Runs n ticks and returns the (speed, orientation) of the `u.wd` messages sent meanwhile. A hello first, as
    in slices 10 and 11: it keeps the test client alive (session.lua TIMEOUT)."""
    send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
    tick(n)
    return [(m["s"], m["o"]) for m in of_type(take(), "u.wd")]


surf = g.game.surfaces[1]
surf.wind_speed, surf.wind_orientation = 0.0002, 0.25
# A resync clears what was sent, so the first round after it sends the wind.
send({"t": "resync", "full": 1})
wd = wind_msgs(120)
check(wd == [(20, 250)], f"u.wd: the first round sends the wind (speed in 1/100000, orientation in 1/1000): {wd}")
wd = wind_msgs(400)
check(wd == [], f"u.wd: an unchanged wind is not sent again within 400 ticks: {wd}")
surf.wind_speed = 0.0005
wd = wind_msgs(120)
check(wd == [(50, 250)], f"u.wd: a changed speed is sent again: {wd}")
surf.wind_orientation = 0.3
wd = wind_msgs(120)
check(wd == [(50, 300)], f"u.wd: a turned wind is sent again: {wd}")
# Orientations are counted the short way round: 0.999 to 0.001 is 2 units, not sent.
surf.wind_orientation = 0.999
wd = wind_msgs(120)
check(wd == [(50, 999)], f"u.wd: an orientation near north is sent: {wd}")
surf.wind_orientation = 0.001
wd = wind_msgs(120)
check(wd == [], f"u.wd: a turn of 2 units across north is not sent: {wd}")
surf.wind_orientation = 0.25
send({"t": "resync", "full": 1})
wd = wind_msgs(120)
check(wd == [(50, 250)], f"u.wd: a resync sends the wind again within 120 ticks: {wd}")
take()

# --- cliffs blown up (CL7): del for the one that goes, upd for the cliffs beside it ----------------------
# Three cliffs in a line, 4 tiles apart, in a subscribed chunk. The middle one goes with no mod event (the
# harness raises none), so the handler is called with its registration number as the game would.
reg_of = lua.eval('function(e) return F.registered[e] end')
tracker = lua.eval('package.loaded["scripts.tracker"]')
cliff_line = [spawn("cliff", x, 160.5, cliff_orientation="west-to-east") for x in (133.5, 137.5, 141.5)]
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "sub", "c": [[4, 5]]})  # the chunk the three cliffs are in (32 tiles a chunk)
tick(300)
take()
mid_rec = to_py(record_of(cliff_line[1]))
mid_reg = reg_of(cliff_line[1])
cliff_line[1].destroy()
cliff_line[0].cliff_orientation = "west-to-none"
tracker.on_object_destroyed(lua.table_from({"registration_number": mid_reg}))
tick(2)
msgs = take()
dels = of_type(msgs, "del")
upds = sorted(of_type(msgs, "upd"), key=lambda m: m["e"][2])
check(len(dels) == 1 and {k: dels[0][k] for k in ("t", "u", "p", "x", "y")}
      == {"t": "del", "u": 0, "p": mid_rec[1], "x": mid_rec[2], "y": mid_rec[3]},
      f"CL7: a blown-up cliff in a subscribed chunk is sent del with its p, x, y: {dels} vs {mid_rec}")
check(len(upds) == 2 and [m["e"][2] for m in upds] == [fixed(133.5), fixed(141.5)]
      and upds[0]["e"][5] == {"co": "west-to-none", "tv": 1} and upds[1]["e"][5] == {"co": "west-to-east", "tv": 1},
      f"CL7: the cliffs either side are sent upd, the first with its new piece: {upds}")
for e in cliff_line:
    if e.valid:
        e.destroy()
tick(5)  # the chunk's own round sends the two left for their going: not what the next check is about
take()

# A cliff outside every subscribed chunk: its record is made (so it is registered), then it goes: nothing sent.
far = spawn("cliff", 400.5, 400.5, cliff_orientation="west-to-east")
record_of(far)
far_reg = reg_of(far)
far.destroy()
tracker.on_object_destroyed(lua.table_from({"registration_number": far_reg}))
tick(2)
msgs = take()
check(of_type(msgs, "del") == [] and of_type(msgs, "upd") == [],
      f"CL7: a cliff outside the subscribed chunks sends nothing: {msgs}")
take()

# A cliff alone in its chunk, gone while that chunk's snapshot is being read (after its strip was read): the
# read is marked touched (which makes world.lua read the chunk again), and the cliff's del goes out.
lone = spawn("cliff", 150.5, 170.5, cliff_orientation="west-to-east")
lone_rec = to_py(record_of(lone))
lone_reg = reg_of(lone)
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})  # keeps the test client alive (session.lua TIMEOUT)
send({"t": "sub", "c": [[4, 5]]})
tick(300)
take()
# The harness can't stop a snapshot part-way (a chunk this small is read in one step), so the job is a stand-in:
# a job in storage.f3d.snap for the chunk, as world.lua keeps one while it reads it. No tick runs before it is cleared.
stand_in = lua.table_from({"k": "4,5", "cx": 4, "cy": 5, "step": 1, "touched": False})
g.storage.f3d.snap = stand_in
lone.destroy()
tracker.on_object_destroyed(lua.table_from({"registration_number": lone_reg}))
marked = bool(stand_in.touched)
g.storage.f3d.snap = None
tick(2)
msgs = take()
check(marked, "CL7: a cliff gone while its chunk's snapshot is read marks that read touched")
check(any(m["p"] == lone_rec[1] for m in of_type(msgs, "del")),
      f"CL7: the lone cliff's del goes out: {of_type(msgs, 'del')}")
take()
