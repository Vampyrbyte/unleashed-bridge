# Bridge test slice 24_alt_view.py (AM0): Alt-mode's views and contents for a client whose hello says `av` (alt_mode.lua):
# a record's `extra.av` for a crafter's recipe, an inserter's, loader's and splitter's filters, a pump's fluid and an
# entity ghost's recipe; `avu` when a view changes with no record (the open window's recipe, a circuit-set recipe);
# `ac` items with qualities and the tie order, `am` slots with 0 for empty ones, `af` for storage tanks; `altc` off
# sends nothing. A client without `av` gets the icons it always got (`ai`), and none of the new messages.
# Everything is spawned before the hello, so the handshake's chunks carry the records.
fresh_world()
F.charted["0,0"] = True  # a ghost needs a charted area (map.check_charted)


def with_filter(e, i, name, quality, comparator="="):
    e.set_filter(i, lua.table_from({"name": name, "quality": quality, "comparator": comparator}))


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
asm2 = spawn("assembling-machine-2", 30.5, 14.5, force="player")
# A module in the third of four slots (stacks of one module each, set slot by slot).
asm2.get_module_inventory()[3].set_stack(lua.table_from({"name": "speed-module", "count": 1}))
ghost = spawn("entity-ghost", 36.5, 3.5, force="player", inner_name="assembling-machine-1", ghost_recipe="iron-gear-wheel")
# A wired assembler, watched from its record (a circuit network may set its recipe with no event).
cc = spawn("constant-combinator", 40.5, 20.5, force="player")
asm_w = spawn("assembling-machine-1", 36.5, 20.5, force="player")
F.connect(asm_w, cc, g.defines.wire_type.red)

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


check(extra_of(hs, asm).get("av") == ["r", "concrete"], f"av: a crafter's record has its recipe: {extra_of(hs, asm)}")
check("ai" not in extra_of(hs, asm) and "fa" not in extra_of(hs, asm) and "fc" not in extra_of(hs, asm),
      "av: no ai, fa or fc in the record in their place")
check(extra_of(hs, asm_q).get("av") == ["r", "concrete", "rare"], f"av: a quality recipe: {extra_of(hs, asm_q)}")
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
check(extra_of(hs, splitter).get("av") == ["s", "iron-plate", "l", "r"],
      f"av: a splitter's filter and priorities: {extra_of(hs, splitter)}")
check("av" not in extra_of(hs, splitter_none), "av: a splitter with no priority gives no view")
check(extra_of(hs, lane).get("av") == ["s", 0, 0, "l"], f"av: a lane splitter's output priority: {extra_of(hs, lane)}")
check(extra_of(hs, pump).get("av") == ["p", "water"], f"av: a pump's fluid: {extra_of(hs, pump)}")
check(extra_of(hs, ghost).get("av") == ["r", "iron-gear-wheel"], f"av: a ghost's recipe: {extra_of(hs, ghost)}")
check("ai" not in extra_of(hs, ghost), "av: a ghost's record has no ai")

# --- altc on: the contents, the modules and the tanks in rounds --------------------------------------
send({"t": "altc", "on": 1, "g": 1})
tick(300)
msgs = take()
ac = rows(msgs, "ac")
am = rows(msgs, "am")
af = rows(msgs, "af")
check([chest.unit_number, "iron-plate", ["copper-plate", ["iron-plate", "rare"], "iron-ore"]] in ac,
      f"ac: a chest's four kinds most first, qualities apart, a tie in slot order: {ac}")
check([asm2.unit_number, [0, 0, "speed-module", 0]] in am, f"am: a module in the third slot, 0 for the empty ones: {am}")
check([turret.unit_number, 0, ["firearm-magazine"]] in am, f"am: a turret's ammunition as its third item, names only: {am}")
check([tank.unit_number, "water"] in af, f"af: a tank's fluid: {af}")
check(all(m.get("g") == 1 for m in of_type(msgs, "ac") + of_type(msgs, "am") + of_type(msgs, "af")),
      "ac, am and af carry the altc's g")
check(not [r for r in ac + am if r[0] in (ins_f.unit_number, asm.unit_number)], "ac, am: no rows for inserters or empty machines")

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
tick(300)
avu = rows(take(), "avu")
check([asm_w.unit_number, ["r", "iron-gear-wheel"]] in avu, f"avu: a recipe set by a circuit network, with no event: {avu}")

# --- a tank emptied is sent as its unit alone. The window's handshake (a new puppet) clears the world, so the
# client says hello again, subscribes and turns Alt-mode on, as it does after a welcome.
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "av": 1})
send({"t": "focus", "x": fixed(20.5), "y": fixed(12.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
send({"t": "altc", "on": 1, "g": 2})
tick(300)
take()
F.set_fluid(tank, 1, None)
tick(300)
af = rows(take(), "af")
check([tank.unit_number] in af, f"af: an emptied tank is sent as [unit]: {af}")

# --- altc off sends nothing --------------------------------------------------------------------------
send({"t": "altc", "on": 0})
tick(2)
take()
F.set_fluid(tank, 1, lua.table_from({"name": "water", "amount": 50, "temperature": 15}), 25000)
tick(400)
msgs = take()
check(not [m for m in msgs if m.get("t") in ("ac", "am", "af", "avu")], "altc off: no ac, am, af or avu")

# --- a client that doesn't say av: its icons as before, and none of the new messages ---------------------
fresh_world()
F.charted["0,0"] = True
asm_old = spawn("assembling-machine-1", 3.5, 3.5, force="player")
asm_old.set_recipe("concrete")
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(30)
hs_old = take()
pid_old = {rec[1]: rec[0] for m in of_type(hs_old, "protos") for rec in m["l"]}
check(extra_of(hs_old, asm_old).get("ai") == ["recipe", "concrete"],
      f"no av: the record keeps its ai: {extra_of(hs_old, asm_old)}")
check("av" not in extra_of(hs_old, asm_old), "no av: no extra.av")
send({"t": "altc", "on": 1, "g": 1})
tick(200)
send({"t": "open", "u": asm_old.unit_number, "p": pid_old["assembling-machine-1"],
      "x": fixed(3.5), "y": fixed(3.5)})
tick(2)
take()
send({"t": "set_recipe", "u": asm_old.unit_number, "recipe": "iron-gear-wheel"})
tick(300)
msgs = take()
check(not [m for m in msgs if m.get("t") in ("avu", "af", "ac", "am")], "no av: no avu, af, ac or am")
check(any(m.get("t") == "aiu" and [asm_old.unit_number, "recipe", "iron-gear-wheel"] in m.get("l", []) for m in msgs),
      "no av: the recipe change comes as aiu, as before")
