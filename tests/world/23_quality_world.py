# Bridge test slice 23_quality_world.py (QW0): the bridge's part of the quality of buildings in the world. `pq` (the
# poles' reach and area in each quality, once after eprops, nothing without a quality), `uq` beside `up`, a ghost build
# and a real build over the same building in another quality (marked for an upgrade and turned, replaced, or refused
# as the game's table says), the undo and redo of that mark, and the pole probe in a quality.
# No player: the bridge plays its own character, moved next to the builds (the reach is 10 tiles).
fresh_world()
F.charted["0,0"] = True  # a ghost needs a charted area (map.check_charted)
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(30)
hs = take()

puppet = g.storage.f3d.puppet
puppet.teleport(lua.table_from({"x": 10.0, "y": 10.0}))
inv = puppet.get_main_inventory()
puppet.insert(lua.table_from({"name": "transport-belt", "count": 3, "quality": "rare"}))
puppet.insert(lua.table_from({"name": "wooden-chest", "count": 5, "quality": "rare"}))
puppet.insert(lua.table_from({"name": "wooden-chest", "count": 2}))
tick(2)
take()
pid = {rec[1]: rec[0] for m in of_type(hs, "protos") for rec in m["l"]}
lua.execute("""
function qw_at(surface, x, y, name, ghost, quality)
  for _, e in pairs(surface.find_entities_filtered({ area = { { x - 0.1, y - 0.1 }, { x + 0.1, y + 0.1 } } })) do
    if e.position.x == x and e.position.y == y then
      local is_ghost = e.type == "entity-ghost"
      if is_ghost == ghost and (is_ghost and e.ghost_name or e.name) == name and (quality == nil or e.quality.name == quality) then
        return e
      end
    end
  end
  return nil
end
function qw_mark(e, name, q)
  return e.order_upgrade({ target = { name = name, quality = q }, force = e.force })
end
""")


def at(x, y, name, ghost=False, quality=None):
    return g.qw_at(F.surface, x, y, name, ghost, quality)


def inv_count(name, quality="normal"):
    return inv.get_item_count(lua.table_from({"name": name, "quality": quality}))


def build(item, x, y, d=0, **extra):
    """Sends a build and returns what came back after two ticks."""
    send({"t": "build", "item": item, "x": fixed(x), "y": fixed(y), "d": d, **extra})
    tick(2)
    return take()


def upd_extra(msgs, e):
    """The extras of the last `upd` record of entity `e` in msgs (or {})."""
    rows = [m["e"] for m in of_type(msgs, "upd") if m["e"][0] == e.unit_number]
    return rows[-1][5] if rows and len(rows[-1]) > 5 else {}


def texts(msgs):
    return [m.get("text", "") for m in of_type(msgs, "msg")]


# --- pq: the poles' reach in each quality, after eprops -----------------------------------------
kinds = [m["t"] for m in hs]
check("pq" in kinds and kinds.index("pq") > kinds.index("eprops"), f"pq: sent once after eprops in the handshake: {kinds}")
pq = of_type(hs, "pq")
pl = pq[0]["l"] if pq else []
check(len(pq) == 1 and [pid["small-electric-pole"], "rare", 11.5, 4.5] in pl and [pid["big-electric-pole"], "rare", 34, 4] in pl,
      f"pq: a rare pole's wire reach and supply area (the fake's growth from normal): {pl[:4]}")
check(all(e[1] != "normal" and len(e) == 4 for e in pl), "pq: entries are [proto id, quality not normal, reach, area]")

# --- Shift over the same building in another quality: marked, turned, nothing taken --------------
belt_a = spawn("transport-belt", 4.5, 4.5, force="player", direction=0)
msgs = build("transport-belt", 4.5, 4.5, d=4, ghost=1, q="rare")
check(F.upgrade_marks[belt_a] is not None and F.upgrade_quality[belt_a] == "rare",
      f"Shift over a belt of another quality marks it for the held quality: {F.upgrade_quality[belt_a]}")
check(belt_a.direction == 4, f"Shift over a belt marked turns it to the held direction: {belt_a.direction}")
check(inv_count("transport-belt", "rare") == 3, "Shift over a building takes nothing from the inventory")
ex = upd_extra(msgs, belt_a)
check(ex.get("uq") == "rare" and ex.get("up") == pid["transport-belt"],
      f"uq: the marked belt's record carries its target's quality beside up: {ex}")

# Twice does nothing more, and over the same quality nothing new.
msgs = build("transport-belt", 4.5, 4.5, d=4, ghost=1, q="rare")
check(F.upgrade_quality[belt_a] == "rare" and inv_count("transport-belt", "rare") == 3 and not texts(msgs),
      f"Shift again over the marked belt does nothing more: {texts(msgs)}")
belt_b = spawn("transport-belt", 6.5, 4.5, force="player", direction=0)
msgs = build("transport-belt", 6.5, 4.5, d=0, ghost=1, q="normal")
check(F.upgrade_marks[belt_b] is None and "uq" not in upd_extra(msgs, belt_b),
      "Shift over the same quality marks nothing")

# An enemy's building is left alone.
belt_c = spawn("transport-belt", 8.5, 4.5, force="enemy", direction=0)
msgs = build("transport-belt", 8.5, 4.5, d=4, ghost=1, q="rare")
check(F.upgrade_marks[belt_c] is None and belt_c.direction == 0, "Shift over an enemy's building of another quality does nothing")

# A splitter across (neither its direction nor the opposite) is refused.
sp_a = spawn("splitter", 12.5, 4.0, force="player", direction=0)
msgs = build("splitter", 12.5, 4.0, d=4, ghost=1, q="rare")
check(F.upgrade_marks[sp_a] is None and sp_a.direction == 0 and "Can't place that there" in texts(msgs),
      f"a splitter across the held direction is refused: {texts(msgs)}")

# A splitter in the opposite direction is marked and turned.
sp_b = spawn("splitter", 16.0, 6.5, force="player", direction=0)
msgs = build("splitter", 16.0, 6.5, d=8, ghost=1, q="rare")
check(F.upgrade_quality[sp_b] == "rare" and sp_b.direction == 8,
      f"a splitter in the opposite direction is marked and turned: {F.upgrade_quality[sp_b]} {sp_b.direction}")

# --- vehicles (QW0 review): a car of another quality is neither replaced nor marked, as before QW0 ----
car_a = spawn("car", 6.0, 16.5, force="player", direction=0)
puppet.insert(lua.table_from({"name": "car", "count": 1, "quality": "rare"}))
car_before = inv_count("car", "rare")
msgs = build("car", 6.0, 16.5, d=0, q="rare")
check(at(6.0, 16.5, "car", False, "normal") is not None and inv_count("car", "rare") == car_before
      and "Can't place that there" in texts(msgs),
      f"a rare car over a normal car is refused, the normal one kept and nothing taken: {texts(msgs)}")
car_b = spawn("car", 16.0, 20.5, force="player", direction=0)
msgs = build("car", 16.0, 20.5, d=0, ghost=1, q="rare")
check(F.upgrade_marks[car_b] is None and "uq" not in upd_extra(msgs, car_b),
      f"Shift over a car of another quality marks nothing: {F.upgrade_quality[car_b]}")

# --- a ghost replaced by one of another quality, and kept when the build is refused ------------
spawn("entity-ghost", 4.5, 8.5, force="player", inner_name="wooden-chest")
before = inv_count("wooden-chest", "rare")
msgs = build("wooden-chest", 4.5, 8.5, q="rare")
check(at(4.5, 8.5, "wooden-chest", False, "rare") is not None and at(4.5, 8.5, "wooden-chest", True) is None
      and inv_count("wooden-chest", "rare") == before - 1,
      f"a rare build replaces a normal ghost of the same building: {texts(msgs)}")

spawn("storage-chest", 14.5, 14.5, force="player")
spawn("entity-ghost", 14.5, 14.5, force="player", inner_name="wooden-chest")
before = inv_count("wooden-chest", "rare")
msgs = build("wooden-chest", 14.5, 14.5, q="rare")
check(at(14.5, 14.5, "wooden-chest", True, "normal") is not None and at(14.5, 14.5, "wooden-chest", False, "rare") is None
      and inv_count("wooden-chest", "rare") == before and "Can't place that there" in texts(msgs),
      f"a refused rare build keeps the normal ghost and takes nothing: {texts(msgs)}")

# --- a rare build over a normal building, and over an uncommon ghost ---------------------------
spawn("wooden-chest", 10.5, 13.5, force="player")
before_rare, before_normal = inv_count("wooden-chest", "rare"), inv_count("wooden-chest")
msgs = build("wooden-chest", 10.5, 13.5, q="rare")
check(at(10.5, 13.5, "wooden-chest", False, "rare") is not None and at(10.5, 13.5, "wooden-chest", False, "normal") is None,
      f"a rare build over a normal chest gives a rare one: {texts(msgs)}")
check(inv_count("wooden-chest", "rare") == before_rare - 1 and inv_count("wooden-chest") == before_normal + 1,
      "a rare build over a normal chest takes one rare and hands back the normal one")

spawn("entity-ghost", 12.5, 16.5, force="player", inner_name="wooden-chest", quality="uncommon")
before_rare = inv_count("wooden-chest", "rare")
msgs = build("wooden-chest", 12.5, 16.5, q="rare")
check(at(12.5, 16.5, "wooden-chest", False, "rare") is not None and at(12.5, 16.5, "wooden-chest", True) is None
      and inv_count("wooden-chest", "rare") == before_rare - 1,
      f"a rare build over an uncommon ghost gives a rare one and takes one rare: {texts(msgs)}")

# --- undo and redo of the mark (recorded as an upgrade planner's is) ---------------------------
belt_d = spawn("transport-belt", 2.5, 2.5, force="player", direction=0)
msgs = build("transport-belt", 2.5, 2.5, d=0, ghost=1, q="rare", a=7)
hist = [m for m in of_type(msgs, "hist") if m.get("what") == "upgrade"]
check(hist and F.upgrade_quality[belt_d] == "rare", f"the mark of a Shift build is recorded for undo: {hist}")
if hist:
    h = hist[-1]["h"]
    send({"t": "undo", "h": h})
    tick(2)
    take()
    check(F.upgrade_marks[belt_d] is None, "undo takes the mark away")
    send({"t": "redo", "h": h})
    tick(2)
    take()
    check(F.upgrade_marks[belt_d] is not None and F.upgrade_quality[belt_d] == "rare", "redo marks it again, in the same quality")

# A normal mark carries no uq; a rare one does.
belt_e = spawn("transport-belt", 2.5, 6.5, force="player", direction=0)
g.qw_mark(belt_e, "fast-transport-belt", "normal")
tick(2)
ex = upd_extra(take(), belt_e)
check(ex.get("up") == pid["fast-transport-belt"] and "uq" not in ex, f"uq is absent for a normal target: {ex}")

# --- the pole probe in a quality reaches further ----------------------------------------------
pole_a = spawn("small-electric-pole", 30.5, 30.5, force="player")
pole_b = spawn("small-electric-pole", 37.5, 30.5, force="player")


def probe(i, q=None):
    """Sends pole_wires for a cursor at (41.5, 30.5) and returns the pwr reply's w as a set (or None)."""
    msg = {"t": "pole_wires", "item": "small-electric-pole", "x": fixed(41.5), "y": fixed(30.5), "i": i}
    if q is not None:
        msg["q"] = q
    send(msg)
    tick(2)
    replies = of_type(take(), "pwr")
    return set(replies[-1]["w"]) if replies else None


check(probe(1) == {pole_b.unit_number}, "the probe of a normal pole reaches the near pole only")
check(probe(2, "rare") == {pole_a.unit_number, pole_b.unit_number}, "the probe of a rare pole reaches the far pole too")
check(not [e for e in F.surface.entities.values() if e.name == "entity-ghost" and e.position.x == 41.5],
      "the probe destroys its ghost")


# --- no quality, no pq entries (a fresh game with every quality hidden) -------------------------
fresh_world()
lua.execute("for n, q in pairs(prototypes.quality) do if n ~= 'normal' then q.hidden = true end end")
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
tick(30)
pq0 = of_type(take(), "pq")
check(len(pq0) == 1 and pq0[0]["l"] == [], f"pq: empty when no quality is shown: {pq0}")
