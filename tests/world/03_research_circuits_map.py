# Bridge test slice 03_research_circuits_map.py (lines 3605-5898 of original test_bridge.py)
# --- research ---------------------------------------------------------------------------------------
lua.eval("function() storage.f3d.techs_dirty = true end")()
tick(2)
techs = {r[0]: r for m in of_type(take(), "techs") for r in m["l"]}
check(set(techs) == {"automation", "logistics", "steel-processing"}, f"techs: every shown technology: {sorted(techs)}")
check(techs.get("logistics", [0] * 8)[2:8] == [["automation"], [["automation-science-pack", 1]], 10, 10, 0, ""]
      and techs["automation"][6] == 1 and techs["steel-processing"][6] == 2,
      f"techs: prerequisites, cost, time, state (locked/available/researched): {techs.get('logistics')}")
check(len(techs.get("automation", [])) == 15 and techs["automation"][8] == [["unlock-recipe", "iron-gear-wheel", 0]]
      and techs["automation"][9:] == [1, 1, [], 0, "", 1] and techs["logistics"][14] == 0,
      f"techs: effects, level, max level, trigger detail, saved progress, formula, essential: {techs.get('automation')}")
send({"t": "research", "name": "automation"})
send({"t": "research", "name": "logistics"})
send({"t": "research", "name": "secret"})
tick(2)
msgs = take()
rs = of_type(msgs, "rs")
check(rs and rs[-1]["cur"] == "automation" and rs[-1]["q"] == ["automation", "logistics"],
      f"research starts one and queues the next (the queue's first is the current research, as Factorio's): {rs[-1:]}")
check(any(m["text"] == "Can't research secret" for m in of_type(msgs, "msg")), "hidden technologies can't be researched")
g.game.forces.player.research_progress = 0.4
send({"t": "research_cancel", "name": "logistics"})
tick(2)
rs = of_type(take(), "rs")
check(rs and rs[-1]["q"] == ["automation"] and rs[-1]["pr"] == 400, f"research_cancel takes it off the queue: {rs[-1:]}")
send({"t": "research_cancel", "name": "automation"})
tick(4)
msgs = take()
rs = of_type(msgs, "rs")
check(rs and rs[-1]["cur"] == "", "and stops the current research")
saved = {r[0]: r[12] for m in of_type(msgs, "techs") for r in m["l"]}
check(saved.get("automation") == 400, f"a stopped research's saved progress goes to the client (techs again): {saved}")
g.game.forces.player.technologies.automation.researched = True
finished_at = g.game.tick
F["raise"]("on_research_finished", lua.table_from({"research": g.game.forces.player.technologies.automation}))
tick(1)
first = take()
tick(5)
msgs = first + take()
techs = {r[0]: r[6] for m in of_type(msgs, "techs") for r in m["l"]}
check(techs.get("automation") == 2 and techs.get("logistics") == 1, f"finished research resends the tree: {techs}")
# K23: `rdone` names what finished, once (reliable), the research after it right behind (`rs`).
done = of_type(msgs, "rdone")
check(len(done) == 1 and done[0]["l"] == [["automation", 0]] and "n" not in done[0] and done[0]["tick"] == finished_at,
      f"research completed: one rdone naming the technology (level 0: it has one), its tick: {done}")
check(of_type(first, "rdone") and of_type(first, "rs") and first.index(of_type(first, "rs")[0]) > first.index(done[0]),
      f"and the research status after it in the same tick: {[m['t'] for m in first]}")
check(not [m for m in of_type(msgs, "msg") if "automation" in m.get("text", "")], "no msg as well (the client says it)")
g.game.forces.player.technologies.automation.researched = False
# Several in one tick are one message (Factorio's chime plays once for them); an infinite technology
# names the level it finished (its `level` is the next one by then); another force's research isn't
# the character's; past 100, `n` counts the rest.
lua.execute("""
local f = game.forces.player
local proto = setmetatable({ level = 3, max_level = 4294967295, hidden = false }, { __index = function(_, k) error("LuaTechnologyPrototype doesn't contain key " .. tostring(k), 2) end })
local function tech(name, force, level, researched, p)
  return setmetatable({ name = name, force = force, level = level, researched = researched, prototype = p },
    { __index = function(_, k) error("LuaTechnology doesn't contain key " .. tostring(k), 2) end })
end
storage.k23 = {
  tech("mining-productivity-3", f, 8, false, proto),
  tech("logistics", f, 1, true, f.technologies.logistics.prototype),
  tech("automation", game.forces.enemy, 1, true, f.technologies.automation.prototype),
}
""")
take()
for t in lua.eval("storage.k23").values():
    F["raise"]("on_research_finished", lua.table_from({"research": t}))
tick(1)
done = of_type(take(), "rdone")
check(len(done) == 1 and done[0]["l"] == [["mining-productivity-3", 7], ["logistics", 0]],
      f"rdone: one message a tick, an infinite level by the one finished, not another force's: {done}")
for _ in range(105):
    F["raise"]("on_research_finished", lua.table_from({"research": g.storage.k23[2]}))
tick(1)
done = of_type(take(), "rdone")
check(len(done) == 1 and len(done[0]["l"]) == 100 and done[0].get("n") == 5, f"rdone: 100 named, n the rest: {[(len(m['l']), m.get('n')) for m in done]}")
g.storage.k23 = None
tick(4)
take()
# L12: a technology whose prerequisites aren't all researched is queued after the missing ones, in order, as
# Factorio's technology screen does: 2.1.24's add_research alone refuses it, and refuses trigger technologies and an
# eighth in the queue (measured in real headless 2.1.24; the fake does the same). The owner's case: Plastics being
# researched, Advanced circuits queued behind it.
lua.execute("""
local f = game.forces.player
local T = f.technologies
local function proto(trigger)
  return { hidden = false, essential = false, effects = {}, level = 1, max_level = 1, research_trigger = trigger }
end
local function add(name, pres, trigger)
  local p = {}
  for _, n in ipairs(pres) do p[n] = T[n] end
  T[name] = F.make_tech(name, p, { prototype = proto(trigger), force = f })
  prototypes.technology[name] = T[name].prototype
end
f.research_queue = {}
add("l12-plastics", { "logistics" })
add("l12-circuits", { "l12-plastics", "automation" })
add("l12-oil", {}, { type = "mine-entity", entity = "crude-oil" })
add("l12-gas", { "l12-oil" })
add("l12-d1", {}) add("l12-d2", { "l12-d1" }) add("l12-d3", { "l12-d2" }) add("l12-d4", { "l12-d3" })
""")
take()
send({"t": "research", "name": "l12-plastics"})
tick(2)
rs = of_type(take(), "rs")
check(rs and rs[-1]["cur"] == "automation" and rs[-1]["q"] == ["automation", "logistics", "l12-plastics"],
      f"research of a locked technology: its missing prerequisites queued first, in order, then it: {rs[-1:]}")
send({"t": "research", "name": "l12-circuits"})
tick(2)
rs = of_type(take(), "rs")
check(rs and rs[-1]["q"] == ["automation", "logistics", "l12-plastics", "l12-circuits"],
      f"one whose prerequisites are queued goes behind them (Advanced circuits behind Plastics): {rs[-1:]}")
send({"t": "research", "name": "l12-gas"})
tick(2)
msgs = take()
rs = of_type(msgs, "rs")
check(rs and rs[-1]["q"] == ["automation", "logistics", "l12-plastics", "l12-circuits"]
      and any(m["text"] == "Can't research l12-gas yet: l12-oil is unlocked by doing its task" for m in of_type(msgs, "msg")),
      f"a trigger technology on the way: nothing queued, and why: {rs[-1:]}, {[m['text'] for m in of_type(msgs, 'msg')]}")
send({"t": "research", "name": "l12-d4"})
tick(2)
msgs = take()
rs = of_type(msgs, "rs")
check(rs and rs[-1]["q"] == ["automation", "logistics", "l12-plastics", "l12-circuits"]
      and any(m["text"] == "Research queue full: l12-d4 needs 3 more queued first" for m in of_type(msgs, "msg")),
      f"a chain past the queue's 7: what was queued for it comes off again: {rs[-1:]}, {[m['text'] for m in of_type(msgs, 'msg')]}")
g.storage.f3d_perf = lua.table_from({"research_chain": False})
lua.execute("game.forces.player.research_queue = {}")
send({"t": "research", "name": "l12-plastics"})
tick(2)
msgs = take()
rs = of_type(msgs, "rs")
check(rs and rs[-1]["q"] == [] and any(m["text"] == "Can't research l12-plastics yet" for m in of_type(msgs, "msg")),
      f"/f3d-perf research_chain off: add_research alone, refused as before: {rs[-1:]}")
g.storage.f3d_perf = None
lua.execute("""
local f = game.forces.player
f.research_queue = {}
for _, n in ipairs({ "l12-plastics", "l12-circuits", "l12-oil", "l12-gas", "l12-d1", "l12-d2", "l12-d3", "l12-d4" }) do
  f.technologies[n] = nil
  prototypes.technology[n] = nil
end
storage.f3d.techs_dirty = true
""")
tick(4)
take()
# A technology unlocking thousands of recipes (Space Exploration's recycling, 3,253) made one record
# of 187 KB, past a datagram, and its whole message was lost: the record keeps what fits under 30 KB
# and says how many it left out, and every message stays under 40 KB, `parts` growing to count them.
lua.execute("""
local p = game.forces.player.technologies.logistics.prototype
local many = {}
for i = 1, 3500 do many[i] = { type = "unlock-recipe", recipe = "a-rather-long-modded-recycling-recipe-" .. i } end
rawset(p, "effects", many)
""")
g.storage.f3d.techs_dirty = True
tick(4)
msgs = of_type(take(), "techs")
sizes = [len(json.dumps(m)) for m in msgs]
recs = {r[0]: r for m in msgs for r in m["l"]}
big = recs.get("logistics")
check(msgs and max(sizes) < 45000 and all(m["part"] < m["parts"] for m in msgs[:-1]) and msgs[-1]["part"] == msgs[-1]["parts"]
      and [m["part"] for m in msgs] == list(range(1, len(msgs) + 1)),
      f"techs: every message under the limit, parts counted to the last: {[(m['part'], m['parts']) for m in msgs]} {sizes}")
check(big is not None and len(big) == 16 and len(big[8]) + big[15] == 3500 and len(json.dumps(big)) < 31000 and "automation" in recs,
      f"techs: a giant record keeps what fits and says how many effects it left out: {big and (len(big), len(big[8]), big[15:])}")
lua.execute('rawset(game.forces.player.technologies.logistics.prototype, "effects", {})')
g.storage.f3d.techs_dirty = True
tick(4)
take()
# A job saved by an older bridge mid-send (part/parts, no block) is started over, not an error.
lua.execute('storage.f3d.techs_job = { names = { "automation" }, part = 1, parts = 3 }')
tick(4)
msgs = of_type(take(), "techs")
check(msgs and msgs[-1]["part"] == msgs[-1]["parts"] and g.storage.f3d.techs_job is None,
      f"techs: an older bridge's job in a save sends the tree again: {[(m['part'], m['parts']) for m in msgs]}")

# --- fast-replace, rails, rolling stock, quality ----------------------------------------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
inv = puppet.get_main_inventory()
belts = inv.get_item_count("transport-belt")
spot = {"x": new_belt[2], "y": new_belt[3]}  # the belt built and turned south above
send({"t": "build", "item": "transport-belt", "d": 4, **spot})
tick(2)
msgs = take()
upd = of_type(msgs, "upd")
check(upd and upd[-1]["e"][4] == 4 and not of_type(msgs, "add") and inv.get_item_count("transport-belt") == belts,
      f"building a belt over the same belt turns it, for free: {upd[-1:]}")
send({"t": "build", "item": "transport-belt", "d": 4, **spot})
tick(2)
msgs = take()
check(not (of_type(msgs, "upd") or of_type(msgs, "add") or of_type(msgs, "msg")), "and over itself facing the same way does nothing")
puppet.insert(lua.table_from({"name": "fast-transport-belt", "count": 2}))
send({"t": "build", "item": "fast-transport-belt", "d": 4, **spot})
tick(2)
msgs = take()
dels, adds = of_type(msgs, "del"), of_type(msgs, "add")
check(dels and dels[0]["u"] == new_belt[0] and adds and adds[0]["e"][1] == eid["fast-transport-belt"] and adds[0]["e"][2:5] == [spot["x"], spot["y"], 4],
      f"a faster belt fast-replaces it: del then add: {dels[:1]} {adds[:1]}")
check(inv.get_item_count("fast-transport-belt") == 1 and inv.get_item_count("transport-belt") == belts + 1,
      "the fast belt is used and the old belt comes back")
# J9: a splitter stands on the tile edge between the two belts it covers: it lands where the cursor
# snaps it (the nearest tile corner across, the tile along), replacing both, each sent gone and given back.
j9_belts = [spawn("transport-belt", 1.5, 7.5, force="player"), spawn("transport-belt", 2.5, 7.5, force="player")]
j9_units = sorted(b.unit_number for b in j9_belts)
belts = inv.get_item_count("transport-belt")
puppet.insert(lua.table_from({"name": "splitter", "count": 1}))
send({"t": "build", "item": "splitter", "x": fixed(1.9), "y": fixed(7.7), "d": 0})
tick(2)
msgs = take()
adds = [a["e"] for a in of_type(msgs, "add") if a["e"][1] == eid["splitter"]]
check(sorted(d["u"] for d in of_type(msgs, "del")) == j9_units and adds and adds[0][2:5] == [fixed(2), fixed(7.5), 0]
      and inv.get_item_count("transport-belt") == belts + 2,
      f"J9: a splitter over two belts replaces both where it was aimed: {adds[:1]}, dels {[d['u'] for d in of_type(msgs, 'del')]}")
# J9: at negative coordinates the same rule (floor): a point a hair left of the tile middle at -3.5 (the client
# sends it rounded down, -897) is the tile edge at -4; the middle itself (-896, what a client cutting towards zero
# sent for that point) is the edge at -3, one tile over.
puppet.insert(lua.table_from({"name": "splitter", "count": 2}))
j9_home = {"x": puppet.position.x, "y": puppet.position.y}
puppet.teleport(lua.table_from({"x": -3.5, "y": -20.5}))
for j9_x, j9_y in ((-897, fixed(-22.3)), (-896, fixed(-24.3))):
    send({"t": "build", "item": "splitter", "x": j9_x, "y": j9_y, "d": 0})
    tick(2)
take()
puppet.teleport(lua.table_from(j9_home))
# (Read from the game: the client doesn't watch that chunk, so no `add` comes.)
j9_at = sorted(([e.position.x, e.position.y] for e in F.surface.entities.values() if e.name == "splitter" and e.position.y < -20),
               key=lambda p: -p[1])
check(j9_at == [[-4, -22.5], [-3, -24.5]],
      f"J9: left of zero a splitter sent a hair under a tile's middle stands on the edge below it, the middle itself on the edge above: {j9_at}")
for e in list(F.surface.entities.values()):
    if e.name == "splitter":
        e.destroy()
take()

# M2: an underground pair the character builds over a run of belts mines the belts between (and their items)
# into the character, as Factorio's player build does ("Any belts in between the entrance and exit of the
# underground belt will be mined automatically"); pipes-to-ground over pipes the same. Only a plain run: every
# tile between a belt the pair's way, straight, fed by nothing from the side (a pipe with no connection off the
# line); anything else and none go. The ends' own belts and their items come back too.
m2_x0 = math.floor(puppet.position.x)
m2_y0 = math.floor(puppet.position.y) + 8


M2_TYPES = ("transport-belt", "underground-belt", "pipe", "pipe-to-ground")


def m2_clear():
    for e in list(F.surface.entities.values()):
        p = e.position
        if e.valid and e.type in M2_TYPES and m2_x0 - 1 <= p.x <= m2_x0 + 8 and m2_y0 - 2 <= p.y <= m2_y0 + 2:
            e.destroy()
    take()


def m2_row(dy, name="transport-belt", n=7, d=4, items=False):
    row = [spawn(name, m2_x0 + i + 0.5, m2_y0 + dy + 0.5, force="player", direction=d) for i in range(n)]
    if items:
        for i, b in enumerate(row):
            F.put_on_belt(b, 1, "iron-plate", 0.5, 9000 + 10 * dy + i)
    return row


def m2_pair(dy, item="underground-belt", d_in=4, d_out=4, at=(0, 5)):
    puppet.insert(lua.table_from({"name": item, "count": 2}))
    for x, d in zip(at, (d_in, d_out)):
        send({"t": "build", "item": item, "x": fixed(m2_x0 + x + 0.5), "y": fixed(m2_y0 + dy + 0.5), "d": d})
    tick(2)
    return take()


m2_clear()
row = m2_row(0, items=True)
beside = m2_row(1)  # the next line over, the same way: not the pair's
middle = {b.unit_number for b in row[1:5]}
ends = {row[0].unit_number, row[5].unit_number}
belts0, plates0 = inv.get_item_count("transport-belt"), inv.get_item_count("iron-plate")
msgs = m2_pair(0)
pair = [e for e in F.surface.entities.values() if e.valid and e.name == "underground-belt" and e.position.y == m2_y0 + 0.5]
mnd = {m["u"]: m for m in of_type(msgs, "mnd")}
check(len(pair) == 2 and all(not b.valid for b in row[1:6]) and row[6].valid and all(b.valid for b in beside),
      f"M2: an underground pair over a run mines the belts between, the line beside and the belt after it stay: "
      f"{[b.valid for b in row]} {[b.valid for b in beside]}")
check(set(mnd) == middle and all(m["g"] == 1 and ["transport-belt", 1] in m["l"] and ["iron-plate", 1] in m["l"]
                                 for m in mnd.values()),
      f"M2: each belt between is said at once (`mnd`), gone, its belt and its item to the character: {sorted(mnd)}")
check({d["u"] for d in of_type(msgs, "del")} >= middle | ends,
      f"M2: their `del`s, and the ends' replaced belts': {[d['u'] for d in of_type(msgs, 'del')]}")
check(inv.get_item_count("transport-belt") == belts0 + 6 and inv.get_item_count("iron-plate") == plates0 + 6
      and inv.get_item_count("underground-belt") == 0,
      f"M2: the four between and the two the ends replaced come back with their six plates: "
      f"belts +{inv.get_item_count('transport-belt') - belts0}, plates +{inv.get_item_count('iron-plate') - plates0}")
inv_k = [m["k"] for m in of_type(msgs, "inv")]
check(bool(inv_k), f"M2: the inventory is sent at once with them: {inv_k}")

# Not a plain run: nothing between goes (the ends are still built over their belts).
m2_cases = {}
m2_clear()
side = m2_row(0)
feeder = spawn("transport-belt", m2_x0 + 2.5, m2_y0 - 0.5, force="player", direction=8)
F.link_belts(feeder, side[2])
m2_pair(0)
m2_cases["a belt fed from the side"] = [b.valid for b in side[1:5]]
m2_clear()
back = m2_row(0)
back[3].direction = 12
m2_pair(0)
m2_cases["a belt the other way"] = [b.valid for i, b in enumerate(back[1:5]) if i != 2]
m2_clear()
gap = m2_row(0)
gap[2].destroy()
m2_pair(0)
m2_cases["a gap"] = [b.valid for b in (gap[1], gap[3], gap[4])]
m2_clear()
bent = m2_row(0)
F.entity_data(bent[2]).belt_shape = "left"
m2_pair(0)
m2_cases["a curve"] = [b.valid for b in bent[1:5]]
m2_clear()
west = m2_row(0, d=12)
m2_pair(0)  # the pair goes east under belts going west
m2_cases["belts going the other way"] = [b.valid for b in west[1:5]]
for name, kept in m2_cases.items():
    check(all(kept), f"M2: {name} between keeps the run: {kept}")

# Pipes-to-ground over pipes: the same, and a branch keeps them.
m2_clear()
pipes = m2_row(0, name="pipe")
pipes0 = inv.get_item_count("pipe")
msgs = m2_pair(0, item="pipe-to-ground", d_in=12, d_out=4)
ptg = [e for e in F.surface.entities.values() if e.valid and e.name == "pipe-to-ground"]
check(len(ptg) == 2 and all(not p.valid for p in pipes[:6]) and pipes[6].valid
      and inv.get_item_count("pipe") == pipes0 + 6 and inv.get_item_count("pipe-to-ground") == 0
      and {m["u"] for m in of_type(msgs, "mnd")} == {p.unit_number for p in pipes[1:5]},
      f"M2: a pipe-to-ground pair over pipes mines the pipes between: {[p.valid for p in pipes]}, "
      f"pipes +{inv.get_item_count('pipe') - pipes0}")
m2_clear()
pipes = m2_row(0, name="pipe")
spawn("pipe", m2_x0 + 3.5, m2_y0 - 0.5, force="player")
m2_pair(0, item="pipe-to-ground", d_in=12, d_out=4)
check(all(p.valid for p in pipes[1:5]), f"M2: a pipe with a branch between keeps the pipes: {[p.valid for p in pipes]}")

# A full inventory: mined anyway, the rest spilled at the character's feet, as Factorio's build spills it.
m2_clear()
row = m2_row(0, items=True)
spilled0 = len(F.spilled)
F.inventory_space = 3
m2_pair(0)
F.inventory_space = float("inf")
check(all(not b.valid for b in row[1:5]) and len(F.spilled) > spilled0,
      f"M2: a full inventory still mines the run, the rest spilled: {len(F.spilled) - spilled0} stacks")

# /f3d-perf under_clear off: as before (the run stays, an end's items deleted with its belt).
m2_clear()
row = m2_row(0, items=True)
g.storage.f3d_perf = lua.table_from({"under_clear": False})  # (set_perf, below)
plates0 = inv.get_item_count("iron-plate")
msgs = m2_pair(0)
g.storage.f3d_perf = None
check(all(b.valid for b in row[1:5]) and not of_type(msgs, "mnd") and inv.get_item_count("iron-plate") == plates0,
      f"M2: under_clear off: the belts between stay and no `mnd`, as before: {[b.valid for b in row]}")
m2_clear()

puppet.insert(lua.table_from({"name": "rail", "count": 3}))
send({"t": "build", "item": "rail", "x": int(4.2 * 256), "y": int(3.7 * 256), "d": 0})
tick(2)
adds = of_type(take(), "add")
check(adds and adds[0]["e"][1] == eid["straight-rail"] and adds[0]["e"][2:4] == [5 * 256, 3 * 256],
      f"rail (a 2.x rail planner) builds a straight rail on the two-tile grid: {adds[:1]}")
puppet.insert(lua.table_from({"name": "locomotive", "count": 2}))
send({"t": "build", "item": "locomotive", "x": int(5.4 * 256), "y": int(3.8 * 256), "d": 12})
send({"t": "build", "item": "locomotive", "x": int(-6 * 256), "y": int(-6 * 256), "d": 0})
tick(2)
msgs = take()
locos = [e for e in F.surface.entities.values() if e.name == "locomotive"]
check(len(locos) == 1 and (locos[0].position.x, locos[0].position.y, locos[0].direction) == (5, 3, 0),
      "rolling stock goes onto the nearest rail, along it")
check(any(m["text"] == "Rolling stock goes on rails" for m in of_type(msgs, "msg")), "and not where there is no rail")
# Issue #13: a rolling stock ghost is sent facing its way (its orientation: its direction reads
# north), and when it goes (robots build the train, which is a mover and never `add`ed) its del.
locos[0].destroy()
tick(2)
take()
send({"t": "build", "item": "locomotive", "x": int(5.4 * 256), "y": int(3.8 * 256), "d": 8, "ghost": 1})
tick(2)
stock_ghosts = [m["e"] for m in of_type(take(), "add") if m["e"][1] == eid["entity-ghost"]]
check(len(stock_ghosts) == 1 and stock_ghosts[0][5].get("gh") == eid["locomotive"] and stock_ghosts[0][4] == 8,
      f"#13: a locomotive ghost is sent facing its orientation (south), not its direction: {stock_ghosts}")
stock_ghost = next(e for e in F.surface.entities.values() if e.name == "entity-ghost" and e.ghost_name == "locomotive")
stock_ghost.revive()  # what a construction robot does, raising on_robot_built_entity for a mover
tick(2)
msgs = take()
built = [e for e in F.surface.entities.values() if e.name == "locomotive"]
check(stock_ghosts and any(d["u"] == stock_ghosts[0][0] for d in of_type(msgs, "del")) and len(built) == 1
      and built[0].direction == 8, f"#13: the train built from the ghost sends the ghost's del: {of_type(msgs, 'del')}")

inv.remove(lua.table_from({"name": "transport-belt", "count": 999}))
puppet.insert(lua.table_from({"name": "transport-belt", "count": 2, "quality": "rare"}))
puppet.insert(lua.table_from({"name": "transport-belt", "count": 1}))
send({"t": "build", "item": "transport-belt", "x": int(0.5 * 256), "y": int(7.5 * 256), "d": 0, "q": "rare"})
send({"t": "build", "item": "transport-belt", "x": int(1.5 * 256), "y": int(7.5 * 256), "d": 0})
send({"t": "build", "item": "transport-belt", "x": int(2.5 * 256), "y": int(7.5 * 256), "d": 0})
tick(2)
adds = [m["e"] for m in of_type(take(), "add")]
check([a[5].get("q") for a in adds] == ["rare", None],
      f"q picks the stack's quality; without it normal comes first; with none of that left nothing is built: {[a[5] for a in adds]}")
contents = {(it["name"], it["quality"]): it["count"] for it in inv.get_contents().values() if it["name"] == "transport-belt"}
check(contents == {("transport-belt", "rare"): 1}, f"each build used its own stack; the rare belt left is not built with: {contents}")
for e in list(F.surface.entities.values()):
    if e.name in ("locomotive", "straight-rail") or (e.name == "transport-belt" and e.position.y == 7.5):
        e.destroy()

# --- tiles, capsules, the rail planner ----------------------------------------------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
puppet.insert(lua.table_from({"name": "concrete", "count": 5}))
puppet.insert(lua.table_from({"name": "stone-brick", "count": 1}))
F.surface.set_tile(4, 3, "stone-path")
while g.game.tick % 30 != 10:  # (SB2: well clear of inventory.tick's 30-tick report)
    tick()
take()
send({"t": "tile", "item": "concrete", "x": fixed(4.6), "y": fixed(3.6), "n": 2})
tick(2)
msgs = take()
flat = [v for m in of_type(msgs, "tiles") for v in m["l"]]
laid = {(flat[i], flat[i + 1]): flat[i + 2] for i in range(0, len(flat), 3)}
check(laid == {(x, y): tid["concrete"] for x in (4, 5) for y in (3, 4)} and inv.get_item_count("concrete") == 1
      and inv.get_item_count("stone-brick") == 2,
      f"tile: a 2x2 brush on the nearest corner, one concrete each, the stone path under it comes back: {laid}")
concrete_slots = [sum(v[1] for v in m["l"]["main"] if v != 0 and v[0] == "concrete") for m in of_type(msgs, "slots")]
check(concrete_slots and concrete_slots[-1] == inv.get_item_count("concrete"),
      f"SB2: laying tiles sends the slots at once: {concrete_slots}")
send({"t": "tile", "item": "concrete", "x": fixed(-45.5), "y": fixed(0.5), "n": 1})
send({"t": "tile", "item": "concrete", "x": fixed(4.5), "y": fixed(3.5), "n": 1})
tick(2)
check(not of_type(take(), "tiles") and inv.get_item_count("concrete") == 1, "not on water (its condition), nor on itself")
send({"t": "tile", "item": "concrete", "x": fixed(8.5), "y": fixed(12.5), "n": 3, "ghost": 1})
tick(2)
ghosts = [m["e"] for m in of_type(take(), "add") if m["e"][1] == eid["tile-ghost"]]
check(len(ghosts) == 9 and all(g[5].get("tg") == tid["concrete"] for g in ghosts) and inv.get_item_count("concrete") == 1,
      f"ghost: tile ghosts for the robots (extra.tg), no items: {ghosts[:1]}")
while g.game.tick % 30 != 10:  # (SB2: well clear of inventory.tick's 30-tick report)
    tick()
take()
send({"t": "tile_mine", "x": fixed(4.5), "y": fixed(3.5), "n": 1})
send({"t": "tile_mine", "x": fixed(8.5), "y": fixed(12.5), "n": 3})
tick(2)
msgs = take()
flat = [v for m in of_type(msgs, "tiles") for v in m["l"]]
check(flat == [4, 3, tid["grass-1"]] and inv.get_item_count("concrete") == 2 and len(of_type(msgs, "del")) == 9,
      f"tile_mine: the tile back into the inventory (LuaControl.mine_tile), tile ghosts removed: {flat}")
mined_slots = [sum(v[1] for v in m["l"]["main"] if v != 0 and v[0] == "concrete") for m in of_type(msgs, "slots")]
check(mined_slots and mined_slots[-1] == inv.get_item_count("concrete"),
      f"SB2: mining tiles sends the slots at once: {mined_slots}")
for e in list(F.surface.entities.values()):
    if e.type == "tile-ghost":
        e.destroy()

# TL1: a tile change is sent as one `tiles` message per chunk, each with that chunk's tiles only, and it goes with
# its chunk: after a snapshot of that chunk already on its way, so the snapshot can't put the old tile back.
def lay_tiles(points, name):
    F.surface.set_tiles(lua.table_from([lua.table_from({"name": name, "position": {"x": x, "y": y}}, recursive=True)
                                        for x, y in points]), True, False, True, True)


def chunk_tiles(m, grid):
    """Writes a chunk message's run-length tiles into grid (row by row, 32 tiles a row, as read_tiles)."""
    i = 0
    for k in range(0, len(m["tiles"]), 2):
        for _ in range(m["tiles"][k + 1]):
            grid[(m["cx"] * 32 + i % 32, m["cy"] * 32 + i // 32)] = m["tiles"][k]
            i += 1


send({"t": "resync", "full": 0, "c": [[0, 0], [1, 0]]})
tick(60)
take()
lay_tiles([(31, 3), (32, 3)], "concrete")
tick(2)
per = sorted(m["l"] for m in of_type(take(), "tiles"))
check(per == [[31, 3, tid["concrete"]], [32, 3, tid["concrete"]]],
      f"TL1: a tile change in two chunks is one tiles message for each, with that chunk's tile: {per}")

lua.execute('settings.global["f3d-bytes-per-tick"].value = 1')
send({"t": "resync", "full": 0, "c": [[0, 0], [1, 0]]})
held = []
for _ in range(60):
    tick(1)
    held += take()
    if g.storage.f3d.outbox_chunks["1,0"]:
        break
check(g.storage.f3d.outbox_chunks["1,0"], "TL1: the snapshot of chunk 1,0 waits in the outbox (one byte a tick)")
lay_tiles([(40, 4)], "concrete")
tick(40)
msgs = held + take()
ci = [i for i, m in enumerate(msgs) if m["t"] == "chunk" and (m.get("cx"), m.get("cy")) == (1, 0)]
ti = [i for i, m in enumerate(msgs) if m["t"] == "tiles" and m["l"][:2] == [40, 4]]
# (a chunk's regular refresh may follow: it was read after the change, so it has the tile)


def tile_in(chunk, x, y):
    left = y * 32 + x
    for tile, n in zip(chunk["tiles"][::2], chunk["tiles"][1::2]):
        if left < n:
            return tile
        left -= n


check(ci and ti and ci[0] < ti[0] and all(tile_in(msgs[i], 8, 4) == tid["concrete"] for i in ci if i > ti[0]),
      f"TL1: a tiles message for a chunk whose snapshot waits comes after that chunk message: chunk {ci}, tiles {ti}")
lua.execute('settings.global["f3d-bytes-per-tick"].value = 131072')
tick(30)
take()

# TL1: a tile changed while its chunk is being read (over several ticks) still ends with the new tile on the client,
# when every chunk and tiles message is applied in the order received.
snap_step = lua.eval("function() local s = storage.f3d.snap return s and s.step or -1 end")
old_tile = F.surface.get_tile(41, 5).name
send({"t": "budget", "u": 50})
send({"t": "resync", "full": 0, "c": [[1, 0]]})
got = []
for _ in range(200):
    tick(1)
    got += take()
    if snap_step() >= 1:
        break
check(snap_step() >= 1, f"TL1: the chunk 1,0 is being read over several ticks: step {snap_step()}")
lay_tiles([(41, 5)], "concrete")
tick(60)
got += take()
send({"t": "budget", "u": 300})
world_mod = g.package.loaded["scripts.world"]
for _ in range(2000):
    if world_mod.queue_length() == 0:
        break
    tick(1)
    got += take()
tick(30)
got += take()
grid = {}
for m in got:
    if m["t"] == "chunk" and "tiles" in m:
        chunk_tiles(m, grid)
    elif m["t"] == "tiles":
        for i in range(0, len(m["l"]), 3):
            grid[(m["l"][i], m["l"][i + 1])] = m["l"][i + 2]
check(old_tile != "concrete" and grid.get((41, 5)) == tid["concrete"],
      f"TL1: a tile changed while its chunk is read ends as the new tile on the client: {old_tile} -> {grid.get((41, 5))}")

puppet.insert(lua.table_from({"name": "grenade", "count": 2}))
send({"t": "throw", "item": "grenade", "x": fixed(puppet.position.x + 5), "y": fixed(puppet.position.y)})
send({"t": "throw", "item": "grenade", "x": fixed(puppet.position.x + 30), "y": fixed(puppet.position.y)})
tick(2)
msgs = take()
check(len(F.capsules) == 1 and F.capsules[1].name == "grenade" and inv.get_item_count("grenade") == 1
      and any(m["text"] == "Out of range" for m in of_type(msgs, "msg")),
      "throw: LuaItemStack.use_capsule at the target in range (one used), not out of range")
puppet.insert(lua.table_from({"name": "cliff-explosives", "count": 1}))
send({"t": "throw", "item": "cliff-explosives", "x": fixed(puppet.position.x + 3), "y": fixed(puppet.position.y)})
tick(2)
check(len(F.capsules) == 1 and any(m["text"] == "No cliff there" for m in of_type(take(), "msg")),
      "cliff explosives need a cliff in their radius")

inv.remove(lua.table_from({"name": "rail", "count": 999}))
puppet.insert(lua.table_from({"name": "rail", "count": 3}))
px, py = puppet.position.x, puppet.position.y
rx, ry = math.floor(px / 2) * 2 + 1, math.floor(py / 2) * 2 + 1
path = [["straight-rail", fixed(rx), fixed(ry + 6), 0], ["curved-rail-a", fixed(rx), fixed(ry + 9), 8],
        ["straight-rail", fixed(rx), fixed(ry + 24), 0]]
send({"t": "rails", "item": "rail", "l": path})
tick(2)
msgs = take()
adds = [m["e"] for m in of_type(msgs, "add")]
got = sorted((a[1], a[5].get("gh") if len(a) > 5 else None) for a in adds)
check(got == sorted([(eid["straight-rail"], None), (eid["entity-ghost"], eid["curved-rail-a"]), (eid["entity-ghost"], eid["straight-rail"])])
      and inv.get_item_count("rail") == 2 and any("2 rail pieces placed as ghosts" in m["text"] for m in of_type(msgs, "msg")),
      f"rails: the planner's pieces in order, ghosts where rails run out (a curve costs 3) or out of reach: {got}")
send({"t": "rails", "item": "rail", "l": [["assembling-machine-1", fixed(rx), fixed(ry), 0]]})
tick(2)
check(any(m["text"] == "Can't build that with rail" for m in of_type(take(), "msg")), "and nothing the planner can't build")
for e in list(F.surface.entities.values()):
    if e.type in ("straight-rail", "curved-rail-a") or (e.type == "entity-ghost" and e.ghost_name in ("straight-rail", "curved-rail-a")):
        e.destroy()

# --- fluids, wires, power ------------------------------------------------------------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
pole_a = spawn("small-electric-pole", 14.5, 5.5, force="player")
pole_b = spawn("small-electric-pole", 18.5, 5.5, force="player")
F.connect(pole_a, pole_b, g.defines.wire_type.copper)
F.connect(pole_a, pole_b, g.defines.wire_type.red)
pipe = spawn("pipe", 12.5, 6.5, force="player")
F.set_fluid(pipe, 1, lua.table_from({"name": "water", "amount": 80, "temperature": 15}))
send({"t": "resync", "full": 0, "c": [[0, 0]]})
tick(60)
msgs = take()
recs = {r[0]: r for m in of_type(msgs, "ents") for r in m["e"]}
check(recs.get(pole_a.unit_number, [None] * 6)[5:] == [{"w": [pole_b.unit_number], "r": [pole_b.unit_number]}],
      f"pole records carry their copper and red wires by unit number: {recs.get(pole_a.unit_number)}")
fl = [m["l"] for m in of_type(msgs, "fl")]
check(fl and [pipe.unit_number, 1, fid["water"], 80, 100, 15] == fl[-1][fl[-1].index(pipe.unit_number):fl[-1].index(pipe.unit_number) + 6],
      f"fl: fluid in a pipe near the camera (box, fluid, amount, capacity, temperature): {fl[-1:]}")
power_asm = spawn("assembling-machine-1", 16.5, 9.5, force="player")
power_asm.status = g.defines.entity_status.no_power
tick(60)
pw = [m["l"] for m in of_type(take(), "pw")]
check(pw and pw[-1][pw[-1].index(power_asm.unit_number) + 1] == 0, f"pw: a machine without power: {pw[-1:]}")
power_asm.status = g.defines.entity_status.low_power
tick(60)
pw = [m["l"] for m in of_type(take(), "pw")]
check(pw and pw[-1][pw[-1].index(power_asm.unit_number) + 1] == 1, "pw: and with low power")
power_asm.status = g.defines.entity_status.working
F.set_fluid(power_asm, 1, lua.table_from({"name": "water", "amount": 50}), 200)
power_asm.energy = 500
puppet.position = lua.table_from({"x": 14, "y": 8})
send(open_cmd(power_asm))
tick(60)
msgs = take()
pw = [m["l"] for m in of_type(msgs, "pw")]
check(pw and power_asm.unit_number not in pw[-1][::2], "a powered machine drops out of pw")
gui = guis(msgs, power_asm)
check(gui and gui[-1].get("fb") == [["water", 50, 200, 15]] and gui[-1].get("status") == "working" and gui[-1].get("pw") == 500,
      f"gui: fluid boxes, status and how full the power buffer is: {gui[-1:]}")
send({"t": "close"})
puppet.position = lua.table_from({"x": 0, "y": 0})
for e in (pole_a, pole_b, pipe, power_asm):
    e.destroy()
tick(2)
take()

# --- blueprints, ghosts, planners -----------------------------------------------------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
F.blueprint = lua.table_from([{"name": "transport-belt", "x": 0, "y": 0}, {"name": "wooden-chest", "x": 1, "y": 0}], recursive=True)
for name in ("blueprint", "deconstruction-planner", "upgrade-planner"):
    puppet.insert(lua.table_from({"name": name, "count": 1}))
inv = puppet.get_main_inventory()
size = lua.eval("function(t) return #t end")(inv)  # Python's len() skips the __len metamethod
slot = {name: next(i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].name == name)
        for name in ("blueprint", "deconstruction-planner", "upgrade-planner", "wood")}
send({"t": "blueprint", "i": slot["blueprint"], "x": int(1.5 * 256), "y": int(8.5 * 256), "d": 0})
send({"t": "blueprint", "i": slot["wood"], "x": 0, "y": 0, "d": 0})
tick(2)
msgs = take()
ghosts = [m["e"] for m in of_type(msgs, "add") if m["e"][1] == eid["entity-ghost"]]
check(sorted((g[2], g[3], g[5].get("gh")) for g in ghosts) == [(384, 2176, eid["transport-belt"]), (640, 2176, eid["wooden-chest"])],
      f"blueprint places ghosts, sent as static entities with the entity they stand for: {ghosts}")
check(any(m["text"] == "That isn't a blueprint" for m in of_type(msgs, "msg")), "a slot without a blueprint is refused")
check(F.last_build_mode == 1, "a blueprint without bm is placed forced, as older clients expect")
for bm, mode in ((0, 0), (1, 1), (2, 2)):
    send({"t": "blueprint", "i": slot["blueprint"], "x": int(1.5 * 256), "y": int(30.5 * 256), "d": 0, "bm": bm})
    tick(1)
    check(F.last_build_mode == mode, f"bm {bm}: build_mode {mode} (click normal, Shift forced, Ctrl+Shift super-forced)")
for e in list(F.surface.entities.values()):
    if e.position.y == 30.5:
        e.destroy()
take()
belt_ghost = next(g for g in ghosts if g[5]["gh"] == eid["transport-belt"])
puppet.insert(lua.table_from({"name": "transport-belt", "count": 1}))
belts = inv.get_item_count("transport-belt")
# Plates lying where the belt goes: 2.1's revive picks them up and returns them as
# array[ItemWithQualityCount], which the bridge read as name -> count and threw on.
spawn("item-on-ground", belt_ghost[2] / 256, belt_ghost[3] / 256, stack={"name": "iron-plate", "count": 3})
plates = inv.get_item_count("iron-plate")
send({"t": "build", "item": "transport-belt", "x": belt_ghost[2], "y": belt_ghost[3], "d": 0})
tick(2)
msgs = take()
check(any(d["u"] == belt_ghost[0] for d in of_type(msgs, "del")) and any(a["e"][1] == eid["transport-belt"] and a["e"][2:4] == belt_ghost[2:4] for a in of_type(msgs, "add"))
      and inv.get_item_count("transport-belt") == belts - 1, "building over a ghost revives it: the ghost's del, the belt's add")
check(inv.get_item_count("iron-plate") == plates + 3 and not any("Bridge error" in m["text"] for m in of_type(msgs, "msg")),
      f"what the revived belt collided with (2.1: an array of ItemWithQualityCount) goes to the character: "
      f"{inv.get_item_count('iron-plate') - plates} plates, {[m['text'] for m in of_type(msgs, 'msg')]}")
belt_real = next(e for e in F.surface.entities.values() if e.name == "transport-belt" and e.position.y == 8.5)
area = {"x1": 0, "y1": 8 * 256, "x2": 3 * 256, "y2": 9 * 256}
chest_ghost = next(g for g in ghosts if g[5]["gh"] == eid["wooden-chest"])
send({"t": "decon", "i": 0, **area})
tick(2)
msgs = take()
upd = [m["e"] for m in of_type(msgs, "upd") if m["e"][0] == belt_real.unit_number]
check(upd and upd[-1][5].get("d") == 1, f"decon without a planner marks the area; the record says so: {upd[-1:]}")
# Owner's #20: Factorio deletes the ghosts in the area with no event, so the client must be told.
check(any(d["u"] == chest_ghost[0] for d in of_type(msgs, "del")), f"decon (Alt+D) removes the ghosts in the area and sends their del: {of_type(msgs, 'del')}")
send({"t": "decon", "i": slot["deconstruction-planner"], "cancel": 1, **area})
tick(2)
upd = [m["e"] for m in of_type(take(), "upd") if m["e"][0] == belt_real.unit_number]
check(upd and "d" not in upd[-1][5], "a deconstruction planner's cancel unmarks it")
F.upgrades = lua.table_from({"transport-belt": "fast-transport-belt"})
send({"t": "upgrade", "i": slot["upgrade-planner"], **area})
tick(2)
upd = [m["e"] for m in of_type(take(), "upd") if m["e"][0] == belt_real.unit_number]
check(upd and upd[-1][5].get("up") == eid["fast-transport-belt"], f"upgrade marks it with its target: {upd[-1:]}")
send({"t": "upgrade", "i": slot["upgrade-planner"], "cancel": 1, **area})
send({"t": "upgrade", "i": slot["wood"], **area})
tick(2)
msgs = take()
check(any("up" not in m["e"][5] for m in of_type(msgs, "upd") if m["e"][0] == belt_real.unit_number), "cancelling the upgrade unmarks it")
check(any(m["text"] == "That isn't an upgrade planner" for m in of_type(msgs, "msg")), "a slot without an upgrade planner is refused")
# Downgrade (right-drag): the planner's mappings the other way round.
up = inv[slot["upgrade-planner"]]
up.set_mapper(1, "from", lua.table_from({"type": "entity", "name": "transport-belt"}))
up.set_mapper(1, "to", lua.table_from({"type": "entity", "name": "fast-transport-belt"}))
fast = spawn("fast-transport-belt", 0.5, 8.5)
take()
send({"t": "upgrade", "i": slot["upgrade-planner"], "down": 1, **area})
tick(2)
msgs = take()
upd = [m["e"] for m in of_type(msgs, "upd") if m["e"][0] == fast.unit_number]
check(upd and upd[-1][5].get("up") == eid["transport-belt"], f"down: 1 marks by the reversed mappings (fast belt -> belt): {upd[-1:]}")
check(not any(m["e"][0] == belt_real.unit_number and m["e"][5].get("up") for m in of_type(msgs, "upd")), "and not the plain belt")
check(up.mapper_count == 1 and up.get_mapper(1, "from").name == "transport-belt", "the planner itself keeps its mappings")
send({"t": "upgrade", "i": slot["upgrade-planner"], "cancel": 1, **area})
tick(2)
take()
# bp_del: the planner window's delete button destroys the planner; anything else stays.
puppet.insert(lua.table_from({"name": "blueprint-book", "count": 1}))
spare = next(i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].name == "blueprint-book")
# Owner's #13: the icons a book was given are drawn over it in the inventory, so they go with `slots`.
inv[spare].preview_icons = lua.eval('{{signal = {type = "virtual", name = "signal-A"}, index = 2}, {signal = {name = "iron-plate"}, index = 1}}')
tick(31)
ic = [m.get("ic") for m in of_type(take(), "slots")]
check(ic and [spare, [["item", "iron-plate"], ["virtual", "signal-A"]]] in (ic[-1] or []),
      f"slots carries a book's icons in their order (ic): {ic[-1:]}")
send({"t": "bp_del", "i": spare})
send({"t": "bp_del", "i": slot["wood"]})
tick(1)
check(not inv[spare].valid_for_read and inv[slot["wood"]].valid_for_read, "bp_del destroys a planner, not other items")

# BP0: a blueprint from a slot (bp_look), copies into the library stack (copy `new`, `keep`), bp_put,
# and an empty upgrade planner (upgrade `i` 0) with its downgrade from the prototypes.
count = lua.eval("function(t) return #t end")  # Python's len() skips the __len metamethod
used_at_start = {i for i in range(1, size + 1) if inv[i].valid_for_read}
area_a = {"x1": fixed(60), "y1": fixed(60), "x2": fixed(63), "y2": fixed(61)}
area_b = {"x1": fixed(70), "y1": fixed(70), "x2": fixed(71), "y2": fixed(71)}
area_empty = {"x1": fixed(80), "y1": fixed(80), "x2": fixed(81), "y2": fixed(81)}
area_ghosts = {"x1": fixed(90), "y1": fixed(90), "x2": fixed(91), "y2": fixed(91)}
belt_a = spawn("transport-belt", 60.5, 60.5, force="player")
spawn("wooden-chest", 61.5, 60.5, force="player")
fast_a = spawn("fast-transport-belt", 62.5, 60.5, force="player")
belt_b = spawn("transport-belt", 70.5, 70.5, force="player")
ghost_fast = F.surface.create_entity(lua.table_from({"name": "entity-ghost", "inner_name": "fast-transport-belt",
                                                     "position": lua.table_from({"x": 90.5, "y": 90.5}), "force": "player"}))


def bpx_put(name):
    i = next(i for i in range(1, size + 1) if not inv[i].valid_for_read)
    inv[i].set_stack(lua.table_from({"name": name, "count": 1}))
    return i


def bpx_blueprints():
    return [i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].name == "blueprint"]


def bpx_lib():
    return g.storage.f3d.lib_cursor[1]


take()
look_bp = bpx_put("blueprint")
inv[look_bp].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0},
    {"entity_number": 2, "name": "wooden-chest", "position": {"x": 1.5, "y": 0.5}},
], recursive=True))
big_bp = bpx_put("blueprint")
inv[big_bp].set_blueprint_entities(lua.table_from([
    {"entity_number": k, "name": "wooden-chest", "position": {"x": k % 50 + 0.5, "y": k // 50 + 0.5}}
    for k in range(1, 1002)], recursive=True))
empty_bp = bpx_put("blueprint")
plates_at = bpx_put("iron-plate")
send({"t": "bp_look", "i": look_bp})
tick(2)
looks = of_type(take(), "clip")
check(len(looks) == 1 and looks[0]["i"] == look_bp and [e[0] for e in looks[0]["l"]] == [eid["transport-belt"], eid["wooden-chest"]],
      f"bp_look answers the blueprint's entities, with its slot: {looks}")
send({"t": "bp_look", "i": big_bp})
tick(2)
parts = of_type(take(), "clip")
check(len(parts) >= 2 and all(m["i"] == big_bp for m in parts) and sum(len(m["l"]) for m in parts) == 1001,
      f"bp_look on more than one part: every part has i: {[(m.get('p'), m['i'], len(m['l'])) for m in parts]}")
send({"t": "bp_look", "i": empty_bp})
send({"t": "bp_look", "i": plates_at})
tick(2)
empties = of_type(take(), "clip")
check(len(empties) == 2 and all(m["l"] == [] and m["i"] in (empty_bp, plates_at) for m in empties),
      f"bp_look on an empty blueprint and on plates answers an empty clip with the slot: {empties}")
send({"t": "copy", "cut": 0, "bp": 0, **area_a})
tick(2)
take()
clip_before = g.storage.f3d.clipboard[1].export_stack()
blueprints_before = bpx_blueprints()
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, **area_a})
tick(2)
msgs = take()
answers = of_type(msgs, "clip")
check(len(answers) == 1 and answers[0]["i"] == -1 and len(answers[0]["l"]) == 3 and not of_type(msgs, "bp_ok")
      and bpx_lib().valid_for_read and count(bpx_lib().get_blueprint_entities()) == 3,
      f"copy with new puts the blueprint in the library stack and answers with i -1: {answers}")
check(g.storage.f3d.clipboard[1].export_stack() == clip_before and bpx_blueprints() == blueprints_before,
      "a copy into the library stack leaves the clipboard and the inventory alone")
send({"t": "bp_look", "i": -1})
tick(2)
look = of_type(take(), "clip")
check(len(look) == 1 and look[0]["i"] == -1 and len(look[0]["l"]) == 3, f"bp_look -1 answers the library stack: {look}")
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, **area_empty})
tick(2)
msgs = take()
answers = of_type(msgs, "clip")
check(len(answers) == 1 and answers[0]["l"] == [] and answers[0]["i"] == -1
      and any(m["text"] == "Nothing to copy there" for m in of_type(msgs, "msg")) and count(bpx_lib().get_blueprint_entities()) == 3,
      f"nothing in the area: an empty clip with i -1, and the library stack is not touched: {answers}")
# keep, then bp_put: the blueprint goes to the first empty slot, set up; the library stack is empty after.
first_empty = next(i for i in range(1, size + 1) if not inv[i].valid_for_read)
before = bpx_blueprints()
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, "keep": 1, **area_b})
tick(2)
take()
check(g.storage.f3d.lib_keep is True, "copy with keep marks the library stack kept")
send({"t": "bp_put"})
tick(2)
take()
moved = [i for i in bpx_blueprints() if i not in before]
check(len(moved) == 1 and moved[0] == first_empty and count(inv[moved[0]].get_blueprint_entities()) == 1
      and not bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None,
      f"keep then bp_put: a set-up blueprint in the first empty slot, the library stack empty: {moved}")
# no keep, then bp_put: cleared, the inventory as it was.
before = bpx_blueprints()
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, **area_b})
tick(2)
take()
check(bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None, "copy without keep: the library stack holds it, not kept")
send({"t": "bp_put"})
tick(2)
take()
check(bpx_blueprints() == before and not bpx_lib().valid_for_read, "no keep: bp_put clears the library stack, the inventory stays")
# a second copy with new after a kept one: the kept one goes to the inventory, the new one is in the library.
before = bpx_blueprints()
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, "keep": 1, **area_b})
tick(2)
take()
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, **area_a})
tick(2)
take()
kept = [i for i in bpx_blueprints() if i not in before]
check(len(kept) == 1 and count(inv[kept[0]].get_blueprint_entities()) == 1 and count(bpx_lib().get_blueprint_entities()) == 3
      and g.storage.f3d.lib_keep is None, f"a second copy with new keeps both: the kept one in the inventory: {kept}")
send({"t": "bp_put"})
tick(2)
take()
# a full inventory refuses the copy, the kept blueprint stays in the library stack.
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, "keep": 1, **area_a})
tick(2)
take()
filled = []
for i in range(1, size + 1):
    if not inv[i].valid_for_read:
        inv[i].set_stack(lua.table_from({"name": "iron-plate", "count": 1}))
        filled.append(i)
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, **area_b})
tick(2)
msgs = take()
answers = of_type(msgs, "clip")
check(len(answers) == 1 and answers[0]["l"] == [] and answers[0]["i"] == -1
      and any(m["text"] == "Inventory full" for m in of_type(msgs, "msg")) and count(bpx_lib().get_blueprint_entities()) == 3
      and g.storage.f3d.lib_keep is True, f"a full inventory refuses the copy and keeps the kept one: {answers}")
for i in filled:
    inv[i].clear()
send({"t": "bp_put"})
tick(2)
take()
# a kept blueprint in the library stack isn't overwritten by a record while the inventory is full (refused);
# bp_del -1 destroys the library stack and its kept mark with it.
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, "keep": 1, **area_a})
tick(2)
take()
filled = []
for i in range(1, size + 1):
    if not inv[i].valid_for_read:
        inv[i].set_stack(lua.table_from({"name": "iron-plate", "count": 1}))
        filled.append(i)
send({"t": "bp_set", "q": 12, "i": -1, "s": "0FAKE|blueprint|Record over a kept one|transport-belt"})
tick(2)
msgs = take()
check(not of_type(msgs, "bp_ok") and any(m["text"] == "Inventory full" for m in of_type(msgs, "msg"))
      and count(bpx_lib().get_blueprint_entities()) == 3 and g.storage.f3d.lib_keep is True,
      f"a record over a kept blueprint with a full inventory is refused, and the kept one stays: {[m['t'] for m in msgs]}")
for i in filled:
    inv[i].clear()
send({"t": "bp_del", "i": -1})
tick(2)
take()
check(not bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None,
      "bp_del -1 destroys the library stack and clears its kept mark")
# a record put into the library after a kept one was moved is not moved by bp_put.
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, "keep": 1, **area_b})
tick(2)
take()
send({"t": "bp_put"})
tick(2)
take()
check(g.storage.f3d.lib_keep is None, "the kept one moved: lib_keep is cleared")
send({"t": "bp_set", "q": 11, "i": -1, "s": "0FAKE|blueprint|Library record|transport-belt,wooden-chest"})
tick(2)
take()
before = bpx_blueprints()
send({"t": "bp_put"})
tick(2)
take()
check(bpx_blueprints() == before and not bpx_lib().valid_for_read,
      "a record put into the library after a kept one was moved is cleared, not moved")
# upgrade with i 0: an empty planner upgrades to next_upgrade (the chest has none, so it is left alone).
send({"t": "upgrade", "i": 0, **area_a})
tick(2)
take()
mark = F.upgrade_marks[belt_a]
check(mark is not None and mark.name == "fast-transport-belt" and F.upgrade_marks[fast_a] is None,
      "upgrade with i 0 marks a belt for its next_upgrade, and a fast belt (none) is left alone")
check(not g.storage.f3d.hist_scratch[1].valid_for_read, "the empty planner is cleared after use")
send({"t": "upgrade", "i": 0, "cancel": 1, **area_a})
tick(2)
take()
check(F.upgrade_marks[belt_a] is None, "upgrade with i 0 and cancel unmarks it")
# down with i 0: the prototypes' pairs for the targets in the area (fast belt -> belt); the plain belt is not marked.
send({"t": "upgrade", "i": 0, "down": 1, **area_a})
tick(2)
take()
mark = F.upgrade_marks[fast_a]
check(mark is not None and mark.name == "transport-belt" and dict(F.last_upgrade_map.items()) == {"fast-transport-belt": "transport-belt"},
      f"down with i 0 downgrades by the prototypes' pairs: {dict(F.last_upgrade_map.items())}")
check(F.upgrade_marks[belt_a] is None, "and the plain belt is not marked")
# down over an area with only ghosts: the fast belt's ghost counts as standing there.
send({"t": "upgrade", "i": 0, "down": 1, **area_ghosts})
tick(2)
take()
check(dict(F.last_upgrade_map.items()) == {"fast-transport-belt": "transport-belt"}, "down over an area with only ghosts maps its target (a ghost counts)")
check(not g.storage.f3d.hist_scratch[1].valid_for_read, "and the empty planner is cleared after that too")
# a planner from a slot with no mappings downgrades by the prototypes as well, and keeps no mapping.
fresh_up = bpx_put("upgrade-planner")
send({"t": "upgrade", "i": fresh_up, "down": 1, **area_a})
tick(2)
take()
check(dict(F.last_upgrade_map.items()) == {"fast-transport-belt": "transport-belt"} and inv[fresh_up].mapper_count == 0,
      "a planner with no mappings downgrades by the prototypes, and keeps none")
# A downgrade over plain belts marks nothing: an empty planner, or a slot planner with no whole mapping, would
# upgrade them (to the next_upgrade it has) if it were used as it is.
send({"t": "upgrade", "i": 0, "down": 1, **area_b})
tick(2)
take()
check(F.upgrade_marks[belt_b] is None, f"down with i 0 over plain belts marks nothing: {F.upgrade_marks[belt_b]}")
plain_up = bpx_put("upgrade-planner")
send({"t": "upgrade", "i": plain_up, "down": 1, **area_b})
tick(2)
take()
check(F.upgrade_marks[belt_b] is None, f"down with a slot planner with no mapping over plain belts marks nothing: {F.upgrade_marks[belt_b]}")
# A downgrade keeps the quality (Space Age): one mapping per quality standing in the area, each with its own quality
# on both sides, the normal one first. The ghost of an uncommon belt counts too.
area_q = {"x1": fixed(60), "y1": fixed(80), "x2": fixed(63), "y2": fixed(81)}
area_qg = {"x1": fixed(60), "y1": fixed(82), "x2": fixed(63), "y2": fixed(83)}
# A rare one placed first: the mappings still come normal, uncommon, rare (by level, not by placing).
spawn("fast-transport-belt", 62.5, 80.5, force="player", quality="rare")
fast_q_normal = spawn("fast-transport-belt", 60.5, 80.5, force="player")
fast_q_uncommon = spawn("fast-transport-belt", 61.5, 80.5, force="player", quality="uncommon")
F.surface.create_entity(lua.table_from({"name": "entity-ghost", "inner_name": "fast-transport-belt", "quality": "uncommon",
                                        "position": lua.table_from({"x": 62.5, "y": 82.5}), "force": "player"}))
send({"t": "upgrade", "i": 0, "down": 1, **area_q})
tick(2)
take()
check(F.last_upgrade_text == "fast-transport-belt/normal=transport-belt/normal;fast-transport-belt/uncommon=transport-belt/uncommon"
      ";fast-transport-belt/rare=transport-belt/rare",
      f"down keeps the quality: one mapping per quality, normal first, rare last: {F.last_upgrade_text}")
check(F.upgrade_marks[fast_q_normal] is not None and F.upgrade_marks[fast_q_normal].name == "transport-belt"
      and F.upgrade_quality[fast_q_normal] is None, "a normal fast belt downgrades to a normal belt")
check(F.upgrade_marks[fast_q_uncommon] is not None and F.upgrade_marks[fast_q_uncommon].name == "transport-belt"
      and F.upgrade_quality[fast_q_uncommon] == "uncommon", "an uncommon fast belt downgrades to an uncommon belt")
send({"t": "upgrade", "i": 0, "down": 1, **area_qg})
tick(2)
take()
check(F.last_upgrade_text == "fast-transport-belt/uncommon=transport-belt/uncommon",
      f"down over an uncommon ghost maps it to an uncommon belt: {F.last_upgrade_text}")
F.upgrade_marks[fast_a] = None
F.upgrade_marks[belt_a] = None
for e in list(F.surface.entities.values()):
    if e.name in ("transport-belt", "fast-transport-belt", "wooden-chest", "entity-ghost") and 60 <= e.position.x <= 91 and 60 <= e.position.y <= 91:
        e.destroy()
for i in range(1, size + 1):
    if inv[i].valid_for_read and i not in used_at_start:
        inv[i].clear()
take()
for e in list(F.surface.entities.values()):
    if e.position.y == 8.5 and e.position.x < 3:
        e.destroy()

# --- exchange strings, the library, undo, super-forced build, qualities -------------------------
take()
g.package.loaded["scripts.planners"].send_initial()  # sent at every handshake
tick(1)
quals = of_type(take(), "quals")
check(quals and [q[0] for q in quals[-1]["l"]] == ["normal", "uncommon", "rare", "epic", "legendary"]
      and quals[-1]["l"][2][2] == 1 and quals[-1]["l"][3][2] == 0,
      f"quals lists the qualities in order, unlocked ones marked, without quality-unknown: {quals[-1:]}")
inv[slot["blueprint"]].import_stack("0FAKE|blueprint|Belt and chest|transport-belt,wooden-chest")
send({"t": "bp_get", "q": 7, "i": slot["blueprint"]})
tick(2)
bp = of_type(take(), "bp")
check(len(bp) == 1 and bp[0]["q"] == 7 and bp[0]["s"].startswith("0FAKE|blueprint|Belt and chest") and bp[0]["item"] == "blueprint",
      f"bp_get exports the blueprint as its string: {bp}")
send({"t": "bp_get", "q": 8, "i": slot["wood"]})
tick(2)
bp = of_type(take(), "bp")
check(bp and bp[0]["s"] == "" and bp[0].get("err"), f"bp_get on something else says so: {bp}")
long_label = "x" * 40000
inv[slot["blueprint"]].import_stack("0FAKE|blueprint|" + long_label + "|transport-belt")
send({"t": "bp_get", "q": 9, "i": slot["blueprint"]})
tick(2)
bp = of_type(take(), "bp")
check(len(bp) == 3 and [m["part"] for m in bp] == [1, 2, 3] and all(m["parts"] == 3 for m in bp)
      and "".join(m["s"] for m in bp) == "0FAKE|blueprint|" + long_label + "|transport-belt",
      "a long string comes in parts that join up again")
inv[slot["blueprint"]].import_stack("0FAKE|blueprint|Belt and chest|transport-belt,wooden-chest")
# BW0: the blueprint window's bridge. bp_open answers bpw (name, description, icons, grid, the items the
# prototypes place, the modules) and then the contents with en and tn; bp_save writes what the window holds
# and refuses what it can't; the copy button and a new blueprint go to the library stack; "Select new
# contents" keeps icons and grid; a string that doesn't import leaves a temporary library stack there.
bw_summary = lua.eval("""function(s)
  local out = {}
  for _, b in ipairs(s.get_blueprint_entities()) do
    local w = {}
    for _, r in ipairs(b.wires or {}) do
      w[#w + 1] = table.concat(r, ":")
    end
    out[#out + 1] = b.entity_number .. "=" .. b.name .. "[" .. table.concat(w, ";") .. "]"
  end
  return table.concat(out, " ")
end""")
bw_grid = lua.eval("""function(s)
  local v = s.blueprint_snap_to_grid
  if not v then
    return "none"
  end
  local p = s.blueprint_position_relative_to_grid
  return v.x .. "x" .. v.y .. (s.blueprint_absolute_snapping and (" abs " .. (p and (p.x .. "," .. p.y) or "-")) or " rel")
end""")
bw_icons = lua.eval("""function(s)
  local out = {}
  for _, ic in ipairs(s.preview_icons or {}) do
    out[#out + 1] = ic.index .. ":" .. ic.signal.type .. ":" .. ic.signal.name
  end
  return table.concat(out, " ")
end""")
bw_slots = []


def bw_put(name):
    i = bpx_put(name)
    bw_slots.append(i)
    return i


# Three entities of their own for the copies (the earlier areas are empty by now).
bw_area = {"x1": fixed(100), "y1": fixed(100), "x2": fixed(103), "y2": fixed(101)}
spawn("transport-belt", 100.5, 100.5, force="player")
spawn("wooden-chest", 101.5, 100.5, force="player")
spawn("fast-transport-belt", 102.5, 100.5, force="player")
take()
bw_bp = bw_put("blueprint")
inv[bw_bp].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0},
    {"entity_number": 2, "name": "wooden-chest", "position": {"x": 1.5, "y": 0.5},
     "items": [{"id": {"name": "speed-module"}, "items": {"in_inventory": [{"inventory": 1, "stack": 0, "count": 2}, {"inventory": 1, "stack": 1}]}},
               {"id": {"name": "productivity-module", "quality": "uncommon"}, "items": {"grid_count": 4}}]},
], recursive=True))
inv[bw_bp].set_blueprint_tiles(lua.table_from([{"name": "concrete", "position": {"x": 0, "y": 0}}], recursive=True))
inv[bw_bp].label = "Test label"
inv[bw_bp].blueprint_description = "A description"
inv[bw_bp].preview_icons = lua.eval('{{signal = {type = "virtual", name = "signal-A"}, index = 2}, {signal = {type = "item", name = "iron-plate"}, index = 1}}')
inv[bw_bp].blueprint_snap_to_grid = lua.table_from({"x": 2, "y": 2})
inv[bw_bp].blueprint_absolute_snapping = True
inv[bw_bp].blueprint_position_relative_to_grid = lua.table_from({"x": 1, "y": 3})
send({"t": "bp_open", "q": 21, "i": bw_bp})
tick(2)
msgs = take()
kinds = [m["t"] for m in msgs if m["t"] in ("bpw", "clip")]
win = of_type(msgs, "bpw")
clips = of_type(msgs, "clip")
w = win[0] if len(win) == 1 else {}
check(kinds == ["bpw", "clip"] and w.get("q") == 21 and w.get("i") == bw_bp and "no" not in w,
      f"bp_open answers bpw, then the clip: {kinds}")
check(w.get("name") == "Test label" and w.get("text") == "A description", f"bpw: name and description: {w.get('name')!r} {w.get('text')!r}")
check(w.get("ic") == [[1, "item", "iron-plate"], [2, "virtual", "signal-A"]], f"bpw: icons by index, with the signal's type: {w.get('ic')}")
check(w.get("snap") == [2, 2] and w.get("abs") == 1 and w.get("pos") == [1, 3], f"bpw: the grid: {w.get('snap')} {w.get('abs')} {w.get('pos')}")
check(w.get("pl") == [[eid["transport-belt"], "transport-belt", 1], [eid["wooden-chest"], "wooden-chest", 1]],
      f"bpw: the item each entity prototype places (pl): {w.get('pl')}")
check(w.get("tpl") == [["concrete", "concrete", 1]], f"bpw: the item each tile prototype places (tpl): {w.get('tpl')}")
check(w.get("mods") == [[2, "speed-module", 3], [2, "productivity-module", 4, "uncommon"]] and "cut" not in w,
      f"bpw: the modules, counted over their inventories or the grid, with the quality: {w.get('mods')}")
check(len(clips) == 1 and clips[0]["i"] == bw_bp and clips[0]["en"] == [1, 2] and clips[0]["tn"] == [1],
      f"bp_open's clip carries en and tn: {clips}")
send({"t": "bp_look", "i": bw_bp})
tick(2)
look = of_type(take(), "clip")
check(look and "en" not in look[0] and "tn" not in look[0], "bp_look's clip carries neither en nor tn")
# A window over 40,000 bytes (a long name) leaves its modules out and says cut.
inv[bw_bp].label = "x" * 40000
send({"t": "bp_open", "q": 24, "i": bw_bp})
tick(2)
long_w = of_type(take(), "bpw")
check(long_w and long_w[0].get("cut") == 1 and "mods" not in long_w[0] and len(long_w[0].get("name", "")) == 40000,
      f"a window over 40,000 bytes leaves its modules out and says cut: {[(m.get('cut'), 'mods' in m) for m in long_w]}")
inv[bw_bp].label = "Test label"
# Many entities and tiles: en and tn join up over the parts.
bw_many = bw_put("blueprint")
inv[bw_many].set_blueprint_entities(lua.table_from([
    {"entity_number": k, "name": "wooden-chest", "position": {"x": k % 50 + 0.5, "y": 200 + k // 50 + 0.5}}
    for k in range(1, 601)], recursive=True))
inv[bw_many].set_blueprint_tiles(lua.table_from([
    {"name": "concrete", "position": {"x": k % 50, "y": 300 + k // 50}} for k in range(1, 601)], recursive=True))
send({"t": "bp_open", "q": 25, "i": bw_many})
tick(2)
parts = of_type(take(), "clip")
check(len(parts) >= 2 and all(m["i"] == bw_many for m in parts)
      and [n for m in parts for n in m["en"]] == list(range(1, 601)) and [n for m in parts for n in m["tn"]] == list(range(1, 601))
      and all(len(m["en"]) == len(m["l"]) and len(m["tn"]) == len(m.get("tl", [])) for m in parts),
      f"bp_open's clip over parts: en and tn join up: {[(len(m['l']), len(m.get('tl', []))) for m in parts]}")
# Not a blueprint: an empty slot and plates answer bpw with no and say so.
plates_w = bw_put("iron-plate")
empty_w = next(i for i in range(1, size + 1) if not inv[i].valid_for_read)
send({"t": "bp_open", "q": 22, "i": empty_w})
send({"t": "bp_open", "q": 23, "i": plates_w})
tick(2)
msgs = take()
nos = of_type(msgs, "bpw")
check(len(nos) == 2 and all(m.get("no") == 1 and m["i"] in (empty_w, plates_w) for m in nos) and not of_type(msgs, "clip")
      and sum(1 for m in of_type(msgs, "msg") if m["text"] == "That isn't a blueprint") == 2,
      f"bp_open on an empty slot and on plates answers bpw with no, and says so: {nos}")
# bp_save: a removed entity in the middle of three wired ones; the others are renumbered and the wires follow.
bw_mid = bw_put("blueprint")
inv[bw_mid].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0,
     "wires": [[1, 1, 2, 1], [1, 2, 3, 2]]},
    {"entity_number": 2, "name": "wooden-chest", "position": {"x": 1.5, "y": 0.5},
     "wires": [[1, 1, 2, 1], [2, 1, 3, 1]]},
    {"entity_number": 3, "name": "transport-belt", "position": {"x": 2.5, "y": 0.5}, "direction": 0,
     "wires": [[2, 1, 3, 1], [1, 2, 3, 2]]},
], recursive=True))
inv[bw_mid].label = "Old name"
send({"t": "bp_save", "q": 31, "i": bw_mid, "re": [2, 2], "ic": [[1, "item", "transport-belt"]],
      "name": "Cut middle", "text": "Two belts", "snap": [4, 4], "abs": 0})
tick(2)
msgs = take()
oks = of_type(msgs, "bp_ok")
check(oks and oks[0]["q"] == 31 and oks[0]["i"] == bw_mid and oks[0]["item"] == "blueprint" and "no" not in oks[0],
      f"bp_save answers bp_ok with the slot: {oks}")
check(bw_summary(inv[bw_mid]) == "1=transport-belt[1:2:2:2] 2=transport-belt[1:2:2:2]",
      f"a removed entity in the middle: the others renumbered, the wires follow: {bw_summary(inv[bw_mid])}")
check(inv[bw_mid].label == "Cut middle" and inv[bw_mid].blueprint_description == "Two belts"
      and bw_icons(inv[bw_mid]) == "1:item:transport-belt" and bw_grid(inv[bw_mid]) == "4x4 rel",
      f"bp_save writes the name, description, icons and grid: {inv[bw_mid].label} {bw_icons(inv[bw_mid])} {bw_grid(inv[bw_mid])}")
# Refusals leave the blueprint as it was: no icon, an unknown icon, everything removed, not a blueprint.
mid_before = bw_summary(inv[bw_mid])
send({"t": "bp_save", "q": 32, "i": bw_mid, "ic": [], "name": "No icon"})
send({"t": "bp_save", "q": 33, "i": bw_mid, "ic": [[1, "item", "no-such-item"]], "name": "Unknown icon"})
send({"t": "bp_save", "q": 34, "i": bw_mid, "re": [1, 3], "ic": [[1, "item", "iron-plate"]], "name": "Nothing"})
send({"t": "bp_save", "q": 35, "i": plates_w, "ic": [[1, "item", "iron-plate"]], "name": "Plates"})
tick(2)
msgs = take()
refused = of_type(msgs, "bp_ok")
refusal_msgs = sorted(m["text"] for m in of_type(msgs, "msg"))
check(sorted(m["q"] for m in refused) == [32, 33, 34, 35] and all(m.get("no") == 1 and m["item"] == "" for m in refused)
      and refusal_msgs == sorted(["Blueprint has to have at least one icon", "Blueprint has to have at least one icon",
                                  "Blueprint is empty", "That isn't a blueprint"]),
      f"refusals: no icon (none known too), nothing left, not a blueprint: {refused} {refusal_msgs}")
check(bw_summary(inv[bw_mid]) == mid_before and inv[bw_mid].label == "Cut middle", "a refused save changes nothing")
# Rolling stock: a belt, a locomotive and a wagon joined (stock_connections is one table naming entity numbers:
# its own `stock`, `front`, `back`). The belt taken out renumbers both; the wagon taken out leaves the
# locomotive with its own number only.
bw_train = bw_put("blueprint")
inv[bw_train].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0},
    {"entity_number": 2, "name": "locomotive", "position": {"x": 1.5, "y": 0.5}, "direction": 0,
     "stock_connections": {"stock": 2, "front": 3}},
    {"entity_number": 3, "name": "cargo-wagon", "position": {"x": 3.5, "y": 0.5}, "direction": 0,
     "stock_connections": {"stock": 3, "back": 2}},
], recursive=True))
bw_links = lua.eval("""function(s)
  local out = {}
  for _, b in ipairs(s.get_blueprint_entities()) do
    local c = b.stock_connections
    if c then
      out[#out + 1] = b.entity_number .. "=" .. tostring(c.stock) .. "/" .. tostring(c.front) .. "/" .. tostring(c.back)
    end
  end
  return table.concat(out, " ")
end""")
send({"t": "bp_save", "q": 36, "i": bw_train, "re": [1, 1], "ic": [[1, "item", "iron-plate"]], "name": "Train"})
tick(2)
take()
check(bw_links(inv[bw_train]) == "1=1/2/nil 2=2/nil/1",
      f"the belt taken out: both trains name each other by the new numbers: {bw_links(inv[bw_train])}")
send({"t": "bp_save", "q": 37, "i": bw_train, "re": [2, 2], "ic": [[1, "item", "iron-plate"]], "name": "Train"})
tick(2)
take()
check(bw_links(inv[bw_train]) == "1=1/nil/nil",
      f"the wagon taken out: the locomotive keeps only its own number: {bw_links(inv[bw_train])}")
# The copy button: the copy goes to the library stack, kept, and the slot keeps its name.
send({"t": "bp_del", "i": -1})
tick(1)
take()
send({"t": "bp_save", "q": 41, "i": bw_bp, "to": -1, "ic": [[1, "item", "iron-plate"]], "name": "Copied"})
tick(2)
msgs = take()
oks = of_type(msgs, "bp_ok")
clips = of_type(msgs, "clip")
check(oks and oks[0]["i"] == -1 and oks[0]["item"] == "blueprint" and "no" not in oks[0] and len(clips) == 1 and clips[0]["i"] == -1
      and [m["t"] for m in msgs if m["t"] in ("clip", "bp_ok")] == ["clip", "bp_ok"],
      f"the copy button answers the library's clip, then bp_ok -1: {[m['t'] for m in msgs]}")
check(inv[bw_bp].label == "Test label" and bpx_lib().label == "Copied" and g.storage.f3d.lib_keep is True,
      "the copy button leaves the slot as it was, and the copy is in the library, kept")
# With a full inventory and another kept copy in the library, the copy button is refused.
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, "keep": 1, **bw_area})
tick(2)
take()
lib_before = bw_summary(bpx_lib())
filled = []
for i in range(1, size + 1):
    if not inv[i].valid_for_read:
        inv[i].set_stack(lua.table_from({"name": "iron-plate", "count": 1}))
        filled.append(i)
send({"t": "bp_save", "q": 42, "i": bw_bp, "to": -1, "ic": [[1, "item", "iron-plate"]], "name": "Refused"})
tick(2)
msgs = take()
oks = of_type(msgs, "bp_ok")
check(oks and oks[0]["q"] == 42 and oks[0].get("no") == 1 and any(m["text"] == "Inventory full" for m in of_type(msgs, "msg"))
      and inv[bw_bp].label == "Test label" and bw_summary(bpx_lib()) == lib_before and g.storage.f3d.lib_keep is True,
      f"the copy button with a full inventory and a kept copy is refused, the slot and the kept copy stay: {oks}")
for i in filled:
    inv[i].clear()
send({"t": "bp_del", "i": -1})
tick(1)
take()
# A new blueprint confirmed (i -1, no to): the library stack takes it; lib_keep stays as it was.
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, **bw_area})
tick(2)
take()
send({"t": "bp_save", "q": 51, "i": -1, "ic": [[1, "item", "iron-plate"]], "name": "Fresh"})
tick(2)
msgs = take()
oks = of_type(msgs, "bp_ok")
clips = of_type(msgs, "clip")
check(oks and oks[0]["i"] == -1 and "no" not in oks[0] and clips and clips[0]["i"] == -1 and bpx_lib().label == "Fresh"
      and g.storage.f3d.lib_keep is None, f"a new blueprint confirmed goes to the library stack, clip then bp_ok: {[m['t'] for m in msgs]}")
send({"t": "bp_del", "i": -1})
tick(1)
take()
# copy into a slot ("Select new contents") keeps its name, description, icons and grid.
bw_into = bw_put("blueprint")
inv[bw_into].label = "Keep me"
inv[bw_into].blueprint_description = "Kept"
inv[bw_into].preview_icons = lua.eval('{{signal = {type = "item", name = "iron-plate"}, index = 1}}')
inv[bw_into].blueprint_snap_to_grid = lua.table_from({"x": 4, "y": 4})
inv[bw_into].blueprint_absolute_snapping = False
send({"t": "copy", "cut": 0, "bp": 1, "to": bw_into, **bw_area})
tick(2)
msgs = take()
check(inv[bw_into].label == "Keep me" and inv[bw_into].blueprint_description == "Kept" and bw_icons(inv[bw_into]) == "1:item:iron-plate"
      and bw_grid(inv[bw_into]) == "4x4 rel" and count(inv[bw_into].get_blueprint_entities()) == 3,
      f"select new contents keeps the name, description, icons and grid: {inv[bw_into].label} {bw_icons(inv[bw_into])} {bw_grid(inv[bw_into])}")
# BW4a: the clip's origin (o) and grid (snap, abs, pos); a placed blueprint with a grid is placed from a copy
# without one, so it stands at the sent place and keeps its grid; mv moves what is kept by whole tiles.
bw_places = lua.eval("""function(s)
  local out = {}
  for _, b in ipairs(s.get_blueprint_entities()) do
    out[#out + 1] = b.name .. "@" .. b.position.x .. "," .. b.position.y
  end
  for _, t in ipairs(s.get_blueprint_tiles()) do
    out[#out + 1] = t.name .. "@" .. t.position.x .. "," .. t.position.y
  end
  return table.concat(out, " ")
end""")
bw_grid_bp = bw_put("blueprint")
inv[bw_grid_bp].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0,
     "wires": [[1, 1, 2, 1]]},
    {"entity_number": 2, "name": "wooden-chest", "position": {"x": 1.5, "y": 0.5}},
], recursive=True))
inv[bw_grid_bp].set_blueprint_tiles(lua.table_from([{"name": "concrete", "position": {"x": 0, "y": 0}}], recursive=True))
inv[bw_grid_bp].label = "Grid"
inv[bw_grid_bp].preview_icons = lua.eval('{{signal = {type = "item", name = "iron-plate"}, index = 1}}')
inv[bw_grid_bp].blueprint_snap_to_grid = lua.table_from({"x": 2, "y": 2})
inv[bw_grid_bp].blueprint_absolute_snapping = True
inv[bw_grid_bp].blueprint_position_relative_to_grid = lua.table_from({"x": 1, "y": 0})
send({"t": "bp_look", "i": bw_grid_bp})
tick(2)
look = of_type(take(), "clip")
check(look and look[0].get("o") == [fixed(-1), fixed(-0.5)] and look[0].get("snap") == [2, 2]
      and look[0].get("abs") == 1 and look[0].get("pos") == [1, 0],
      f"the clip carries its origin and its grid: {[(m.get('o'), m.get('snap'), m.get('abs'), m.get('pos')) for m in look]}")
bw_plain = bw_put("blueprint")
inv[bw_plain].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "wooden-chest", "position": {"x": 0.5, "y": 0.5}}], recursive=True))
send({"t": "bp_look", "i": bw_plain})
tick(2)
look = of_type(take(), "clip")
check(look and look[0].get("o") == [fixed(-0.5), fixed(-0.5)] and "snap" not in look[0] and "abs" not in look[0]
      and "pos" not in look[0], f"a blueprint without a grid has an origin and no grid: {look}")
# A placed blueprint with an absolute grid: its ghosts stand as without the grid, its slot keeps the grid.
for e in list(F.surface.entities.values()):
    if 59 <= e.position.x <= 63 and 59 <= e.position.y <= 62:
        e.destroy()
send({"t": "blueprint", "i": bw_grid_bp, "x": fixed(60.5), "y": fixed(60.5), "d": 0})
tick(2)
take()
ghosts_at = sorted((e.ghost_name, e.position.x, e.position.y) for e in F.surface.entities.values()
                   if e.type == "entity-ghost" and 59 <= e.position.x <= 63 and 59 <= e.position.y <= 62)
check(ghosts_at == [("transport-belt", 60.5, 60.5), ("wooden-chest", 61.5, 60.5)],
      f"a placed blueprint with a grid stands at the sent place: {ghosts_at}")
check(F.last_build_grid is False, "what is built has no grid, so the game doesn't snap it again")
check(bw_grid(inv[bw_grid_bp]) == "2x2 abs 1,0" and not g.storage.f3d.hist_scratch[1].valid_for_read,
      f"the slot keeps its grid, and the scratch copy is cleared: {bw_grid(inv[bw_grid_bp])}")
for e in list(F.surface.entities.values()):
    if 59 <= e.position.x <= 63 and 59 <= e.position.y <= 62:
        e.destroy()
# mv: the kept things move by whole tiles, the wires stay; a zero mv moves nothing.
bw_move = bw_put("blueprint")
inv[bw_move].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0,
     "wires": [[1, 1, 2, 1]]},
    {"entity_number": 2, "name": "wooden-chest", "position": {"x": 1.5, "y": 0.5}},
], recursive=True))
inv[bw_move].set_blueprint_tiles(lua.table_from([{"name": "concrete", "position": {"x": 0, "y": 0}}], recursive=True))
send({"t": "bp_save", "q": 61, "i": bw_move, "ic": [[1, "item", "transport-belt"]], "name": "Moved", "mv": [2, -1]})
tick(2)
oks = of_type(take(), "bp_ok")
check(oks and oks[0]["q"] == 61 and "no" not in oks[0], f"bp_save with mv answers bp_ok: {oks}")
check(bw_places(inv[bw_move]) == "transport-belt@2.5,-0.5 wooden-chest@3.5,-0.5 concrete@2,-1"
      and bw_summary(inv[bw_move]) == "1=transport-belt[1:1:2:1] 2=wooden-chest[]",
      f"mv moves the entities and tiles, the wires stay: {bw_places(inv[bw_move])} {bw_summary(inv[bw_move])}")
send({"t": "bp_save", "q": 62, "i": bw_move, "re": [2, 2], "ic": [[1, "item", "transport-belt"]], "name": "Moved", "mv": [0, 0]})
tick(2)
take()
check(bw_places(inv[bw_move]) == "transport-belt@2.5,-0.5 concrete@2,-1" and bw_summary(inv[bw_move]) == "1=transport-belt[]",
      f"a zero mv moves nothing, and a removed chest leaves the rest: {bw_places(inv[bw_move])} {bw_summary(inv[bw_move])}")
# A string that doesn't import leaves a temporary library stack where it is.
send({"t": "copy", "cut": 0, "bp": 1, "to": -1, "new": 1, **bw_area})
tick(2)
take()
send({"t": "bp_set", "q": 61, "i": -1, "s": "garbage"})
tick(2)
msgs = take()
check(bpx_lib().valid_for_read and bpx_lib().label is None and g.storage.f3d.lib_keep is None
      and any(m["text"] == "That isn't a blueprint string Factorio can import" for m in of_type(msgs, "msg")),
      "a string that doesn't import leaves a temporary library stack there")
send({"t": "bp_del", "i": -1})
for i in bw_slots:
    inv[i].clear()
tick(2)
take()
# PW0: the planner windows' bridge. pl_open answers plw (the kind, label, description, icons; a deconstruction
# planner's modes and filters by place, gaps included; an upgrade planner's mappings with 0 for an empty side);
# pl_set changes one thing and answers plw; pl_copy puts a copy in the library stack, kept.
pw_d = bpx_put("deconstruction-planner")
pw_u = bpx_put("upgrade-planner")
pw_plate = bpx_put("iron-plate")
pw_empty = next(i for i in range(1, size + 1) if not inv[i].valid_for_read)
dp, up_p = inv[pw_d], inv[pw_u]
dp.set_entity_filter(1, lua.table_from({"name": "wooden-chest"}))
dp.set_entity_filter(12, lua.table_from({"name": "transport-belt", "quality": "uncommon", "comparator": "\u2265"}))
dp.set_tile_filter(1, "concrete")
lua.eval("function(s) s.entity_filter_mode = defines.deconstruction_item.entity_filter_mode.blacklist end")(dp)
dp.label = "Clear it"
dp.planner_description = "Some text"
dp.preview_icons = lua.eval('{{signal = {type = "item", name = "iron-plate"}, index = 1}}')
up_p.set_mapper(1, "from", lua.table_from({"type": "entity", "name": "transport-belt"}))
up_p.set_mapper(1, "to", lua.table_from({"type": "entity", "name": "fast-transport-belt"}))
up_p.set_mapper(5, "to", lua.table_from({"type": "entity", "name": "wooden-chest", "quality": "rare"}))
up_p.set_mapper(6, "from", lua.table_from({"type": "item", "name": "speed-module", "module_filter": "beacon"}))
up_p.set_mapper(6, "to", lua.table_from({"type": "item", "name": "productivity-module", "module_limit": 3, "module_slots": 2}))
send({"t": "pl_open", "q": 41, "i": pw_d})
send({"t": "pl_open", "q": 42, "i": pw_u})
send({"t": "pl_open", "q": 43, "i": pw_plate})
send({"t": "pl_open", "q": 44, "i": pw_empty})
tick(2)
msgs = take()
plws = {m["q"]: m for m in of_type(msgs, "plw")}
w = plws.get(41, {})
check(w.get("kind") == "d" and w.get("i") == pw_d and w.get("name") == "Clear it" and w.get("text") == "Some text"
      and w.get("ic") == [[1, "item", "iron-plate"]] and "no" not in w, f"pl_open answers plw with the label, text and icons: {w}")
check(w.get("em") == 1 and "tm" not in w and "trees" not in w and w.get("ts") == 2,
      f"pl_open: the blacklist, and the tile selection never (an entity filter turns normal into never): {w}")
check(w.get("ef") == [[1, "wooden-chest"], [12, "transport-belt", "uncommon", "\u2265"]] and w.get("tf") == [[1, "concrete"]],
      f"pl_open: the filters by place (a gap left out), a quality with its comparator: {w.get('ef')} {w.get('tf')}")
w = plws.get(42, {})
check(w.get("kind") == "u" and "name" not in w and "ic" not in w and "ts" not in w and "ef" not in w, f"pl_open: an upgrade planner with no label or icons: {w}")
check(w.get("maps") == [[1, ["entity", "transport-belt"], ["entity", "fast-transport-belt"]], [5, 0, ["entity", "wooden-chest", "rare"]],
                        [6, ["item", "speed-module"], ["item", "productivity-module"]]],
      f"pl_open: the mappings by place, 0 for an empty side, no empty mapping: {w.get('maps')}")
check(plws.get(43, {}).get("no") == 1 and plws.get(44, {}).get("no") == 1
      and any(m["text"] == "That isn't a planner" for m in of_type(msgs, "msg")),
      f"pl_open on an iron plate and an empty slot answers plw with no, and says so: {[plws.get(43), plws.get(44)]}")
# pl_set: each set once; each answer is the planner as it is now.
send({"t": "pl_set", "q": 51, "i": pw_d, "set": "label", "name": "Sweep", "text": "Trees", "ic": []})
send({"t": "pl_set", "q": 52, "i": pw_d, "set": "trees", "v": 1})
send({"t": "pl_set", "q": 53, "i": pw_d, "set": "em", "v": 0})
send({"t": "pl_set", "q": 54, "i": pw_d, "set": "tm", "v": 1})
send({"t": "pl_set", "q": 55, "i": pw_d, "set": "ts", "v": 0})
send({"t": "pl_set", "q": 56, "i": pw_d, "set": "ef", "n": 3, "name": "wooden-chest"})
send({"t": "pl_set", "q": 57, "i": pw_d, "set": "ts", "v": 1})
send({"t": "pl_set", "q": 58, "i": pw_d, "set": "ef", "n": 4, "name": "transport-belt"})
send({"t": "pl_set", "q": 59, "i": pw_d, "set": "ts", "v": 7})
send({"t": "pl_set", "q": 60, "i": pw_d, "set": "ef", "n": 2, "name": "transport-belt", "quality": "rare", "cmp": "\u2264"})
send({"t": "pl_set", "q": 61, "i": pw_d, "set": "ef", "n": 2})
send({"t": "pl_set", "q": 62, "i": pw_d, "set": "tf", "n": 2, "name": "concrete"})
send({"t": "pl_set", "q": 63, "i": pw_d, "set": "tf", "n": 2})
send({"t": "pl_set", "q": 64, "i": pw_d, "set": "ef", "n": 4, "name": "no-such-entity"})
send({"t": "pl_set", "q": 65, "i": pw_d, "set": "ef", "n": 0, "name": "wooden-chest"})
send({"t": "pl_set", "q": 66, "i": pw_d, "set": "tf", "n": 1, "name": "no-such-tile"})
send({"t": "pl_set", "q": 67, "i": pw_d, "set": "map", "n": 1, "side": "from", "type": "item", "name": "iron-plate"})
send({"t": "pl_set", "q": 68, "i": pw_plate, "set": "trees", "v": 1})
# Changes that must leave the planner as it is: places outside 1 to 1000, names that aren't names, bad icons.
send({"t": "pl_set", "q": 81, "i": pw_d, "set": "label", "name": "Iconed", "text": "Two", "ic": [[2, "item", "iron-plate"], [4, "item", "no-such-item"]]})
send({"t": "pl_set", "q": 82, "i": pw_d, "set": "label", "name": "Half", "ic": [1]})
send({"t": "pl_set", "q": 83, "i": pw_d, "set": "ef", "n": 1001, "name": "wooden-chest"})
send({"t": "pl_set", "q": 84, "i": pw_d, "set": "ef", "n": 1.5, "name": "wooden-chest"})
send({"t": "pl_set", "q": 85, "i": pw_d, "set": "ef", "n": 1, "name": 5})
send({"t": "pl_set", "q": 86, "i": pw_d, "set": "tf", "n": 1, "name": ""})
send({"t": "pl_set", "q": 87, "i": pw_u, "set": "map", "n": 1, "side": "from", "type": "entity", "name": ""})
tick(2)
msgs = take()
plws = {m["q"]: m for m in of_type(msgs, "plw")}
check(plws[51].get("name") == "Sweep" and plws[51].get("text") == "Trees" and "ic" not in plws[51],
      f"pl_set label: the name and text are taken, and no icons (none is no icon): {plws[51]}")
check(plws[52].get("trees") == 1 and plws[53].get("em") is None and plws[54].get("tm") == 1,
      f"pl_set trees, em (whitelist left out) and tm: {plws[52].get('trees')} {plws[53].get('em')} {plws[54].get('tm')}")
check(plws[55].get("ts") == 0 and plws[56].get("ts") == 2 and [3, "wooden-chest"] in plws[56].get("ef", []),
      f"pl_set ts 0, then an entity filter turns normal into never: {plws[55].get('ts')} {plws[56].get('ts')}")
check(plws[57].get("ts") == 1 and plws[58].get("ts") == 1, "an entity filter leaves always as it is")
check(plws[59].get("ts") == 1, f"pl_set ts with a value out of range changes nothing: {plws[59].get('ts')}")
check(plws[60].get("ef") and [2, "transport-belt", "rare", "\u2264"] in plws[60]["ef"],
      f"pl_set ef with a quality takes the comparator: {plws[60].get('ef')}")
check([2, "transport-belt", "rare", "\u2264"] not in plws[61].get("ef", []) and not any(r[0] == 2 for r in plws[61].get("ef", [])),
      f"pl_set ef with no name empties the filter: {plws[61].get('ef')}")
check(plws[62].get("tf") == [[1, "concrete"], [2, "concrete"]] and plws[63].get("tf") == [[1, "concrete"]],
      f"pl_set tf sets and empties a tile filter: {plws[62].get('tf')} {plws[63].get('tf')}")
check(plws[64].get("ef") == [[1, "wooden-chest"], [3, "wooden-chest"], [4, "transport-belt"], [12, "transport-belt", "uncommon", "\u2265"]]
      and plws[65].get("ef") == plws[64].get("ef") and plws[66].get("tf") == [[1, "concrete"]],
      f"an unknown name and place 0 change nothing, and the answer comes all the same: {plws[64].get('ef')}")
check(plws[67].get("maps") is None and plws[67].get("ef") == plws[64].get("ef") and plws[67].get("kind") == "d",
      "pl_set map on a deconstruction planner changes nothing")
check(plws[68].get("no") == 1 and any(m["text"] == "That isn't a planner" for m in of_type(msgs, "msg")),
      "pl_set on an iron plate answers plw with no")
check(plws[81].get("ic") == [[2, "item", "iron-plate"]] and plws[81].get("name") == "Iconed",
      f"pl_set label writes the icons, and leaves an unknown one out: {plws[81]}")
check(plws[82].get("name") == "Iconed" and plws[82].get("text") == "Two" and plws[82].get("ic") == plws[81].get("ic")
      and any(m["text"] == "Can't change this planner" for m in of_type(msgs, "msg")),
      f"pl_set label with icons that can't be read changes nothing, and says so: {plws[82]}")
check(dp.get_entity_filter(0) is None and [dp.entity_filter_count, dp.tile_filter_count] == [12, 1]
      and all(plws[q].get("ef") == plws[81].get("ef") and plws[q].get("tf") == plws[81].get("tf") for q in (83, 84, 85, 86)),
      f"a place outside 1 to 1000 or a name that isn't one changes no filter: {plws[86].get('ef')} {plws[86].get('tf')}")
check(plws[87].get("maps")[0] == [1, ["entity", "transport-belt"], ["entity", "fast-transport-belt"]],
      f"an empty name doesn't empty a mapping's side: {plws[87].get('maps')}")
# Upgrade planner: a mapping's sides; a module keeps its limit when it stays the same item.
send({"t": "pl_set", "q": 71, "i": pw_u, "set": "map", "n": 7, "side": "from", "type": "entity", "name": "transport-belt",
      "quality": "uncommon", "cmp": "\u2265"})
send({"t": "pl_set", "q": 72, "i": pw_u, "set": "map", "n": 7, "side": "to", "type": "entity", "name": "fast-transport-belt",
      "quality": "rare", "cmp": "\u2265"})
tick(2)
plws = {m["q"]: m for m in of_type(take(), "plw")}
check(plws[71].get("maps")[-1] == [7, ["entity", "transport-belt", "uncommon", "\u2265"], 0],
      f"pl_set map from: a quality and its comparator: {plws[71].get('maps')}")
check(plws[72].get("maps")[-1] == [7, ["entity", "transport-belt", "uncommon", "\u2265"], ["entity", "fast-transport-belt", "rare"]]
      and up_p.get_mapper(7, "to").comparator is None, f"pl_set map to: a quality and no comparator: {plws[72].get('maps')}")
# Checked between the changes: the module's limit is not in plw.
send({"t": "pl_set", "q": 78, "i": pw_u, "set": "map", "n": 6, "side": "from", "type": "item", "name": "speed-module",
      "quality": "rare"})
send({"t": "pl_set", "q": 73, "i": pw_u, "set": "map", "n": 6, "side": "to", "type": "item", "name": "productivity-module",
      "quality": "rare"})
tick(2)
take()
check(up_p.get_mapper(6, "to").module_limit == 3 and up_p.get_mapper(6, "to").module_slots == 2
      and up_p.get_mapper(6, "to").quality == "rare",
      "pl_set map to the same module with another quality keeps its module limit and slots")
check(up_p.get_mapper(6, "from").module_filter == "beacon" and up_p.get_mapper(6, "from").quality == "rare"
      and up_p.get_mapper(6, "from").comparator == "=",
      "pl_set map from the same module with another quality keeps its entity filter")
send({"t": "pl_set", "q": 74, "i": pw_u, "set": "map", "n": 6, "side": "to", "type": "item", "name": "speed-module"})
tick(2)
take()
check(up_p.get_mapper(6, "to").name == "speed-module" and up_p.get_mapper(6, "to").module_limit is None,
      "pl_set map to another module drops the module limit")
send({"t": "pl_set", "q": 75, "i": pw_u, "set": "map", "n": 7, "side": "from"})
send({"t": "pl_set", "q": 76, "i": pw_u, "set": "map", "n": 8, "side": "to", "type": "item", "name": "no-such-item"})
send({"t": "pl_set", "q": 77, "i": pw_u, "set": "ef", "n": 1, "name": "wooden-chest"})
tick(2)
plws = {m["q"]: m for m in of_type(take(), "plw")}
check(plws[75].get("maps")[-1] == [7, 0, ["entity", "fast-transport-belt", "rare"]] and up_p.get_mapper(7, "from").name is None,
      f"pl_set map with no name empties its side: {plws[75].get('maps')}")
check(up_p.mapper_count == 7 and plws[76].get("maps")[-1][0] == 7 and plws[77].get("maps")[0][0] == 1
      and not any(r[0] == 8 for r in plws[76].get("maps", [])), "an unknown item changes nothing; ef is not an upgrade planner's")
# Right drag with the planner's own mappings: the "to" side is exactly its quality, the target the "from" side's quality.
pw_r = bpx_put("upgrade-planner")
area_pw = {"x1": fixed(100), "y1": fixed(100), "x2": fixed(103), "y2": fixed(101)}
fast_pw_n = spawn("fast-transport-belt", 100.5, 100.5, force="player")
fast_pw_u = spawn("fast-transport-belt", 101.5, 100.5, force="player", quality="uncommon")
inv[pw_r].set_mapper(1, "from", lua.table_from({"type": "entity", "name": "transport-belt", "quality": "uncommon", "comparator": "\u2265"}))
inv[pw_r].set_mapper(1, "to", lua.table_from({"type": "entity", "name": "fast-transport-belt", "quality": "rare"}))
send({"t": "upgrade", "i": pw_r, "down": 1, **area_pw})
tick(2)
take()
check(F.last_upgrade_text == "fast-transport-belt/rare=transport-belt/uncommon" and F.last_upgrade_comparators[1] == "=",
      f"right drag, uncommon >= to rare: the reversed mapping, comparator =: {F.last_upgrade_text}")
inv[pw_r].set_mapper(1, "from", lua.table_from({"type": "entity", "name": "transport-belt"}))
inv[pw_r].set_mapper(1, "to", lua.table_from({"type": "entity", "name": "fast-transport-belt"}))
send({"t": "upgrade", "i": pw_r, "down": 1, **area_pw})
tick(2)
take()
check(F.upgrade_marks[fast_pw_n] is not None and F.upgrade_marks[fast_pw_n].name == "transport-belt" and F.upgrade_marks[fast_pw_u] is None
      and F.last_upgrade_comparators[1] == "=",
      f"right drag without qualities: only the normal fast belt is marked, comparator =: {F.upgrade_marks[fast_pw_u]}")
for e in (fast_pw_n, fast_pw_u):
    e.destroy()
# pl_copy: the copy goes to the library stack, kept; the slot keeps the planner.
send({"t": "bp_del", "i": -1})
tick(1)
take()
send({"t": "pl_copy", "q": 81, "i": pw_u})
send({"t": "pl_copy", "q": 82, "i": -1})
send({"t": "pl_copy", "q": 83, "i": pw_plate})
tick(2)
msgs = take()
oks = {m["q"]: m for m in of_type(msgs, "bp_ok")}
check(oks[81].get("i") == -1 and oks[81].get("item") == "upgrade-planner" and "no" not in oks[81] and not of_type(msgs, "clip"),
      f"pl_copy answers bp_ok with i -1 and the item, and no clip: {oks.get(81)}")
check(inv[pw_u].valid_for_read and inv[pw_u].name == "upgrade-planner" and inv[pw_u].mapper_count == up_p.mapper_count
      and bpx_lib().name == "upgrade-planner" and bpx_lib().mapper_count == up_p.mapper_count and g.storage.f3d.lib_keep is True,
      "pl_copy: the slot keeps its planner, the library stack has the same mappings, kept")
check(oks[82].get("no") == 1 and oks[83].get("no") == 1 and any(m["text"] == "That isn't a planner" for m in of_type(msgs, "msg")),
      "pl_copy with no slot (-1) or an iron plate is refused, and the library stack stays")
filled = []
for i in range(1, size + 1):
    if not inv[i].valid_for_read:
        inv[i].set_stack(lua.table_from({"name": "iron-plate", "count": 1}))
        filled.append(i)
send({"t": "pl_copy", "q": 84, "i": pw_d})
tick(2)
msgs = take()
oks = {m["q"]: m for m in of_type(msgs, "bp_ok")}
check(oks[84].get("no") == 1 and any(m["text"] == "Inventory full" for m in of_type(msgs, "msg"))
      and bpx_lib().name == "upgrade-planner" and g.storage.f3d.lib_keep is True,
      "pl_copy with a full inventory is refused, and the kept copy stays in the library stack")
for i in filled:
    inv[i].clear()
send({"t": "bp_del", "i": -1})
# BK0: the blueprint book's bridge. bk_open answers bkw (the active place, the size and the pages by place), bk_label
# the name, description and icons, bk_page moves the active page over the empty places, bk_take takes a page into the
# hand (bp_put puts it back into its place), into the inventory or with its item, and bk_put swaps or adds. A page is
# named by a path (pt), also down through a book in a book. The sends and the state are checked here; the answers
# are read after the tick below (bk_msgs), so these steps add no tick.
bk_empty = [i for i in range(1, size + 1) if not inv[i].valid_for_read]
bk_size = lua.eval("function(b) return #b.get_inventory(defines.inventory.item_main) end")
bk_at = lua.eval("function(b, n) return b.get_inventory(defines.inventory.item_main)[n] end")
bk_add = lua.eval("function(b, item) return b.get_inventory(defines.inventory.item_main).insert({name = item, count = 1}) end")
bk_drop = lua.eval("function(b, n) b.get_inventory(defines.inventory.item_main)[n].clear() end")
bk_rows = lambda m: [[r[0], r[1], r[2], r[3], r[4] if isinstance(r[4], list) else [], r[5]] for r in m["l"]]
bk_places = lambda m: [r[0] for r in m["l"]]
# A book with pages 1 (a set up blueprint), 2 (a gap), 3 (a planner) and 4 (a book with a gap at 1 and an empty blueprint at 2).
bk_book = bpx_put("blueprint-book")
bk_add(inv[bk_book], "blueprint")
bk_add(inv[bk_book], "blueprint")
bk_add(inv[bk_book], "deconstruction-planner")
bk_add(inv[bk_book], "blueprint-book")
bk_drop(inv[bk_book], 2)
bk_at(inv[bk_book], 1).set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0}], recursive=True))
bk_at(inv[bk_book], 1).label = "One"
bk_at(inv[bk_book], 1).blueprint_description = "First"
bk_at(inv[bk_book], 1).preview_icons = lua.eval('{{signal = {type = "item", name = "iron-plate"}, index = 1}}')
bk_at(inv[bk_book], 3).label = "Three"
bk_at(inv[bk_book], 4).label = "Nest"
bk_add(bk_at(inv[bk_book], 4), "blueprint")
bk_add(bk_at(inv[bk_book], 4), "blueprint")
bk_drop(bk_at(inv[bk_book], 4), 1)
check(bk_size(inv[bk_book]) == 4 and bk_size(bk_at(inv[bk_book], 4)) == 2,
      "BK0 setup: a book's places run to its last used one (4 here, with a gap), and a book in it has 2")
# The bridge's answers: a page by path, a refused path (a gap, a blueprint on the way, too deep, not a list), not a book.
send({"t": "bk_open", "q": 301, "i": bk_book})
send({"t": "bk_open", "q": 302, "i": bk_book, "pt": [2]})
send({"t": "bk_open", "q": 303, "i": bk_book, "pt": [1]})
send({"t": "bk_open", "q": 304, "i": pw_plate})
send({"t": "bk_open", "q": 305, "i": bk_book, "pt": [4]})
send({"t": "bk_open", "q": 306, "i": bk_book, "pt": [4, 2]})
send({"t": "bk_open", "q": 307, "i": bk_book, "pt": [4, 1]})
send({"t": "bk_open", "q": 308, "i": bk_book, "pt": [1, 1]})
send({"t": "bk_open", "q": 309, "i": bk_book, "pt": [4, 4, 4, 4, 4, 4, 4, 4, 4]})
send({"t": "bk_open", "q": 310, "i": bk_book, "pt": "3"})
send({"t": "bk_label", "q": 311, "i": bk_book, "name": "Trains", "text": "Rail", "ic": [[1, "item", "transport-belt"]]})
check(inv[bk_book].label == "Trains" and inv[bk_book].blueprint_description == "Rail"
      and inv[bk_book].preview_icons[1].signal.name == "transport-belt",
      "bk_label sets the book's name, description and icons")
# bk_page: over the gap, round the ends, and without q (answers as look does, nothing else).
send({"t": "bk_page", "q": 313, "i": bk_book, "d": 1})
send({"t": "bk_page", "q": 314, "i": bk_book, "d": 1})
send({"t": "bk_page", "q": 315, "i": bk_book, "d": 1})
send({"t": "bk_page", "q": 316, "i": bk_book, "d": -1})
send({"t": "bk_page", "i": bk_book, "d": -1})
check(inv[bk_book].active_index == 3, f"bk_page without q moves the active page on: {inv[bk_book].active_index}")
send({"t": "bk_page", "q": 317, "i": bk_book, "d": -1})
check(inv[bk_book].active_index == 1, "bk_page -1 from 3 goes over the gap to 1")
# bk_take to the hand (k 0): the page leaves its place, and bp_put puts it back into the same place.
send({"t": "bk_take", "q": 320, "i": bk_book, "pt": [3], "k": 0})
check(not bk_at(inv[bk_book], 3).valid_for_read and g.storage.f3d.lib_from.i == bk_book
      and g.storage.f3d.lib_from.pt[1] == 3 and g.storage.f3d.lib_keep is True and bpx_lib().name == "deconstruction-planner",
      "bk_take k 0: the page is in the hand, kept, and remembered with its place")
send({"t": "bp_put"})
check(bk_at(inv[bk_book], 3).valid_for_read and bk_at(inv[bk_book], 3).name == "deconstruction-planner"
      and bk_at(inv[bk_book], 3).label == "Three" and g.storage.f3d.lib_from is None and not bpx_lib().valid_for_read,
      "bp_put puts the page back into its own place, and the hand is empty")
# Taking the active page moves the active place on (round the end); the page comes back above the size, with the gap kept.
inv[bk_book].active_index = 4
send({"t": "bk_take", "q": 321, "i": bk_book, "pt": [4], "k": 0})
check(inv[bk_book].active_index == 1 and bk_size(inv[bk_book]) == 3, "a taken active page moves on, round the end; the book shrinks")
send({"t": "bp_put"})
check(bk_at(inv[bk_book], 4).name == "blueprint-book" and bk_size(bk_at(inv[bk_book], 4)) == 2
      and not bk_at(inv[bk_book], 2).valid_for_read and bk_size(inv[bk_book]) == 4 and inv[bk_book].active_index == 1,
      "a page that comes back past the last place goes there, the gap before it is kept, and the active page stays")
# bk_take into the inventory (k 1), and every page of one item into it (k 2).
send({"t": "bk_take", "q": 322, "i": bk_book, "pt": [1], "k": 1})
check(not bk_at(inv[bk_book], 1).valid_for_read and any(inv[i].valid_for_read and inv[i].label == "One" for i in bpx_blueprints())
      and inv[bk_book].active_index == 3, "bk_take k 1: the page is in the inventory with its contents, and the active page moves on")
# The same clicks again, quickly: the page is gone, and the answer is the book as it is (not "no book").
send({"t": "bk_take", "q": 344, "i": bk_book, "pt": [1], "k": 1})
send({"t": "bk_take", "q": 345, "i": bk_book, "pt": [1], "k": 0})
# A page in the library stack and a slot with another blueprint (bp_put `to`): swapped, and bp_put puts that one into
# the page's place.
bk_sw = bpx_put("blueprint-book")
for bk_name in ("Swap A", "Swap B"):
    bk_add(inv[bk_sw], "blueprint")
    bk_at(inv[bk_sw], bk_size(inv[bk_sw])).label = bk_name
bk_swi = bpx_put("blueprint")
inv[bk_swi].label = "Swap C"
send({"t": "bk_take", "q": 346, "i": bk_sw, "pt": [1], "k": 0})
send({"t": "bp_put", "to": bk_swi})
check(inv[bk_swi].label == "Swap A" and bpx_lib().label == "Swap C", "bp_put `to` a slot with a blueprint swaps the two")
send({"t": "bp_put"})
check(bk_at(inv[bk_sw], 1).label == "Swap C" and not bpx_lib().valid_for_read and inv[bk_swi].label == "Swap A",
      "and the one that came out goes into the page's place")
bk_swd = bpx_put("deconstruction-planner")
send({"t": "bk_take", "q": 347, "i": bk_sw, "pt": [2], "k": 0})
send({"t": "bp_put", "to": bk_swd})
check(inv[bk_swd].label == "Swap B" and bpx_lib().name == "deconstruction-planner", "a planner in the slot is swapped too")
send({"t": "bp_put"})
for i in (bk_sw, bk_swi, bk_swd):
    inv[i].clear()
bk_two = bpx_put("blueprint-book")
bk_add(inv[bk_two], "blueprint")
bk_add(inv[bk_two], "blueprint")
bk_add(inv[bk_two], "deconstruction-planner")
send({"t": "bk_take", "q": 323, "i": bk_two, "pt": [1], "k": 2})
check(not bk_at(inv[bk_two], 1).valid_for_read and not bk_at(inv[bk_two], 2).valid_for_read
      and bk_at(inv[bk_two], 3).name == "deconstruction-planner" and bk_size(inv[bk_two]) == 3,
      "bk_take k 2: every page of the same item goes into the inventory, the others stay")
# bk_put: swap into a gap, refusals (an iron plate, the book itself, past the end), a new page at 0, the end with a gap
# before it, and the library stack (a swap leaves the page that came out kept, an insert empties it).
bk_pb = bpx_put("blueprint-book")
bk_add(inv[bk_pb], "blueprint")
bk_add(inv[bk_pb], "blueprint")
bk_add(inv[bk_pb], "deconstruction-planner")
bk_drop(inv[bk_pb], 2)
bk_spare = bpx_put("blueprint")
inv[bk_spare].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0}], recursive=True))
inv[bk_spare].label = "Spare"
bk_spare2 = bpx_put("blueprint")
inv[bk_spare2].set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0}], recursive=True))
inv[bk_spare2].label = "Spare2"
send({"t": "bk_put", "q": 330, "i": bk_pb, "n": 2, "s": bk_spare})
check(bk_at(inv[bk_pb], 2).valid_for_read and bk_at(inv[bk_pb], 2).label == "Spare" and not inv[bk_spare].valid_for_read,
      "bk_put into a gap within the book: the stack is in the place, and the gap's empty place is in the slot")
send({"t": "bk_put", "q": 331, "i": bk_pb, "n": 4, "s": pw_plate})
send({"t": "bk_put", "q": 332, "i": bk_pb, "n": 4, "s": bk_pb})
send({"t": "bk_put", "q": 333, "i": bk_pb, "n": 9, "s": bk_spare2})
check(bk_size(inv[bk_pb]) == 3 and inv[bk_pb].label is None and inv[bk_spare2].valid_for_read,
      "bk_put refused (an iron plate, the book itself, past the end): the book and the stack stay as they were")
send({"t": "bk_put", "q": 334, "i": bk_pb, "n": 0, "s": bk_spare2})
check(bk_at(inv[bk_pb], 4).label == "Spare2" and not inv[bk_spare2].valid_for_read,
      "bk_put at 0 with no empty place: a new page at the end")
bk_drop(inv[bk_pb], 2)
bpx_lib().set_stack(lua.table_from({"name": "deconstruction-planner", "count": 1}))
g.storage.f3d.lib_keep = True
g.storage.f3d.lib_from = lua.table_from({"i": bk_pb, "pt": lua.table_from([2])})
send({"t": "bk_put", "q": 335, "i": bk_pb, "n": 5, "s": -1})
check(bk_at(inv[bk_pb], 5).name == "deconstruction-planner" and not bk_at(inv[bk_pb], 2).valid_for_read
      and not bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None and g.storage.f3d.lib_from is None,
      "bk_put past the end goes to that place, the gap before it stays, and the library stack's kept mark goes")
bpx_lib().set_stack(lua.table_from({"name": "deconstruction-planner", "count": 1}))
g.storage.f3d.lib_keep = True
g.storage.f3d.lib_from = lua.table_from({"i": bk_pb, "pt": lua.table_from([1])})
send({"t": "bk_put", "q": 336, "i": bk_pb, "n": 1, "s": -1})
check(bpx_lib().name == "blueprint" and bk_at(inv[bk_pb], 1).name == "deconstruction-planner"
      and g.storage.f3d.lib_keep is True and g.storage.f3d.lib_from is None,
      "bk_put a swap: the page that came out is in the library stack, still kept, and no longer a page to go back to")
send({"t": "bp_del", "i": -1})
# A copy of a library record (not kept) swapped with a page: the page is the character's own, so it is kept.
bpx_lib().set_stack(lua.table_from({"name": "upgrade-planner", "count": 1}))
g.storage.f3d.lib_keep = None
send({"t": "bk_put", "q": 337, "i": bk_pb, "n": 5, "s": -1})
check(bpx_lib().name == "deconstruction-planner" and bk_at(inv[bk_pb], 5).name == "upgrade-planner"
      and g.storage.f3d.lib_keep is True, "bk_put of a stack that isn't kept: the page that came out is kept")
# bp_put with a slot filtered to something else: the slot refuses it, and it goes to another one.
bk_free = [i for i in range(1, size + 1) if not inv[i].valid_for_read]
inv.set_filter(bk_free[1], "iron-plate")
send({"t": "bp_put", "to": bk_free[1]})
check(not inv[bk_free[1]].valid_for_read and inv[bk_free[0]].name == "deconstruction-planner" and not bpx_lib().valid_for_read,
      "bp_put to a slot with another filter: the stack isn't lost, it goes to the first empty slot")
inv.set_filter(bk_free[1], None)
inv[bk_free[0]].clear()
# The book is moved while its page is in the hand, and another book is in its slot: the page finds its own book.
bk_other = bpx_put("blueprint-book")
bk_add(inv[bk_other], "blueprint")
send({"t": "bk_take", "q": 338, "i": bk_pb, "pt": [5], "k": 0})
inv[bk_pb].swap_stack(inv[bk_other])
send({"t": "bp_put"})
check(bk_size(inv[bk_pb]) == 1 and bk_at(inv[bk_other], 5).name == "upgrade-planner" and not bpx_lib().valid_for_read,
      "a page goes back into its own book, also when the book is in another slot by then")
inv[bk_pb].swap_stack(inv[bk_other])
# The book has left the inventory, and another one is in its slot: the page goes into the inventory, not into that one.
send({"t": "bk_take", "q": 339, "i": bk_pb, "pt": [5], "k": 0})
bk_away = lua.eval("function() return game.create_inventory(1) end")()
bk_away[1].swap_stack(inv[bk_pb])
inv[bk_pb].swap_stack(inv[bk_other])
bk_planners = lambda: [i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].name == "upgrade-planner"]
bk_before_put = bk_planners()
send({"t": "bp_put"})
check(bk_size(inv[bk_pb]) == 1 and len(bk_planners()) == len(bk_before_put) + 1 and not bpx_lib().valid_for_read,
      "a page whose book has left the inventory goes into the inventory, not into another book")
inv[bk_pb].clear()
inv[bk_pb].swap_stack(bk_away[1])
# A book that the book refuses (nested too deep) past the end with a gap before it: nothing changes, no blueprints stay.
bk_deep = bpx_put("blueprint-book")
for _ in range(9):
    bk_outer = lua.eval("function() local i = game.create_inventory(1) i[1].set_stack({name = 'blueprint-book'}) return i end")()
    if bk_outer[1].get_inventory(g.defines.inventory.item_main).insert(inv[bk_deep]) == 0:
        break
    inv[bk_deep].set_stack(bk_outer[1])
bk_was = [bk_at(inv[bk_pb], k).valid_for_read for k in range(1, bk_size(inv[bk_pb]) + 1)]
send({"t": "bk_put", "q": 342, "i": bk_pb, "n": bk_size(inv[bk_pb]) + 1, "s": bk_deep})
check(False in bk_was and [bk_at(inv[bk_pb], k).valid_for_read for k in range(1, bk_size(inv[bk_pb]) + 1)] == bk_was
      and inv[bk_deep].valid_for_read, "bk_put refused past the end: the gap stays empty, and the stack stays")
# A page's window (bp_open, bp_save with a path) changes the page and not the book.
bk_at(inv[bk_pb], 4).label = "Spare2"
send({"t": "bp_open", "q": 340, "i": bk_pb, "pt": [4]})
send({"t": "bp_save", "q": 341, "i": bk_pb, "pt": [4], "ic": [[1, "item", "iron-plate"]], "name": "Saved", "text": "Kept"})
check(bk_at(inv[bk_pb], 4).label == "Saved" and inv[bk_pb].label is None and bk_at(inv[bk_pb], 4).valid_for_read,
      "bp_save with a path writes the page, and the book keeps its own name")
inv[bk_pb].active_index = 4
send({"t": "bp_save", "q": 343, "i": bk_pb, "pt": [4], "ic": [[1, "item", "iron-plate"]], "name": "Saved", "text": "Kept"})
check(inv[bk_pb].active_index == 4, "bp_save of the active page leaves it the active one")
# decon and upgrade with a book: its active page is the planner, and a blueprint page refuses.
bk_mk = bpx_put("blueprint-book")
bk_add(inv[bk_mk], "deconstruction-planner")
bk_add(inv[bk_mk], "blueprint")
bk_mk_chest = spawn("wooden-chest", 60.5, 60.5, force="player")
bk_mk_chest2 = spawn("wooden-chest", 63.5, 60.5, force="player")
send({"t": "decon", "i": bk_mk, "x1": fixed(60), "y1": fixed(60), "x2": fixed(62), "y2": fixed(61)})
inv[bk_mk].active_index = 2
send({"t": "decon", "i": bk_mk, "x1": fixed(63), "y1": fixed(60), "x2": fixed(64), "y2": fixed(61)})
check(F.decon_marks[bk_mk_chest] is True and F.decon_marks[bk_mk_chest2] is None,
      "decon with a book marks by its active page (a planner), and a blueprint page marks nothing")
bk_one = bpx_put("blueprint-book")
bk_add(inv[bk_one], "blueprint")
send({"t": "bk_page", "i": bk_one, "d": 1})
bk_mu = bpx_put("blueprint-book")
bk_add(inv[bk_mu], "upgrade-planner")
bk_at(inv[bk_mu], 1).set_mapper(1, "from", lua.table_from({"type": "entity", "name": "transport-belt"}))
bk_at(inv[bk_mu], 1).set_mapper(1, "to", lua.table_from({"type": "entity", "name": "fast-transport-belt"}))
bk_up_belt = spawn("transport-belt", 70.5, 60.5, force="player")
send({"t": "upgrade", "i": bk_mu, "x1": fixed(70), "y1": fixed(60), "x2": fixed(71), "y2": fixed(61)})
check(F.upgrade_marks[bk_up_belt] is not None and F.upgrade_marks[bk_up_belt].name == "fast-transport-belt",
      "upgrade with a book marks by its active page (an upgrade planner)")
# bk_open in two parts: three pages whose labels are long.
bk_long = bpx_put("blueprint-book")
for n in range(3):
    bk_add(inv[bk_long], "deconstruction-planner")
    bk_at(inv[bk_long], n + 1).label = "L" * 9000
bk_eb = bpx_put("blueprint-book")
send({"t": "bp_look", "i": bk_eb})
send({"t": "bk_open", "q": 350, "i": bk_long})
# ST0: the strings of the bridge. bp_get takes a page of a book (pt) as its own string. bp_set with i -1 and keep 1 is the
# client's Import: the string goes into the hand, kept, and what the hand held goes to the inventory first; a full
# inventory refuses it (no 1, the hand as it was); a string that doesn't import empties the hand (no 2, no text); a
# string in parts answers once, when its last part is there. The state is checked here, the answers after the tick
# below (st_ans, st_bp), so these steps add no tick.
st_book = bpx_put("blueprint-book")
bk_add(inv[st_book], "blueprint")
bk_add(inv[st_book], "deconstruction-planner")
bk_at(inv[st_book], 1).set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": 0.5, "y": 0.5}, "direction": 0}], recursive=True))
bk_at(inv[st_book], 1).label = "Page A"
bk_at(inv[st_book], 2).label = "Page B"
st_page_a = bk_at(inv[st_book], 1).export_stack()
st_page_b = bk_at(inv[st_book], 2).export_stack()
st_book_str = inv[st_book].export_stack()
send({"t": "bp_get", "q": 360, "i": st_book, "pt": [1]})
send({"t": "bp_get", "q": 361, "i": st_book, "pt": [2]})
send({"t": "bp_get", "q": 362, "i": st_book, "pt": [3]})
send({"t": "bp_get", "q": 363, "i": st_book})
send({"t": "bp_del", "i": -1})
send({"t": "bp_set", "q": 364, "i": -1, "keep": 1, "s": "0FAKE|blueprint|Imported kept|transport-belt"})
check(bpx_lib().valid_for_read and bpx_lib().label == "Imported kept" and g.storage.f3d.lib_keep is True
      and g.storage.f3d.lib_from is None, f"ST0: bp_set keep with nothing held: the string is kept in the hand: {bpx_lib().label}")
send({"t": "bp_set", "q": 365, "i": -1, "keep": 1, "s": "0FAKE|blueprint|Second|wooden-chest"})
st_first = [i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].is_blueprint and inv[i].label == "Imported kept"]
check(len(st_first) == 1 and bpx_lib().label == "Second" and g.storage.f3d.lib_keep is True,
      f"ST0: a kept stack in the hand goes to the inventory first, and the new string is in the hand: {st_first}")
st_held = bpx_lib().export_stack()
st_filled = []
for i in range(1, size + 1):
    if not inv[i].valid_for_read:
        inv[i].set_stack(lua.table_from({"name": "iron-plate", "count": 1}))
        st_filled.append(i)
send({"t": "bp_set", "q": 366, "i": -1, "keep": 1, "s": "0FAKE|blueprint|Refused|transport-belt"})
check(bpx_lib().export_stack() == st_held and g.storage.f3d.lib_keep is True
      and not any(inv[i].valid_for_read and inv[i].is_blueprint and inv[i].label == "Refused" for i in range(1, size + 1)),
      "ST0: a full inventory refuses a string over the kept one, and the hand keeps what it held")
for i in st_filled:
    inv[i].clear()
send({"t": "bp_set", "q": 367, "i": -1, "keep": 1, "s": "garbage"})
st_second = [i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].is_blueprint and inv[i].label == "Second"]
check(not bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None and g.storage.f3d.lib_from is None and len(st_second) == 1,
      f"ST0: a bad string empties the hand (the kept one went to the inventory first): {st_second}")
st_data = "0FAKE|blueprint|In parts|transport-belt,wooden-chest"
send({"t": "bp_set", "q": 368, "i": -1, "keep": 1, "id": 79, "part": 3, "parts": 3, "d": st_data[30:]})
send({"t": "bp_set", "q": 368, "i": -1, "keep": 1, "id": 79, "part": 1, "parts": 3, "d": st_data[:12]})
check(not bpx_lib().valid_for_read, "ST0: a string in parts is not imported until its last part is there")
send({"t": "bp_set", "q": 368, "i": -1, "keep": 1, "id": 79, "part": 2, "parts": 3, "d": st_data[12:30]})
check(bpx_lib().label == "In parts" and g.storage.f3d.lib_keep is True, f"ST0: the third of three parts imports the string: {bpx_lib().label}")
send({"t": "bp_del", "i": -1})
F.import_result = -1
send({"t": "bp_set", "q": 369, "i": -1, "keep": 1, "s": "0FAKE|blueprint|With errors|transport-belt"})
F.import_result = None
check(bpx_lib().label == "With errors" and g.storage.f3d.lib_keep is True,
      f"ST0: a string imported with errors is kept in the hand too: {bpx_lib().label}")
st_used = st_first + st_second
send({"t": "bp_del", "i": -1})
for i in st_used + [st_book]:
    inv[i].clear()
for i in (pw_d, pw_u, pw_plate, pw_r):
    inv[i].clear()
# LB0: the library's shelves, read only. -2 is "My blueprints" (the owner's records), -3 "Game blueprints". A shelf is a book
# that can't be changed: bk_open answers its records (a path into a record book too), bp_get exports a record, bk_take copies
# one (the record stays: into the hand, or with k 1 into the inventory) and bp_put with rec 1 puts the copy in a slot. Every
# other command with -2 or -3 changes nothing. The sends are made here and their answers are read after the tick below
# (lb_bkw and the rest), so these steps add no tick. The owner is set for the steps that need one, and put back after them.
lb_owner = (g.storage.f3d.owner_checked, g.storage.f3d.owner_index)
lb_clear = lua.eval("function(t) for k in pairs(t) do t[k] = nil end end")
lb_list = lua.eval("function(t) local out = {} for k, r in pairs(t) do out[#out + 1] = k .. ':' .. tostring(r.label) end return table.concat(out, ',') end")
lb_iron = lua.eval('{{signal = {type = "item", name = "iron-plate"}, index = 1}}')
lb_none = lua.table_from({})
lb_occupied = [i for i in range(1, size + 1) if inv[i].valid_for_read]
lb_slots = lambda: [(i, inv[i].name) for i in range(1, size + 1) if inv[i].valid_for_read]
lb_free = lambda: next(i for i in range(1, size + 1) if not inv[i].valid_for_read)
lb_make = lambda kind, label, data, icons=None, **opts: F.make_record(kind, label, data, lb_opts(icons, opts))


def lb_opts(icons, opts):
    o = lua.table_from(opts)
    if icons is not None:
        o["icons"] = icons
    return o


lb_clear(F.game_blueprints)
lb_clear(F.my_blueprints)
# The game's library: a blueprint, a book with no icons of its own whose active place is a book (no icons) with a planner.
F.game_blueprints[1] = lb_make("blueprint", "Lib one", "0FAKE|blueprint|Lib one|transport-belt", description="Lib desc")
lb_book = lb_make("blueprint-book", "Lib book", "0FAKE|blueprint-book|Lib book|", lb_none, active=3, description="Book desc")
lb_book.contents[1] = lb_make("blueprint", "Inner", "0FAKE|blueprint|Inner|", lb_none, setup=False)
lb_deep = lb_make("blueprint-book", "Deep", "0FAKE|blueprint-book|Deep|", lb_none)
lb_deep.contents[1] = lb_make("deconstruction-planner", "Deep planner", "0FAKE|deconstruction-planner|Deep planner|", lb_iron, description="Planner desc")
lb_book.contents[3] = lb_deep
F.game_blueprints[2] = lb_book
# The owner: no owner first (the empty shelf, and a book's active place falls back to 1), then the player, with no records.
g.storage.f3d.owner_checked = True
g.storage.f3d.owner_index = None
send({"t": "bk_open", "q": 370, "i": -2})
send({"t": "bk_open", "q": 371, "i": -3, "pt": [2]})
g.storage.f3d.owner_index = 1
# No player is in the fake at this point, so the owner is a stand-in with the library (only `blueprints` is read).
F.players_by[1] = lua.eval("function(records) return { index = 1, name = 'owner', blueprints = records } end")(F.my_blueprints)
send({"t": "bk_open", "q": 372, "i": -2})
send({"t": "bk_open", "q": 373, "i": -3})
send({"t": "bk_open", "q": 374, "i": -3, "pt": [2]})
send({"t": "bk_open", "q": 375, "i": -3, "pt": [2, 3]})
send({"t": "bk_open", "q": 376, "i": -3, "pt": [2, 2]})
send({"t": "bk_open", "q": 377, "i": -3, "pt": [1]})
send({"t": "bk_open", "q": 378, "i": -3, "pt": [1, 1]})
send({"t": "bk_open", "q": 379, "i": -3, "pt": [2, 3, 1]})
send({"t": "bk_open", "q": 380, "i": -3, "pt": [9]})
send({"t": "bk_open", "q": 381, "i": -3, "pt": "2"})
send({"t": "bk_open", "q": 382, "i": -3, "pt": [2, 3, 1, 1, 1, 1, 1, 1, 1]})
# My blueprints: two records, the second a planner with an icon of its own.
F.my_blueprints[1] = lb_make("blueprint", "Mine one", "0FAKE|blueprint|Mine one|transport-belt")
F.my_blueprints[2] = lb_make("deconstruction-planner", "Mine planner", "0FAKE|deconstruction-planner|Mine planner|", lb_iron)
send({"t": "bk_open", "q": 383, "i": -2})
send({"t": "bk_open", "q": 384, "i": -2, "pt": [1]})
send({"t": "bp_get", "q": 385, "i": -3, "pt": [1]})
send({"t": "bp_get", "q": 386, "i": -3, "pt": [2, 3, 1]})
send({"t": "bp_get", "q": 387, "i": -3})
send({"t": "bp_get", "q": 388, "i": -3, "pt": [5]})
send({"t": "bp_get", "q": 389, "i": -2, "pt": [1]})
# bk_take k 0 with an empty hand: a copy in the hand, kept by nothing, the record where it was.
send({"t": "bp_del", "i": -1})
send({"t": "bk_take", "q": 390, "i": -3, "pt": [1], "k": 0})
check(bpx_lib().valid_for_read and bpx_lib().label == "Lib one" and g.storage.f3d.lib_keep is None
      and g.storage.f3d.lib_from is None and F.game_blueprints[1].label == "Lib one",
      "LB0 bk_take of a shelf's record into an empty hand: a copy, not kept, and the record stays where it is")
# With a kept blueprint in the hand it goes to the inventory first, and the copy of the planner comes in its place.
bpx_lib().set_stack(lua.table_from({"name": "blueprint", "count": 1}))
bpx_lib().label = "Kept by hand"
g.storage.f3d.lib_keep = True
send({"t": "bk_take", "q": 391, "i": -3, "pt": [2, 3, 1], "k": 0})
check(any(inv[i].valid_for_read and inv[i].is_blueprint and inv[i].label == "Kept by hand" for i in range(1, size + 1))
      and bpx_lib().name == "deconstruction-planner" and bpx_lib().label == "Deep planner" and g.storage.f3d.lib_keep is None,
      "LB0 bk_take k 0 over a kept blueprint: that one goes to the inventory, and the copy of the planner is in the hand")
# k 1: a copy into the first empty slot; the hand is not touched.
send({"t": "bk_take", "q": 392, "i": -2, "pt": [1], "k": 1})
check(len([i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].is_blueprint and inv[i].label == "Mine one"]) == 1
      and F.my_blueprints[1].label == "Mine one" and bpx_lib().name == "deconstruction-planner",
      "LB0 bk_take k 1: a copy of the record in the first empty slot, the record and the hand as they were")
# k 2 is refused for a shelf, as an unknown k is.
send({"t": "bk_take", "q": 393, "i": -3, "pt": [1], "k": 2})
check(bpx_lib().name == "deconstruction-planner" and F.game_blueprints[1].label == "Lib one",
      "LB0 bk_take k 2 on a shelf changes nothing")
# A record that can't be exported, and one whose string doesn't import: the hand is left empty, and the slots too.
F.game_blueprints[3] = lb_make("blueprint", "Broken", None)
F.game_blueprints[4] = lb_make("blueprint", "Garbage", "garbage")
send({"t": "bk_take", "q": 394, "i": -3, "pt": [3], "k": 0})
check(not bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None and F.game_blueprints[3] is not None,
      "LB0 bk_take k 0 of a record that can't be exported: the hand is left empty, the record stays")
slots_before_garbage = lb_slots()
send({"t": "bk_take", "q": 395, "i": -3, "pt": [4], "k": 1})
check(lb_slots() == slots_before_garbage and F.game_blueprints[4] is not None,
      "LB0 bk_take k 1 of a string that doesn't import: no slot is used, the record stays")
# A preview (its contents haven't come yet) isn't taken, though it has a string.
F.game_blueprints[4] = lb_make("blueprint", "Preview", "0FAKE|blueprint|Preview|transport-belt", preview=True)
send({"t": "bk_take", "q": 404, "i": -3, "pt": [4], "k": 1})
check(lb_slots() == slots_before_garbage, "LB0 bk_take k 1 of a preview: no slot is used")
F.game_blueprints[3] = None
F.game_blueprints[4] = None
# bp_put with rec 1: with `to` the copy goes into an empty slot (kept no more).
send({"t": "bk_take", "q": 396, "i": -3, "pt": [1], "k": 0})
lb_slot = lb_free()
send({"t": "bp_put", "to": lb_slot, "rec": 1})
check(inv[lb_slot].valid_for_read and inv[lb_slot].label == "Lib one" and not bpx_lib().valid_for_read
      and g.storage.f3d.lib_keep is None and g.storage.f3d.lib_from is None and F.game_blueprints[1].label == "Lib one",
      "LB0 bp_put rec 1 to an empty slot: the copy is in the slot, and the hand and the record are as they were")
# ... and over a blueprint in the slot the two are swapped: what came out is kept, and `bp_put` alone puts it away.
send({"t": "bk_take", "q": 397, "i": -2, "pt": [1], "k": 0})
lb_swap = bpx_put("blueprint")
inv[lb_swap].label = "Swapped"
send({"t": "bp_put", "to": lb_swap, "rec": 1})
check(inv[lb_swap].label == "Mine one" and bpx_lib().label == "Swapped" and g.storage.f3d.lib_keep is True
      and g.storage.f3d.lib_from is None,
      "LB0 bp_put rec 1 over a blueprint: the copy is in the slot, the blueprint that came out is kept")
send({"t": "bp_put"})
check(not bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None
      and any(inv[i].valid_for_read and inv[i].is_blueprint and inv[i].label == "Swapped" for i in range(1, size + 1)),
      "LB0 the kept blueprint from the swap goes into the inventory with bp_put")
# rec 1 without `to` changes nothing: the copy is cleared as any other copy is.
send({"t": "bk_take", "q": 398, "i": -3, "pt": [1], "k": 0})
send({"t": "bp_put", "rec": 1})
check(not bpx_lib().valid_for_read and g.storage.f3d.lib_keep is None and F.game_blueprints[1].label == "Lib one",
      "LB0 bp_put rec 1 without to: the copy is cleared, the record stays")
# A full inventory refuses the hand's put-away: the kept blueprint stays in the hand.
lb_full = []
for i in range(1, size + 1):
    if not inv[i].valid_for_read:
        inv[i].set_stack(lua.table_from({"name": "iron-plate", "count": 1}))
        lb_full.append(i)
bpx_lib().set_stack(lua.table_from({"name": "blueprint", "count": 1}))
bpx_lib().label = "Kept full"
g.storage.f3d.lib_keep = True
send({"t": "bk_take", "q": 399, "i": -3, "pt": [1], "k": 0})
check(bpx_lib().label == "Kept full" and g.storage.f3d.lib_keep is True and F.game_blueprints[1].label == "Lib one",
      "LB0 bk_take k 0 with a full inventory: refused, the kept blueprint stays in the hand, the record stays")
for i in lb_full:
    inv[i].clear()
send({"t": "bp_del", "i": -1})
# Nothing changes in a shelf for the commands that would write: bk_put, bk_label, bp_del, bp_save and bp_set.
lb_spare = bpx_put("blueprint")
inv[lb_spare].label = "Spare"
lb_before = (lb_list(F.game_blueprints), lb_list(F.my_blueprints), lb_slots(), g.storage.f3d.lib_keep)
send({"t": "bk_put", "q": 400, "i": -3, "n": 1, "s": lb_spare})
send({"t": "bk_label", "q": 401, "i": -2, "name": "Changed", "text": "Changed", "ic": [[1, "item", "iron-plate"]]})
send({"t": "bk_label", "q": 402, "i": -3, "name": "Changed", "text": "Changed", "ic": [[1, "item", "iron-plate"]]})
send({"t": "bp_del", "i": -3})
send({"t": "bp_del", "i": -2})
send({"t": "bp_save", "q": 403, "i": -3, "ic": [[1, "item", "iron-plate"]], "name": "Changed", "text": "Changed"})
send({"t": "bp_set", "q": 404, "i": -2, "s": "0FAKE|blueprint|Set|transport-belt"})
lb_after = (lb_list(F.game_blueprints), lb_list(F.my_blueprints), lb_slots(), g.storage.f3d.lib_keep)
check(lb_before == lb_after and inv[lb_spare].label == "Spare",
      f"LB0 bk_put, bk_label, bp_del and bp_save with -2 or -3, and bp_set with -2, change nothing: {lb_after}")
send({"t": "bp_del", "i": -1})
for i in range(1, size + 1):
    if i not in lb_occupied and inv[i].valid_for_read:
        inv[i].clear()
lb_clear(F.game_blueprints)
lb_clear(F.my_blueprints)
g.storage.f3d.owner_checked, g.storage.f3d.owner_index = lb_owner
F.players_by[1] = None
tick(2)
bk_msgs = take()
# The answers: every one is read here, from the tick above.
bk_bkw = {}
for m in of_type(bk_msgs, "bkw"):
    bk_bkw.setdefault(m["q"], []).append(m)
bk_texts = [m["text"] for m in of_type(bk_msgs, "msg")]
bk_clips = of_type(bk_msgs, "clip")
one = bk_bkw.get(301, [{}])[0]
check(len(bk_bkw.get(301, [])) == 1 and one.get("a") == 1 and one.get("size") == 4 and "ic" not in one and "name" not in one
      and bk_rows(one) == [[1, "blueprint", "One", "First", [[1, "item", "iron-plate"]], 1],
                           [3, "deconstruction-planner", "Three", "", [], 1],
                           [4, "blueprint-book", "Nest", "", [], 1]],
      f"bk_open answers bkw: the pages by place with their label, text, icons and set, the active place and the size: {bk_bkw.get(301)}")
check(all(bk_bkw.get(q, [{}])[0].get("no") == 1 for q in (302, 303, 306, 307, 308, 309, 310))
      and all(m.get("no") == 1 for m in bk_bkw.get(304, [])),
      "bk_open: a gap, a blueprint on the way, a path too deep or not a list, and an iron plate answer bkw with no")
check("That isn't a blueprint book" in bk_texts, f"bk_open on a non-book says so: {bk_texts}")
inner = bk_bkw.get(305, [{}])[0]
check([r[:5] for r in bk_rows(inner)] == [[2, "blueprint", "", "", []]] and inner.get("size") == 2 and "no" not in inner,
      f"bk_open by path into a book in a book: its pages by place, and the book's size: {bk_bkw.get(305)}")
label_m = bk_bkw.get(311, [{}])[0]
check(label_m.get("name") == "Trains" and label_m.get("text") == "Rail" and label_m.get("ic") == [[1, "item", "transport-belt"]],
      f"bk_label answers bkw with the name, text and icons: {label_m}")
check([bk_bkw[q][0].get("a") for q in (313, 314, 315, 316, 317)] == [3, 4, 1, 4, 1],
      f"bk_page: the next place with a page, over the gap, round the ends: {[bk_bkw.get(q) and bk_bkw[q][0].get('a') for q in (313, 314, 315, 316, 317)]}")
check(any(m.get("i") == bk_book and m.get("b") == "deconstruction" and m.get("bk") == 1 for m in bk_clips),
      "bk_page without q answers as bp_look does for the slot: the book's hand, a planner, with bk 1")
check(not any(m.get("i") == bk_one for m in bk_clips), "bk_page without q in a book with one page answers nothing")
bk_kinds = [(m.get("t"), m.get("q")) for m in bk_msgs]
bk_before = [[t for t, _ in bk_kinds[max(0, bk_kinds.index(("bkw", q)) - 3):bk_kinds.index(("bkw", q))]] for q in (331, 332, 333)]
check(all("slots" in kinds for kinds in bk_before), f"bk_put from a slot answers with the slots too when it is refused: {bk_before}")
bk_again = [bk_bkw.get(q, [{}])[0] for q in (344, 345)]
check(all("no" not in m and m.get("size") == 4 and 1 not in bk_places(m) for m in bk_again)
      and any(m["q"] == 345 and m.get("no") == 1 for m in of_type(bk_msgs, "bp_ok")),
      f"bk_take of a page that is gone answers the book as it is, and bp_ok no for the hand: {bk_again}")
t320 = bk_bkw.get(320, [{}])[0]
check(bk_places(t320) == [1, 4] and t320.get("a") == 1 and t320.get("size") == 4,
      f"bk_take k 0 answers bkw for the book, the taken place gone: {bk_places(t320)}")
check(any(m.get("i") == -1 and m.get("b") == "deconstruction" and "bk" not in m for m in bk_clips)
      and any(m["t"] == "bp_ok" and m["q"] == 320 and m["i"] == -1 and m["item"] == "deconstruction-planner" for m in bk_msgs),
      "bk_take k 0 answers bp_ok for the library stack, then its hand as bp_look does (a deconstruction planner)")
t321 = bk_bkw.get(321, [{}])[0]
check(bk_places(t321) == [1, 3] and t321.get("a") == 1 and t321.get("size") == 3,
      f"bk_take of the active page: the book's places after it went, and its active place moved on: {t321.get('a')}")
check(any(m.get("i") == bk_eb and m.get("b") == "none" and m.get("bk") == 1 for m in bk_clips),
      f"a book with no pages answers b none and bk 1 to the look: {[m for m in bk_clips if m.get('i') == bk_eb]}")
t322 = bk_bkw.get(322, [{}])[0]
check(bk_places(t322) == [3, 4] and t322.get("a") == 3, f"bk_take k 1 answers bkw for the book: {bk_places(t322)}")
t323 = bk_bkw.get(323, [{}])[0]
check(bk_places(t323) == [3] and t323.get("size") == 3, f"bk_take k 2 answers bkw with the rest: {bk_places(t323)}")
check(any(m.get("i") == -1 and m.get("b") == "gone" for m in bk_clips), "bk_put from the library stack that emptied answers gone")
check(all(bk_bkw.get(q) and "no" not in bk_bkw[q][0] for q in (330, 331, 332, 333, 334)),
      "bk_put answers bkw for the book, refused or not (the book is there)")
check("Only Blueprints can be inserted here, not iron-plate" in bk_texts, f"bk_put an iron plate: the message says so: {bk_texts}")
check("A book can't go into itself" in bk_texts and "Can't put that in this book" in bk_texts,
      f"bk_put the book into itself, and past the end: the messages say so: {bk_texts}")
check(bk_bkw.get(335) and "no" not in bk_bkw[335][0], "bk_put from the library stack answers bkw for the book")
p340 = of_type(bk_msgs, "bpw")
check(any(m["q"] == 340 and "no" not in m and m.get("name") == "Spare2" for m in p340)
      and any(m["t"] == "bp_ok" and m["q"] == 341 and "no" not in m for m in bk_msgs),
      "bp_open and bp_save with a path answer for the page")
check("That isn't a deconstruction planner" in bk_texts,
      f"decon with a blueprint as the book's active page is refused: {bk_texts}")
part_m = bk_bkw.get(350, [])
check(len(part_m) == 2 and [m.get("p") for m in part_m] == [1, 2] and all(m.get("n") == 2 for m in part_m)
      and "name" not in part_m[1] and "a" not in part_m[1] and part_m[0].get("size") == 3
      and [r[2] for m in part_m for r in bk_rows(m)] == ["L" * 9000] * 3,
      f"bk_open of a long book comes in two parts, the rows in order, and the name and places in part 1: {[m.get('p') for m in part_m]}")
# ST0: the answers of the strings above, from the tick above.
st_ans = lambda q: [m for m in of_type(bk_msgs, "bp_ok") if m["q"] == q]
st_bp = lambda q: [m for m in of_type(bk_msgs, "bp") if m["q"] == q]
st_text = lambda q: "".join(m["s"] for m in sorted(st_bp(q), key=lambda m: m["part"]))
check(len(st_bp(360)) == 1 and st_text(360) == st_page_a and st_bp(360)[0]["item"] == "blueprint" and st_bp(360)[0]["i"] == st_book,
      f"ST0: bp_get of a page of a book answers the page's string: {[m.get('s') for m in st_bp(360)]}")
check(st_text(361) == st_page_b and st_bp(361)[0]["item"] == "deconstruction-planner",
      "ST0: bp_get of a page that is a planner answers its string and item")
check(len(st_bp(362)) == 1 and st_bp(362)[0].get("err") and st_text(362) == "",
      "ST0: bp_get of a place with no page answers err")
check(st_text(363) == st_book_str and st_bp(363)[0]["item"] == "blueprint-book", "ST0: bp_get with no pt still answers the book")
st_ok = st_ans(364)
check(len(st_ok) == 1 and st_ok[0]["i"] == -1 and st_ok[0]["item"] == "blueprint" and "no" not in st_ok[0]
      and bk_msgs[bk_msgs.index(st_ok[0]) + 1].get("t") == "clip" and bk_msgs[bk_msgs.index(st_ok[0]) + 1].get("i") == -1,
      f"ST0: a string into the hand answers bp_ok, then the hand as look does: {st_ok}")
check(len(st_ans(365)) == 1 and st_ans(365)[0]["item"] == "blueprint" and "no" not in st_ans(365)[0],
      "ST0: a string over a kept one answers bp_ok too")
st_full = st_ans(366)
check(len(st_full) == 1 and st_full[0].get("no") == 1 and st_full[0]["item"] == "" and st_full[0]["i"] == -1
      and any(m["text"] == "Inventory full" for m in of_type(bk_msgs, "msg"))
      and bk_msgs[bk_msgs.index(st_full[0]) + 1].get("t") == "clip" and bk_msgs[bk_msgs.index(st_full[0]) + 1].get("i") == -1,
      f"ST0: a refused string answers bp_ok no 1, the message, then the hand: {st_full}")
st_bad = st_ans(367)
st_bad_next = bk_msgs[bk_msgs.index(st_bad[0]) + 1] if st_bad else {}
check(len(st_bad) == 1 and st_bad[0].get("no") == 2 and st_bad[0]["item"] == "" and st_bad[0]["i"] == -1
      and not any("can import" in m["text"] for m in of_type(bk_msgs, "msg")) and st_bad_next.get("t") != "clip",
      f"ST0: a bad string answers bp_ok no 2 only, with no text and no hand after it: {st_bad}")
check(len(st_ans(368)) == 1 and st_ans(368)[0]["item"] == "blueprint" and st_ans(368)[0]["i"] == -1,
      f"ST0: a string in parts answers once, when the last part is there: {st_ans(368)}")
check(len(st_ans(369)) == 1 and st_ans(369)[0]["item"] == "blueprint" and "no" not in st_ans(369)[0]
      and any(m["text"].startswith("Imported, with errors") for m in of_type(bk_msgs, "msg")),
      f"ST0: a string imported with errors answers bp_ok and says so: {st_ans(369)}")
# LB0: the answers of the shelves above, from the tick above. A refusal without a message has none before its bkw.
lb_bkw = lambda q: [m for m in of_type(bk_msgs, "bkw") if m["q"] == q]
lb_bp = lambda q: [m for m in of_type(bk_msgs, "bp") if m["q"] == q]
lb_ok = lambda q: [m for m in of_type(bk_msgs, "bp_ok") if m["q"] == q]
lb_text = lambda q: "".join(m["s"] for m in sorted(lb_bp(q), key=lambda m: m["part"]))
lb_before_msg = lambda q: bk_msgs[bk_msgs.index(lb_bkw(q)[0]) - 1].get("t") if lb_bkw(q) else None
lb_after_msg = lambda q: bk_msgs[bk_msgs.index(lb_ok(q)[0]) + 1] if lb_ok(q) else {}
lb_rows = lambda q: [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in lb_bkw(q)[0]["l"]] if lb_bkw(q) else None
check(len(lb_bkw(370)) == 1 and lb_bkw(370)[0].get("a") == 0 and lb_bkw(370)[0].get("size") == 0 and lb_bkw(370)[0]["l"] == []
      and "no" not in lb_bkw(370)[0] and "name" not in lb_bkw(370)[0],
      f"LB0 bk_open -2 with no owner: an empty shelf (size 0, no rows, a 0), not no: {lb_bkw(370)}")
check(lb_bkw(371) and lb_bkw(371)[0].get("name") == "Lib book" and lb_bkw(371)[0].get("a") == 1 and lb_bkw(371)[0].get("size") == 3
      and "ic" not in lb_bkw(371)[0] and lb_rows(371) == [[1, "blueprint", "Inner", "", [], 0],
                                                          [3, "blueprint-book", "Deep", "", [[1, "item", "iron-plate"]], 1]],
      f"LB0 bk_open -3 path [2] with no owner: the book's places, with a at 1 and its icons from its pages: {lb_bkw(371)}")
check(lb_bkw(372) and lb_bkw(372)[0]["l"] == [] and lb_bkw(372)[0].get("size") == 0 and "no" not in lb_bkw(372)[0],
      f"LB0 bk_open -2 with an owner and no records: size 0, not no: {lb_bkw(372)}")
check(lb_bkw(373) and lb_bkw(373)[0].get("a") == 0 and lb_bkw(373)[0].get("size") == 2 and "name" not in lb_bkw(373)[0]
      and lb_rows(373) == [[1, "blueprint", "Lib one", "Lib desc", [[1, "item", "transport-belt"]], 1],
                           [2, "blueprint-book", "Lib book", "Book desc", [[1, "item", "iron-plate"]], 1]],
      f"LB0 bk_open -3: its records by place, the book's icons from its active pages (two deep): {lb_rows(373)}")
check(lb_bkw(374) and lb_bkw(374)[0].get("name") == "Lib book" and lb_bkw(374)[0].get("text") == "Book desc" and lb_bkw(374)[0].get("a") == 3
      and lb_bkw(374)[0].get("size") == 3 and "ic" not in lb_bkw(374)[0]
      and lb_rows(374) == [[1, "blueprint", "Inner", "", [], 0], [3, "blueprint-book", "Deep", "", [[1, "item", "iron-plate"]], 1]],
      f"LB0 bk_open -3 path [2]: the book with its active place, its size (sparse, 3) and its places: {lb_bkw(374)}")
check(lb_bkw(375) and lb_bkw(375)[0].get("name") == "Deep" and lb_bkw(375)[0].get("a") == 1 and lb_bkw(375)[0].get("size") == 1
      and lb_rows(375) == [[1, "deconstruction-planner", "Deep planner", "Planner desc", [[1, "item", "iron-plate"]], 1]],
      f"LB0 bk_open -3 path [2, 3]: a book in a book: {lb_bkw(375)}")
refused = [376, 377, 378, 379, 380, 381, 382, 384]
check(all(lb_bkw(q) and lb_bkw(q)[0].get("no") == 1 and lb_before_msg(q) != "msg" for q in refused),
      f"LB0 bk_open: a gap, a blueprint or a planner on the way, an unknown or too deep place, a string path and -2 with a blueprint answer no 1 without a message: {[lb_bkw(q) for q in refused]}")
check(lb_bkw(383) and lb_rows(383) == [[1, "blueprint", "Mine one", "", [[1, "item", "transport-belt"]], 1],
                                      [2, "deconstruction-planner", "Mine planner", "", [[1, "item", "iron-plate"]], 1]]
      and lb_bkw(383)[0].get("a") == 0 and lb_bkw(383)[0].get("size") == 2,
      f"LB0 bk_open -2: the owner's records in order, with their own icons: {lb_rows(383)}")
check(lb_text(385) == "0FAKE|blueprint|Lib one|transport-belt" and lb_bp(385)[0]["item"] == "blueprint" and lb_bp(385)[0]["i"] == -3,
      f"LB0 bp_get of a shelf's record: its string and its item: {lb_bp(385)}")
check(lb_text(386) == "0FAKE|deconstruction-planner|Deep planner|" and lb_bp(386)[0]["item"] == "deconstruction-planner",
      "LB0 bp_get of a record in a book on a shelf: its string and item")
check(lb_bp(387) and lb_bp(387)[0].get("err") and lb_text(387) == "" and lb_bp(388) and lb_bp(388)[0].get("err"),
      "LB0 bp_get of a shelf itself, and of an empty place: err")
check(lb_text(389) == "0FAKE|blueprint|Mine one|transport-belt" and lb_bp(389)[0]["i"] == -2,
      "LB0 bp_get of -2: the owner's record")
check(len(lb_ok(390)) == 1 and lb_ok(390)[0]["i"] == -1
      and lb_ok(390)[0]["item"] == "blueprint" and "no" not in lb_ok(390)[0]
      and lb_after_msg(390).get("t") == "clip" and lb_after_msg(390).get("i") == -1,
      f"LB0 bk_take k 0: bp_ok with i -1 and the item, then the hand as look does: {lb_ok(390)}")
check(len(lb_ok(391)) == 1 and lb_ok(391)[0]["item"] == "deconstruction-planner" and "no" not in lb_ok(391)[0],
      f"LB0 bk_take k 0 over a kept blueprint answers for the copy: {lb_ok(391)}")
check(not [m for m in bk_msgs if m.get("q") == 392], "LB0 bk_take k 1 answers nothing (no bkw, no bp_ok)")
check(lb_bkw(393) and lb_bkw(393)[0].get("no") == 1, "LB0 bk_take k 2 on a shelf answers bkw with no 1")
check(len(lb_ok(394)) == 1 and lb_ok(394)[0].get("no") == 1 and lb_ok(394)[0]["i"] == -1 and lb_ok(394)[0]["item"] == ""
      and any(m.get("text") == "That blueprint can't be read" for m in of_type(bk_msgs, "msg")),
      f"LB0 bk_take k 0 of a record that can't be exported: bp_ok no 1 for the hand, and the message: {lb_ok(394)}")
check(not [m for m in bk_msgs if m.get("q") == 395], "LB0 bk_take k 1 of a string that doesn't import answers nothing")
check(len(lb_ok(399)) == 1 and lb_ok(399)[0].get("no") == 1 and lb_ok(399)[0]["i"] == -3
      and lb_after_msg(399).get("t") == "clip" and lb_after_msg(399).get("i") == -1
      and any(m.get("text") == "Inventory full" for m in of_type(bk_msgs, "msg")),
      f"LB0 bk_take k 0 refused by a full inventory: bp_ok no 1 for the shelf, the message, then the hand: {lb_ok(399)}")
check(lb_bkw(400) and lb_bkw(400)[0].get("no") == 1 and lb_bkw(401) and lb_bkw(401)[0].get("no") == 1
      and lb_bkw(402) and lb_bkw(402)[0].get("no") == 1,
      "LB0 bk_put, bk_label with -2 and -3 answer bkw with no 1")
check(len(lb_ok(403)) == 1 and lb_ok(403)[0].get("no") == 1 and lb_ok(403)[0]["i"] == -3,
      f"LB0 bp_save with -3 answers bp_ok no 1 as a refused save: {lb_ok(403)}")
check(not [m for m in bk_msgs if m.get("q") == 404], "LB0 bp_set with -2 answers nothing")
for e in (bk_mk_chest, bk_mk_chest2, bk_up_belt):
    e.destroy()
for i in range(1, size + 1):
    if i in bk_empty and inv[i].valid_for_read:
        inv[i].clear()
take()

# SB0: bk_new makes a new, empty book in the library stack (the shortcut bar's book button). The state is checked here,
# the answers after the tick below (nb_msgs, the one the parts of bp_set wait for), so these steps add no tick.
nb_size = lua.eval("function(b) return #b.get_inventory(defines.inventory.item_main) end")
nb_books = lambda: [i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].name == "blueprint-book"]
send({"t": "bp_del", "i": -1})
nb_books_before = nb_books()
send({"t": "bk_new", "q": 410, "item": "blueprint-book"})
check(bpx_lib().name == "blueprint-book" and nb_size(bpx_lib()) == 0 and g.storage.f3d.lib_keep is None
      and g.storage.f3d.lib_from is None and nb_books() == nb_books_before,
      "SB0 bk_new: a new, empty book in the library stack, not kept, and the inventory as it was")
send({"t": "bp_put"})
check(not bpx_lib().valid_for_read and nb_books() == nb_books_before,
      "SB0 bp_put with no `to` clears the new book, and the inventory has no more books")
nb_slot = next(i for i in range(1, size + 1) if not inv[i].valid_for_read)
send({"t": "bk_new", "q": 411, "item": "blueprint-book"})
send({"t": "bp_put", "to": nb_slot, "rec": 1})
check(inv[nb_slot].valid_for_read and inv[nb_slot].name == "blueprint-book" and not bpx_lib().valid_for_read
      and g.storage.f3d.lib_keep is None, "SB0 bp_put `to` an empty slot with rec 1 puts the new book there")
inv[nb_slot].clear()
# A kept stack in the library stack goes into the inventory first; the new book is then in the library stack.
bpx_lib().set_stack(lua.table_from({"name": "blueprint", "count": 1}))
g.storage.f3d.lib_keep = True
g.storage.f3d.lib_from = None
nb_bp_before = [i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].name == "blueprint"]
send({"t": "bk_new", "q": 412, "item": "blueprint-book"})
nb_kept = [i for i in range(1, size + 1) if inv[i].valid_for_read and inv[i].name == "blueprint" and i not in nb_bp_before]
check(len(nb_kept) == 1 and bpx_lib().name == "blueprint-book" and g.storage.f3d.lib_keep is None,
      f"SB0 bk_new over a kept stack: that stack goes into the inventory first: {nb_kept}")
for i in nb_kept:
    inv[i].clear()
send({"t": "bp_del", "i": -1})
# An iron plate and no item at all are refused, and the library stack stays as it was.
bpx_lib().set_stack(lua.table_from({"name": "deconstruction-planner", "count": 1}))
g.storage.f3d.lib_keep = True
send({"t": "bk_new", "q": 413, "item": "iron-plate"})
send({"t": "bk_new", "q": 414})
check(bpx_lib().name == "deconstruction-planner" and g.storage.f3d.lib_keep is True,
      "SB0 bk_new with an iron plate or no item: refused, and the library stack stays as it was")
# A kept stack with a full inventory: refused, and the stack stays in the library stack.
nb_filled = []
for i in range(1, size + 1):
    if not inv[i].valid_for_read:
        inv[i].set_stack(lua.table_from({"name": "iron-plate", "count": 1}))
        nb_filled.append(i)
send({"t": "bk_new", "q": 416, "item": "blueprint-book"})
check(bpx_lib().name == "deconstruction-planner" and g.storage.f3d.lib_keep is True,
      "SB0 bk_new with a full inventory: refused, and the kept stack stays in the library stack")
for i in nb_filled:
    inv[i].clear()
send({"t": "bp_del", "i": -1})

# bp_set: a new one in the inventory, in parts; the cursor's library stack (-1)
data = "0FAKE|blueprint|From the library|transport-belt,wooden-chest"
send({"t": "bp_set", "q": 3, "i": 0, "id": 41, "part": 2, "parts": 2, "d": data[20:]})
send({"t": "bp_set", "q": 3, "i": 0, "id": 41, "part": 1, "parts": 2, "d": data[:20]})
tick(2)
nb_msgs = take()
ok = of_type(nb_msgs, "bp_ok")
# SB0: the answers of bk_new above, from this tick (they come before the bp_set answers).
nb_ok = lambda q: [m for m in of_type(nb_msgs, "bp_ok") if m["q"] == q]
nb_next = lambda q: nb_msgs[nb_msgs.index(nb_ok(q)[0]) + 1] if nb_ok(q) else {}
check(len(nb_ok(410)) == 1 and nb_ok(410)[0]["i"] == -1 and nb_ok(410)[0]["item"] == "blueprint-book" and "no" not in nb_ok(410)[0]
      and nb_next(410).get("t") == "clip" and nb_next(410).get("i") == -1,
      f"SB0 bk_new answers bp_ok with i -1 and the item, then the hand as look does: {nb_ok(410)}")
check(len(nb_ok(411)) == 1 and nb_ok(411)[0]["item"] == "blueprint-book" and "no" not in nb_ok(411)[0],
      f"SB0 bk_new answers bp_ok for a new book, too: {nb_ok(411)}")
check(len(nb_ok(412)) == 1 and nb_ok(412)[0]["item"] == "blueprint-book" and "no" not in nb_ok(412)[0],
      f"SB0 bk_new over a kept stack answers bp_ok: {nb_ok(412)}")
check(len(nb_ok(413)) == 1 and nb_ok(413)[0].get("no") == 1 and nb_ok(413)[0]["i"] == -1 and nb_ok(413)[0]["item"] == ""
      and len(nb_ok(414)) == 1 and nb_ok(414)[0].get("no") == 1
      and sum(m["text"] == "That isn't a blueprint book" for m in of_type(nb_msgs, "msg")) == 2,
      f"SB0 bk_new with an iron plate or no item: bp_ok no 1 and the message: {nb_ok(413)} {nb_ok(414)}")
check(len(nb_ok(416)) == 1 and nb_ok(416)[0].get("no") == 1 and nb_ok(416)[0]["i"] == -1
      and any(m["text"] == "Inventory full" for m in of_type(nb_msgs, "msg"))
      and nb_next(416).get("t") == "clip" and nb_next(416).get("i") == -1,
      f"SB0 bk_new refused by a full inventory: the message, bp_ok no 1, then the hand: {nb_ok(416)}")
check(ok and ok[-1]["q"] == 3 and ok[-1]["item"] == "blueprint" and inv[ok[-1]["i"]].valid_for_read
      and inv[ok[-1]["i"]].export_stack().startswith("0FAKE|blueprint|From the library"),
      f"bp_set in parts makes a new blueprint in the inventory and says which slot: {ok}")
send({"t": "bp_set", "q": 4, "i": slot["wood"], "s": data})
send({"t": "bp_set", "q": 5, "i": 0, "s": "not a blueprint string"})
tick(2)
msgs = take()
check(not of_type(msgs, "bp_ok") and any(m["text"] == "That slot holds something else" for m in of_type(msgs, "msg"))
      and any("can import" in m["text"] for m in of_type(msgs, "msg")), "bp_set refuses another item's slot and a bad string")
send({"t": "bp_set", "q": 6, "i": -1, "s": data})
tick(2)
ok = of_type(take(), "bp_ok")
check(ok and ok[-1]["i"] == -1 and g.storage.f3d.lib_cursor[1].valid_for_read, f"bp_set -1 fills the library stack in the cursor: {ok}")
send({"t": "blueprint", "i": -1, "x": fixed(2.5), "y": fixed(26.5), "d": 0})
tick(2)
msgs = take()
placed = [m["e"] for m in of_type(msgs, "add") if m["e"][1] == eid["entity-ghost"]]
hist = of_type(msgs, "hist")
check(len(placed) == 2 and hist and hist[-1]["what"] == "blueprint", f"the cursor's library blueprint places ghosts, remembered for undo: {hist}")
send({"t": "undo", "h": hist[-1]["h"] if hist else 0})
tick(2)
dels = [m["u"] for m in of_type(take(), "del")]
check(sorted(dels) == sorted(p[0] for p in placed), f"undo takes the placed ghosts away: {dels}")
send({"t": "redo", "h": hist[-1]["h"] if hist else 0})
tick(2)
again = [m["e"] for m in of_type(take(), "add") if m["e"][1] == eid["entity-ghost"]]
check(len(again) == 2, "redo places them again")
# m: 1, a held blueprint flipped: a mirrored copy is placed; the blueprint itself stays as it was.
lib = g.storage.f3d.lib_cursor[1]
lib.set_blueprint_entities(lua.table_from([
    {"entity_number": 1, "name": "transport-belt", "position": {"x": -1.5, "y": 0.5}, "direction": 4},
    {"entity_number": 2, "name": "assembling-machine-1", "position": {"x": 2.5, "y": 0.5}},
], recursive=True))
send({"t": "blueprint", "i": -1, "x": fixed(40.5), "y": fixed(40.5), "d": 0, "m": 1})
tick(2)
take()
built = {b.name: b for b in F.last_built.values()}
belt_b, asm_b2 = built.get("transport-belt"), built.get("assembling-machine-1")
check(belt_b and belt_b.position.x == 1.5 and belt_b.direction == 12 and asm_b2 and asm_b2.position.x == -2.5 and not asm_b2.mirror,
      "m: 1 places the blueprint mirrored: x negated, east becomes west; an assembling machine is not mirrored (no use_mirroring)")
check(lib.get_blueprint_entities()[1].position.x == -1.5, "and the held blueprint itself is unchanged")
for e in list(F.surface.entities.values()):
    if e.position.y == 40.5 or e.position.y == 41.5 or e.position.y == 39.5:
        e.destroy()
take()
send({"t": "undo", "h": 99999})
tick(2)
check(any(m["text"] == "That can no longer be undone" for m in of_type(take(), "msg")), "an unknown undo entry is refused")
# Deconstruction marks: undo removes exactly the marks that action added.
chest_a = spawn("wooden-chest", 40.5, 40.5, force="player")
chest_b = spawn("wooden-chest", 41.5, 40.5, force="player")
chest_b.order_deconstruction("player")
send({"t": "decon", "i": 0, "x1": fixed(40), "y1": fixed(40), "x2": fixed(42), "y2": fixed(41)})
tick(2)
hist = of_type(take(), "hist")
check(hist and hist[-1]["what"] == "deconstruction" and F.decon_marks[chest_a] is True, f"decon is remembered: {hist}")
send({"t": "undo", "h": hist[-1]["h"] if hist else 0})
tick(2)
check(F.decon_marks[chest_a] is None and F.decon_marks[chest_b] is True, "undo removes its own marks and keeps the older one")
send({"t": "redo", "h": hist[-1]["h"] if hist else 0})
tick(2)
check(F.decon_marks[chest_a] is True, "redo marks it again")
send({"t": "decon", "i": 0, "cancel": 1, "x1": fixed(40), "y1": fixed(40), "x2": fixed(42), "y2": fixed(41)})
tick(2)
hist = of_type(take(), "hist")
check(hist and hist[-1]["what"] == "cancel deconstruction" and F.decon_marks[chest_b] is None, "cancelling is remembered too")
send({"t": "undo", "h": hist[-1]["h"] if hist else 0})
tick(2)
check(F.decon_marks[chest_a] is True and F.decon_marks[chest_b] is True, "undoing a cancel puts the marks back")
# Upgrade marks
belt_u = spawn("transport-belt", 44.5, 40.5, force="player")
send({"t": "upgrade", "i": slot["upgrade-planner"], "x1": fixed(44), "y1": fixed(40), "x2": fixed(45), "y2": fixed(41)})
tick(2)
hist = of_type(take(), "hist")
check(hist and hist[-1]["what"] == "upgrade" and F.upgrade_marks[belt_u] is not None, "upgrade is remembered")
send({"t": "undo", "h": hist[-1]["h"] if hist else 0})
tick(2)
check(F.upgrade_marks[belt_u] is None, "undo cancels the upgrade")
send({"t": "redo", "h": hist[-1]["h"] if hist else 0})
tick(2)
check(F.upgrade_marks[belt_u] is not None and F.upgrade_marks[belt_u].name == "fast-transport-belt", "redo marks the upgrade again, to the same target")
# Rotation
d0 = belt_u.direction
send({"t": "rotate", "u": belt_u.unit_number, "p": eid["transport-belt"], "x": fixed(44.5), "y": fixed(40.5), "rev": 0})
tick(2)
hist = of_type(take(), "hist")
check(hist and hist[-1]["what"] == "rotation" and belt_u.direction == (d0 + 4) % 16, "a rotation is remembered")
send({"t": "undo", "h": hist[-1]["h"] if hist else 0})
tick(2)
check(belt_u.direction == d0, "undo turns it back")
# Super-forced build (Ctrl+Shift+click): a ghost through a one-entity blueprint
puppet.insert(lua.table_from({"name": "wooden-chest", "count": 1}))
send({"t": "build", "item": "wooden-chest", "x": fixed(10.5), "y": fixed(26.5), "d": 0, "ghost": 1, "sf": 1})
tick(2)
msgs = take()
sf = [m["e"] for m in of_type(msgs, "add") if m["e"][1] == eid["entity-ghost"] and m["e"][5].get("gh") == eid["wooden-chest"]]
check(sf and sf[0][2:4] == [fixed(10.5), fixed(26.5)] and of_type(msgs, "hist"), f"super-forced build places a ghost there, undoably: {sf}")
# UR1: a build or a mining with its number `a` (the client's key press) is undone as the game undoes it: what it
# built is marked for deconstruction (a ghost of it is taken away), what it removed comes back as a ghost with its
# settings, and redo does the reverse. Without `a` nothing is remembered; a restarted client's numbers start an entry.
lua.execute("""
function F_at(surface, x, y, name, ghost, quality)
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
function F_clear_area(surface, x1, y1, x2, y2)
  for _, e in pairs(surface.find_entities_filtered({ area = { { x1, y1 }, { x2, y2 } } })) do
    if e.type ~= "character" then
      e.destroy()
    end
  end
end
""")
ur_home = (puppet.position.x, puppet.position.y)
puppet.teleport(lua.table_from({"x": 80.5, "y": 80.5}))
ur_inv = puppet.get_main_inventory()
UR_ITEMS = ("wooden-chest", "transport-belt", "fast-transport-belt", "underground-belt", "assembling-machine-1", "car",
            "wood", "iron-ore")
ur_start = {n: ur_inv.get_item_count(n) for n in UR_ITEMS}
puppet.insert(lua.table_from({"name": "wooden-chest", "count": 12}))
puppet.insert(lua.table_from({"name": "transport-belt", "count": 4}))
puppet.insert(lua.table_from({"name": "fast-transport-belt", "count": 1}))
puppet.insert(lua.table_from({"name": "underground-belt", "count": 2}))
take()


def ur_at(x, y, name, ghost=False, quality=None):
    return g.F_at(F.surface, x, y, name, ghost, quality)


def ur_build(item, x, y, a, **extra):
    msg = {"t": "build", "item": item, "x": fixed(x), "y": fixed(y), "d": extra.pop("d", 0), **extra}
    if a is not None:
        msg["a"] = a
    send(msg)


def ur_press(t, h):
    send({"t": t, "h": h})
    tick(2)
    return take()


def ur_marked(e):
    return e is not None and F.decon_marks[e] is True


# One build with a number: one entry; undo marks the chest, redo takes the mark off.
ur_build("wooden-chest", 80.5, 80.5, 1)
tick(2)
h = of_type(take(), "hist")
c_a = ur_at(80.5, 80.5, "wooden-chest")
check(len(h) == 1 and h[0]["what"] == "build" and c_a is not None, f"UR1: a build with a number is remembered in one hist: {h}")
hid_a = h[0]["h"] if h else 0
ur_press("undo", hid_a)
check(ur_marked(c_a), "UR1: undo marks the chest the build made for deconstruction")
ur_press("redo", hid_a)
check(c_a is not None and c_a.valid and F.decon_marks[c_a] is None, "UR1: redo takes the mark off again")
# Three builds with one number: one entry; undo marks all three.
row_b = [(80.5, 81.5), (81.5, 81.5), (82.5, 81.5)]
for x, y in row_b:
    ur_build("wooden-chest", x, y, 2)
tick(2)
h = of_type(take(), "hist")
chests_b = [ur_at(x, y, "wooden-chest") for x, y in row_b]
check(len(h) == 1 and all(c is not None for c in chests_b), f"UR1: three builds with one number are one hist: {h}")
hid_b = h[0]["h"] if h else 0
ur_press("undo", hid_b)
check(all(ur_marked(c) for c in chests_b), "UR1: undo marks all three")
ur_press("redo", hid_b)
check(all(c is not None and c.valid and F.decon_marks[c] is None for c in chests_b), "UR1: redo takes all three marks off")
# Another number is another entry, and no number is none.
ur_build("wooden-chest", 80.5, 82.5, 3)
tick(2)
h = of_type(take(), "hist")
check(len(h) == 1 and h[0]["h"] != hid_b, f"UR1: a build with another number is a second entry: {h}")
ur_build("wooden-chest", 80.5, 83.5, None)
tick(2)
check(not of_type(take(), "hist") and ur_at(80.5, 83.5, "wooden-chest") is not None,
      "UR1: a build without a number is not remembered")
# Refused: out of reach, and blocked by a chest the belt can't replace.
ur_build("wooden-chest", 95.5, 80.5, 4)
tick(2)
msgs = take()
check(not of_type(msgs, "hist") and any(m.get("text") == "Out of reach" for m in of_type(msgs, "msg")),
      "UR1: a build out of reach is refused and remembered as nothing")
spawn("wooden-chest", 80.5, 85.5, force="player")
ur_build("transport-belt", 80.5, 85.5, 5)
tick(2)
msgs = take()
check(not of_type(msgs, "hist") and any(m.get("text") == "Can't place that there" for m in of_type(msgs, "msg")),
      "UR1: a build on something in the way is refused and remembered as nothing")
# Turning a belt: no entry.
turn_belt = spawn("transport-belt", 81.5, 85.5, force="player", direction=0)
ur_build("transport-belt", 81.5, 85.5, 6, d=4)
tick(2)
msgs = take()
check(turn_belt.valid and turn_belt.direction == 4 and not of_type(msgs, "hist"),
      f"UR1: turning a belt makes no entry: direction {turn_belt.direction}")
# A fast replace: one entry of two actions; undo marks the fast belt and leaves a ghost of the old one.
belt_f = spawn("transport-belt", 82.5, 85.5, force="player", direction=0)
ur_build("fast-transport-belt", 82.5, 85.5, 7)
tick(2)
h = of_type(take(), "hist")
fast = ur_at(82.5, 85.5, "fast-transport-belt")
check(len(h) == 1 and fast is not None and not belt_f.valid, f"UR1: a fast replace is one entry: {h}")
hid_f = h[0]["h"] if h else 0
ur_press("undo", hid_f)
check(ur_marked(fast) and ur_at(82.5, 85.5, "transport-belt", True) is not None,
      "UR1: undo marks the fast belt and leaves a ghost of the belt it replaced")
ur_press("redo", hid_f)
check(not ur_marked(fast) and ur_at(82.5, 85.5, "transport-belt", True) is None,
      "UR1: redo takes the mark off and the ghost goes")
# A placed ghost: undo takes it away, redo puts it back.
ur_build("wooden-chest", 80.5, 87.5, 8, ghost=1)
tick(2)
h = of_type(take(), "hist")
hid_g = h[0]["h"] if h else 0
check(len(h) == 1 and ur_at(80.5, 87.5, "wooden-chest", True) is not None, f"UR1: a placed ghost is one entry: {h}")
ur_press("undo", hid_g)
check(ur_at(80.5, 87.5, "wooden-chest", True) is None, "UR1: undo takes the placed ghost away")
ur_press("redo", hid_g)
check(ur_at(80.5, 87.5, "wooden-chest", True) is not None, "UR1: redo puts the ghost back")
# A belt, then a fast belt over it, under one number: one entry of three actions. Undo runs them last to first, so
# both go: the fast belt is marked and no ghost of the first belt is left; redo takes the mark off and leaves none.
puppet.insert(lua.table_from({"name": "fast-transport-belt", "count": 1}))
ur_build("transport-belt", 78.5, 86.5, 21, d=0)
ur_build("fast-transport-belt", 78.5, 86.5, 21, d=0)
tick(2)
h = of_type(take(), "hist")
fast_r = ur_at(78.5, 86.5, "fast-transport-belt")
check(len(h) == 1 and fast_r is not None, f"UR1: a belt and the fast belt over it, under one number, are one entry: {h}")
hid_r = h[0]["h"] if h else 0
ur_press("undo", hid_r)
check(ur_marked(fast_r) and ur_at(78.5, 86.5, "transport-belt", True) is None,
      "UR1: undo takes the first belt away too: the fast belt is marked and no ghost of the first belt is left")
ur_press("redo", hid_r)
check(not ur_marked(fast_r) and ur_at(78.5, 86.5, "transport-belt", True) is None,
      "UR1: redo takes the mark off the fast belt, and leaves no ghost")
# An underground pair over two belts: the belts between are mined in the same build, and come back as ghosts in its undo.
belt_i1 = spawn("transport-belt", 81.5, 91.5, force="player", direction=4)
belt_i2 = spawn("transport-belt", 82.5, 91.5, force="player", direction=4)
ur_build("underground-belt", 80.5, 91.5, 10, d=4, ex=0)
ur_build("underground-belt", 83.5, 91.5, 10, d=4, ex=1)
tick(2)
h = of_type(take(), "hist")
ug_in = ur_at(80.5, 91.5, "underground-belt")
ug_out = ur_at(83.5, 91.5, "underground-belt")
check(len(h) == 1 and ug_in is not None and ug_out is not None and not belt_i1.valid and not belt_i2.valid,
      f"UR1: an underground pair over belts is one entry, the belts between are mined: {h}")
hid_i = h[0]["h"] if h else 0
ur_press("undo", hid_i)
check(ur_marked(ug_in) and ur_marked(ug_out) and ur_at(81.5, 91.5, "transport-belt", True) is not None
      and ur_at(82.5, 91.5, "transport-belt", True) is not None,
      "UR1: undo marks the pair and puts the belts between back as ghosts")
ur_press("redo", hid_i)
check(not ur_marked(ug_in) and not ur_marked(ug_out) and ur_at(81.5, 91.5, "transport-belt", True) is None
      and ur_at(82.5, 91.5, "transport-belt", True) is None, "UR1: redo unmarks the pair and takes the belt ghosts away")
# Hand mining a machine with a number: one mining entry; undo puts a ghost with its recipe, redo removes it.
asm = spawn("assembling-machine-1", 85.5, 81.5, force="player")
asm.set_recipe("iron-gear-wheel")
asm_u = asm.unit_number
take()
for _ in range(80):
    if not asm.valid:
        break
    send({"t": "mine", "u": asm_u, "p": eid["assembling-machine-1"], "x": fixed(85.5), "y": fixed(81.5), "a": 12})
    tick(5)
h = of_type(take(), "hist")
check(not asm.valid and len(h) == 1 and h[0]["what"] == "mining", f"UR1: a machine mined with a number is one mining entry: {h}")
hid_m = h[0]["h"] if h else 0
ur_press("undo", hid_m)
check(ur_at(85.5, 81.5, "assembling-machine-1", True) is not None, "UR1: undo puts a ghost where the machine stood")
ur_press("redo", hid_m)
check(ur_at(85.5, 81.5, "assembling-machine-1", True) is None, "UR1: redo removes the ghost")
ur_press("undo", hid_m)
ghost_m = ur_at(85.5, 81.5, "assembling-machine-1", True)
revived = ghost_m.revive()
recipe_m = revived[1].get_recipe()
check(recipe_m[0] is not None and recipe_m[0].name == "iron-gear-wheel",
      "UR1: the ghost keeps the machine's recipe (read by reviving it)")
# Trees and ore: mined with a number, nothing is remembered.
tree_u = spawn("tree-01", 78.5, 80.5)
take()
for _ in range(20):
    if not tree_u.valid:
        break
    send({"t": "mine", "u": 0, "p": eid["tree-01"], "x": fixed(78.5), "y": fixed(80.5), "a": 11})
    tick(15)
msgs = take()
check(not tree_u.valid and not of_type(msgs, "hist"), "UR1: a tree mined with a number is not remembered")
ore_u = spawn("iron-ore", 78.5, 81.5, amount=50)
take()
for _ in range(40):
    if ore_u.amount < 50:
        break
    send({"t": "mine", "u": 0, "p": eid["iron-ore"], "x": fixed(78.5), "y": fixed(81.5), "a": 13})
    tick(15)
msgs = take()
check(not of_type(msgs, "hist") and ore_u.valid and ore_u.amount < 50 and ur_inv.get_item_count("iron-ore") > 0,
      f"UR1: ore mined with a number is not remembered: {ore_u.amount}")
car_u = spawn("car", 78.5, 84.5, force="player")
take()
for _ in range(20):
    if not car_u.valid:
        break
    send({"t": "mine", "u": car_u.unit_number, "p": eid["car"], "x": fixed(78.5), "y": fixed(84.5), "a": 14})
    tick(15)
msgs = take()
check(not car_u.valid and not of_type(msgs, "hist"), "UR1: a car mined with a number is not remembered")
# Back to where the character was, the slice's own entities and items taken away.
g.F_clear_area(F.surface, 77.0, 78.0, 98.0, 97.0)
for n in UR_ITEMS:
    cur = ur_inv.get_item_count(n)
    if cur > ur_start[n]:
        ur_inv.remove(lua.table_from({"name": n, "count": cur - ur_start[n]}))
    elif cur < ur_start[n]:
        ur_inv.insert(lua.table_from({"name": n, "count": ur_start[n] - cur}))
puppet.teleport(lua.table_from({"x": ur_home[0], "y": ur_home[1]}))
tick(2)
take()

# The game's and an offline player's libraries
F.game_blueprints[1] = F.make_record("blueprint", "Smelting", "0FAKE|blueprint|Smelting|stone-furnace")
F.game_blueprints[2] = F.make_record("blueprint-book", "Trains", "0FAKE|blueprint-book|Trains|")
send({"t": "bp_lib"})
tick(2)
bpl = of_type(take(), "bpl")
check(bpl and bpl[0]["src"] == "game" and bpl[0]["l"][0][:3] == [1, "blueprint", "Smelting"] and bpl[0]["l"][1][1] == "blueprint-book"
      and bpl[0]["l"][0][3] == [["item", "transport-belt"]], f"bp_lib lists the game's library: {bpl}")
send({"t": "bp_rec", "q": 11, "src": "game", "ix": 1})
tick(2)
bp = of_type(take(), "bp")
check(bp and bp[0]["s"] == "0FAKE|blueprint|Smelting|stone-furnace" and bp[0]["src"] == "game" and bp[0]["ix"] == 1,
      f"bp_rec sends a record's string: {bp}")
send({"t": "bp_rec", "q": 12, "src": "game", "ix": 2, "to": -1})
tick(2)
ok = of_type(take(), "bp_ok")
check(ok and ok[-1]["i"] == -1 and ok[-1]["item"] == "blueprint-book", f"bp_rec with to = -1 takes it into the cursor: {ok}")
send({"t": "bp_page", "i": -1, "a": 2})
tick(2)
check(g.storage.f3d.lib_cursor[1].active_index == 2, "bp_page picks the book's page")
send({"t": "bp_rec", "q": 13, "src": "player", "ix": 1})
tick(2)
bp = of_type(take(), "bp")
check(bp and bp[0]["s"] == "" and bp[0].get("err"), "without a player taken over there is no player library")
for e in (chest_a, chest_b, belt_u):
    e.destroy()
for e in list(F.surface.entities.values()):
    if e.type == "entity-ghost" and e.position.y == 26.5:
        e.destroy()
take()

# --- circuit network ------------------------------------------------------------------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
ids = g.defines.wire_connector_id
arith = spawn("arithmetic-combinator", 4.5, 3.0, force="player")
const = spawn("constant-combinator", 6.5, 3.5, force="player")
F.signals[arith] = lua.table_from({ids.circuit_red: [{"signal": {"type": "item", "name": "iron-plate"}, "count": 40}]}, recursive=True)
send(open_cmd(arith))
tick(2)
gui = guis(take(), arith)
check(gui and gui[-1]["kind"] == "combinator" and gui[-1]["cb"].get("operation") == "*" and gui[-1]["cb"].get("second_constant") == 2,
      f"an arithmetic combinator opens with its parameters: {gui[-1:]}")
check(gui and gui[-1].get("sig") == {"r": [["item", "iron-plate", 40]], "g": []}, f"and the signals on its networks: {gui[-1:]}")
params = dict(gui[-1]["cb"]) if gui else {}
params["operation"] = "+"
send({"t": "set_cb", "u": arith.unit_number, "cb": params})
tick(2)
gui = guis(take(), arith)
check(gui and gui[-1]["cb"]["operation"] == "+" and arith.get_control_behavior().parameters.operation == "+",
      "set_cb writes the parameters back")
send(open_cmd(const))
send({"t": "set_cb", "u": const.unit_number, "cb": {"enabled": True, "signals": [["item", "iron-plate", 5], ["virtual", "signal-A", -3]]}})
tick(2)
gui = guis(take(), const)
check(gui and gui[-1]["cb"]["enabled"] is True and gui[-1]["cb"]["signals"] == [["item", "iron-plate", 5], ["virtual", "signal-A", -3]],
      f"a constant combinator's signals are set and read back: {gui[-1:]}")
# Sections: a second one, inactive with a multiplier; then back to one (the extra is removed).
two = [{"g": "", "on": 1, "m": 1, "s": [["item", "iron-plate", 5]]}, {"g": "", "on": 0, "m": 2, "s": [["virtual", "signal-B", 7, "rare"]]}]
send({"t": "set_cb", "u": const.unit_number, "cb": {"enabled": True, "sections": two}})
tick(2)
gui = guis(take(), const)
check(gui and gui[-1]["cb"]["sections"] == two and gui[-1]["cb"]["signals"] == [["item", "iron-plate", 5]],
      f"constant combinator sections (add_section, active, multiplier, quality) read back: {gui[-1:]}")
send({"t": "set_cb", "u": const.unit_number, "cb": {"enabled": False, "sections": two[:1]}})
tick(2)
gui = guis(take(), const)
check(gui and len(gui[-1]["cb"]["sections"]) == 1 and gui[-1]["cb"]["enabled"] is False, f"remove_section drops the extra one: {gui[-1:]}")
send({"t": "set_cb", "u": const.unit_number, "cb": "nonsense"})
tick(2)
check(any(m["text"] == "That isn't a combinator" for m in of_type(take(), "msg")), "bad settings are refused")
send({"t": "close"})

# Wire tools: red wire from the constant combinator to the arithmetic one's input, again to undo.
def wire_end(entity, dx=0.0, dy=0.0):
    p = entity.position
    return {"u": entity.unit_number, "p": eid[entity.name], "x": fixed(p.x), "y": fixed(p.y),
            "mx": fixed(p.x + dx), "my": fixed(p.y + dy)}


send({"t": "wire", "k": "r", "a": wire_end(const), "b": wire_end(arith, 0, 0.4)})
tick(2)
msgs = take()
red = arith.get_wire_connector(ids.combinator_input_red, False)
check(red.is_connected_to(const.get_wire_connector(ids.circuit_red, False)), "wire: a red wire connects two combinators (connect_to)")
check({m["e"][0] for m in of_type(msgs, "upd")} >= {arith.unit_number, const.unit_number}
      and arith.unit_number in of_type(msgs, "upd")[-1]["e"][5].get("r", []) + [m["e"][5].get("r", [0])[0] for m in of_type(msgs, "upd")],
      f"and both ends are sent again with their wires: {of_type(msgs, 'upd')}")
send({"t": "wire", "k": "r", "a": wire_end(const), "b": wire_end(arith, 0, 0.4)})
tick(2)
take()
check(not red.is_connected_to(const.get_wire_connector(ids.circuit_red, False)), "wire: the same pair again disconnects them")
send({"t": "wire", "k": "w", "a": wire_end(const), "b": wire_end(arith)})
tick(2)
check(any("Copper wire" in m["text"] for m in of_type(take(), "msg")), "copper wire on combinators is refused")
pole_a = spawn("small-electric-pole", -2.5, 4.5, force="player")
pole_b = spawn("small-electric-pole", 3.5, 4.5, force="player")
pole_far = spawn("small-electric-pole", 6.5, -4.5, force="player")
send({"t": "wire", "k": "w", "a": wire_end(pole_a), "b": wire_end(pole_b)})
tick(2)
take()
copper = pole_a.get_wire_connector(ids.pole_copper, False)
check(copper.is_connected_to(pole_b.get_wire_connector(ids.pole_copper, False)), "copper wire connects two poles")
F.wire_reach = 7.5
send({"t": "wire", "k": "w", "a": wire_end(pole_a), "b": wire_end(pole_far)})
tick(2)
check(any(m["text"] == "Wire can't reach that far" for m in of_type(take(), "msg")), "a wire that can't reach is refused (can_wire_reach)")
send({"t": "wire_clear", **{k: v for k, v in wire_end(pole_a).items() if k in ("u", "p", "x", "y")}})
tick(2)
msgs = take()
check(len(copper.connections) == 0 and len(pole_b.get_wire_connector(ids.pole_copper, False).connections) == 0,
      "wire_clear removes a pole's copper cables (disconnect_all)")
check(any(m["e"][0] == pole_b.unit_number for m in of_type(msgs, "upd")), "and the pole at the other end is sent again")

# Circuit settings (gui.cc / set_cc): an inserter's enable condition and read modes.
ins_c = spawn("inserter", 2.5, 6.5, force="player")
F.networks[ins_c] = lua.table_from({ids.circuit_red: lua.table_from({"network_id": 12})})
send(open_cmd(ins_c))
tick(2)
gui = guis(take(), ins_c)
cc = gui[-1].get("cc") if gui else None
check(cc and cc["o"] == "inserter" and cc["w"] == 1 and cc["nets"] == {"r": 12, "g": 0}
      and cc["f"].get("circuit_hand_read_mode") == "hold" and cc["f"].get("circuit_enable_disable") == 0,
      f"gui.cc: an inserter's circuit settings, wired to network 12: {cc}")
send({"t": "set_cc", "u": ins_c.unit_number, "f": {
    "circuit_enable_disable": 1, "circuit_condition": {"first_signal": {"type": "item", "name": "iron-plate"}, "comparator": ">", "constant": 50},
    "circuit_hand_read_mode": "pulse", "circuit_read_hand_contents": 1, "circuit_set_stack_size": 1,
    "circuit_stack_control_signal": {"type": "virtual", "name": "signal-S"}, "not_a_field": 1}})
tick(2)
gui = guis(take(), ins_c)
f = gui[-1]["cc"]["f"] if gui else {}
check(f.get("circuit_enable_disable") == 1 and f.get("circuit_condition", {}).get("first_signal") == {"type": "item", "name": "iron-plate"}
      and f["circuit_condition"].get("constant") == 50 and f.get("circuit_hand_read_mode") == "pulse"
      and f.get("circuit_stack_control_signal") == {"type": "virtual", "name": "signal-S"}, f"set_cc writes the behaviour's fields: {f}")
send({"t": "set_cc", "u": ins_c.unit_number, "f": {"circuit_stack_control_signal": {}}})
tick(2)
gui = guis(take(), ins_c)
check(gui and gui[-1]["cc"]["f"].get("circuit_stack_control_signal") in ({}, []), "an empty signal clears it")

# A lamp's colour and its circuit colour settings.
lamp_c = spawn("small-lamp", 4.5, 6.5, force="player")
send(open_cmd(lamp_c))
tick(2)
gui = guis(take(), lamp_c)
check(gui and gui[-1].get("col") == [255, 255, 255] and gui[-1]["cc"]["o"] == "lamp" and gui[-1]["cc"]["w"] == 0,
      f"a lamp opens with its colour and circuit settings: {gui[-1:]}")
send({"t": "set_color", "u": lamp_c.unit_number, "c": [255, 64, 0]})
send({"t": "set_cc", "u": lamp_c.unit_number, "f": {"use_colors": 1, "color_mode": "components", "red_signal": {"type": "virtual", "name": "signal-R"}}})
tick(2)
gui = guis(take(), lamp_c)
check(gui and gui[-1]["col"] == [255, 64, 0] and gui[-1]["cc"]["f"].get("use_colors") == 1 and gui[-1]["cc"]["f"].get("color_mode") == "components",
      f"set_color and the lamp's colour mode: {gui[-1:]}")
check(gui and gui[-1].get("ao") == 0, f"a lamp sends Always on: {gui[-1:]}")
send({"t": "set_lamp", "u": lamp_c.unit_number, "ao": 1})
tick(2)
gui = guis(take(), lamp_c)
check(gui and gui[-1].get("ao") == 1 and lamp_c.always_on, f"set_lamp turns Always on on: {gui[-1:]}")

# A rail signal opens (status only); a combinator sends and takes its description.
rsig = spawn("rail-signal", 6.5, 6.5, force="player")
send(open_cmd(rsig))
tick(2)
check(bool(guis(take(), rsig)), "a rail signal opens a window")
rod = spawn("lightning-rod", 5.5, 8.5, force="player")
send(open_cmd(rod))
tick(2)
msgs = take()
check(not guis(msgs, rod) and not [m for m in of_type(msgs, "msg") if "open" in m["text"]],
      "a lightning rod opens no window and says nothing, as in 2.1.23")
rod.destroy()
desc_c = spawn("constant-combinator", 3.5, 7.5, force="player")
send(open_cmd(desc_c))
tick(2)
gui = guis(take(), desc_c)
check(gui and gui[-1].get("desc") == "", f"a combinator sends its description: {gui[-1:]}")
send({"t": "set_desc", "u": desc_c.unit_number, "text": "Outpost"})
tick(2)
gui = guis(take(), desc_c)
check(gui and gui[-1].get("desc") == "Outpost" and desc_c.combinator_description == "Outpost", f"set_desc: {gui[-1:]}")
send({"t": "close"})
tick(1)
take()
for e in (rsig, desc_c):
    e.destroy()

# Turret priority targets.
tur_c = spawn("gun-turret", -4.0, 7.0, force="player")
send(open_cmd(tur_c))
send({"t": "set_targets", "u": tur_c.unit_number, "l": ["small-biter", "nonsense"], "ign": 1})
tick(2)
gui = guis(take(), tur_c)
check(gui and gui[-1].get("tgt") == {"l": ["small-biter"], "ign": 1}, f"set_targets: priority targets and ignore the rest: {gui[-1:]}")
send({"t": "set_targets", "u": tur_c.unit_number, "l": []})
tick(2)
gui = guis(take(), tur_c)
check(gui and gui[-1]["tgt"]["l"] in ([], {}), f"and clears them (set_priority_target without an entity): {gui[-1:]}")
send({"t": "close"})
for e in (arith, const, pole_a, pole_b, pole_far, ins_c, lamp_c, tur_c):
    e.destroy()
tick(2)
take()

# Spidertrons (entity_ui.lua veh, set_vehicle; spiders.lua spider_go / spider_q), artillery's auto
# targeting (art, set_artillery), a storage tank's pipeline and flush (pl, flush), a train's group.
spider = spawn("spidertron", -3.0, 4.0, force="player")
send(open_cmd(spider))
tick(2)
gui = guis(take(), spider)
check(gui and gui[-1].get("kind") == "vehicle" and gui[-1].get("veh") == {"grid": 0, "lbl": "", "at": [1, 0]} and gui[-1].get("col") == [255, 128, 0],
      f"a spidertron opens with its name, auto targeting and colour: {gui[-1:]}")
send({"t": "set_vehicle", "u": spider.unit_number, "lbl": "Spidey", "wi": 1})
send({"t": "set_color", "u": spider.unit_number, "c": [0, 0, 255]})
tick(2)
gui = guis(take(), spider)
check(gui and gui[-1]["veh"] == {"grid": 0, "lbl": "Spidey", "at": [1, 1]} and gui[-1]["col"] == [0, 0, 255] and spider.entity_label == "Spidey",
      f"set_vehicle names it and turns targeting with a gunner on; set_color colours it: {gui[-1:]}")
send({"t": "close"})
send({"t": "spider_go", "l": [spider.unit_number, 999999], "x": fixed(20), "y": fixed(-5)})
tick(1)
spd = of_type(take(), "spd")
check(spd and spd[-1]["l"] == [[spider.unit_number, [[fixed(20), fixed(-5)]]]], f"spider_go sends it there (autopilot_destination): {spd[-1:]}")
send({"t": "spider_go", "l": [spider.unit_number], "x": fixed(25), "y": fixed(-5), "q": 1})
send({"t": "spider_q", "l": [spider.unit_number]})
tick(1)
spd = of_type(take(), "spd")
check(spd and spd[-1]["l"][0][1] == [[fixed(20), fixed(-5)], [fixed(25), fixed(-5)]], f"Shift queues a waypoint (add_autopilot_destination): {spd[-1:]}")
send({"t": "spider_go", "l": [spider.unit_number], "x": fixed(1), "y": fixed(1)})
tick(1)
spd = of_type(take(), "spd")
check(spd and spd[-1]["l"][0][1] == [[fixed(1), fixed(1)]], f"a plain click replaces the queue: {spd[-1:]}")
spider.destroy()
art = spawn("artillery-turret", -8.5, 4.5, force="player")
send(open_cmd(art))
tick(2)
gui = guis(take(), art)
check(gui and gui[-1].get("art") == 1, f"artillery sends its auto targeting: {gui[-1:]}")
send({"t": "set_artillery", "u": art.unit_number, "on": 0})
tick(2)
gui = guis(take(), art)
check(gui and gui[-1].get("art") == 0 and art.artillery_auto_targeting is False, f"set_artillery turns it off: {gui[-1:]}")
send({"t": "close"})
art.destroy()
tank = spawn("storage-tank", -3.5, 8.5, force="player")
F.set_fluid(tank, 1, lua.table_from({"name": "crude-oil", "amount": 2000}), 25000)
F.segments[tank] = lua.table_from({"fluid": lua.table_from({"name": "crude-oil", "amount": 6000}), "capacity": 40000})
send(open_cmd(tank))
tick(2)
gui = guis(take(), tank)
check(gui and gui[-1].get("pl") == ["crude-oil", 6000, 40000], f"a storage tank sends its pipeline's contents (get_fluid_segment_fluid): {gui[-1:]}")
send({"t": "flush", "u": tank.unit_number, "pipe": 0})
tick(2)
gui = guis(take(), tank)
check(tank.get_fluid(1) is None, f"flush empties the tank (remove_fluid): {gui[-1:]}")
send({"t": "flush", "u": tank.unit_number, "pipe": 1})
tick(2)
gui = guis(take(), tank)
check(gui and gui[-1].get("pl") == ["", 0, 25000], f"flush with pipe 1 empties the pipeline (clear_fluid_segment_fluid): {gui[-1:]}")
send({"t": "close"})
tank.destroy()
tick(2)
take()

# A storage tank's fluid system (fluid_system.lua, tk): its own amount and its pipeline's, the filter of an empty
# one, the contents of the system (the pumps and pipelines joined to it, the most first), flush with pipe 2 and its
# fluid, the 300-entity limit, and a boiler's other box, which is not in the system.
def tk_of(e):
    gui = guis(take(), e)
    return gui[-1].get("tk") if gui else None


def tk_near(x, y):
    # The character stands by the test's entities, so each opens in reach.
    puppet.teleport(lua.table_from({"x": x, "y": y}))


tk_home = puppet.position
tk_home = (tk_home.x, tk_home.y)
tk_near(-60.5, -55.5)
tk_tank = spawn("storage-tank", -60.5, -60.5, force="player")
F.set_fluid(tk_tank, 1, lua.table_from({"name": "water", "amount": 12345.678, "temperature": 15}), 25000)
send(open_cmd(tk_tank))
tick(2)
tk = tk_of(tk_tank)
check(tk and tk["a"] == 12345678 and tk["f"] == "water" and tk["t"] == 150 and tk["c"] == 25000
      and tk["s"] == [["water", 12345678]],
      f"tk: a tank's amount in thousandths, its temperature in tenths and the system's contents: {tk}")
send({"t": "close"})
tk_tank.destroy()
tick(2)
take()

empty_tk = spawn("storage-tank", -60.5, -54.5, force="player")
F.segment_filters[empty_tk] = lua.table_from({"name": "crude-oil"})
send(open_cmd(empty_tk))
tick(2)
tk = tk_of(empty_tk)
check(tk and tk["f"] == "crude-oil" and "t" not in tk and tk["a"] == 0 and tk["pa"] == 0,
      f"tk: an empty tank with a filter shows the filter's fluid and no temperature: {tk}")
send({"t": "close"})
empty_tk.destroy()
tick(2)
take()

tk_near(-60.5, -45.5)
sys_tank = spawn("storage-tank", -60.5, -50.5, force="player")
F.set_fluid(sys_tank, 1, lua.table_from({"name": "water", "amount": 12.5, "temperature": 15}), 25000)
sys_pump = spawn("pump", -58.5, -50.5, force="player")
F.set_fluid(sys_pump, 1, lua.table_from({"name": "crude-oil", "amount": 3, "temperature": 15}), 50)
sys_pipe = spawn("pipe", -56.5, -50.5, force="player")
F.segments[sys_pipe] = lua.table_from({"fluid": lua.table_from({"name": "crude-oil", "amount": 40}), "capacity": 100})
F.box_neighbours[sys_pump] = lua.table_from({1: lua.table_from({
    1: lua.table_from({"entity": sys_tank, "index": 1}), 2: lua.table_from({"entity": sys_pipe, "index": 1})})})
send(open_cmd(sys_tank))
tick(2)
tk = tk_of(sys_tank)
check(tk and tk["s"] == [["crude-oil", 43000], ["water", 12500]],
      f"tk: the system holds a pump's and a second pipeline's fluid, added up, the most first: {tk}")
send({"t": "flush", "u": sys_tank.unit_number, "pipe": 2, "f": "crude-oil"})
tick(2)
tk = tk_of(sys_tank)
check(sys_pump.get_fluid(1) is None and sys_pipe.get_fluid_segment_fluid(1) is None
      and sys_tank.get_fluid(1).name == "water" and tk and tk["s"] == [["water", 12500]],
      f"flush with pipe 2 and a fluid empties only that fluid in the system: {tk}")
send({"t": "flush", "u": sys_tank.unit_number, "pipe": 2})
tick(2)
tk = tk_of(sys_tank)
check(sys_tank.get_fluid(1) is None and tk and tk["s"] in ([], {}),
      f"flush with pipe 2 and no fluid empties the whole system: {tk}")
send({"t": "close"})
for e in (sys_tank, sys_pump, sys_pipe):
    e.destroy()
tick(2)
take()

tk_near(-60.5, -35.5)
limit_tank = spawn("storage-tank", -60.5, -40.5, force="player")
F.set_fluid(limit_tank, 1, lua.table_from({"name": "water", "amount": 5, "temperature": 15}), 25000)
F.segments[limit_tank] = lua.table_from({"box": lua.table_from({
    "left_top": lua.table_from({"x": -90, "y": -45}), "right_bottom": lua.table_from({"x": -30, "y": -35})})})
crowd = [spawn("pump", -85.5 + k % 50, -44.5 + k // 50, force="player") for k in range(301)]
send(open_cmd(limit_tank))
tick(2)
tk = tk_of(limit_tank)
check(tk and tk["a"] == 5000 and "s" not in tk, f"tk: past 300 entities in the system there is no contents: {tk}")
send({"t": "close"})
for e in crowd:
    e.destroy()
limit_tank.destroy()
tick(2)
take()

tk_near(-60.5, -25.5)
boiler_pipe = spawn("pipe", -60.5, -30.5, force="player")
F.segments[boiler_pipe] = lua.table_from({"fluid": lua.table_from({"name": "water", "amount": 7}), "capacity": 100})
boiler = spawn("boiler", -58.5, -30.5, force="player")
F.set_fluid(boiler, 1, lua.table_from({"name": "water", "amount": 4, "temperature": 15}), 100)
F.set_fluid(boiler, 2, lua.table_from({"name": "steam", "amount": 50, "temperature": 165}), 100)
steam_pipe = spawn("pipe", -58.5, -28.5, force="player")
F.segments[steam_pipe] = lua.table_from({"fluid": lua.table_from({"name": "steam", "amount": 20}), "capacity": 100})
F.box_neighbours[boiler] = lua.table_from({
    1: lua.table_from({1: lua.table_from({"entity": boiler_pipe, "index": 1})}),
    2: lua.table_from({1: lua.table_from({"entity": steam_pipe, "index": 1})})})
send(open_cmd(boiler_pipe))
tick(2)
tk = tk_of(boiler_pipe)
check(tk and tk["s"] == [["water", 11000]],
      f"tk: a boiler's water box is in its pipe's system and its steam box is not: {tk}")
send({"t": "close"})
for e in (boiler_pipe, boiler, steam_pipe):
    e.destroy()
tick(2)
take()
tk_near(*tk_home)

# --- map: charts and tags -------------------------------------------------------------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
F.charted["0,0"] = True
g.storage.f3d.explored = None  # what the character charted itself, tested below
wall = spawn("stone-wall", 28.5, 28.5, force="player")
ore = spawn("iron-ore", 29.5, 28.5, amount=100)
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 1, "cy2": 0, "res": 2})
tick(2)
msgs = take()
charts = {(m["cx"], m["cy"]): m for m in of_type(msgs, "chart")}
c00 = charts.get((0, 0))
check(c00 and c00["n"] == 16 and len(c00["px"]) == 256, f"a charted chunk comes as 16 x 16 pixels at 2 tiles each: {c00}")
check(charts.get((1, 0), {}).get("n") == 0, "a chunk not charted yet says so (n = 0)")
check(c00 and c00["pal"][c00["px"][14 * 16 + 14]] == [204, 217, 204],
      "a wall without a map colour gets Factorio's wall colour, over the ore under it")
check(c00 and [51, 128, 26] in c00["pal"], "tiles are drawn in their map colour")
check(of_type(msgs, "tags") and of_type(msgs, "tags")[-1]["l"] in ([], {}), "a map request sends the tags (none yet)")
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 3})
tick(1)
c00 = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)]
check(c00 and c00[0]["n"] == 8, "an unknown resolution falls back to 4 tiles per pixel")
send({"t": "map", "cx1": -100, "cy1": -100, "cx2": 100, "cy2": 100, "res": 32})
tick(1)
check(len(g.storage.f3d.map.queue) <= 1024, "a huge request is cut to the 1024 chunks nearest its centre")
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 32})
tick(2)
c00 = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)]
check(c00 and c00[0]["n"] == 1 and len(c00[0]["px"]) == 1, "32 tiles per pixel is one pixel per chunk")
wall.destroy()
ore.destroy()

# MB0: `map` at res 1 sends the game's own chart of the chunk (get_chunk_chart) as text, with v (seen now) and a
# stamp of that text; a held picture with the same stamp comes as `same`, and a changed one as a new `z`.
def chart_text(seed):
    return "".join(chr(32 + (i * seed) % 90) for i in range(2048))  # (2048 bytes, printable)

def chart_stamp(z):
    h = len(z)
    for b in z.encode():
        h = (h * 31 + b) % 2147483647
    return h

F.chunk_charts["0,0"] = chart_text(7)
F.chunk_charts["1,0"] = chart_text(3)
F.visible["0,0"] = True
take()
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 2, "cy2": 0, "res": 1})
tick(3)
got = take()
pics = {(m["cx"], m["cy"]): m for m in of_type(got, "chart")}
check(not of_type(got, "tags"), "no tags come with charts at res 1")
p00, p10, p20 = pics.get((0, 0), {}), pics.get((1, 0), {}), pics.get((2, 0), {})
hex00 = "".join("%02x" % ord(c) for c in chart_text(7))
check(p00.get("z") == hex00 and p00.get("n") == 32 and p00.get("v") == 1,
      f"a chart at res 1 is the game's picture as text, 32 pixels a side, seen now: {sorted(p00)}")
check(p00.get("st") == chart_stamp(hex00) and p00.get("si") == 1,
      f"its stamp is the hash of the text: {p00.get('st')}")
check(p10.get("z") and p10.get("v") == 0, f"a charted chunk not seen now has v 0: {sorted(p10)}")
check(p20.get("n") == 0 and "z" not in p20, f"an uncharted chunk at res 1 says n 0: {p20}")
check(not any(k in p00 for k in ("pal", "px", "pol", "ov")), f"no palette, pixels or layers at res 1: {sorted(p00)}")
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 2, "cy2": 0, "res": 1, "h": [[0, 0, p00.get("st")]]})
tick(3)
same00 = next((m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)), {})
check(same00.get("same") == p00.get("st") and same00.get("v") == 1 and "z" not in same00,
      f"the same stamp in h gives same and no z: {same00}")
F.visible["0,0"] = False
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 1, "h": [[0, 0, p00.get("st")]]})
tick(3)
same00 = next((m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)), {})
check(same00.get("same") == p00.get("st") and same00.get("v") == 0, f"same carries the chunk's seen-now flag: {same00}")
F.chunk_charts["0,0"] = chart_text(5)
F.visible["0,0"] = True
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 1, "h": [[0, 0, p00.get("st")]]})
tick(3)
new00 = next((m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)), {})
hex_new = "".join("%02x" % ord(c) for c in chart_text(5))
check(new00.get("z") == hex_new and new00.get("st") != p00.get("st") and "same" not in new00,
      f"a changed chart with the old stamp comes as a new z: {sorted(new00)}")
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 2})
tick(2)
r2 = next((m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)), {})
check("pal" in r2 and "px" in r2 and "z" not in r2, f"res 2 still gives a palette and pixels: {sorted(r2)}")

# The work budget (budget.lua): a busy chunk's chart and snapshot are read in slices over several
# ticks, and no tick spends more than the budget; `budget` sets it (clamped), `wb` reports it.
start_tick = g.game.tick
send({"t": "budget", "u": 400})
tick(1)
check(g.storage.f3d.bud.limit == 400, f"budget sets the work budget: {g.storage.f3d.bud.limit}")
F.charted["-3,3"] = True
dense = [spawn("stone-wall", -95.5 + i % 32, 96.5 + i // 32, force="player") for i in range(1000)]
take()
send({"t": "map", "cx1": -3, "cy1": 3, "cx2": -3, "cy2": 3, "res": 2})
used, got, ticks = [], None, 0
while got is None and ticks < 40:
    tick(1)
    ticks += 1
    used.append(g.storage.f3d.bud.used)
    got = next((m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (-3, 3)), None)
check(got and got["n"] == 16 and sum(1 for p in got["px"] if got["pal"][p] == [204, 217, 204]) == 256,
      f"a chart read in strips still has every wall: {got and got['pal']}")
check(ticks >= 4 and max(used) <= 400, f"a 1000-entity chart takes several ticks, none over the budget: {ticks} ticks, {used}")
old_subs = [[int(c[1]), int(c[2])] for c in g.storage.f3d.subs.values()]
send({"t": "sub", "c": old_subs + [[-3, 3]]})
used, ents, head, ticks = [], [], None, 0
while not (head and len(ents) == head.get("parts", -1)) and ticks < 200:
    tick(1)
    ticks += 1
    used.append(g.storage.f3d.bud.used)
    msgs = take()
    head = next((m for m in of_type(msgs, "chunk") if (m["cx"], m["cy"]) == (-3, 3)), head)
    ents += [m for m in of_type(msgs, "ents") if (m["cx"], m["cy"]) == (-3, 3)]
records = [rec for m in ents for rec in m["e"]]
check(head and len(records) == 1000, f"a snapshot read in strips has every entity once: {len(records)} {head}")
check(max(used) <= 400, f"no tick of the snapshot over the budget: {max(used)}")
send({"t": "sub", "c": old_subs})
for e in dense:
    e.destroy()
for u, want in ((5, 50), (10 ** 9, 20000), ("x", 20000), (500, 500)):
    send({"t": "budget", "u": u})
    tick(1)
    check(g.storage.f3d.bud.limit == want, f"budget {u!r} -> {want}: {g.storage.f3d.bud.limit}")
tick(60)
wb = of_type(take(), "wb")
check(wb and wb[-1]["b"] == 500 and wb[-1]["n"] == 60 and {"chunks", "map", "reqs", "radars", "techs"} <= set(wb[-1]["q"]),
      f"wb once a second: the budget, the units used and the queues: {wb[-1:]}")
# Periodic jobs share the tick (budget.admit): one waits while the tick already holds more than
# PERIODIC budgets' worth, runs once its slack runs out, and its expected cost follows what it read.
B = g.package.loaded["scripts.budget"]
B.set(lua.table_from({"u": 300}))
B.begin()
B.commit(560, "bi")
check(not B.admit("probe", 100), "a periodic job waits when the tick is full")
check(B.admit("probe", 100, True), "and runs when its slack is out")
B.learn("probe", 200)
check(B.estimate("probe") == 200, f"its first run sets what it is expected to cost: {B.estimate('probe')}")
B.learn("probe", 100)
check(B.estimate("probe") == 170, f"and later runs move it there: {B.estimate('probe')}")
B.begin()
B.commit(100, "bi")
check(B.admit("probe", 100) and B.left() == 300, "on a light tick it runs, and the queues keep their whole budget")
B.begin()
B.commit(50, "bi")
g.storage.f3d.bud.cost["huge"] = 5000
check(B.admit("huge", 0), "a job dearer than a whole tick runs on a tick that holds little")
B.set(lua.table_from({"u": 500}))
# The movers' search while the focus moves: again after SCAN_MOVE tiles, through the budget; at once
# after a jump.
fx0, fy0, fr0 = g.storage.f3d.focus.x, g.storage.f3d.focus.y, g.storage.f3d.focus.r
def focus_at(x):
    send({"t": "focus", "x": fixed(x), "y": fixed(fy0), "r": fr0})
focus_at(fx0)
tick(20)
# Line up just after a periodic search (every SCAN_TICKS, 8), so the two ticks below can't reach the
# next one whatever tick this part starts on (a test added earlier shifted it onto one).
last = g.storage.f3d.mv_scan.tick
for _ in range(20):
    tick(1)
    if g.storage.f3d.mv_scan.tick != last:
        break
first = g.storage.f3d.mv_scan.tick
focus_at(fx0 + 1)
tick(2)
check(g.storage.f3d.mv_scan.tick == first, "a step of the focus doesn't search the movers' area again")
focus_at(fx0 + 60)
tick(3)
check(g.storage.f3d.mv_scan.tick > first and g.storage.f3d.mv_scan.x == fx0 + 60,
      f"a jump searches it at once: {g.storage.f3d.mv_scan.x} for {fx0 + 60}")
# perfbridge2: while searches keep finding the same movers the ticks between them double, up to the
# f3d-mover-rescan setting (8: every 8 ticks, as before); a search that finds anything else goes back to 8.
g.settings["global"]["f3d-mover-rescan"] = lua.table_from({"value": 32})
movers_mod = g.package.loaded["scripts.movers"]
movers_mod.reset()
every, gaps, last = [], [], None
for _ in range(140):
    tick(1)
    t = int(g.storage.f3d.mv_scan.tick)
    if t != last:
        if last is not None:
            gaps.append(t - last)
        every.append(int(g.storage.f3d.mv_scan.every))
        last = t
check(every[:4] == [8, 16, 32, 32] and gaps[:3] == [8, 16, 32] and max(gaps) <= 32,
      f"movers: searches finding the same movers come 8, 16, then 32 ticks apart (f3d-mover-rescan 32): every {every[:5]}, gaps {gaps[:5]}")
newcomer = spawn("car", fx0 + 20, fy0 + 10, force="player")
for _ in range(40):
    tick(1)
    if int(g.storage.f3d.mv_scan.tick) != last:
        break
check(int(g.storage.f3d.mv_scan.every) == 8 and any(rec[0] == newcomer.unit_number for m in of_type(take(), "mv") for rec in m["l"]),
      f"movers: a search that finds a new mover sends it and puts the searches back to every 8 ticks: {g.storage.f3d.mv_scan.every}")
newcomer.destroy()
g.settings["global"]["f3d-mover-rescan"] = lua.table_from({"value": 8})
movers_mod.reset()
last = None
every = set()
for _ in range(40):
    tick(1)
    if g.storage.f3d.mv_scan:
        every.add(int(g.storage.f3d.mv_scan.every))
check(every == {8}, f"movers: f3d-mover-rescan 8 searches every 8 ticks, as before: {every}")
# Multiplayer: what sending the movers charges the tick (budget.commit, which decides which periodic
# jobs run) is the search's count in storage, not the module-local list: a peer that loaded since
# finds its own, later, which may hold a mover more.
# (Just after a search, so the ticks below reach no other.)
last = g.storage.f3d.mv_scan.tick
for _ in range(20):
    tick(1)
    if g.storage.f3d.mv_scan.tick != last:
        break
scan_tick = g.storage.f3d.mv_scan.tick
late_cars = [spawn("car", fx0 + 62, fy0 + dy, force="player") for dy in (0, 3)]
tick(1)
while int(g.game.tick) % 2 != 1:  # the movers' ticks (rate.lua's phase 1 at a 2-tick interval)
    tick(1)
mv_host = g.storage.f3d.bud.jobs.mv
check(forget(movers_mod.tick, "scans"), "the movers' module-local list can be forgotten (a peer that loaded since)")
tick(2)
mv_joined = g.storage.f3d.bud.jobs.mv
check(g.storage.f3d.mv_scan.tick == scan_tick and mv_host == mv_joined,
      f"mv: a send is charged the same on a peer whose own list has two cars more: {mv_host} and {mv_joined}")
mv_n = g.storage.f3d.mv_scan.n
check(mv_n is not None and mv_host == math.floor(mv_n * 0.5),
      f"mv: by the search's count in storage: {mv_host} for {g.storage.f3d.mv_scan.n} movers")
for e in late_cars:
    e.destroy()
focus_at(fx0)
tick(3)
# Every job with a slack says what it read, so its cost is learned and its charge cleared: enemies,
# items on the ground and robots' cargo stayed at their first guess.
for job in ("en", "gi", "rc"):
    g.storage.f3d.bud.cost[job] = None
tick(130)
learned = {job: g.storage.f3d.bud.cost[job] for job in ("en", "gi", "rc")}
check(None not in learned.values() and not any(g.storage.f3d.bud.charged[job] for job in learned),
      f"enemies, ground items and robots' cargo learn what they cost and clear their charge: {learned}")
# The checks below count on the tick staying in step: on to a whole number of 600 ticks.
pad = -(g.game.tick - start_tick) % 600
while pad > 0:
    send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
    tick(min(pad, 100))
    pad -= min(pad, 100)
take()

# D5: a chart is kept while its chunk looks the same, and made again once something is built there.
keep = spawn("stone-wall", 28.5, 28.5, force="player")
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 2})
tick(2)
take()
keep.destroy()
chest = spawn("wooden-chest", 28.5, 28.5, force="player")  # as many entities, and no event
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 2})
tick(2)
kept = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)]
check(kept and kept[0]["pal"][kept[0]["px"][14 * 16 + 14]] == [204, 217, 204],
      "a chunk with as many entities and no event since is sent from its kept chart (D5)")
F["raise"]("script_raised_built", lua.table_from({"entity": chest}))
take()
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 2})
tick(2)
redone = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)]
check(redone and redone[0]["pal"][redone[0]["px"][14 * 16 + 14]] != [204, 217, 204],
      "... and charted again once something is built in it")
chest.destroy()
# perfbridge2: a chart younger than map.chart_trust ticks of a chunk nothing was built, mined or destroyed in
# since (an event) is trusted: its entities aren't counted again (the count was most of a minimap refresh's
# cost). The counts live in storage.f3d_charts, forgotten by the events, so every peer slices the job alike.
counted = []
lua.execute("""
local surface = game.surfaces[1]
F.real_count = surface.count_entities_filtered
-- (Only the charts' counts, made at a chart job's first step; world.lua's snapshots count the same way.)
rawset(surface, "count_entities_filtered", function(f)
  local m = storage.f3d and storage.f3d.map
  if m and m.job and m.job.step == -1 then
    F.counted = (F.counted or 0) + 1
  end
  return F.real_count(f)
end)
""")
def map_count_calls(res=2):
    g.F.counted = 0
    send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": res})
    tick(2)
    take()
    return int(g.F.counted)
g.storage.f3d_charts = None  # (the charts above remembered theirs)
first_count = map_count_calls()
trusted = map_count_calls()
rec = g.storage.f3d_charts and g.storage.f3d_charts[f"1,0,0,2"]
check(first_count == 1 and trusted == 0 and rec is not None and rec[3] == "player",
      f"map: a chunk's entity count is remembered in storage and trusted for a young chart: {first_count}, {trusted}, {rec and list(rec.values())}")
quiet_chest = spawn("wooden-chest", 28.5, 28.5, force="player")
F["raise"]("script_raised_built", lua.table_from({"entity": quiet_chest}))
check(g.storage.f3d_charts["1,0,0,2"] is None and map_count_calls() == 1, "map: something built in the chunk forgets the trusted count, and it is counted again")
g.package.loaded["scripts.map"].chart_trust = 0
check(map_count_calls() == 1, "map: chart_trust 0 counts every time, as before")
g.package.loaded["scripts.map"].chart_trust = 1200
quiet_chest.destroy()
lua.execute('rawset(game.surfaces[1], "count_entities_filtered", F.real_count)')

# The map view's layers ride with the chart: poles, turrets, roboports, stops, signals, robots.
layer_ents = [spawn("small-electric-pole", 20.5, 20.5, force="player"), spawn("gun-turret", 22, 22, force="player"),
              spawn("roboport", 26, 26, force="player"), spawn("train-stop", 16, 16, force="player", backer_name="Iron"),
              spawn("rail-signal", 12.5, 12.5, force="player"), spawn("construction-robot", 10.5, 10.5, force="player"),
              spawn("gun-turret", 6, 6, force="enemy"), spawn("small-electric-pole", 40.5, 20.5, force="player")]
# (The overlay's robots are the movers' last search's (perfbridge2): search again now.)
movers_mod.reset()
tick(2)
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 4})
tick(2)
c00 = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)]
ov = sorted(c00[0].get("ov", []), key=lambda r: r[0]) if c00 else []
check(["e", fixed(20.5), fixed(20.5), 2.5] in ov, f"a pole comes with its supply radius: {ov}")
check(["t", fixed(22), fixed(22), 18] in ov, "a turret with its range")
check(["l", fixed(26), fixed(26), 25, 55] in ov, "a roboport with its logistic and construction radius")
check(["s", fixed(16), fixed(16), "Iron"] in ov, "a train stop with its name")
check(["g", fixed(12.5), fixed(12.5), 1] in ov, "a rail signal with its state")
check(["b", fixed(10.5), fixed(10.5)] in ov, "a worker robot")
check(len(ov) == 6, "nothing of other forces, nothing from the next chunk")
# Owner's C10: the copper wires between poles, each once.
wired = spawn("small-electric-pole", 25.5, 20.5, force="player")
# (Built: its event forgets the chunk's chart and trusted count, as in the game; the fake's spawn is silent.)
F["raise"]("script_raised_built", lua.table_from({"entity": wired}))
layer_ents[0].get_wire_connector(5, True).connect_to(wired.get_wire_connector(5, True))
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 4})
tick(2)
c00 = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)]
wires = [r for r in (c00[0].get("ov", []) if c00 else []) if r[0] == "w"]
check(wires == [["w", fixed(20.5), fixed(20.5), fixed(25.5), fixed(20.5)]], f"a copper wire between two poles, once (C10): {wires}")
layer_ents.append(wired)

# MT0: with `lay` a res 1 chart carries the rows of the kinds asked for (ov), `tags` 1 sends the tags with it.
movers_mod.reset()
tick(2)


def lay_chart(extra, tags=None):
    take()
    req = {"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 1, **extra}
    if tags is not None:
        req["tags"] = tags
    send(req)
    tick(4)
    got = take()
    return got, next((m for m in of_type(got, "chart") if (m["cx"], m["cy"]) == (0, 0)), {})


def by_kind(rows):
    return sorted(rows, key=lambda r: r[0])


stop_row = ["s", fixed(16), fixed(16), "Iron"]
_, c_s = lay_chart({"lay": "s"})
check(c_s.get("ov") == [stop_row] and c_s.get("z"), f"res 1 with lay s: only the stop's row: {c_s.get('ov')}")
_, c_sb = lay_chart({"lay": "sb"})
check(by_kind(c_sb.get("ov", [])) == by_kind([stop_row, ["b", fixed(10.5), fixed(10.5)]]),
      f"res 1 with lay sb: the stop and the robot, no poles: {c_sb.get('ov')}")
_, c_e = lay_chart({"lay": "e"})
check([r[0] for r in c_e.get("ov", [])] == ["e", "e"] and ["e", fixed(20.5), fixed(20.5), 2.5] in c_e.get("ov", []),
      f"res 1 with lay e: the poles' supply areas, no wires: {c_e.get('ov')}")
_, c_w = lay_chart({"lay": "w"})
wires1 = [r for r in c_w.get("ov", []) if r[0] == "w"]
check(wires1 == [["w", fixed(20.5), fixed(20.5), fixed(25.5), fixed(20.5)]] and len(c_w.get("ov", [])) == 1,
      f"res 1 with lay w: the copper wire once and nothing else: {c_w.get('ov')}")
_, c_none = lay_chart({})
check("ov" not in c_none and c_none.get("z"), f"res 1 without lay: no ov: {sorted(c_none)}")
_, c_junk = lay_chart({"lay": "xq"})
check("ov" not in c_junk, f"res 1 with only unknown letters in lay: as without lay: {sorted(c_junk)}")
_, c_xs = lay_chart({"lay": "xs"})
check(c_xs.get("ov") == [stop_row], f"unknown letters in lay are ignored: {c_xs.get('ov')}")
_, c_same = lay_chart({"lay": "s", "h": [[0, 0, c_s.get("st")]]})
check(c_same.get("same") == c_s.get("st") and c_same.get("ov") == [stop_row] and "z" not in c_same,
      f"an answer with same carries ov too: {c_same}")
got_t, _ = lay_chart({}, tags=1)
check(len(of_type(got_t, "tags")) == 1, f"res 1 with tags 1 sends the tags: {len(of_type(got_t, 'tags'))} messages")
got_nt, _ = lay_chart({})
check(not of_type(got_nt, "tags"), "res 1 without tags sends no tags")
for e in layer_ents:
    e.destroy()

# Owner's C12: a chart carries its chunk's pollution.
F.pollution = lua.eval('{["0,0"] = 1234.4}')
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 1, "cy2": 0, "res": 32})
tick(2)
pols = {(m["cx"], m["cy"]): m.get("pol") for m in of_type(take(), "chart")}
check(pols.get((0, 0)) == 1234 and pols.get((1, 0)) is None, f"charts carry their chunk's pollution (pol), none where there is none: {pols}")
F.pollution = lua.eval("{}")

# Owner's I15: the chunks' pollution round the focus, every 300 ticks (pollution.lua), for trees, lakes and smog.
pol_focus = g.storage.f3d.focus
pol_cx, pol_cy = math.floor(pol_focus.x / 32), math.floor(pol_focus.y / 32)
F.pollution = lua.eval('{["%d,%d"] = 250.4, ["%d,%d"] = 12}' % (pol_cx, pol_cy, pol_cx + 1, pol_cy))
take()


def pol_wait():
    # 600 ticks, saying hello as the padding above does, so the client isn't timed out meanwhile.
    for _ in range(6):
        send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
        tick(100)


pol_wait()
pol = of_type(take(), "pol")
pol_w = pol[-1]["w"] if pol else 0
pol_n = (pol_w - 1) // 2
pol_l = pol[-1]["l"] if pol and pol_w > 0 else []
check(pol and pol_w > 0 and pol[-1]["cx"] == pol_cx - pol_n and pol[-1]["cy"] == pol_cy - pol_n and pol[-1]["md"] == 60
      and pol_l[pol_n * pol_w + pol_n] == 250 and pol_l[pol_n * pol_w + pol_n + 1] == 12 and sum(pol_l) == 262,
      f"pol: the chunks' pollution round the focus, row by row, with the tree damage threshold: {pol[-1:]}")
F.pollution = lua.eval("{}")
pol_wait()
pol = of_type(take(), "pol")
check(pol and pol[-1]["w"] == 0 and "l" not in pol[-1], f"pol: none left round the focus sends an empty square: {pol[-1:]}")

# Distant Horizon LOD (lod.lua, world.lua lod_revs, map.chunk_charted):
# 1. hello / welcome capability negotiation.
dh_old_subs = [[int(c[1]), int(c[2])] for c in g.storage.f3d.subs.values()]
lua.execute("F_dh_orig_c = {}; for k, v in pairs(F.charted) do F_dh_orig_c[k] = v end")
send({"t": "hello", "v": 1, "sid": "dh-nolod", "w": 0})
tick(1)
wel_nolod = of_type(take(), "welcome")
check(wel_nolod and "lod" not in wel_nolod[-1] and not g.storage.f3d.client.lod,
      f"dh: welcome omits lod when hello didn't ask: {wel_nolod[-1:]}")
send({"t": "hello", "v": 1, "sid": "s1", "w": 0, "lod": 1})
tick(10)
wel_lod = of_type(take(), "welcome")
check(wel_lod and wel_lod[-1].get("lod") == 1 and g.storage.f3d.client.lod == True,
      f"dh: welcome carries lod=1 when hello asked: {wel_lod[-1:]}")
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "lod": "bad"})
tick(1)
check(not g.storage.f3d.client.lod, "dh: bad hello.lod does not enable lod")
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "lod": 1})
tick(60)
wb_lod = of_type(take(), "wb")
check(wb_lod and "lod" in wb_lod[-1]["q"], f"dh: budget queue 'lod' reported in wb: {wb_lod[-1:]}")

# 2. world.lua region revision bumps & REGION = 16.
W_MOD = g.package.loaded["scripts.world"]
check(int(W_MOD.REGION) == 16, f"dh: world.REGION is 16: {W_MOD.REGION}")
r00_0 = int(W_MOD.region_rev(1, 0, 0))
rn1_0 = int(W_MOD.region_rev(1, -1, -1))
W_MOD.bump(1, lua.table_from({"x": 16, "y": 16}))
check(int(W_MOD.region_rev(1, 0, 0)) == r00_0 + 1 and int(W_MOD.region_rev(1, -1, -1)) == rn1_0,
      "dh: world.bump increments only touched region away from border")
W_MOD.bump(1, lua.table_from({"x": 0.5, "y": 0.5}))
check(int(W_MOD.region_rev(1, 0, 0)) == r00_0 + 2 and int(W_MOD.region_rev(1, -1, -1)) == rn1_0 + 1
      and int(W_MOD.all_region_revs(1)["0,0"]) == r00_0 + 2,
      "dh: chunk-corner bump increments each touched region once")

# 3. lod_sub map / revs / uncharted omission / invalid surface / empty charted map.
F.charted["-3,-3"] = None
if g.storage.f3d.explored and g.storage.f3d.explored[1] and g.storage.f3d.explored[1][-3]:
    saved_exp_n3 = g.storage.f3d.explored[1][-3][-3]
    g.storage.f3d.explored[1][-3][-3] = None
else:
    saved_exp_n3 = None
F.charted["0,0"] = True
F.charted["1,0"] = True
F.charted["-1,0"] = True
take()
send({"t": "lod_sub", "si": 1, "q": 41, "act": "map"})
tick(2)
msgs = take()
lodms = of_type(msgs, "lodm")
lodrs = of_type(msgs, "lodr")
charted_got = {(int(r[0]) + i, int(r[1])) for m in lodms for row in m["w"]
               for j in range(1, len(row), 2) for i in range(row[j + 1])
               for r in [(row[j], row[0])]}
check(lodms and lodms[0]["q"] == 41 and lodms[0]["part"] == 1 and {(0, 0), (1, 0), (-1, 0)} <= charted_got
      and (-3, -3) not in charted_got,
      f"dh: lodm returns charted chunks sorted without uncharted ones: {len(charted_got)}")
flat_r = [v for m in lodrs for v in m["l"]]
triples_r = {(flat_r[i], flat_r[i + 1]): flat_r[i + 2] for i in range(0, len(flat_r), 3)}
check(lodrs and lodrs[0]["q"] == 41 and triples_r.get((0, 0)) == r00_0 + 2 and triples_r.get((-1, -1)) == rn1_0 + 1
      and all(v > 0 for v in triples_r.values()),
      f"dh: map lodr returns all non-zero region revs: {triples_r}")
send({"t": "lod_sub", "si": 999, "q": 42, "act": "map"})
tick(2)
check(not of_type(take(), "lodm"), "dh: unknown surface si is ignored cleanly")
send({"t": "lod_sub", "q": 43, "act": "map"})
tick(2)
fallback_m = of_type(take(), "lodm")
check(fallback_m and fallback_m[-1]["si"] == 1 and fallback_m[-1]["q"] == 43, "dh: missing si falls back to world.surface()")

# A save loaded (or a peer joining) mid-scan has the job in storage but no module-local iterator. The scan
# must not reset storage from that module state: rows already in `storage` stay, the new iterator skips the
# `job.scanned` chunks they cover, and the lodm that follows is the same on every peer. (-3,-3) is uncharted, so
# only the stored partial row can put it in the answer; the old code wiped the rows and lost it.
take()
lua.execute("""
  storage.f3d.lod.map_job = { si = 1, q = 45, rows = { [-3] = { -3 } }, scanned = 3, pages = nil, rev_pages = nil, idx = 1, rev_idx = 1 }
""")
tick(2)
resumed = of_type(take(), "lodm")
resumed_got = {(int(r[0]) + i, int(r[1])) for m in resumed for row in m["w"]
               for j in range(1, len(row), 2) for i in range(row[j + 1])
               for r in [(row[j], row[0])]}
check(resumed and resumed[0]["q"] == 45 and (-3, -3) in resumed_got and {(0, 0), (1, 0), (-1, 0)} <= resumed_got
      and g.storage.f3d.lod.map_job is None,
      f"dh: a map scan resumed without its module iterator keeps the rows in storage (save/load mid-scan): {sorted(resumed_got)[:6]}")

# A resume with a large `scanned` skips its covered chunks a slice a tick: no tick makes more iterator
# calls than the scan budget (MAP_SCAN_PER_TICK, 1024), and the job still finishes with the same lodm.
take()
lua.execute("""
  F_skip_calls, F_skip_max = 0, 0
  F_skip_orig = game.get_surface(1).get_chunks
  game.get_surface(1).get_chunks = function()
    local i = 0
    return function()
      i = i + 1
      F_skip_calls = F_skip_calls + 1
      if i > 5000 then return nil end
      return { x = 200 + i % 100, y = 200 + math.floor(i / 100) }
    end
  end
  storage.f3d.lod.map_job = { si = 1, q = 46, rows = {}, scanned = 3500, pages = nil, rev_pages = nil, idx = 1, rev_idx = 1 }
""")
skip_max = 0
for _ in range(12):
    lua.execute("F_skip_calls = 0")
    tick(1)
    skip_max = max(skip_max, int(lua.eval("F_skip_calls")))
skip_done = of_type(take(), "lodm")
lua.execute("game.get_surface(1).get_chunks = F_skip_orig; F_skip_orig = nil")
check(skip_max <= 1024 and skip_done and skip_done[0]["q"] == 46 and g.storage.f3d.lod.map_job is None,
      f"dh: a resumed scan with scanned=3500 skips in slices (max iterator calls per tick {skip_max} <= 1024) and finishes")

# Empty charted set produces 1 part with w == [].
lua.execute("F_dh_saved_c, F_dh_saved_e = F.charted, storage.f3d.explored; F.charted = {}; storage.f3d.explored = nil")
send({"t": "lod_sub", "si": 1, "q": 44, "act": "map"})
tick(2)
empty_m = of_type(take(), "lodm")
check(len(empty_m) == 1 and empty_m[0]["part"] == 1 and empty_m[0]["parts"] == 1 and empty_m[0]["w"] == [],
      f"dh: empty charted surface yields 1 lodm part with w=[]: {empty_m}")
lua.execute("F.charted, storage.f3d.explored = F_dh_saved_c, F_dh_saved_e; F_dh_saved_c, F_dh_saved_e = nil, nil")

# 4. revs checks mismatch filtering and exact match empty answer.
r00_cur = int(W_MOD.region_rev(1, 0, 0))
rn1_cur = int(W_MOD.region_rev(1, -1, -1))
send({"t": "lod_sub", "si": 1, "q": 51, "act": "revs", "rg": [[0, 0, r00_cur], [-1, -1, 0], [5, 5, 0]]})
tick(1)
rev_diff = of_type(take(), "lodr")
check(len(rev_diff) == 1 and rev_diff[0]["q"] == 51 and rev_diff[0]["l"] == [-1, -1, rn1_cur],
      f"dh: revs returns only differing regions: {rev_diff}")
send({"t": "lod_sub", "si": 1, "q": 52, "act": "revs", "rg": [[0, 0, r00_cur], [-1, -1, rn1_cur], [5, 5, 0]]})
tick(1)
rev_same = of_type(take(), "lodr")
check(len(rev_same) == 1 and rev_same[0]["q"] == 52 and rev_same[0]["l"] == [],
      f"dh: revs returns empty list when all match: {rev_same}")

# Pagination under ~30 KB when many non-zero region revs exist:
lua.execute("""
F_dh_saved_revs = storage.f3d.lod_revs[1]
storage.f3d.lod_revs[1] = {}
for i = 1, 2600 do
  storage.f3d.lod_revs[1][(i + 100) .. ",200"] = 1000000 + i
end
""")
send({"t": "lod_sub", "si": 1, "q": 53, "act": "map"})
tick(3)
paged_lodr = of_type(take(), "lodr")
check(len(paged_lodr) >= 2 and sum(len(m["l"]) for m in paged_lodr) == 2600 * 3
      and all(len(json.dumps(m, separators=(",", ":"))) < 30000 for m in paged_lodr),
      f"dh: large lodr paginates across multiple packets under 30 KB: {len(paged_lodr)} parts")
lua.execute("storage.f3d.lod_revs[1] = F_dh_saved_revs; F_dh_saved_revs = nil")

# 5. on_chunk_charted & on_chunk_deleted events bump region_rev and invalidate cached map state.
g.storage.f3d.lod.map_dirty = False
F["raise"]("on_chunk_charted", lua.table_from({"surface_index": 1, "position": {"x": 2, "y": 3}, "force": g.game.forces.player}, recursive=True))
check(int(W_MOD.region_rev(1, 0, 0)) == r00_cur + 1 and g.storage.f3d.lod.map_dirty is True,
      "dh: on_chunk_charted bumps region rev and invalidates map state")
r10_before = int(W_MOD.region_rev(1, 1, 0))
F["raise"]("on_chunk_deleted", lua.table_from({"surface_index": 1, "positions": [{"x": 16, "y": 0}, {"x": 17, "y": 0}]}, recursive=True))
check(int(W_MOD.region_rev(1, 1, 0)) == r10_before + 1,
      "dh: on_chunk_deleted deduplicates and bumps region rev")
take()

# 6. want sampling across all 5 resolutions, flags (density/glow/cat), uncharted/ungenerated none, zero generate calls.
F.chunk_generate_requests = 0
dh_ents = [
    spawn("small-lamp", 3.5, 3.5, force="player"),
    spawn("stone-furnace", 11.0, 3.0, force="player"),
    spawn("tree-01", 19.5, 3.5, force="neutral"),
    spawn("iron-ore", 27.5, 3.5, force="neutral"),
    spawn("transport-belt", 3.5, 11.5, force="player"),
    spawn("assembling-machine-1", 11.5, 11.5, force="player"),
]
def expand_lod_cells(msg):
    n = 32 // msg["res"]
    tiles, ents = [], []
    tl, el = msg["tl"], msg["el"]
    for i in range(0, len(tl), 2):
        tiles.extend([tl[i]] * tl[i + 1])
    for i in range(0, len(el), 3):
        ents.extend([(el[i], el[i + 1])] * el[i + 2])
    check(len(tiles) == n * n and len(ents) == n * n, f"dh: res {msg['res']} expands to {n*n} cells")
    return n, tiles, ents

# The character charts the ground round it every 120 ticks, which would flag chunk (-3, -3) mid-loop, and an
# explored set of nil would only be made again. So the set is set aside for a copy whose column -3 swallows writes.
lua.execute("""
F_dh_saved_e = storage.f3d.explored
local sink = setmetatable({}, { __newindex = function() end })
local seen = setmetatable({}, { __index = function(_, k) if k == -3 then return sink end end,
  __newindex = function(t, k, v) if k ~= -3 then rawset(t, k, v) end end })
for cx, col in pairs(F_dh_saved_e and F_dh_saved_e[1] or {}) do
  if cx ~= -3 then seen[cx] = col end
end
storage.f3d.explored = { [1] = seen }
""")
for res_v in (32, 16, 8, 4, 2):
    send({"t": "lod_sub", "si": 1, "res": res_v, "act": "want", "c": [[0, 0], [-3, -3], [9, 9]]})
    got_lods = {}
    for _ in range(30):
        tick(1)
        for m in of_type(take(), "lod"):
            got_lods[(m["cx"], m["cy"], m["res"])] = m
        if len(got_lods) >= 3:
            break
    check((-3, -3, res_v) in got_lods and got_lods[(-3, -3, res_v)].get("none") == 1,
          f"dh: uncharted generated chunk returns none=1 at res {res_v}")
    check((9, 9, res_v) in got_lods and got_lods[(9, 9, res_v)].get("none") == 1,
          f"dh: ungenerated chunk returns none=1 at res {res_v}")
    m0 = got_lods.get((0, 0, res_v))
    check(m0 and "none" not in m0, f"dh: chunk (0,0) sampled at res {res_v}")
    if m0 and "none" not in m0:
        n, tiles, ents = expand_lod_cells(m0)
        if res_v == 8:
            lamp_p, lamp_f = ents[0 * n + 0]
            tree_p, tree_f = ents[0 * n + 2]
            ore_p, ore_f = ents[0 * n + 3]
            check(lamp_p > 0 and ((lamp_f >> 4) & 3) == 3 and ((lamp_f >> 6) & 3) == 1 and (lamp_f & 15) >= 1,
                  f"dh: res=8 macro cell picks lamp with glow=3 cat=1: {(lamp_p, lamp_f)}")
            check(tree_p > 0 and ((tree_f >> 6) & 3) == 2, f"dh: res=8 macro cell picks tree cat=2: {(tree_p, tree_f)}")
            check(ore_p > 0 and ((ore_f >> 6) & 3) == 3, f"dh: res=8 macro cell picks ore cat=3: {(ore_p, ore_f)}")
        elif res_v == 2:
            lp, lf = ents[1 * n + 1]
            ap, af = ents[5 * n + 5]
            bp, bf = ents[5 * n + 1]
            check(lp > 0 and ((lf >> 4) & 3) == 3 and ((lf >> 6) & 3) == 1, f"dh: res=2 fine cell lamp glow=3: {(lp, lf)}")
            check(ap > 0 and ((af >> 6) & 3) == 1 and (af & 15) >= 10, f"dh: res=2 fine cell assembler dense: {(ap, af)}")
            check(bp > 0 and ((bf >> 6) & 3) == 3, f"dh: res=2 fine cell belt cat=3: {(bp, bf)}")

lua.execute("storage.f3d.explored = F_dh_saved_e; F_dh_saved_e = nil")

# Empty charted chunk fast exit (pick an empty chunk in -3..3):
empty_cx, empty_cy = lua.eval("""function()
  local s = game.surfaces[1]
  local ex = package.loaded["scripts.registry"].excluded_types()
  for cy = 2, 3 do
    for cx = 2, 3 do
      local n = s.count_entities_filtered({area = {{cx*32, cy*32}, {cx*32+32, cy*32+32}}, type = ex, invert = true, limit = 1})
      if n == 0 then return cx, cy end
    end
  end
  return nil, nil
end""")()
check(empty_cx is not None, "dh: found an empty chunk in test map")
F.charted[f"{empty_cx},{empty_cy}"] = True
send({"t": "lod_sub", "si": 1, "res": 8, "act": "want", "c": [[empty_cx, empty_cy]]})
tick(2)
m_empty = [m for m in of_type(take(), "lod") if (m["cx"], m["cy"]) == (empty_cx, empty_cy)]
check(m_empty and m_empty[0]["el"] == [0, 0, 16], f"dh: empty charted chunk produces single empty el RLE: {m_empty}")

# Fish filtering, rail vs signal priority, and restricted night glow (Step 1):
ex0, ey0 = empty_cx * 32, empty_cy * 32
reg_ents = [
    spawn("fish", ex0 + 2.0, ey0 + 2.0, force="neutral"),
    spawn("straight-rail", ex0 + 18.0, ey0 + 17.5, force="player"),
    spawn("rail-signal", ex0 + 18.0, ey0 + 17.5, force="player"),
    spawn("rail-signal", ex0 + 21.5, ey0 + 17.5, force="player"),
    spawn("assembling-machine-1", ex0 + 25.5, ey0 + 17.5, force="player"),
    spawn("laser-turret", ex0 + 29.5, ey0 + 17.5, force="player"),
    spawn("beacon", ex0 + 17.5, ey0 + 25.5, force="player"),
    spawn("stone-furnace", ex0 + 5.5, ey0 + 25.5, force="player"),
    spawn("nuclear-reactor", ex0 + 26.0, ey0 + 26.0, force="player"),
    spawn("small-lamp", ex0 + 1.5, ey0 + 25.5, force="player"),
]
send({"t": "lod_sub", "si": 1, "res": 16, "act": "want", "c": [[empty_cx, empty_cy]]})
tick(3)
m_r16 = [m for m in of_type(take(), "lod") if (m["cx"], m["cy"], m["res"]) == (empty_cx, empty_cy, 16)]
check(m_r16 and expand_lod_cells(m_r16[0])[2][0][0] == 0, f"dh: fish skipped in res=16 macro LOD: {m_r16}")
send({"t": "lod_sub", "si": 1, "res": 4, "act": "want", "c": [[empty_cx, empty_cy]]})
m_r4 = None
for _ in range(20):
    tick(1)
    for m in of_type(take(), "lod"):
        if (m["cx"], m["cy"], m["res"]) == (empty_cx, empty_cy, 4):
            m_r4 = m
    if m_r4:
        break
check(m_r4 is not None, "dh: res=4 regression chunk sampled")
if m_r4 is not None:
    _, _, e4 = expand_lod_cells(m_r4)
    check(e4[0][0] == 0, f"dh: fish skipped in res=4 fine LOD: {e4[0]}")
    check(e4[4 * 8 + 4][0] == pid["straight-rail"] and ((e4[4 * 8 + 4][1] >> 4) & 3) == 0,
          f"dh: straight-rail beats rail-signal with glow=0: {e4[4 * 8 + 4]}")
    check(e4[4 * 8 + 5][0] == pid["rail-signal"] and ((e4[4 * 8 + 5][1] >> 4) & 3) == 0,
          f"dh: rail-signal glow=0: {e4[4 * 8 + 5]}")
    check(e4[4 * 8 + 6][0] == pid["assembling-machine-1"] and ((e4[4 * 8 + 6][1] >> 4) & 3) == 0,
          f"dh: assembling-machine glow=0: {e4[4 * 8 + 6]}")
    check(e4[4 * 8 + 7][0] == pid["laser-turret"] and ((e4[4 * 8 + 7][1] >> 4) & 3) == 0,
          f"dh: electric-turret glow=0: {e4[4 * 8 + 7]}")
    check(e4[6 * 8 + 4][0] == pid["beacon"] and ((e4[6 * 8 + 4][1] >> 4) & 3) == 0,
          f"dh: beacon glow=0: {e4[6 * 8 + 4]}")
    check(e4[6 * 8 + 1][0] == pid["stone-furnace"] and ((e4[6 * 8 + 1][1] >> 4) & 3) == 1,
          f"dh: stone-furnace glow=1: {e4[6 * 8 + 1]}")
    check(e4[6 * 8 + 6][0] == pid["nuclear-reactor"] and ((e4[6 * 8 + 6][1] >> 4) & 3) == 2,
          f"dh: nuclear-reactor glow=2: {e4[6 * 8 + 6]}")
    check(e4[6 * 8 + 0][0] == pid["small-lamp"] and ((e4[6 * 8 + 0][1] >> 4) & 3) == 3,
          f"dh: small-lamp glow=3: {e4[6 * 8 + 0]}")
for e in reg_ents:
    e.destroy()
tick(1)
take()

# Fine strip slicing under budget on dense chunk (-2, 0) + stop & replace:
F.charted["-2,0"] = True
dense_lod = [spawn("stone-wall", -63.5 + (i % 16) * 2, 0.5 + (i // 16) * 2, force="player") for i in range(180)]
send({"t": "budget", "u": 60})
tick(1)
take()
send({"t": "lod_sub", "si": 1, "res": 2, "act": "want", "c": [[-2, 0], [1, 0], [0, 0]]})
got_dense = None
ticks_dense = 0
while got_dense is None and ticks_dense < 40:
    tick(1)
    ticks_dense += 1
    for m in of_type(take(), "lod"):
        if (m["cx"], m["cy"]) == (-2, 0):
            got_dense = m
check(got_dense and ticks_dense >= 2 and sum(got_dense["el"][2::3]) == 256,
      f"dh: dense res=2 chunk slices over multiple ticks under budget: {ticks_dense} ticks")
send({"t": "lod_sub", "act": "stop"})
tick(5)
check(not of_type(take(), "lod") and g.package.loaded["scripts.lod"].queue_length() == 0,
      "dh: stop clears pending LOD queue and active job")
send({"t": "budget", "u": 500})
tick(1)

# Malformed lod_sub fuzz resilience & request_to_generate_chunks == 0:
bad_huge_c = [[i, 0] for i in range(300)]
for bad in (
    {"t": "lod_sub", "act": "bogus"},
    {"t": "lod_sub", "act": "revs", "si": "nan", "rg": "bad"},
    {"t": "lod_sub", "act": "revs", "rg": [["x", 0, 1], [10**9, 0, 1], [0, 0, "nan"]]},
    {"t": "lod_sub", "act": "want", "res": 7, "c": [["nan", 0], bad_huge_c[0]]},
    {"t": "lod_sub", "act": "want", "res": 32, "c": bad_huge_c},
):
    send(bad)
check(len(g.storage.f3d.lod.queue) <= 256, "dh: want list capped at 256 chunks")
send({"t": "lod_sub", "act": "stop"})
tick(2)
take()
check(int(F.chunk_generate_requests or 0) == 0, f"dh: request_to_generate_chunks never called ({F.chunk_generate_requests})")

# 7. Multi-page lodm pagination (>30 KB row-runs), res=4 strip slicing, low-budget non-starvation, and bye reset:
lua.execute("""
F_dh_saved_get_chunks = game.surfaces[1].get_chunks
F_dh_saved_charted = F.charted
local big_chunks = {}
local big_charted = {}
for cy = -300, 299 do
  for cx = 0, 20, 2 do
    big_chunks[#big_chunks + 1] = { x = cx, y = cy }
    big_charted[cx .. "," .. cy] = true
  end
end
F.charted = big_charted
game.surfaces[1].get_chunks = function()
  local i = 0
  return function()
    i = i + 1
    return big_chunks[i]
  end
end
""")
send({"t": "lod_sub", "si": 1, "q": 61, "act": "map"})
paged_lodms = []
for _ in range(10):
    tick(1)
    paged_lodms.extend(of_type(take(), "lodm"))
    if paged_lodms and len({m["part"] for m in paged_lodms}) >= paged_lodms[0]["parts"]:
        break
check(len(paged_lodms) >= 2 and paged_lodms[0]["parts"] >= 2
      and all(len(json.dumps(m, separators=(",", ":"))) < 30000 for m in paged_lodms)
      and sorted(m["part"] for m in paged_lodms) == list(range(1, paged_lodms[0]["parts"] + 1)),
      f"dh: large lodm paginates cleanly across {len(paged_lodms)} parts under 30 KB")
lua.execute("game.surfaces[1].get_chunks = F_dh_saved_get_chunks; F.charted = F_dh_saved_charted; F_dh_saved_get_chunks = nil; F_dh_saved_charted = nil")

# res=4 multi-strip slicing + determinism check across repeated wants + low-budget non-starvation:
F.charted["-2,0"] = True
extra_r4_walls = [spawn("stone-wall", -63.0 + (i % 16) * 2, 1.5 + (i // 16) * 2, force="player") for i in range(160)]
send({"t": "budget", "u": 50})
tick(1)
take()
send({"t": "lod_sub", "si": 1, "res": 4, "act": "want", "c": [[-2, 0]]})
got_r4_1 = None
ticks_r4 = 0
while got_r4_1 is None and ticks_r4 < 40:
    tick(1)
    ticks_r4 += 1
    for m in of_type(take(), "lod"):
        if (m["cx"], m["cy"], m["res"]) == (-2, 0, 4):
            got_r4_1 = m
send({"t": "lod_sub", "si": 1, "res": 4, "act": "want", "c": [[-2, 0]]})
got_r4_2 = None
for _ in range(40):
    tick(1)
    for m in of_type(take(), "lod"):
        if (m["cx"], m["cy"], m["res"]) == (-2, 0, 4):
            got_r4_2 = m
    if got_r4_2 is not None:
        break
for e in extra_r4_walls:
    e.destroy()
check(got_r4_1 is not None and got_r4_2 is not None and ticks_r4 >= 2
      and got_r4_1["tl"] == got_r4_2["tl"] and got_r4_1["el"] == got_r4_2["el"]
      and sum(got_r4_1["el"][2::3]) == 64,
      f"dh: res=4 strip slicing is deterministic and finishes at budget=50 ({ticks_r4} ticks)")

# bye resets active LOD queue/job without erasing world.lod_revs:
rev_before_bye = int(W_MOD.region_rev(1, 0, 0))
send({"t": "lod_sub", "si": 1, "res": 2, "act": "want", "c": [[-2, 0], [0, 0]]})
tick(1)
send({"t": "bye"})
tick(1)
check(g.package.loaded["scripts.lod"].queue_length() == 0 and int(W_MOD.region_rev(1, 0, 0)) == rev_before_bye,
      "dh: bye clears pending LOD state while preserving world.lod_revs")
send({"t": "hello", "v": 1, "sid": "s1", "w": 0, "lod": 1})
tick(10)
take()
send({"t": "budget", "u": 500})
tick(1)

# 8. lod chunk includes optional pol + pollution.lua covers view_radius+4 and sweeps distant charted chunks via pols:
F.pollution[f"{empty_cx},{empty_cy}"] = 240.0
send({"t": "lod_sub", "si": 1, "res": 32, "act": "want", "c": [[empty_cx, empty_cy]]})
tick(3)
lod_pol_msgs = [m for m in of_type(take(), "lod") if (m["cx"], m["cy"]) == (empty_cx, empty_cy) and "none" not in m]
check(lod_pol_msgs and lod_pol_msgs[-1].get("pol") == 240,
      f"dh: lod chunk carries optional pol when chunk has pollution: {lod_pol_msgs}")
F.pollution[f"{empty_cx},{empty_cy}"] = 0.0
send({"t": "lod_sub", "si": 1, "res": 32, "act": "want", "c": [[empty_cx, empty_cy]]})
tick(3)
lod_clean_msgs = [m for m in of_type(take(), "lod") if (m["cx"], m["cy"]) == (empty_cx, empty_cy) and "none" not in m]
check(lod_clean_msgs and "pol" not in lod_clean_msgs[-1],
      f"dh: lod chunk omits pol when chunk pollution is 0: {lod_clean_msgs}")

send({"t": "sub", "o": [0, 0], "r": 16, "w": []})
send({"t": "focus", "x": 16, "y": 16, "r": 192})
lua.execute("""
F_pol_saved_chunks = game.surfaces[1].get_chunks
F_pol_saved_charted = F.charted
local c_list = { { x = 0, y = 0 }, { x = 30, y = 0 } }
F.charted = { ["0,0"] = true, ["30,0"] = true }
game.surfaces[1].get_chunks = function()
  local i = 0
  return function()
    i = i + 1
    return c_list[i]
  end
end
package.loaded["scripts.pollution"].reset()
""")
F.pollution["0,0"] = 100.0
F.pollution["30,0"] = 320.0
pol_seen, pols_seen = [], []
for _ in range(70):
    tick(1)
    for m in take():
        if m.get("t") == "pol":
            pol_seen.append(m)
        elif m.get("t") == "pols":
            pols_seen.append(m)
check(pol_seen and pol_seen[-1].get("w", 0) >= 41,
      f"pol: sends promptly after reset and covers view_radius+4 (w={pol_seen[-1].get('w') if pol_seen else 0})")
check(pols_seen and pols_seen[-1].get("l") == [30, 0, 320],
      f"pols: background sweep reports distant polluted charted chunk outside live pol square: {pols_seen}")
F.pollution["30,0"] = 0.0
pols_clear = []
for _ in range(70):
    tick(1)
    pols_clear.extend(of_type(take(), "pols"))
check(pols_clear and pols_clear[-1].get("l") == [30, 0, 0],
      f"pols: background sweep sends explicit 0 when distant chunk clears: {pols_clear}")
F.pollution = lua.eval("{}")
lua.execute("game.surfaces[1].get_chunks = F_pol_saved_chunks; F.charted = F_pol_saved_charted; F_pol_saved_chunks = nil; F_pol_saved_charted = nil")

for e in dh_ents + dense_lod:
    e.destroy()
lua.execute("F.charted = F_dh_orig_c; F_dh_orig_c = nil")
if saved_exp_n3 is not None:
    g.storage.f3d.explored[1][-3][-3] = saved_exp_n3
send({"t": "sub", "c": dh_old_subs})
tick(10)
take()

# Owner's #4: Vulcanus' demolisher territories, as their chunks, so the client draws the red borders.
F.territories = lua.eval("{{{x = 1, y = 2}, {x = 2, y = 2}}, {{x = -5, y = 0}}}")
g.package.loaded["scripts.planets"].territories_soon()
tick(1)
terr = of_type(take(), "terr")
check(terr and terr[-1]["parts"] == 1 and terr[-1]["l"] == [[1, 2, 2, 2], [-5, 0]] and terr[-1].get("si") == 1,
      f"terr: every territory's chunks, with the surface they are on (G20): {terr[-1:]}")
# I16: a territory whose demolisher was killed is cleared: left out, and counted in `c`.
F.cleared_territories = lua.eval("{[1] = true}")
g.package.loaded["scripts.planets"].territories_soon()
tick(1)
terr = of_type(take(), "terr")
check(terr and terr[-1]["l"] == [[-5, 0]] and terr[-1].get("c") == 1,
      f"terr leaves out a territory whose demolisher is dead, so its border goes (I16): {terr[-1:]}")
F.cleared_territories = lua.eval("{}")
F.territories = lua.eval("{}")
g.package.loaded["scripts.planets"].territories_soon()
tick(1)
terr = of_type(take(), "terr")
check(terr and terr[-1]["l"] == [], "a surface without territories sends an empty list (it clears them)")

# Owner's #22: right-click on the map removes the ghost there (and says so), else nothing.
map_ghost = spawn("entity-ghost", 7.5, 6.5, inner_name="wooden-chest", force="player")
gu = map_ghost.unit_number
send({"t": "unghost", "q": 7, "x": fixed(7.6), "y": fixed(6.4)})
tick(1)
msgs = take()
check(not map_ghost.valid and [m["n"] for m in of_type(msgs, "unghost")] == [1] and any(d["u"] == gu for d in of_type(msgs, "del")),
      f"unghost removes the ghost under the click and sends its del: {of_type(msgs, 'unghost')}")
send({"t": "unghost", "q": 8, "x": fixed(30.5), "y": fixed(30.5)})
tick(1)
check([(m["q"], m["n"]) for m in of_type(take(), "unghost")] == [(8, 0)], "no ghost there: n = 0, so the client adds a tag")
send({"t": "tag_add", "x": 5 * 256, "y": 6 * 256, "text": "base", "icon": ["item", "iron-plate"]})
tick(1)
tags = of_type(take(), "tags")
check(tags and tags[-1]["l"] == [[1, 5 * 256, 6 * 256, "base", "item", "iron-plate"]], f"tag_add puts a tag on the map: {tags[-1:]}")
send({"t": "tag_add", "x": 50 * 256, "y": 0, "text": "far"})
tick(1)
check(any("Can't put a tag there" in m["text"] for m in of_type(take(), "msg")), "a tag where the map isn't charted is refused")
F["raise"]("on_chart_tag_modified", lua.table_from({}))
tick(1)
check(of_type(take(), "tags"), "the tags are sent again when they change in the game")
send({"t": "tag_del", "id": 1})
tick(1)
tags = of_type(take(), "tags")
check(tags and tags[-1]["l"] in ([], {}), "tag_del removes it")

px, py = g.storage.f3d.puppet.position.x, g.storage.f3d.puppet.position.y
F.chart_requests = lua.table_from([])
tick(121)
take()
reqs = list(F.chart_requests.values())
check(reqs and reqs[0][1][1] + 96 == px and reqs[0][2][2] - 96 == py,
      "the force charts around a player-less character every 2 seconds")
# A headless server with nobody connected never carries those requests out: the chunks the
# character was near count as charted anyway.
send({"t": "map", "cx1": 1, "cy1": 0, "cx2": 1, "cy2": 0, "res": 32})
tick(1)
c10 = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (1, 0)]
check(c10 and c10[0]["n"] == 1 and not F.charted["1,0"],
      f"a chunk the character has been near is charted even if the game never charted it: {c10}")
# The map's surface switcher: the surfaces it can show, and charts of a surface by index.
g.storage.f3d.surfs_sig = None
tick(1)
while g.game.tick % 300:
    tick(1)
tick(1)
surfs = of_type(take(), "surfs")
check(surfs and [1, "nauvis", "nauvis", "", 0] in surfs[-1]["l"], f"the surfaces the map can show are sent when they change: {surfs}")
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})  # keep-alive: the waits above add up past the timeout
other = F.make_surface(50, "f3d-other")
g.storage.f3d.surfs_sig = None
tick(1)
while g.game.tick % 300:
    tick(1)
tick(1)
surfs = of_type(take(), "surfs")
check(surfs and surfs[-1]["l"][-1] == [50, "f3d-other", "", "", 0], f"a surface that is no planet nor platform comes last (Factorio's Other): {surfs[-1:]}")
F.game_surfaces[50] = None
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 32, "si": 1})
tick(2)
msgs = take()
c00 = [m for m in of_type(msgs, "chart") if (m["cx"], m["cy"]) == (0, 0)]
check(c00 and c00[0]["si"] == 1 and of_type(msgs, "tags") and of_type(msgs, "tags")[-1]["si"] == 1,
      "a map request names its surface (si), and its charts and tags say which surface they are")
send({"t": "map", "cx1": 0, "cy1": 0, "cx2": 0, "cy2": 0, "res": 32, "si": 99})
tick(2)
c00 = [m for m in of_type(take(), "chart") if (m["cx"], m["cy"]) == (0, 0)]
check(c00 and c00[0]["si"] == 1, "an unknown surface falls back to the character's")
# Remote building: ghosts only where the map is charted, as in the game.
send({"t": "build", "item": "assembling-machine-1", "x": 5000 * 256, "y": 5000 * 256, "d": 0, "ghost": 1})
tick(1)
msgs = take()
check(any("uncharted" in m["text"] for m in of_type(msgs, "msg")), "a ghost far away on uncharted ground is refused")

# --- trains: stops, train state, schedules, wagons --------------------------------------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
px, py = g.storage.f3d.puppet.position.x, g.storage.f3d.puppet.position.y
stop = spawn("train-stop", px + 3, py + 3, force="player", backer_name="Iron")
stop.color = lua.table_from({"r": 1, "g": 0.5, "b": 0, "a": 1})
F["raise"]("script_raised_built", lua.table_from({"entity": stop}))
tick(1)
adds = [m["e"] for m in of_type(take(), "add") if m["e"][0] == stop.unit_number]
check(adds and adds[0][5].get("n") == "Iron", f"a train stop's record has its name: {adds}")
check(adds and adds[0][5].get("col") == [255, 128, 0], f"and the colour given to it, 0-255 (H21): {adds}")
stop.color = lua.table_from({"r": 0, "g": 0, "b": 1, "a": 1})
F["raise"]("on_entity_color_changed", lua.table_from({"entity": stop}))
tick(1)
upds = [m["e"] for m in of_type(take(), "upd") if m["e"][0] == stop.unit_number]
check(upds and upds[0][5].get("col") == [0, 0, 255], f"a repainted stop sends its new colour (H21): {upds}")
loco2 = spawn("locomotive", px + 6, py + 1, force="player")
wagon = spawn("cargo-wagon", px + 6, py + 8, force="player")
rail = spawn("straight-rail", px + 20, py, force="player")
train = F.couple(loco2, wagon)
td = F.train_data[train]
td.state = g.defines.train_state.wait_station
td.station = stop
td.path_end_stop = stop
td.speed = 0.25
tick(31)  # trains are looked at once every 30 ticks, on a phase of their own
tr = [r for m in of_type(take(), "tr") for r in m["l"] if r[0] == train.id]
check(tr and tr[-1] == [train.id, "wait_station", 0, 250, stop.unit_number, "Iron", [loco2.unit_number, wagon.unit_number]],
      f"tr: a train's state, speed, stop, destination and carriages: {tr[-1:]}")

# D11: the map draws trains live; the client asks with `mtr` while a map is open.
send({"t": "mtr"})
tick(1)
mtr = of_type(take(), "mtr")
cars = mtr[-1]["l"] if mtr else []
check(mtr and mtr[-1]["parts"] == 1 and len(cars) == 12 and cars[0] == fixed(px + 6) and cars[1] == fixed(py + 1)
      and cars[3] > cars[4] > 0 and cars[5] == 0xEB1200 and cars[11] == 0x9A9A9A,
      f"mtr: each carriage's place, turn, size and map colour: {mtr[-1:]}")
send({"t": "mtr"})
tick(1)
check(not of_type(take(), "mtr"), "mtr: asks closer together than a third of a second are ignored")
# D12: only what radars (or the character) see: a train far away shows once a radar covers it, and
# the first part lists the working radars (cov) so the map dims the rest.
far_loco = spawn("locomotive", px + 400, py + 1, force="player")
tick(25)
send({"t": "mtr"})
tick(1)
m1 = of_type(take(), "mtr")
far_radar = spawn("radar", px + 420, py + 20, force="player")
F["raise"]("script_raised_built", lua.table_from({"entity": far_radar}))
tick(301)
send({"t": "mtr"})
tick(1)
m2 = of_type(take(), "mtr")
fx_far = fixed(px + 400)
check(m1 and fx_far not in m1[-1]["l"][0::6] and m1[-1].get("cov") in ([], {}),
      f"mtr: a train no radar covers isn't sent, and no radars means an empty cov: {m1[-1:]}")
rcx, rcy = math.floor((px + 420) / 32), math.floor((py + 20) / 32)
check(m2 and fx_far in m2[-1]["l"][0::6] and m2[-1].get("cov") == [rcx, rcy, 3],
      f"mtr: a working radar's chunks show their trains, and cov lists it: {m2[-1:]}")
# H13: the map's logistic layer shows every roboport on the surface (`mrp`), read from the force's
# logistic networks' cells rather than the charts the client loaded; a personal roboport's cell isn't one.
rp_near = spawn("roboport", px + 30, py + 30, force="player")
rp_far = spawn("roboport", px + 900, py - 700, force="player")
F.lnets = lua.table_from({"nauvis": lua.table_from([
    F.make_network(3, lua.table_from([0, 0, 0, 0]), lua.table(),
                   lua.table_from([F.make_cell(rp_near, 25, 55), F.make_cell(rp_far, 25, 55)])),
    F.make_network(4, lua.table_from([0, 0, 0, 0]), lua.table(), lua.table_from([F.make_cell(far_loco, 0, 10)]))])})
send({"t": "mrp", "q": 5})
tick(2)
rp = of_type(take(), "mrp")
check(rp and rp[-1].get("last") == 1 and rp[-1].get("q") == 5 and rp[-1].get("si") == 1
      and rp[-1].get("l") == [fixed(px + 30), fixed(py + 30), fixed(25), fixed(55), fixed(px + 900), fixed(py - 700), fixed(25), fixed(55)],
      f"mrp: every roboport of the surface's networks with its logistic and construction radius: {rp[-1:]}")
send({"t": "mrp", "q": 6})
tick(2)
check(not of_type(take(), "mrp"), "mrp: asks within a second for the same surface are ignored")
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})  # keep-alive: the waits here add up past the timeout
# Ground in a roboport's construction area counts as seen, like a radar's (H13): the map's trains
# there, the remote view's movers and buildings to open; a mobile cell (a personal roboport) doesn't.
# Chunks are seen by their centres: these are chunk centres inside (in_x, in_x2) and past (out_x) the
# far roboport's construction square (55 tiles round px + 900, py - 700).
rx, ry = px + 900, py - 700
mid_y = math.floor(ry / 32) * 32 + 16
in_x, in_x2 = math.floor((rx + 30) / 32) * 32 + 16, math.floor((rx - 30) / 32) * 32 + 16
out_x = math.floor((rx + 90) / 32) * 32 + 16
rp_loco = spawn("locomotive", rx, ry + 10, force="player")
mobile_car = spawn("car", px - 900, py + 700, force="player")
mobile_loco = spawn("locomotive", px - 900, py + 690, force="player")
F.lnets["nauvis"][3] = F.make_network(5, lua.table_from([0, 0, 0, 0]), lua.table(),
                                      lua.table_from([F.make_cell(mobile_car, 15, 30)]))
tick(21)
send({"t": "mtr"})
tick(1)
mt = of_type(take(), "mtr")
mt_x = mt[-1]["l"][0::6] if mt else []
check(mt and fixed(rx) in mt_x and fixed(px - 900) not in mt_x,
      f"mtr: a train in a roboport's construction area is shown, one by a personal roboport isn't: {mt_x}")
rp_asm = spawn("assembling-machine-1", in_x + 0.5, mid_y + 0.5, force="player")
far_asm2 = spawn("assembling-machine-1", out_x + 0.5, mid_y + 0.5, force="player")
send(dict(open_cmd(rp_asm), rv=1))
tick(2)
check(bool(guis(take(), rp_asm)), "rv: a building in a roboport's construction area opens from the remote view (D10)")
send(dict(open_cmd(far_asm2), rv=1))
tick(2)
check(not guis(take(), far_asm2), "rv: one past the construction area doesn't")
send({"t": "close"})
rp_car = spawn("car", in_x2, mid_y)
past_car = spawn("car", out_x, mid_y)
send({"t": "focus", "x": fixed(rx), "y": fixed(ry), "r": 128, "rv": 1})
tick(61)
rp_units = {rec[0] for rec in decode_records(last_frame(take(), "mv"))}
check(rp_car.unit_number in rp_units and past_car.unit_number not in rp_units,
      f"remote view: a mover in a roboport's construction area is sent, one past it isn't: {sorted(rp_units)}")
send({"t": "focus", "x": fixed(px), "y": fixed(py), "r": 32})
tick(2)
take()
for e in (rp_loco, mobile_car, mobile_loco, rp_asm, far_asm2, rp_car, past_car):
    e.destroy()
tick(91)  # 180 ticks in all here: the checks further on wait for ticks on a phase of their own
F.lnets = lua.table()
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})  # keep-alive
send({"t": "mrp", "q": 7})
tick(2)
rp = of_type(take(), "mrp")
check(rp and rp[-1].get("q") == 7 and rp[-1].get("last") == 1 and rp[-1].get("l") in ([], {}),
      f"mrp: no networks, an empty last part: {rp[-1:]}")
# H23: switching the map to a planet centres on the force's landing pad there (`lpad`).
pad = spawn("cargo-landing-pad", px + 60, py - 40, force="player")
F["raise"]("script_raised_built", lua.table_from({"entity": pad}))
send({"t": "lpad", "si": 1, "q": 11})
tick(2)
lp = of_type(take(), "lpad")
check(lp and lp[-1].get("q") == 11 and lp[-1].get("si") == 1 and lp[-1].get("x") == fixed(px + 60) and lp[-1].get("y") == fixed(py - 40),
      f"lpad: the landing pad's position on that surface: {lp[-1:]}")
send({"t": "lpad", "si": 999, "q": 12})
tick(2)
lp = of_type(take(), "lpad")
check(lp and lp[-1].get("q") == 12 and "x" not in lp[-1], f"lpad: no such surface, no position: {lp[-1:]}")
pad.destroy()
# The 3D remote view (focus rv = 1) sends moving things only where radars or the character see,
# and `cov` about once a second; the normal view sends everything.
seen_car = spawn("car", px + 450, py + 30)  # the radar at px + 420 reveals 3 chunks round its own
unseen_car = spawn("car", px + 555, py + 30)
send({"t": "focus", "x": fixed(px + 500), "y": fixed(py), "r": 64, "rv": 1})
tick(61)
rv_msgs = take()
rv_units = {rec[0] for rec in decode_records(last_frame(rv_msgs, "mv"))}
covs = of_type(rv_msgs, "cov")
check(seen_car.unit_number in rv_units and unseen_car.unit_number not in rv_units,
      f"remote view: a mover a radar sees is sent, one no radar sees isn't: {sorted(rv_units)}")
check(covs and covs[-1]["l"] == [rcx, rcy, 3] and covs[-1]["x"] == fixed(px) and covs[-1]["cr"] == 96 and covs[-1]["si"] == 1,
      f"remote view: cov lists the radars and the character's place and radius: {covs[-1:]}")
# Multiplayer: the filter keeps radars' statuses a second (module-local), which suits what is sent;
# belt items' rounds keep the belts they found in storage, so they ask for the game as it is now.
map_mod = g.package.loaded["scripts.map"]
rv_belt = spawn("transport-belt", px + 505.5, py + 0.5, force="player", direction=4)
F.put_on_belt(rv_belt, 1, "iron-plate", 0.5, 6101)


def bi_uids(msgs):
    out = set()
    for m in of_type(msgs, "bi"):
        l, prev = m["l"], [0, 0, 0, 0]
        for i in range(0, len(l), 4):
            prev = [a + b for a, b in zip(prev, l[i:i + 4])] if m.get("z") else l[i:i + 4]
            out.add(prev[0])
    return out


tick(30)
before_off = bi_uids(take())
far_radar.status = g.defines.entity_status.no_power
tick(1)
exact_now = map_mod.view_filter(True)(px + 505, py)
tick(18)
off_msgs = take()
last_k = max((m["k"] for m in of_type(off_msgs, "bi")), default=None)
# (The first update after carries an item it no longer reads on once, where it would be.)
after_off = bi_uids([m for m in off_msgs if m.get("k") == last_k])
far_radar.status = g.defines.entity_status.working
check(6101 in before_off and exact_now is False and last_k is not None and 6101 not in after_off,
      f"remote view: belt items' rounds follow the radar's status as it is now (exact filter): before {6101 in before_off}, "
      f"exact {exact_now}, after {6101 in after_off}")
rv_belt.destroy()
send({"t": "focus", "x": fixed(px + 500), "y": fixed(py), "r": 64})
tick(61)
plain_msgs = take()
plain_units = {rec[0] for rec in decode_records(last_frame(plain_msgs, "mv"))}
check({seen_car.unit_number, unseen_car.unit_number} <= plain_units and not of_type(plain_msgs, "cov"),
      f"outside the remote view every mover is sent and no cov: {sorted(plain_units)}")
send({"t": "focus", "x": fixed(px), "y": fixed(py), "r": 32, "rv": 1})
tick(4)
near_units = {rec[0] for rec in decode_records(last_frame(take(), "mv"))}
check({loco2.unit_number, wagon.unit_number} <= near_units,
      f"remote view round the character: nothing is left out (the train beside it): {sorted(near_units)}")
send({"t": "focus", "x": fixed(px), "y": fixed(py), "r": 32})
seen_car.destroy()
unseen_car.destroy()
far_loco.destroy()
# The radars' coverage is read where a module-local cache decides (radar_coverage), so reading it
# leaves storage alone: a gone radar stays listed until M.tick prunes the lists on a tick of its own
# (checked at the end). A peer joining mid-game, its cache empty, would otherwise change storage.
far_radar_unit = far_radar.unit_number
far_radar.destroy()
radar_list = g.storage.f3d_radars[1].list
g.package.loaded["scripts.map"].covered(puppet.surface, puppet.force, lua.table_from({"x": px + 420, "y": py + 20}))
check(radar_list[far_radar_unit] is not None, "reading the radars' coverage leaves a gone radar in storage")

send(open_cmd(loco2))
tick(2)
gui = guis(take(), loco2)
check(gui and gui[-1]["kind"] == "train" and gui[-1]["tr"]["id"] == train.id and gui[-1]["tr"]["station"] == "Iron"
      and gui[-1]["tr"]["sched"]["records"] in ([], {}), f"a locomotive opens as a train with an empty schedule: {gui[-1:]}")
records = [{"station": "Iron", "wait_conditions": [{"type": "time", "compare_type": "or", "ticks": 300}]},
           {"rail": [fixed(px + 20), fixed(py)], "temporary": True}]
send({"t": "set_schedule", "u": loco2.unit_number, "records": records})
send({"t": "train_go", "u": loco2.unit_number, "i": 2})
send({"t": "train_mode", "u": loco2.unit_number, "auto": 0})
tick(2)
gui = guis(take(), loco2)
sched = gui[-1]["tr"]["sched"] if gui else {}
check(sched.get("records") == records and sched.get("current") == 2,
      f"set_schedule and train_go: records (a temporary stop's rail as a position) and the current one: {sched}")
check(train.manual_mode is True and gui[-1]["tr"]["manual"] == 1, "train_mode 0 is manual")
send({"t": "train_mode", "u": loco2.unit_number, "auto": 1})
send({"t": "set_schedule", "u": loco2.unit_number, "records": [{"wait_conditions": []}]})
send({"t": "set_stop", "u": loco2.unit_number, "name": "x"})
tick(2)
said = texts(take())
check(train.manual_mode is False, "train_mode 1 is automatic")
interrupts = [{"name": "Refuel", "conditions": [{"type": "fuel_item_count_any", "compare_type": "and",
               "condition": {"first_signal": {"type": "item", "name": "coal"}, "comparator": "<", "constant": 5}}],
               "targets": [{"station": "Iron", "wait_conditions": [{"type": "inactivity", "compare_type": "and", "ticks": 120}]}],
               "inside_interrupt": False}]
send({"t": "set_interrupts", "u": loco2.unit_number, "interrupts": interrupts})
send({"t": "train_temp", "u": loco2.unit_number, "station": "Iron"})
tick(2)
gui = guis(take(), loco2)
tri = gui[-1]["tr"] if gui else {}
sched = tri.get("sched", {})
check(sched.get("interrupts") == interrupts, f"set_interrupts: the interrupts come back in the same shape: {sched.get('interrupts')}")
check(len(sched.get("records", [])) == 3 and sched["records"][sched["current"] - 1].get("temporary") is True
      and sched["records"][sched["current"] - 1]["station"] == "Iron", f"train_temp: a temporary stop after the current one, and it goes there: {sched}")
check(tri.get("stops") == ["Iron"] and tri.get("pos") == [fixed(loco2.position.x), fixed(loco2.position.y)] and tri.get("fuel") in ([], {}),
      f"a train's screen lists the force's stops, the front's position and the fuel: {tri}")
send({"t": "trains_list"})
tick(1)
got = take()
trl = [r for m in of_type(got, "trl") for r in m["l"]]
mine = [r for r in trl if r[0] == train.id]
check(mine and mine[0][3] == "Iron" and mine[0][5] == 2 and mine[0][6] == loco2.unit_number, f"trains_list: every train of the force (trl): {trl}")
send({"t": "train_mode_id", "id": train.id, "auto": 0})
tick(1)
check(train.manual_mode is True and of_type(take(), "trl"), "train_mode_id switches a train from the overview")
# Inputs: a burst of switches lists the trains once (queued as trains_list), not once a packet.
for i in range(40):
    send({"t": "train_mode_id", "id": train.id, "auto": i % 2})
tick(1)
lists = [m for m in of_type(take(), "trl") if m["part"] == 1]
check(len(lists) == 1, f"inputs: 40 train_mode_id in a tick answer with one trains overview, not 40: {len(lists)}")
# Train groups: "Change train group" joins one (gc: trains in it, groups: the force's), Ctrl renames them all.
other = spawn("locomotive", px - 30, py + 30, force="player")
other.train.group = "Copper"
send({"t": "set_train_group", "u": loco2.unit_number, "g": "Copper"})
tick(2)
gui = guis(take(), loco2)
tri = gui[-1]["tr"] if gui else {}
check(train.group == "Copper" and tri.get("sched", {}).get("group") == "Copper" and tri.get("gc") == 2 and ["Copper", 2] in tri.get("groups", []),
      f"set_train_group: the train joins the group; gc counts its trains: {tri.get('gc')} {tri.get('groups')}")
send({"t": "set_train_group", "u": loco2.unit_number, "g": "Copper ore", "all": 1})
tick(2)
gui = guis(take(), loco2)
tri = gui[-1]["tr"] if gui else {}
check(train.group == "Copper ore" and other.train.group == "Copper ore" and ["Copper ore", 2] in tri.get("groups", [])
      and not any(g[0] == "Copper" for g in tri.get("groups", [])),
      f"and with all 1 renames the whole group: {tri.get('groups')}")
send({"t": "set_train_group", "u": loco2.unit_number, "g": ""})
tick(2)
gui = guis(take(), loco2)
check(train.group == "" and gui and gui[-1]["tr"].get("gc") is None, "an empty name leaves the group")
other.destroy()
send({"t": "train_mode_id", "id": train.id, "auto": 1})
tick(1)
take()
check(any(t.startswith("Can't set the schedule") for t in said) and "That isn't a train stop" in said,
      f"a bad schedule and a stop command on a train are refused: {said}")

F.inventories[wagon].cargo.insert(lua.table_from({"name": "iron-plate", "count": 80}))
send(open_cmd(wagon))
tick(2)
gui = guis(take(), wagon)
check(gui and gui[-1]["kind"] == "train" and gui[-1]["inv"].get("cargo") == [["iron-plate", 80]] and len(gui[-1]["slots"]["cargo"]) == 40,
      f"a cargo wagon shows its cargo: {gui[-1:]}")
check(gui and gui[-1]["tr"].get("cargo") == [["iron-plate", 80]], "and the whole train's cargo")

send(open_cmd(stop))
tick(2)
gui = guis(take(), stop)
st = gui[-1]["stop"] if gui else {}
check(gui and gui[-1]["kind"] == "stop" and st.get("name") == "Iron" and st.get("limit") == -1 and st.get("count") == 0
      and st.get("pri") == 50 and st.get("cb", {}).get("wired") == 0 and st.get("cb", {}).get("send") == 1, f"a train stop's screen (send to train is on by default): {gui[-1:]}")
send({"t": "set_stop", "u": stop.unit_number, "pri": 80, "cb": {"en": 1, "cond": {"first_signal": {"type": "item", "name": "iron-plate"},
      "comparator": ">", "constant": 10}, "limit": 1, "limit_sig": {"type": "virtual", "name": "signal-L"}, "read": 1}})
tick(2)
st = guis(take(), stop)[-1]["stop"]
cb = st["cb"]
check(stop.train_stop_priority == 80 and st["pri"] == 80 and cb["en"] == 1 and cb["cond"]["constant"] == 10
      and cb["cond"]["first_signal"]["name"] == "iron-plate" and cb["limit"] == 1 and cb["limit_sig"]["name"] == "signal-L" and cb["read"] == 1,
      f"set_stop sets the priority and the circuit settings: {st}")
send({"t": "set_stop", "u": stop.unit_number, "name": "Copper", "limit": 2})
tick(2)
msgs = take()
gui = guis(msgs, stop)
upds = [m["e"] for m in of_type(msgs, "upd") if m["e"][0] == stop.unit_number]
check(stop.backer_name == "Copper" and stop.trains_limit == 2 and gui and gui[-1]["stop"]["limit"] == 2, "set_stop renames and limits")
check(upds and upds[-1][5].get("n") == "Copper", "and the stop's record follows")
send({"t": "set_stop", "u": stop.unit_number, "limit": -1})
tick(2)
check(stop.trains_limit is None, "limit -1 removes the limit")
stop.trains_limit = 4294967295  # how 2.1 reads a stop without a limit
tick(31)
gui = guis(take(), stop)
check(gui and gui[-1]["stop"]["limit"] == -1, f"2.1's no-limit value (uint32 max) is sent as -1: {gui[-1:]}")
stop.trains_limit = None
F["raise"]("on_entity_renamed", lua.table_from({"entity": stop}))
tick(1)
check([m for m in of_type(take(), "upd") if m["e"][0] == stop.unit_number], "a rename in the game updates the record")
send({"t": "close"})
for e in (stop, loco2, wagon, rail):
    e.destroy()
tick(2)
take()

# --- network data: pipe connections, unplugged machines, heat, wires added later --------------------
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
p1 = spawn("pipe", 20.5, 25.5, force="player")
F["raise"]("script_raised_built", lua.table_from({"entity": p1}))
p2 = spawn("pipe", 21.5, 25.5, force="player")
F["raise"]("script_raised_built", lua.table_from({"entity": p2}))
tick(1)
msgs = take()
p2_add = [m["e"] for m in of_type(msgs, "add") if m["e"][0] == p2.unit_number]
p1_upd = [m["e"] for m in of_type(msgs, "upd") if m["e"][0] == p1.unit_number]
check(p2_add and p2_add[0][5].get("pc") == 8, f"a pipe's record says which sides connect (8 = west): {p2_add}")
check(p1_upd and p1_upd[-1][5].get("pc") == 2, f"building a pipe updates the pipe it joins (2 = east): {p1_upd}")
F["raise"]("script_raised_destroy", lua.table_from({"entity": p2}))
p2.destroy()
tick(2)
p1_upd = [m["e"] for m in of_type(take(), "upd") if m["e"][0] == p1.unit_number]
check(p1_upd and p1_upd[-1][5].get("pc") == 0, f"and removing it updates it again: {p1_upd}")

lamp2 = spawn("small-lamp", 22.5, 27.5, force="player")
lamp2.status = g.defines.entity_status.not_plugged_in_electric_network
# 2.1 says no_power for a consumer out of reach of every pole; it has no electric network then.
lamp3 = spawn("small-lamp", 21.5, 27.5, force="player")
lamp3.status = g.defines.entity_status.no_power
lamp3.electric_network_id = None
hot = spawn("heat-pipe", 12.5, 12.5, force="player", temperature=512.4)
# (The whole square's look every half second, as before the 0.2.1 hotfix: /f3d-perf wire_strips off. The
# strips are checked at the end.)
g.storage.f3d_perf = lua.table_from({"wire_strips": False})
pa = spawn("small-electric-pole", 24.5, 28.5, force="player")
pb = spawn("small-electric-pole", 27.5, 28.5, force="player")
for e in (pa, pb):
    F["raise"]("script_raised_built", lua.table_from({"entity": e}))
tick(1)
take()
while g.game.tick % 60:
    tick(1)
msgs = take()
pw = [v for m in of_type(msgs, "pw") for v in m["l"]]
check([lamp2.unit_number, 2] in [pw[i:i + 2] for i in range(0, len(pw), 2)], f"pw: 2 for a machine not connected to any pole: {pw}")
check([lamp3.unit_number, 2] in [pw[i:i + 2] for i in range(0, len(pw), 2)], f"pw: 2 for no_power without an electric network (2.1): {pw}")
ht = [v for m in of_type(msgs, "ht") for v in m["l"]]
check(ht == [hot.unit_number, 512], f"ht: a heat pipe's temperature: {ht}")
F.connect(pa, pb, g.defines.wire_type.copper)
tick(31)
upds = {m["e"][0]: m["e"] for m in of_type(take(), "upd")}
check(upds.get(pa.unit_number, [0] * 6)[5].get("w") == [pb.unit_number] and pb.unit_number in upds,
      f"a wire added between two existing poles updates both within half a second: {upds}")
g.storage.f3d_perf = None
for e in (p1, lamp2, lamp3, hot, pa, pb):
    e.destroy()
tick(2)
take()

# --- ghosts of fluid entities: their fk / fo, and what joins them (GP1) -----------------------------------
# A pipe-to-ground ghost facing north at (gx, gy), in free ground in the chunk the client watches (chunk 0, 0, where
# the pipes above are). Its ghosts' records come as add / upd like the real one's, matched by prototype and
# position (a ghost has no unit number here).
gx, gy = 8.5, 22.5


def ghost_recs(msgs, kind, x, y):
    return [m["e"] for m in of_type(msgs, kind) if m["e"][1] == eid["entity-ghost"] and m["e"][2:4] == [fixed(x), fixed(y)]]


def ghost_ends(rec):
    return rec[5] if len(rec) > 5 else {}


ghost_ptg = spawn("entity-ghost", gx, gy, force="player", inner_name="pipe-to-ground", direction=0)
F["raise"]("script_raised_built", lua.table_from({"entity": ghost_ptg}))
tick(2)
adds = ghost_recs(take(), "add", gx, gy)
check(adds and ghost_ends(adds[0]).get("fo") == [0, fixed(-1)] and "fk" not in ghost_ends(adds[0]),
      f"GP1: a lone pipe-to-ground ghost facing north has fo at its north neighbour and no fk: {adds}")
# A real pipe built on its open side joins it: the ghost is sent again with fk there and no fo.
p_n = spawn("pipe", gx, gy - 1, force="player")
F["raise"]("script_raised_built", lua.table_from({"entity": p_n}))
tick(2)
upds = ghost_recs(take(), "upd", gx, gy)
check(upds and ghost_ends(upds[-1]).get("fk") == [0, fixed(-1)] and "fo" not in ghost_ends(upds[-1]),
      f"GP1: a pipe built on the ghost's open side updates it with fk and no fo: {upds}")
# The pipe removed: the ghost's open end is back.
F["raise"]("script_raised_destroy", lua.table_from({"entity": p_n}))
p_n.destroy()
tick(2)
upds = ghost_recs(take(), "upd", gx, gy)
check(upds and ghost_ends(upds[-1]).get("fo") == [0, fixed(-1)] and "fk" not in ghost_ends(upds[-1]),
      f"GP1: the pipe removed updates the ghost with fo again: {upds}")
# A second pipe-to-ground ghost facing it (south, at the first's north): both are joined.
ghost_b = spawn("entity-ghost", gx, gy - 1, force="player", inner_name="pipe-to-ground", direction=8)
F["raise"]("script_raised_built", lua.table_from({"entity": ghost_b}))
tick(2)
msgs = take()
first_upd = ghost_recs(msgs, "upd", gx, gy)
second_add = ghost_recs(msgs, "add", gx, gy - 1)
check(first_upd and ghost_ends(first_upd[-1]).get("fk") == [0, fixed(-1)] and "fo" not in ghost_ends(first_upd[-1])
      and second_add and ghost_ends(second_add[0]).get("fk") == [0, fixed(1)],
      f"GP1: two facing pipe-to-ground ghosts both say fk: {first_upd} {second_add}")
# The second removed by the client's deconstruct command (a decon over its tile): the first is sent with fo.
send({"t": "decon", "i": 0, "x1": fixed(gx - 0.4), "y1": fixed(gy - 1.4), "x2": fixed(gx + 0.4), "y2": fixed(gy - 0.6)})
tick(2)
msgs = take()
upds = ghost_recs(msgs, "upd", gx, gy)
check(not ghost_b.valid and upds and ghost_ends(upds[-1]).get("fo") == [0, fixed(-1)] and "fk" not in ghost_ends(upds[-1]),
      f"GP1: a ghost removed by the client's deconstruct command updates the other with fo: {upds}")
# The same pair again, the second removed through on_pre_ghost_deconstructed (a player's planner).
ghost_b = spawn("entity-ghost", gx, gy - 1, force="player", inner_name="pipe-to-ground", direction=8)
F["raise"]("script_raised_built", lua.table_from({"entity": ghost_b}))
tick(2)
take()
F["raise"]("on_pre_ghost_deconstructed", lua.table_from({"ghost": ghost_b}))
ghost_b.destroy()
tick(2)
upds = ghost_recs(take(), "upd", gx, gy)
check(upds and ghost_ends(upds[-1]).get("fo") == [0, fixed(-1)] and "fk" not in ghost_ends(upds[-1]),
      f"GP1: on_pre_ghost_deconstructed updates the other ghost with fo: {upds}")
# Ghosts with no fk or fo at all: a plain pipe's (pc is for real pipes only), and a chest's.
ghost_plain = spawn("entity-ghost", gx + 3, gy, force="player", inner_name="pipe", direction=0)
ghost_chest = spawn("entity-ghost", gx + 5, gy, force="player", inner_name="wooden-chest", direction=0)
for e in (ghost_plain, ghost_chest):
    F["raise"]("script_raised_built", lua.table_from({"entity": e}))
tick(2)
msgs = take()
plain_rec = ghost_recs(msgs, "add", gx + 3, gy)
chest_rec = ghost_recs(msgs, "add", gx + 5, gy)
check(plain_rec and chest_rec and not ({"fk", "fo"} & set(ghost_ends(plain_rec[0]))) and not ({"fk", "fo"} & set(ghost_ends(chest_rec[0]))),
      f"GP1: a plain pipe's ghost and a chest's ghost have neither fk nor fo: {plain_rec} {chest_rec}")
for e in (ghost_ptg, ghost_plain, ghost_chest):
    e.destroy()
tick(2)
take()

# --- ghosts' upkeep: plain pipes' ghosts, a deconstruct that leaves a ghost, building over one, tanks and pumps ----
# Twenty plain pipe ghosts in a row, built in one tick: they are sent as adds, and each is sent again at most once (their
# pc changes as they join; one look for the whole tick sends each neighbour once, JS1).
row = [spawn("entity-ghost", 1.5 + i, 30.5, force="player", inner_name="pipe", direction=0) for i in range(20)]
for e in row:
    F["raise"]("script_raised_built", lua.table_from({"entity": e}))
tick(2)
msgs = take()
row_adds = [m["e"] for m in of_type(msgs, "add") if len(m["e"]) > 5 and m["e"][1] == eid["entity-ghost"] and m["e"][5].get("gh") == eid["pipe"]]
row_upds = [m["e"] for m in of_type(msgs, "upd") if m["e"][1] == eid["entity-ghost"]]
check(len(row_adds) == 20 and len(row_upds) <= 20 and len({u[0] for u in row_upds}) == len(row_upds),
      f"GP1/JS1: 20 pipe ghosts built in one tick: {len(row_adds)} adds, {len(row_upds)} upd, at most one each")
for e in row:
    e.destroy()
tick(2)
take()

# A deconstruct that leaves a fluid ghost standing queues nothing (its neighbours have no reason to be looked at). The
# fake's deconstruct area removes every ghost in it, so this calls tracker.deconstructing directly, with an action that
# removes nothing; with one that removes the ghost, one neighbour look is queued.
stays = spawn("entity-ghost", 4.5, 16.5, force="player", inner_name="pipe-to-ground", direction=0)
F["raise"]("script_raised_built", lua.table_from({"entity": stays}))
tick(2)
take()
trk = g.package.loaded["scripts.tracker"]
dec_area = lua.table_from([[4.0, 15.0], [5.0, 17.0]], recursive=True)
trk.deconstructing(F.surface, dec_area, g.game.forces.player, lua.eval("function() end"))
queued_standing = lua.eval("function() return #storage.f3d.pipe_refresh end")()
check(queued_standing == 0 and stays.valid, f"GP1: a deconstruct that leaves a fluid ghost queues no neighbour look: {queued_standing}")
trk.deconstructing(F.surface, dec_area, g.game.forces.player, lambda: stays.destroy())
queued_removed = lua.eval("function() return #storage.f3d.pipe_refresh end")()
check(not stays.valid and queued_removed == 1, f"GP1: the same deconstruct removing the ghost queues one look: {queued_removed}")
tick(2)
take()

# Building a chest over the joined end of a pair of pipe-to-ground ghosts: the other ghost says fo again.
joined_a = spawn("entity-ghost", 6.5, 1.5, force="player", inner_name="pipe-to-ground", direction=0)
joined_b = spawn("entity-ghost", 6.5, 0.5, force="player", inner_name="pipe-to-ground", direction=8)
for e in (joined_a, joined_b):
    F["raise"]("script_raised_built", lua.table_from({"entity": e}))
tick(2)
take()
puppet.insert(lua.table_from({"name": "wooden-chest", "count": 1}))
send({"t": "build", "item": "wooden-chest", "x": 6 * 256 + 128, "y": 0 * 256 + 128, "d": 0})
tick(2)
msgs = take()
joined_upd = ghost_recs(msgs, "upd", 6.5, 1.5)
check(not joined_b.valid and joined_upd and ghost_ends(joined_upd[-1]).get("fo") == [0, fixed(-1)]
      and "fk" not in ghost_ends(joined_upd[-1]),
      f"GP1: a real build over a fluid ghost makes the ghost joined to it say fo again: {joined_upd}")
for e in [x for x in F.surface.entities.values() if x.name == "wooden-chest" and x.position.x == 6.5 and x.position.y == 0.5]:
    e.destroy()
joined_a.destroy()
tick(2)
take()

# A storage tank's and an offshore pump's ghosts carry fo for their open ends, as their prototypes list them: a tank
# has four ordinary connections (2 tiles out from its centre), a pump one (1.5 tiles out, north).
tank_ghost = spawn("entity-ghost", 16.5, 12.5, force="player", inner_name="storage-tank", direction=0)
pump_ghost = spawn("entity-ghost", 24.5, 14.0, force="player", inner_name="offshore-pump", direction=0)
for e in (tank_ghost, pump_ghost):
    F["raise"]("script_raised_built", lua.table_from({"entity": e}))
tick(2)
msgs = take()
tank_rec = ghost_recs(msgs, "add", 16.5, 12.5)
pump_rec = ghost_recs(msgs, "add", 24.5, 14.0)
tank_fo = ghost_ends(tank_rec[0]).get("fo", []) if tank_rec else []
tank_ends = set(zip(tank_fo[0::2], tank_fo[1::2]))
check(tank_ends == {(0, fixed(-2)), (fixed(2), 0), (0, fixed(2)), (fixed(-2), 0)} and "fk" not in ghost_ends(tank_rec[0]),
      f"GP1: a storage tank's ghost has fo at its four connections: {tank_rec}")
check(pump_rec and ghost_ends(pump_rec[0]).get("fo") == [0, fixed(-1.5)] and "fk" not in ghost_ends(pump_rec[0]),
      f"GP1: an offshore pump's ghost has fo at its north connection: {pump_rec}")
for e in (tank_ghost, pump_ghost):
    e.destroy()
tick(2)
take()

# --- joined sides (JS1): jn on walls, gates and heat pipes, pc on pipe ghosts ----------------------------------------
# The region x 16..32, y 8..32 of chunk (0, 0) is cleared first; everything below is built in it. A record is matched
# by its prototype id and position (a ghost's by the prototype it stands for, gh).
for e in list(F.surface.entities.values()):
    if e.valid and e.type != "character" and 16 <= e.position.x < 32 and 8 <= e.position.y < 32:
        e.destroy()
tick(2)
take()


def joined_recs(msgs, kinds, name, x, y, ghost=False):
    """The records sent with a kind in `kinds` for the entity `name` at (x, y), in order; a ghost's are those of ghosts of it."""
    out = []
    for m in msgs:
        e = m.get("e")
        if m.get("t") not in kinds or not e or e[2:4] != [fixed(x), fixed(y)]:
            continue
        if ghost and e[1] == eid["entity-ghost"] and len(e) > 5 and e[5].get("gh") == eid[name]:
            out.append(e)
        elif not ghost and e[1] == eid[name]:
            out.append(e)
    return out


def jn_of(rec):
    return rec[5].get("jn", 0) if len(rec) > 5 else 0


def raise_built(ent):
    F["raise"]("script_raised_built", lua.table_from({"entity": ent}))


# A lone wall has no jn. A wall with a wall east and a gate facing east west of it: 2 + 128 (a gate's bit is 16 times
# its side's); removing the east wall sends it again with 128.
lone = spawn("stone-wall", 21.5, 11.5, force="player")
raise_built(lone)
tick(2)
lone_recs = joined_recs(take(), ("add",), "stone-wall", 21.5, 11.5)
check(lone_recs and jn_of(lone_recs[-1]) == 0, f"JS1: a lone wall has no jn: {lone_recs}")
subject = spawn("stone-wall", 24.5, 12.5, force="player")
raise_built(subject)
tick(2)
take()
gate_w = spawn("gate", 23.5, 12.5, force="player", direction=4)
raise_built(gate_w)
tick(2)
take()
east = spawn("stone-wall", 25.5, 12.5, force="player")
raise_built(east)
tick(2)
msgs = take()
subj = joined_recs(msgs, ("add", "upd"), "stone-wall", 24.5, 12.5)
check(subj and jn_of(subj[-1]) == 2 + 128, f"JS1: a wall with a wall east and a gate facing east west of it: jn 130: {subj}")
F["raise"]("script_raised_destroy", lua.table_from({"entity": east}))
east.destroy()
tick(2)
subj = joined_recs(take(), ("upd",), "stone-wall", 24.5, 12.5)
check(subj and jn_of(subj[-1]) == 128, f"JS1: removing the east wall re-sends the wall with jn 128: {subj}")

# A gate facing north between a wall to its north and one to its south: jn 1 + 4, none of its own (its flat sides are
# its own line's neighbours only, so a wall there isn't joined).
gate_n = spawn("gate", 28.5, 12.5, force="player", direction=0)
raise_built(gate_n)
tick(2)
take()
for y in (11.5, 13.5):
    raise_built(spawn("stone-wall", 28.5, y, force="player"))
tick(2)
gn = joined_recs(take(), ("add", "upd"), "gate", 28.5, 12.5)
check(gn and jn_of(gn[-1]) == 1 + 4, f"JS1: a gate facing north between two walls: jn 5: {gn}")

# A ghost wall beside a real wall: each has the other's side (the ghost says east, 2; the real wall west, 8).
gw = spawn("entity-ghost", 22.5, 16.5, force="player", inner_name="stone-wall", direction=0)
rw = spawn("stone-wall", 23.5, 16.5, force="player")
raise_built(gw)
raise_built(rw)
tick(2)
msgs = take()
gw_recs = joined_recs(msgs, ("add", "upd"), "stone-wall", 22.5, 16.5, ghost=True)
rw_recs = joined_recs(msgs, ("add", "upd"), "stone-wall", 23.5, 16.5)
check(gw_recs and jn_of(gw_recs[-1]) == 2 and rw_recs and jn_of(rw_recs[-1]) == 8,
      f"JS1: a ghost wall beside a real one: the ghost says east (2), the wall west (8): {gw_recs} {rw_recs}")

# A ghost wall beside the flat side of a gate: no bit either way.
g_flat = spawn("gate", 26.5, 16.5, force="player", direction=0)
gwf = spawn("entity-ghost", 25.5, 16.5, force="player", inner_name="stone-wall", direction=0)
raise_built(g_flat)
raise_built(gwf)
tick(2)
msgs = take()
gwf_recs = joined_recs(msgs, ("add", "upd"), "stone-wall", 25.5, 16.5, ghost=True)
g_recs = joined_recs(msgs, ("add", "upd"), "gate", 26.5, 16.5)
check(gwf_recs and jn_of(gwf_recs[-1]) == 0 and g_recs and jn_of(g_recs[-1]) == 0,
      f"JS1: a ghost wall at a gate's flat side has no bit, and the gate none: {gwf_recs} {g_recs}")
# The same gate's line end: a ghost wall north of it is joined (the ghost has the gate's south side, 4 * 16 = 64; the
# gate has the wall north, 1).
gws = spawn("entity-ghost", 26.5, 15.5, force="player", inner_name="stone-wall", direction=0)
raise_built(gws)
tick(2)
msgs = take()
gws_recs = joined_recs(msgs, ("add", "upd"), "stone-wall", 26.5, 15.5, ghost=True)
g_recs = joined_recs(msgs, ("add", "upd"), "gate", 26.5, 16.5)
check(gws_recs and jn_of(gws_recs[-1]) == 64 and g_recs and jn_of(g_recs[-1]) == 1,
      f"JS1: a ghost wall at a gate's line end: the ghost has the gate's side (64), the gate the wall (1): {gws_recs} {g_recs}")

# Heat pipes: a heat pipe at a reactor's edge has the reactor's side (west, 8); the corner of an L has both of its sides
# (north 1 and east 2: 3).
reactor = spawn("nuclear-reactor", 18.5, 26.5, force="player")
raise_built(reactor)
tick(2)
take()
edge = spawn("heat-pipe", 21.5, 26.5, force="player")
raise_built(edge)
tick(2)
edge_recs = joined_recs(take(), ("add", "upd"), "heat-pipe", 21.5, 26.5)
check(edge_recs and jn_of(edge_recs[-1]) == 8, f"JS1: a heat pipe at a reactor's edge has the reactor's side (8): {edge_recs}")
north_pipe = spawn("heat-pipe", 30.5, 23.5, force="player")
east_pipe = spawn("heat-pipe", 31.5, 24.5, force="player")
raise_built(north_pipe)
raise_built(east_pipe)
tick(2)
take()
corner = spawn("heat-pipe", 30.5, 24.5, force="player")
raise_built(corner)
tick(2)
corner_recs = joined_recs(take(), ("add", "upd"), "heat-pipe", 30.5, 24.5)
check(corner_recs and jn_of(corner_recs[-1]) == 1 + 2, f"JS1: the corner of a heat pipe L has both its sides (3): {corner_recs}")

# A ghost pipe beside a real pipe: both have pc (the ghost's pc is its west, 8; the real pipe's east, 2).
real_pipe = spawn("pipe", 16.5, 30.5, force="player")
raise_built(real_pipe)
tick(2)
take()
pipe_ghost = spawn("entity-ghost", 17.5, 30.5, force="player", inner_name="pipe", direction=0)
raise_built(pipe_ghost)
tick(2)
msgs = take()
pg = joined_recs(msgs, ("add", "upd"), "pipe", 17.5, 30.5, ghost=True)
rp = joined_recs(msgs, ("add", "upd"), "pipe", 16.5, 30.5)
check(pg and pg[-1][5].get("pc") == 8 and rp and rp[-1][5].get("pc") == 2,
      f"JS1: a pipe ghost beside a real pipe: both have pc (8 and 2): {pg} {rp}")

# A wall built beside a pipe re-sends no pipe.
wall_pipe = spawn("pipe", 31.5, 28.5, force="player")
raise_built(wall_pipe)
tick(2)
take()
beside = spawn("stone-wall", 30.5, 28.5, force="player")
raise_built(beside)
tick(2)
pipe_upds = joined_recs(take(), ("upd",), "pipe", 31.5, 28.5)
check(not pipe_upds, f"JS1: a wall built beside a pipe re-sends no pipe: {pipe_upds}")

# --- JS1's costs: marks change no sides, walls' looks come in one pass, an entry without `wall` ----------------------
# The same region is cleared, then built in again.
for e in list(F.surface.entities.values()):
    if e.valid and e.type != "character" and 16 <= e.position.x < 32 and 8 <= e.position.y < 32:
        e.destroy()
tick(2)
take()


def upds_of(msgs, name, x, y, ghost=False):
    return joined_recs(msgs, ("upd",), name, x, y, ghost)


# A diagonal wall isn't a neighbour: a wall built diagonally to another sends it nothing.
diag_a = spawn("stone-wall", 30.5, 20.5, force="player")
raise_built(diag_a)
tick(2)
take()
diag_b = spawn("stone-wall", 31.5, 21.5, force="player")
raise_built(diag_b)
tick(2)
check(not upds_of(take(), "stone-wall", 30.5, 20.5), "JS1 costs: a wall built diagonally to another sends it no upd")

# A row of walls, one marked for deconstruction: the marked wall's own upd (with its mark) and no other, and the same
# for a row of pipes.
row_w = [spawn("stone-wall", x + 0.5, 29.5, force="player") for x in range(16, 21)]
for e in row_w:
    raise_built(e)
tick(2)
take()
row_w[2].order_deconstruction(g.game.forces.player)
F["raise"]("on_marked_for_deconstruction", lua.table_from({"entity": row_w[2]}))
tick(2)
msgs = take()
wall_upds = [u for x in range(16, 21) for u in upds_of(msgs, "stone-wall", x + 0.5, 29.5)]
check(len(wall_upds) == 1 and wall_upds[0][5].get("d") == 1 and wall_upds[0][2] == fixed(18.5),
      f"JS1 costs: a mark on a wall in a row sends one upd, its own: {wall_upds}")
row_p = [spawn("pipe", x + 0.5, 31.5, force="player") for x in range(16, 21)]
for e in row_p:
    raise_built(e)
tick(2)
take()
row_p[2].order_deconstruction(g.game.forces.player)
F["raise"]("on_marked_for_deconstruction", lua.table_from({"entity": row_p[2]}))
tick(2)
msgs = take()
pipe_upds = [u for x in range(16, 21) for u in upds_of(msgs, "pipe", x + 0.5, 31.5)]
check(len(pipe_upds) == 1 and pipe_upds[0][2] == fixed(18.5) and pipe_upds[0][5].get("d") == 1,
      f"JS1 costs: a mark on a pipe in a line sends one upd, its own: {pipe_upds}")

# The same for a mark handled at once rather than queued.
row_p[1].order_deconstruction(g.game.forces.player)
tick(2)
take()  # the order's own event, so that nothing is queued for the pipe
lua.eval('package.loaded["scripts.tracker"]').changed(row_p[1], False)
tick(2)
msgs = take()
pipe_upds = [u for x in range(16, 21) for u in upds_of(msgs, "pipe", x + 0.5, 31.5)]
check(len(pipe_upds) == 1 and pipe_upds[0][2] == fixed(17.5),
      f"JS1 costs: a mark handled at once sends one upd too: {pipe_upds}")

# A gate rotated: the walls beside it that were or are in its line (north, south, and east now) are sent again.
gate_r = spawn("gate", 24.5, 22.5, force="player", direction=0)
walls_r = [spawn("stone-wall", 24.5, 21.5, force="player"), spawn("stone-wall", 24.5, 23.5, force="player"),
           spawn("stone-wall", 25.5, 22.5, force="player")]
raise_built(gate_r)
tick(2)
take()
for e in walls_r:
    raise_built(e)
tick(2)
take()
gate_r.direction = 4
F["raise"]("on_player_rotated_entity", lua.table_from({"entity": gate_r}))
tick(2)
msgs = take()
rot = [upds_of(msgs, "stone-wall", x, y) for x, y in ((24.5, 21.5), (24.5, 23.5), (25.5, 22.5))]
check(all(rot), f"JS1 costs: rotating a gate re-sends the walls in its line before and after: {[len(r) for r in rot]}")

# A 5x5 block of real walls built in one tick: no wall is sent more than once by the neighbour pass.
block = [spawn("stone-wall", 22.5 + x, 14.5 + y, force="player") for x in range(5) for y in range(5)]
for e in block:
    raise_built(e)
tick(2)
msgs = take()
counts = [len(upds_of(msgs, "stone-wall", e.position.x, e.position.y)) for e in block]
check(max(counts) <= 1 and sum(counts) > 0, f"JS1 costs: a 5x5 block of walls built in one tick: at most one upd each: {counts}")

# An entry saved without `wall` (an older version's) is a fluid one's: the pipe in it is sent again.
lone_pipe = spawn("pipe", 21.5, 12.5, force="player")
raise_built(lone_pipe)
tick(2)
take()
lua.execute("""
local s = storage.f3d
s.pipe_refresh[#s.pipe_refresh + 1] = { surface = s.surface_index,
  box = { left_top = { x = 21.0, y = 12.0 }, right_bottom = { x = 22.0, y = 13.0 } } }
""")
tick(2)
check(upds_of(take(), "pipe", 21.5, 12.5), "JS1 costs: an entry without `wall` re-sends the pipe beside it")

# --- joined heat connections (hc): a reactor's connections whose tile beyond is joined ---------------------------
# The region x 40..90, y 40..70 is cleared first. A 5x5 reactor has 12 connections, three to a side (north 1-3,
# east 4-6, south 7-9, west 10-12), each on its edge tile; the tile beyond a connection is one step outside it.
for e in list(F.surface.entities.values()):
    if e.valid and e.type != "character" and 40 <= e.position.x < 90 and 40 <= e.position.y < 70:
        e.destroy()
# The client subscribes to the chunks this section is in, (1, 1) and (2, 1). A subscription replaces the last one, so
# the chunks subscribed before are sent again at the end.
list_subs = lua.eval("function() local t = {} for _, c in pairs(storage.f3d.subs) do t[#t + 1] = {c[1], c[2]} end return t end")
subscribed_before = [[int(c[1]), int(c[2])] for c in list_subs().values()]
send({"t": "sub", "c": [[1, 1], [2, 1]]})
tick(2)
take()


def hc_of(rec):
    return rec[5].get("hc", 0) if len(rec) > 5 else 0


# A lone reactor has no hc. A heat pipe beyond its middle north connection (connection 2) gives 2; removing it re-sends
# the reactor without hc; a heat pipe one tile east, beyond no connection, gives nothing; one beyond the middle south
# connection (connection 8, whose position is an array) gives 128.
reactor_a = spawn("nuclear-reactor", 42.5, 52.5, force="player")
raise_built(reactor_a)
tick(2)
lone_a = joined_recs(take(), ("add",), "nuclear-reactor", 42.5, 52.5)
check(lone_a and hc_of(lone_a[-1]) == 0, f"JS1 hc: a lone reactor has no hc: {lone_a}")
pipe_n = spawn("heat-pipe", 42.5, 49.5, force="player")
raise_built(pipe_n)
tick(2)
ra = joined_recs(take(), ("upd",), "nuclear-reactor", 42.5, 52.5)
check(ra and hc_of(ra[-1]) == 2, f"JS1 hc: a heat pipe beyond the middle north connection gives 2: {ra}")
F["raise"]("script_raised_destroy", lua.table_from({"entity": pipe_n}))
pipe_n.destroy()
tick(2)
ra = joined_recs(take(), ("upd",), "nuclear-reactor", 42.5, 52.5)
check(ra and hc_of(ra[-1]) == 0, f"JS1 hc: removing that heat pipe re-sends the reactor without hc: {ra}")
pipe_e = spawn("heat-pipe", 43.5, 49.5, force="player")
raise_built(pipe_e)
tick(2)
ra = joined_recs(take(), ("upd",), "nuclear-reactor", 42.5, 52.5)
check(ra and hc_of(ra[-1]) == 0, f"JS1 hc: a heat pipe one tile east, beyond no connection, gives nothing: {ra}")
pipe_s = spawn("heat-pipe", 42.5, 55.5, force="player")
raise_built(pipe_s)
tick(2)
ra = joined_recs(take(), ("upd",), "nuclear-reactor", 42.5, 52.5)
check(ra and hc_of(ra[-1]) == 128, f"JS1 hc: a heat pipe beyond the middle south connection gives 128: {ra}")

# Two reactors side by side, aligned: each has its three connections facing the other joined (east on the west one:
# 8 + 16 + 32; west on the east one: 512 + 1024 + 2048). Set off by one tile, neither has any.
pair_w = spawn("nuclear-reactor", 62.5, 52.5, force="player")
pair_e = spawn("nuclear-reactor", 67.5, 52.5, force="player")
raise_built(pair_w)
raise_built(pair_e)
tick(2)
msgs = take()
pw = joined_recs(msgs, ("add", "upd"), "nuclear-reactor", 62.5, 52.5)
pe = joined_recs(msgs, ("add", "upd"), "nuclear-reactor", 67.5, 52.5)
check(pw and hc_of(pw[-1]) == 8 + 16 + 32 and pe and hc_of(pe[-1]) == 512 + 1024 + 2048,
      f"JS1 hc: two aligned reactors touching have three bits each: {pw} {pe}")
set_w = spawn("nuclear-reactor", 82.5, 52.5, force="player")
set_e = spawn("nuclear-reactor", 88.5, 52.5, force="player")
raise_built(set_w)
raise_built(set_e)
tick(2)
msgs = take()
sw = joined_recs(msgs, ("add", "upd"), "nuclear-reactor", 82.5, 52.5)
se = joined_recs(msgs, ("add", "upd"), "nuclear-reactor", 88.5, 52.5)
check(sw and hc_of(sw[-1]) == 0 and se and hc_of(se[-1]) == 0,
      f"JS1 hc: two reactors set off by one tile have no hc: {sw} {se}")

# A ghost heat pipe beyond a real reactor's middle north connection counts (2). A real heat pipe beyond a ghost
# reactor's middle north connection counts for the ghost (2).
reactor_g = spawn("nuclear-reactor", 42.5, 62.5, force="player")
raise_built(reactor_g)
tick(2)
take()
ghost_pipe = spawn("entity-ghost", 42.5, 59.5, force="player", inner_name="heat-pipe", direction=0)
raise_built(ghost_pipe)
tick(2)
rg = joined_recs(take(), ("upd",), "nuclear-reactor", 42.5, 62.5)
check(rg and hc_of(rg[-1]) == 2, f"JS1 hc: a ghost heat pipe beyond the middle north connection counts (2): {rg}")
# (The heat pipe is built first: a ghost built beside a real pipe is sent with its connections as they are.)
real_pipe_g = spawn("heat-pipe", 62.5, 59.5, force="player")
raise_built(real_pipe_g)
tick(2)
take()
ghost_r = spawn("entity-ghost", 62.5, 62.5, force="player", inner_name="nuclear-reactor", direction=0)
raise_built(ghost_r)
tick(2)
gr = joined_recs(take(), ("add", "upd"), "nuclear-reactor", 62.5, 62.5, ghost=True)
check(gr and hc_of(gr[-1]) == 2, f"JS1 hc: a ghost reactor with a heat pipe beyond its middle north connection has 2: {gr}")
# Back to the chunks subscribed before this section, for the slices after it.
send({"t": "sub", "c": subscribed_before})
tick(2)
take()

# UR1 (more cases): the script's builds first, then the player's (the player is made last and taken away again).
g.F_clear_area(F.surface, 77.0, 100.0, 96.0, 112.0)
puppet.teleport(lua.table_from({"x": 84.5, "y": 104.5}))
puppet.insert(lua.table_from({"name": "wooden-chest", "count": 8}))
take()


# A build onto another force's chest is refused, and records nothing.
other_box = spawn("wooden-chest", 80.5, 100.5, force="neutral")
take()
ur_build("wooden-chest", 80.5, 100.5, 40)
tick(2)
check(other_box.valid and not of_type(take(), "hist") and not ur_marked(other_box),
      "UR1: a build onto another force's chest records nothing")
other_box.destroy()

# A chest built over an assembler ghost with a recipe: the ghost is recorded as removed with its recipe; undo puts
# the ghost back with the recipe, and the chest is marked.
asm_g = F.surface.create_entity(lua.table_from({"name": "entity-ghost", "inner_name": "assembling-machine-1",
                                                 "position": lua.table_from({"x": 88.5, "y": 104.5}), "force": "player",
                                                 "ghost_recipe": "iron-gear-wheel"}))
take()
ur_build("wooden-chest", 88.5, 104.5, 41)
tick(2)
h = of_type(take(), "hist")
chest_g = ur_at(88.5, 104.5, "wooden-chest")
check(len(h) == 1 and chest_g is not None and not asm_g.valid,
      f"UR1: a chest built over an assembler ghost is one entry, the ghost goes: {h}")
hid_g = h[0]["h"] if h else 0
ur_press("undo", hid_g)
ghost_back = ur_at(88.5, 104.5, "assembling-machine-1", True)
check(ur_marked(chest_g) and ghost_back is not None,
      "UR1: undo marks the chest and puts the assembler ghost back")
if ghost_back is not None:
    revived_g = ghost_back.revive()
    check(revived_g[1] is not None and revived_g[1].get_recipe()[0].name == "iron-gear-wheel",
          "UR1: the assembler ghost comes back with its recipe")
ur_press("redo", hid_g)
check(not ur_marked(chest_g) and ur_at(88.5, 104.5, "assembling-machine-1", True) is None,
      "UR1: redo takes the mark off the chest and the ghost goes again")

# Undo puts no ghost where another building now stands (one that isn't marked): the corner chest blocks it.
asm_h = F.surface.create_entity(lua.table_from({"name": "entity-ghost", "inner_name": "assembling-machine-1",
                                                 "position": lua.table_from({"x": 92.5, "y": 104.5}), "force": "player",
                                                 "ghost_recipe": "iron-gear-wheel"}))
take()
ur_build("wooden-chest", 92.5, 104.5, 42)
tick(2)
h = of_type(take(), "hist")
hid_h = h[0]["h"] if h else 0
corner = spawn("wooden-chest", 91.5, 103.5, force="player")
take()
ur_press("undo", hid_h)
check(ur_at(92.5, 104.5, "assembling-machine-1", True) is None and corner.valid,
      f"UR1: a put-back where another building now stands puts no ghost: {ur_at(92.5, 104.5, 'assembling-machine-1', True)}")
# A robot over the spot is not in the way: the ghost comes back.
ur_press("redo", hid_h)
corner.destroy()
bot_h = spawn("construction-robot", 92.5, 104.5, force="player")
take()
ur_press("undo", hid_h)
check(ur_at(92.5, 104.5, "assembling-machine-1", True) is not None,
      "UR1: a robot over the spot doesn't keep a ghost from coming back")
bot_h.destroy()

# One failing action doesn't stop the others: a broken action put last in an entry (undone first) fails, and the
# chest before it is still marked.
ur_build("wooden-chest", 80.5, 110.5, 43)
tick(2)
h = of_type(take(), "hist")
hid_e = h[0]["h"] if h else 0
chest_e = ur_at(80.5, 110.5, "wooden-chest")
lua.execute("function F_break_entry(id) local e = storage.f3d.hist.entries[id]; "
            "e.list[#e.list + 1] = { kind = 'built', name = 'wooden-chest', quality = 'normal', surface = 1, "
            "direction = 0, ghost = false } end")
lua.eval("F_break_entry")(hid_e)
ur_press("undo", hid_e)
check(ur_marked(chest_e), "UR1: one action that fails doesn't stop the others in an undo")

# Two builds with one number, an undo between them: the second starts an entry of its own.
ur_build("wooden-chest", 84.5, 110.5, 44)
tick(2)
h1 = of_type(take(), "hist")
ur_press("undo", h1[0]["h"] if h1 else 0)
ur_build("wooden-chest", 85.5, 110.5, 44)
tick(2)
h2 = of_type(take(), "hist")
check(len(h1) == 1 and len(h2) == 1 and h2[0]["h"] != h1[0]["h"],
      f"UR1: two builds with one number and an undo between give two entries: {h1} {h2}")

# A chest built over a chest ghost of its own fills the ghost: the entry holds only the built chest, so undo leaves no
# ghost behind.
F.surface.create_entity(lua.table_from({"name": "entity-ghost", "inner_name": "wooden-chest",
                                         "position": lua.table_from({"x": 82.5, "y": 102.5}), "force": "player"}))
take()
ur_build("wooden-chest", 82.5, 102.5, 46)
tick(2)
h = of_type(take(), "hist")
chest_s = ur_at(82.5, 102.5, "wooden-chest")
check(len(h) == 1 and chest_s is not None, f"UR1: a chest built over its own ghost is one entry: {h}")
hid_s = h[0]["h"] if h else 0
ur_press("undo", hid_s)
check(ur_marked(chest_s) and ur_at(82.5, 102.5, "wooden-chest", True) is None,
      "UR1: undo marks the chest and leaves no ghost (the ghost it filled is not remembered)")

# --- the player's builds (as_player.lua): a player connected to the puppet, so the builds go through its cursor. ---
g.F_clear_area(F.surface, 77.0, 100.0, 96.0, 112.0)
player_u = F.make_player(puppet)
puppet.insert(lua.table_from({"name": "fast-transport-belt", "count": 2}))
puppet.insert(lua.table_from({"name": "pipe-to-ground", "count": 2}))
puppet.insert(lua.table_from({"name": "pipe", "count": 3}))
take()
ur_build("wooden-chest", 80.5, 108.5, 50)
tick(2)
h = of_type(take(), "hist")
chest_p = ur_at(80.5, 108.5, "wooden-chest")
check(len(h) == 1 and chest_p is not None, f"UR1 player: a plain build through the player is one entry: {h}")
hid_p = h[0]["h"] if h else 0
ur_press("undo", hid_p)
check(ur_marked(chest_p), "UR1 player: undo marks the chest built through the player")
ur_press("redo", hid_p)
check(chest_p is not None and chest_p.valid and not ur_marked(chest_p), "UR1 player: redo takes the mark off")

# A fast replace through the player: the belt goes, the fast belt stands; undo leaves a ghost of the belt.
belt_p = spawn("transport-belt", 82.5, 108.5, force="player", direction=4)
take()
ur_build("fast-transport-belt", 82.5, 108.5, 51, d=4)
tick(2)
h = of_type(take(), "hist")
fast_p = ur_at(82.5, 108.5, "fast-transport-belt")
check(len(h) == 1 and fast_p is not None and not belt_p.valid,
      f"UR1 player: a fast replace through the player is one entry: {h}")
hid_fp = h[0]["h"] if h else 0
ur_press("undo", hid_fp)
check(ur_marked(fast_p) and ur_at(82.5, 108.5, "transport-belt", True) is not None,
      "UR1 player: undo marks the fast belt and leaves a ghost of the belt it replaced")
ur_press("redo", hid_fp)
check(fast_p is not None and fast_p.valid and not ur_marked(fast_p),
      "UR1 player: redo takes the mark off the fast belt")

# A pair of pipe-to-grounds through the player, with three pipes between: the game mines the pipes (the fake does as
# the game does). The second build joins the first one's entry, under the same number.
pa = (88.5, 100.5)
pb = (88.5, 104.5)
for y_ in (101.5, 102.5, 103.5):
    spawn("pipe", 88.5, y_, force="player")
take()
ur_build("pipe-to-ground", pa[0], pa[1], 52, d=0)
tick(2)
h = of_type(take(), "hist")
ur_build("pipe-to-ground", pb[0], pb[1], 52, d=8)
tick(2)
check(not of_type(take(), "hist") and len(h) == 1, f"UR1 player: the second of a pair joins the entry: {h}")
pipes_left = [y_ for y_ in (101.5, 102.5, 103.5) if ur_at(88.5, y_, "pipe") is not None]
check(not pipes_left and ur_at(88.5, pa[1], "pipe-to-ground") is not None
      and ur_at(88.5, pb[1], "pipe-to-ground") is not None,
      f"UR1 player: a pipe pair through the player mines the pipes between: {pipes_left}")
hid_pp = h[0]["h"] if h else 0
ur_press("undo", hid_pp)
check(ur_marked(ur_at(88.5, pa[1], "pipe-to-ground")) and ur_marked(ur_at(88.5, pb[1], "pipe-to-ground"))
      and all(ur_at(88.5, y_, "pipe", True) is not None for y_ in (101.5, 102.5, 103.5)),
      "UR1 player: undo marks the pair and puts the pipes between back as ghosts")
ur_press("redo", hid_pp)
check(not ur_marked(ur_at(88.5, pa[1], "pipe-to-ground")) and not ur_marked(ur_at(88.5, pb[1], "pipe-to-ground"))
      and all(ur_at(88.5, y_, "pipe", True) is None for y_ in (101.5, 102.5, 103.5)),
      "UR1 player: redo unmarks the pair and takes the pipe ghosts away")

# Back to a player-less puppet, the cleared area left for the slices after.
lua.execute("function F_drop_player(c) c.player = nil end")
lua.eval("F_drop_player")(puppet)
F.player = None
g.F_clear_area(F.surface, 77.0, 100.0, 96.0, 112.0)
take()

# UR1: a restarted client's build with the same number starts an entry; the next one with that number joins it. The
# new client starts with no chunks subscribed and no focus, so both are put back after it, for the slices after.
ur_subs = [[int(c[1]), int(c[2])] for c in lua.eval("function() local t = {} for _, c in pairs(storage.f3d.subs) do t[#t + 1] = {c[1], c[2]} end return t end")().values()]
ur_focus = (g.storage.f3d.focus.x, g.storage.f3d.focus.y, g.storage.f3d.focus.r)
puppet.teleport(lua.table_from({"x": 80.5, "y": 80.5}))
ur_inv = puppet.get_main_inventory()
ur_wood = ur_inv.get_item_count("wooden-chest")
puppet.insert(lua.table_from({"name": "wooden-chest", "count": 3}))
take()
ur_build("wooden-chest", 84.5, 78.5, 20)
tick(2)
h = of_type(take(), "hist")
send({"t": "hello", "v": 1, "sid": "ur-restart", "w": 1})
tick(2)
take()
ur_build("wooden-chest", 85.5, 78.5, 20)
tick(2)
h2 = of_type(take(), "hist")
check(len(h) == 1 and len(h2) == 1 and h2[0]["h"] != h[0]["h"],
      f"UR1: a restarted client's build with the same number starts a new entry: {h} {h2}")
ur_build("wooden-chest", 86.5, 78.5, 20)
tick(2)
check(not of_type(take(), "hist"), "UR1: the next build with that number joins the entry")
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "sub", "c": ur_subs})
send({"t": "focus", "x": fixed(ur_focus[0]), "y": fixed(ur_focus[1]), "r": ur_focus[2]})
tick(2)
take()
g.F_clear_area(F.surface, 77.0, 78.0, 98.0, 97.0)
cur = ur_inv.get_item_count("wooden-chest")
if cur > ur_wood:
    ur_inv.remove(lua.table_from({"name": "wooden-chest", "count": cur - ur_wood}))
puppet.teleport(lua.table_from({"x": ur_home[0], "y": ur_home[1]}))
tick(2)
take()
