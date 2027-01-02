# Bridge test slice 24_alt_view.py (AM0): Alt-mode's views and contents for a client whose hello says `av` (alt_mode.lua):
# every view form (a crafter's recipe with its quality, a furnace's last one, filters with qualities, blacklists, empty
# whitelists, a loader's, a splitter's priorities, a pump's fluid, a ghost's settings), `avu` when a view changes with no
# record (an open window's recipe, a circuit network's recipe or filter, a wired pump's fluid), `ac` items with qualities
# and the tie order (slots read only for a tie that starts in the first four: M.top_items counts them), `am` slots with 0
# for empty ones, the ammo turrets left out with `alt_ammo_fuel` off, `af` for storage tanks; `altc` off sends nothing.
# A client without `av` gets its old rows (`ai`, `aiu`, `ac`, `am`), and none of the new messages, from the first round on.
# Everything is spawned before the hello, so the handshake's chunks carry the records.
fresh_world()
F.charted["0,0"] = True  # a ghost needs a charted area (map.check_charted)
alt_mod = g.package.loaded["scripts.alt_mode"]


def with_filter(e, i, name, quality, comparator="="):
    e.set_filter(i, lua.table_from({"name": name, "quality": quality, "comparator": comparator}))


def chest_of(e):
    return e.get_inventory(g.defines.inventory.chest)


asm = spawn("assembling-machine-1", 3.5, 3.5, force="player")
asm.set_recipe("concrete")
asm_q = spawn("assembling-machine-1", 8.5, 3.5, force="player")
asm_q.set_recipe("concrete", "rare")
ins_f = spawn("fast-inserter", 2.5, 8.5, force="player")
ins_f.use_filters = True
with_filter(ins_f, 1, "iron-plate", "normal")
with_filter(ins_f, 2, "copper-plate", "normal")
ins_q = spawn("fast-inserter", 4.5, 8.5, force="player")
ins_q.use_filters = True
with_filter(ins_q, 1, "iron-gear-wheel", "rare")
with_filter(ins_q, 2, "", "rare")
with_filter(ins_q, 3, "copper-plate", "")
ins_b = spawn("fast-inserter", 6.5, 8.5, force="player")
ins_b.use_filters = True
ins_b.inserter_filter_mode = "blacklist"
with_filter(ins_b, 1, "iron-plate", "normal")
ins_w = spawn("fast-inserter", 8.5, 8.5, force="player")
ins_w.use_filters = True
ins_off = spawn("fast-inserter", 10.5, 8.5, force="player")
with_filter(ins_off, 1, "iron-plate", "normal")
ins_bl = spawn("fast-inserter", 12.5, 8.5, force="player")
ins_bl.use_filters = True
ins_bl.inserter_filter_mode = "blacklist"
loader = spawn("loader", 2.5, 12.5, force="player")
with_filter(loader, 1, "iron-plate", "normal")
loader_none = spawn("loader", 4.5, 12.5, force="player")
loader_none.loader_filter_mode = "none"
loader_b = spawn("loader", 6.5, 12.5, force="player")
loader_b.loader_filter_mode = "blacklist"
with_filter(loader_b, 1, "iron-plate", "normal")
loader_w = spawn("loader", 8.5, 12.5, force="player")
splitter = spawn("splitter", 16.0, 4.5, force="player")
splitter.splitter_input_priority = "left"
splitter.splitter_output_priority = "right"
splitter.splitter_filter = lua.table_from({"name": "iron-plate", "quality": "normal", "comparator": "="})
splitter_none = spawn("splitter", 20.0, 4.5, force="player")
lane = spawn("lane-splitter", 24.0, 4.5, force="player")
lane.splitter_output_priority = "left"
pump = spawn("pump", 28.5, 2.5, force="player")
pump.set_fluid_filter(1, "water")
tank = spawn("storage-tank", 30.5, 6.5, force="player")
F.set_fluid(tank, 1, lua.table_from({"name": "water", "amount": 100, "temperature": 15}), 25000)
turret = spawn("gun-turret", 4.0, 18.0, force="player")
turret.get_inventory(g.defines.inventory.turret_ammo).insert(lua.table_from({"name": "firearm-magazine", "count": 5}))
chest = spawn("wooden-chest", 10.5, 18.5, force="player")
chest_inv = chest.get_inventory(g.defines.inventory.chest)
# Five kinds: the first four by count, the two of 4 (iron plate normal and rare, copper) in slot order.
for name, quality, n in [("iron-plate", "normal", 4), ("copper-plate", "normal", 4), ("iron-plate", "rare", 4),
                         ("iron-ore", "normal", 2), ("iron-gear-wheel", "normal", 1)]:
    chest_inv.insert(lua.table_from({"name": name, "quality": quality, "count": n}))
# A tie across the fourth place: the fourth and fifth kinds have 2 each, the iron gear first in slot order (its name
# comes after the circuit's, so name order would not give this).
tie = spawn("wooden-chest", 10.5, 22.5, force="player")
for name, n in [("iron-plate", 6), ("copper-plate", 4), ("iron-ore", 3), ("iron-gear-wheel", 2), ("electronic-circuit", 2)]:
    chest_of(tie).insert(lua.table_from({"name": name, "count": n}))
asm2 = spawn("assembling-machine-2", 30.5, 14.5, force="player")
# A module in the third of four slots (stacks of one module each, set slot by slot).
asm2.get_module_inventory()[3].set_stack(lua.table_from({"name": "speed-module", "count": 1}))
# A lab with science packs in the first and third of its three pack slots, the second empty.
lab = spawn("lab", 24.5, 20.5, force="player")
lab_packs = lab.get_inventory(g.defines.inventory.lab_input)
lab_packs[1].set_stack(lua.table_from({"name": "automation-science-pack", "count": 1}))
lab_packs[3].set_stack(lua.table_from({"name": "logistic-science-pack", "count": 1}))
# A furnace whose ore is rare: its recipe is rare too.
furn = spawn("stone-furnace", 14.5, 22.5, force="player")
furn.get_inventory(g.defines.inventory.furnace_source).insert(lua.table_from({"name": "iron-ore", "count": 5, "quality": "rare"}))
ghost = spawn("entity-ghost", 36.5, 3.5, force="player", inner_name="assembling-machine-1", ghost_recipe="iron-gear-wheel")
# Ghosts keep their settings: an inserter's filter, a splitter's priorities and filter.
ghost_ins = spawn("entity-ghost", 12.5, 4.5, force="player", inner_name="fast-inserter")
ghost_ins.use_filters = True
with_filter(ghost_ins, 1, "iron-plate", "normal")
ghost_sp = spawn("entity-ghost", 14.0, 1.5, force="player", inner_name="splitter")
ghost_sp.splitter_input_priority = "right"
ghost_sp.splitter_output_priority = "left"
ghost_sp.splitter_filter = lua.table_from({"name": "copper-plate", "quality": "normal", "comparator": "="})
# A wired assembler, watched from its record (a circuit network may set its recipe with no event).
cc = spawn("constant-combinator", 40.5, 20.5, force="player")
asm_w = spawn("assembling-machine-1", 36.5, 20.5, force="player")
F.connect(asm_w, cc, g.defines.wire_type.red)
# A wired inserter (its filter set by a circuit network) and a wired pump (its fluid filter), watched too.
ins_c = spawn("fast-inserter", 14.5, 8.5, force="player")
ins_c.use_filters = True
F.connect(ins_c, cc, g.defines.wire_type.red)
pump_c = spawn("pump", 26.5, 8.5, force="player")
F.connect(pump_c, cc, g.defines.wire_type.red)
# Probe chests for ac's order, read through M.top_items directly (out of the focus square).
probes = {}
for key, kinds in {
    "distinct": [("iron-plate", 6), ("copper-plate", 4), ("iron-ore", 3), ("iron-gear-wheel", 2), ("electronic-circuit", 1)],
    "early": [("iron-ore", 2), ("iron-gear-wheel", 2), ("copper-plate", 1)],
    "late": [("iron-plate", 6), ("copper-plate", 5), ("iron-ore", 4), ("iron-gear-wheel", 3), ("electronic-circuit", 2),
             ("stone", 2)],
    "third": [("iron-gear-wheel", 2), ("iron-ore", 2), ("electronic-circuit", 2), ("copper-plate", 1)],
}.items():
    probes[key] = spawn("wooden-chest", 60.5, 60.5 + len(probes), force="player")
    for name, n in kinds:
        chest_of(probes[key]).insert(lua.table_from({"name": name, "count": n}))

send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "av": 1})
send({"t": "focus", "x": fixed(20.5), "y": fixed(12.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(30)
hs = take()
pid = {rec[1]: rec[0] for m in of_type(hs, "protos") for rec in m["l"]}


def extra_of(msgs, e):
    """The extra of entity e's record in msgs (the last one found), or {} when it has none."""
    found = {}

    def walk(x):
        if isinstance(x, list):
            if len(x) == 6 and isinstance(x[5], dict) and x[0] == e.unit_number:
                found["x"] = x[5]
            for v in x:
                walk(v)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)

    for m in msgs:
        walk(m)
    return found.get("x", {})


def rows(msgs, t, key="l"):
    out = []
    for m in of_type(msgs, t):
        out += m.get(key, [])
    return out


def open_msg(e):
    return {"t": "open", "u": e.unit_number, "p": pid[e.name], "x": fixed(e.position.x), "y": fixed(e.position.y)}


SESSION = "s1"  # the client's session id: a hello with a new one is a new client (its handshake sends every record)


def idle(n, av=True):
    """Ticks n, after a keep-alive (a hello of the same session only refreshes the client): the bridge drops a
    client that is quiet for 600 ticks, and then ignores its commands."""
    send({"t": "hello", "v": 1, "sid": SESSION, "w": 1, **({"av": 1} if av else {})})
    tick(n)


def top4(e):
    """M.top_items on a chest: its list and the slots it read."""
    items, reads = alt_mod.top_items(chest_of(e), 4)
    return to_py(items), reads


check(extra_of(hs, asm).get("av") == ["r", "concrete"], f"av: a crafter's record has its recipe: {extra_of(hs, asm)}")
check("ai" not in extra_of(hs, asm) and "fa" not in extra_of(hs, asm) and "fc" not in extra_of(hs, asm),
      "av: no ai, fa or fc in the record in their place")
check(extra_of(hs, asm_q).get("av") == ["r", "concrete", "rare"], f"av: a quality recipe: {extra_of(hs, asm_q)}")
check(extra_of(hs, furn).get("av") == ["r", "iron-plate", "rare"],
      f"av: a furnace's recipe takes the ore's quality: {extra_of(hs, furn)}")
check(extra_of(hs, ins_f).get("av") == ["f", ["iron-plate", "copper-plate"]],
      f"av: an inserter's plain filters: {extra_of(hs, ins_f)}")
check(extra_of(hs, ins_q).get("av") == ["f", [["iron-gear-wheel", "rare", "="], ["", "rare", "="], ["copper-plate", "", "="]]],
      f"av: a quality, a quality alone and any quality: {extra_of(hs, ins_q)}")
check(extra_of(hs, ins_b).get("av") == ["f", ["iron-plate"], 1], f"av: a blacklist: {extra_of(hs, ins_b)}")
check(extra_of(hs, ins_w).get("av") == ["f", []], f"av: an empty whitelist: {extra_of(hs, ins_w)}")
check("av" not in extra_of(hs, ins_off), "av: Use filters off gives no view")
check("av" not in extra_of(hs, ins_bl), "av: an empty blacklist gives no view")
check(extra_of(hs, loader).get("av") == ["f", ["iron-plate"]], f"av: a loader's filters: {extra_of(hs, loader)}")
check("av" not in extra_of(hs, loader_none), "av: a loader with no mode gives no view")
check(extra_of(hs, loader_b).get("av") == ["f", ["iron-plate"], 1], f"av: a loader's blacklist: {extra_of(hs, loader_b)}")
check(extra_of(hs, loader_w).get("av") == ["f", []], f"av: a loader on whitelist without a filter: {extra_of(hs, loader_w)}")
check(extra_of(hs, splitter).get("av") == ["s", "iron-plate", "l", "r"],
      f"av: a splitter's filter and priorities: {extra_of(hs, splitter)}")
check("av" not in extra_of(hs, splitter_none), "av: a splitter with no priority gives no view")
check(extra_of(hs, lane).get("av") == ["s", 0, 0, "l"], f"av: a lane splitter's output priority: {extra_of(hs, lane)}")
check(extra_of(hs, pump).get("av") == ["p", "water"], f"av: a pump's fluid: {extra_of(hs, pump)}")
check("av" not in extra_of(hs, pump_c), "av: a pump with no fluid filter gives no view")
check(extra_of(hs, ghost).get("av") == ["r", "iron-gear-wheel"], f"av: a ghost's recipe: {extra_of(hs, ghost)}")
check("ai" not in extra_of(hs, ghost), "av: a ghost's record has no ai")
check(extra_of(hs, ghost_ins).get("av") == ["f", ["iron-plate"]],
      f"av: a ghost inserter's filter: {extra_of(hs, ghost_ins)}")
check(extra_of(hs, ghost_sp).get("av") == ["s", "copper-plate", "r", "l"],
      f"av: a ghost splitter's filter and priorities: {extra_of(hs, ghost_sp)}")
check(extra_of(hs, ins_c).get("av") == ["f", []], f"av: a wired inserter's empty whitelist: {extra_of(hs, ins_c)}")

# --- altc on: the contents, the modules and the tanks in rounds --------------------------------------
send({"t": "altc", "on": 1, "g": 1})
idle(300)
msgs = take()
ac = rows(msgs, "ac")
am = rows(msgs, "am")
af = rows(msgs, "af")
check([chest.unit_number, "iron-plate", ["copper-plate", ["iron-plate", "rare"], "iron-ore"]] in ac,
      f"ac: a chest's four kinds most first, qualities apart, a tie in slot order: {ac}")
check([tie.unit_number, "iron-plate", ["copper-plate", "iron-ore", "iron-gear-wheel"]] in ac,
      f"ac: a tie across the fourth place goes by slot order: {ac}")
check([asm2.unit_number, [0, 0, "speed-module", 0]] in am, f"am: a module in the third slot, 0 for the empty ones: {am}")
check([turret.unit_number, 0, ["firearm-magazine"]] in am, f"am: a turret's ammunition as its third item, names only: {am}")
check([lab.unit_number, 0, ["automation-science-pack", 0, "logistic-science-pack"]] in am,
      f"am: a lab's packs with an empty slot between: {am}")
check([tank.unit_number, "water"] in af, f"af: a tank's fluid: {af}")
check(all(m.get("g") == 1 for m in of_type(msgs, "ac") + of_type(msgs, "am") + of_type(msgs, "af")),
      "ac, am and af carry the altc's g")
check(not [r for r in ac + am if r[0] in (ins_f.unit_number, asm.unit_number)], "ac, am: no rows for inserters or empty machines")

# --- the slots read for a tie (M.top_items: a kind's first slot, stopped once each is found) -----------------
check(top4(probes["distinct"]) == (["iron-plate", "copper-plate", "iron-ore", "iron-gear-wheel"], 0),
      f"top_items: no tie, no slot read: {top4(probes['distinct'])}")
check(top4(probes["early"]) == (["iron-ore", "iron-gear-wheel", "copper-plate"], 2),
      f"top_items: a tie of the first two reads up to the second's slot: {top4(probes['early'])}")
check(top4(probes["late"]) == (["iron-plate", "copper-plate", "iron-ore", "iron-gear-wheel"], 0),
      f"top_items: a tie beyond the fourth reads no slot: {top4(probes['late'])}")
check(top4(tie) == (["iron-plate", "copper-plate", "iron-ore", "iron-gear-wheel"], 5),
      f"top_items: a tie across the fourth reads up to the fifth's slot: {top4(tie)}")
check(top4(probes["third"]) == (["iron-gear-wheel", "iron-ore", "electronic-circuit", "copper-plate"], 3),
      f"top_items: a tie of three reads up to the third's slot: {top4(probes['third'])}")

# --- a recipe changed in the open window is sent as avu ------------------------------------------------
send(open_msg(asm))
tick(2)
take()
send({"t": "set_recipe", "u": asm.unit_number, "recipe": "iron-gear-wheel"})
tick(30)
avu = rows(take(), "avu")
check([asm.unit_number, ["r", "iron-gear-wheel"]] in avu, f"avu: a recipe set in the open window: {avu}")

# --- a recipe set by a circuit network (watched: a wired assembler) -------------------------------------
asm_w.set_recipe("iron-gear-wheel")
idle(300)
avu = rows(take(), "avu")
check([asm_w.unit_number, ["r", "iron-gear-wheel"]] in avu, f"avu: a recipe set by a circuit network, with no event: {avu}")

# --- a filter set by a circuit network, and a wired pump's fluid filter, with no event ----------------------
ins_c.set_filter(1, lua.table_from({"name": "copper-plate", "quality": "normal", "comparator": "="}))
pump_c.set_fluid_filter(1, "steam")
idle(300)
avu = rows(take(), "avu")
check([ins_c.unit_number, ["f", ["copper-plate"]]] in avu, f"avu: an inserter's filter set by a circuit network: {avu}")
check([pump_c.unit_number, ["p", "steam"]] in avu, f"avu: a wired pump's fluid filter: {avu}")

# --- the furnace's last recipe, with its quality, after its ore is taken out ---------------------------
furn.get_inventory(g.defines.inventory.furnace_source).remove(lua.table_from({"name": "iron-ore", "count": 5, "quality": "rare"}))
idle(300)
avu = rows(take(), "avu")
check(not [r for r in avu if r[0] == furn.unit_number], f"avu: a furnace with no ore keeps its last recipe: {avu}")

# --- a new client gets the furnace's last recipe in its records ----------------------------------------
# (A new session is a new client: its handshake clears the world and sends every record again.)
SESSION = "s2"
send({"t": "hello", "v": 1, "sid": SESSION, "w": 1, "av": 1})
send({"t": "focus", "x": fixed(20.5), "y": fixed(12.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
idle(300)
hs2 = take()
check(extra_of(hs2, furn).get("av") == ["r", "iron-plate", "rare"],
      f"av: a furnace with no ore has its last recipe, with its quality: {extra_of(hs2, furn)}")
send({"t": "altc", "on": 1, "g": 2})
idle(300)
take()
# --- a tank emptied is sent as its unit alone --------------------------------------------------------------
F.set_fluid(tank, 1, None)
idle(300)
af = rows(take(), "af")
check([tank.unit_number] in af, f"af: an emptied tank is sent as [unit]: {af}")

# --- /f3d-perf alt_ammo_fuel off: the ammo turrets are left out, the modules and packs are not -------------
g.storage.f3d_perf = lua.table_from({"alt_ammo_fuel": False})
send({"t": "altc", "on": 1, "g": 3})
idle(300)
am = rows(take(), "am")
g.storage.f3d_perf = None
check(not [r for r in am if r[0] == turret.unit_number], f"am: a turret is left out with alt_ammo_fuel off: {am}")
check([asm2.unit_number, [0, 0, "speed-module", 0]] in am
      and [lab.unit_number, 0, ["automation-science-pack", 0, "logistic-science-pack"]] in am,
      f"am: the modules and the packs still come with alt_ammo_fuel off: {am}")

# --- altc off sends nothing --------------------------------------------------------------------------
send({"t": "altc", "on": 0})
tick(2)
take()
F.set_fluid(tank, 1, lua.table_from({"name": "water", "amount": 50, "temperature": 15}), 25000)
idle(400)
msgs = take()
check(not [m for m in msgs if m.get("t") in ("ac", "am", "af", "avu")], "altc off: no ac, am, af or avu")

# --- a client that doesn't say av: its old rows as before, and none of the new messages, from the first round ---
fresh_world()
F.charted["0,0"] = True
asm_old = spawn("assembling-machine-1", 3.5, 3.5, force="player")
asm_old.set_recipe("concrete")
old_chest = spawn("wooden-chest", 10.5, 10.5, force="player")
for name, quality, n in [("iron-plate", "normal", 4), ("copper-plate", "normal", 2), ("iron-plate", "rare", 3),
                         ("iron-ore", "normal", 1)]:
    chest_of(old_chest).insert(lua.table_from({"name": name, "quality": quality, "count": n}))
asm2_old = spawn("assembling-machine-2", 14.5, 14.5, force="player")
asm2_old.get_module_inventory()[3].set_stack(lua.table_from({"name": "speed-module", "count": 1}))
SESSION = "s1"
send({"t": "hello", "v": 1, "sid": SESSION, "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(30)
hs_old = take()
seen = list(hs_old)
pid_old = {rec[1]: rec[0] for m in of_type(hs_old, "protos") for rec in m["l"]}
check(extra_of(hs_old, asm_old).get("ai") == ["recipe", "concrete"],
      f"no av: the record keeps its ai: {extra_of(hs_old, asm_old)}")
check("av" not in extra_of(hs_old, asm_old), "no av: no extra.av")
send({"t": "altc", "on": 1, "g": 1})
idle(300, av=False)
msgs = take()
seen += msgs
check(rows(msgs, "ac") == [[old_chest.unit_number, "iron-plate", ["copper-plate", "iron-ore"]]],
      f"no av: a chest's old ac row, the qualities together: {rows(msgs, 'ac')}")
check(rows(msgs, "am") == [[asm2_old.unit_number, ["speed-module"]]],
      f"no av: a machine's old am row, its modules only: {rows(msgs, 'am')}")
send({"t": "open", "u": asm_old.unit_number, "p": pid_old["assembling-machine-1"],
      "x": fixed(3.5), "y": fixed(3.5)})
tick(2)
seen += take()
send({"t": "set_recipe", "u": asm_old.unit_number, "recipe": "iron-gear-wheel"})
idle(300, av=False)
msgs = take()
seen += msgs
check(any(m.get("t") == "aiu" and [asm_old.unit_number, "recipe", "iron-gear-wheel"] in m.get("l", []) for m in msgs),
      "no av: the recipe change comes as aiu, as before")
check(not [m for m in seen if m.get("t") in ("avu", "af")], "no av: no avu or af at any time")
check('"av"' not in json.dumps(seen), "no av: no av in any message, the records included")
