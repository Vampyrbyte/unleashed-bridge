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
