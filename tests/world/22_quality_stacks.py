# Bridge test slice 22_quality_stacks.py (QL0): qualities of inserter and splitter filters (`fq`, entries of
# set_inserter and set_splitter), the quickbar's qualities (`lq`, qb_set's `q`, with and without a quickbar
# player, and from an old save, and copied to a player taking over), inventory slot filters (`fl`'s third
# field, inv_filter's `q`), ghosts in the quality asked for, and Ctrl+clicks that go by name and quality.
# No player: the bridge plays its own character (as slice 08 does on a new server game).
fresh_world()
F.charted["0,0"] = True  # a ghost needs a charted area (map.check_charted)
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(10)
take()

puppet = g.storage.f3d.puppet
inv = puppet.get_main_inventory()
# The slot of a stack of the item in the quality (0 when none): a Lua helper, as the fake's stacks are Lua tables.
lua.execute(
    "function find_slot(inv, name, quality) for i = 1, #inv do local s = inv[i] "
    "if s.valid_for_read and s.name == name and ((s.quality and s.quality.name) or 'normal') == quality then return i end end "
    "return 0 end")


def ghost_quality(x, y):
    for e in F.surface.entities.values():
        if e.name == "entity-ghost" and abs(e.position.x - x) < 0.01 and abs(e.position.y - y) < 0.01:
            return e.quality.name
    return None


def qb_last(msgs):
    qb = of_type(msgs, "qb")
    return qb[-1] if qb else None


# --- inserter filters -------------------------------------------------------------------------------
fins = spawn("fast-inserter", 2.5, 4.5, force="player")
send(open_cmd(fins))
send({"t": "set_inserter", "u": fins.unit_number,
      "f": [["iron-plate", "rare", "="], ["copper-plate", "", ""]]})
tick(2)
gui = guis(take(), fins)
check(gui and gui[-1]["ins"]["fq"] == [["rare", "="], ["", ""], 0, 0, 0] and gui[-1]["ins"]["f"][:2] == ["iron-plate", "copper-plate"],
      f"QL0 inserter: a quality and an any-quality filter come as fq, normal and empty as 0: {gui[-1:]}")
q1 = fins.get_filter(1)
check(q1["quality"] == "rare" and q1["comparator"] == "=", "QL0 inserter: the first filter is rare with =")

# A second filter changed by a bare name keeps the first one's quality and comparator.
send({"t": "set_inserter", "u": fins.unit_number, "f": [["iron-plate", "rare", ">"]]})
tick(2)
send({"t": "set_inserter", "u": fins.unit_number, "f": ["iron-plate", "iron-gear-wheel"]})
tick(2)
q1 = fins.get_filter(1)
q2 = fins.get_filter(2)
check(q1["quality"] == "rare" and q1["comparator"] == ">", f"QL0 inserter: a bare name keeps the slot's quality and comparator ({q1['quality']} {q1['comparator']})")
check(q2["name"] == "iron-gear-wheel" and q2["quality"] == "normal" and q2["comparator"] == "=",
      "QL0 inserter: a new bare name gives normal and =")
gui = guis(take(), fins)
check(gui and gui[-1]["ins"]["fq"] == [["rare", ">"], 0, 0, 0, 0], f"QL0 inserter: the state keeps that filter: {gui[-1:]}")
take()

# An any-quality filter is read as ["", ""], and a bare name of the same item keeps it.
send({"t": "set_inserter", "u": fins.unit_number, "f": [["iron-plate", "", ""]]})
tick(2)
send({"t": "set_inserter", "u": fins.unit_number, "f": ["iron-plate"]})
tick(2)
check(fins.get_filter(1)["quality"] == "" and fins.get_filter(1)["name"] == "iron-plate",
      "QL0 inserter: an any-quality filter is kept by its bare name")
gui = guis(take(), fins)
check(gui and gui[-1]["ins"]["fq"][0] == ["", ""], f"QL0 inserter: an any-quality filter reads as [\"\", \"\"]: {gui[-1:]}")

# Normal with = over a rare one of the same item, by the triple: the filter becomes normal.
send({"t": "set_inserter", "u": fins.unit_number, "f": [["iron-plate", "normal", "="]]})
tick(2)
check(fins.get_filter(1)["quality"] == "normal" and fins.get_filter(1)["comparator"] == "=",
      "QL0 inserter: a normal = filter set over a rare one of the same item")
gui = guis(take(), fins)
check(gui and gui[-1]["ins"].get("fq") is None, f"QL0 inserter: normal with = (every slot default) sends no fq: {gui[-1:]}")

# Unknown quality or comparator: normal and =.
send({"t": "set_inserter", "u": fins.unit_number, "f": [["copper-plate", "no-such-quality", ">"], ["copper-plate", "rare", "~"]]})
tick(2)
check(fins.get_filter(1)["quality"] == "normal" and fins.get_filter(1)["comparator"] == "=",
      "QL0 inserter: an unknown quality gives normal and =")
check(fins.get_filter(2)["quality"] == "normal" and fins.get_filter(2)["comparator"] == "=",
      "QL0 inserter: an unknown comparator gives normal and =")
take()

# --- splitter filter --------------------------------------------------------------------------------
spl = spawn("splitter", 6.0, 2.5, force="player")
send(open_cmd(spl))
send({"t": "set_splitter", "u": spl.unit_number, "f": ["iron-plate", "rare", ">"]})
tick(2)
gui = guis(take(), spl)
check(gui and gui[-1]["spl"]["f"] == "iron-plate" and gui[-1]["spl"]["fq"] == ["rare", ">"],
      f"QL0 splitter: its filter's quality and comparator come as fq: {gui[-1:]}")
send({"t": "set_splitter", "u": spl.unit_number, "f": "iron-plate"})
tick(2)
gui = guis(take(), spl)
check(gui and gui[-1]["spl"]["fq"] == ["rare", ">"], f"QL0 splitter: a bare name of the same item keeps it: {gui[-1:]}")
send({"t": "set_splitter", "u": spl.unit_number, "f": "copper-plate"})
tick(2)
gui = guis(take(), spl)
check(gui and gui[-1]["spl"] == {"i": "none", "o": "none", "f": "copper-plate"},
      f"QL0 splitter: a new bare name is normal with =, and no fq is sent: {gui[-1:]}")

# --- quickbar, without a quickbar player ------------------------------------------------------------
send({"t": "qb_set", "i": 3, "item": "iron-plate", "q": "rare"})
send({"t": "qb_set", "i": 4, "item": "iron-plate"})
tick(2)
qb = qb_last(take())
check(qb and qb["l"][2] == "iron-plate" and qb["l"][3] == "iron-plate" and qb.get("lq") == [[3, "rare"]],
      f"QL0 quickbar: the slots' qualities come as lq, normal left out: {qb and qb.get('lq')}")
send({"t": "qb_set", "i": 3, "item": "iron-plate", "q": "no-such-quality"})
tick(2)
qb = qb_last(take())
check(qb and "lq" not in qb, "QL0 quickbar: an unknown quality is normal")
send({"t": "qb_set", "i": 3, "item": "iron-plate", "q": "rare"})
send({"t": "qb_set", "i": 3, "item": ""})
tick(2)
qb = qb_last(take())
check(qb and qb["l"][2] == "" and "lq" not in qb, "QL0 quickbar: clearing a slot clears its quality")

# An old save: the quickbar has no qualities; they are made when missing.
g.storage.f3d.quickbar = lua.table_from({"page": 1, "sel": 0, "items": lua.table()}, recursive=False)
send({"t": "qb_set", "i": 5, "item": "transport-belt", "q": "uncommon"})
tick(2)
qb = qb_last(take())
check(qb and qb["l"][4] == "transport-belt" and qb.get("lq") == [[5, "uncommon"]] and g.storage.f3d.quickbar.quality is not None,
      f"QL0 quickbar: an old save without qualities gets them made: {qb and qb.get('lq')}")

# --- inventory slot filters -------------------------------------------------------------------------
send({"t": "inv_filter", "i": 7, "item": "iron-plate", "q": "rare"})
tick(2)
sl = of_type(take(), "slots")
check(sl and sl[-1].get("fl") == [[7, "iron-plate", "rare"]] and inv.get_filter(7)["quality"] == "rare",
      f"QL0 filters: inv_filter takes q, and fl has the third field: {sl[-1:]}")
send({"t": "inv_filter", "i": 8, "item": "iron-plate"})
tick(2)
sl = of_type(take(), "slots")
check(sl and sl[-1].get("fl") == [[7, "iron-plate", "rare"], [8, "iron-plate"]],
      f"QL0 filters: a normal filter has two fields: {sl[-1:]}")
send({"t": "inv_filter", "i": 7, "item": ""})
send({"t": "inv_filter", "i": 8, "item": ""})
tick(2)
take()

# --- ghosts: the quality asked for, never the one held ------------------------------------------------
inv.remove(lua.table_from({"name": "transport-belt", "count": 9999}))
send({"t": "build", "item": "transport-belt", "x": fixed(3.5), "y": fixed(3.5), "d": 0, "ghost": 1, "q": "uncommon"})
tick(2)
check(ghost_quality(3.5, 3.5) == "uncommon", f"QL0 ghosts: an uncommon ghost with none held is uncommon: {ghost_quality(3.5, 3.5)}")
inv.insert(lua.table_from({"name": "transport-belt", "count": 5, "quality": "rare"}))
send({"t": "build", "item": "transport-belt", "x": fixed(5.5), "y": fixed(3.5), "d": 0, "ghost": 1})
tick(2)
check(ghost_quality(5.5, 3.5) == "normal", f"QL0 ghosts: a normal ghost with only rare held is normal: {ghost_quality(5.5, 3.5)}")
take()
inv.remove(lua.table_from({"name": "transport-belt", "count": 9999}))

# --- Ctrl+clicks: by name and quality, both ways ------------------------------------------------------
box = spawn("wooden-chest", 2.5, 2.5, force="player")
send(open_cmd(box))
tick(2)
take()
chest = box.get_inventory(g.defines.inventory.chest)


def plates(entity, quality):
    return entity.get_item_count(lua.table_from({"name": "iron-plate", "quality": quality}))


inv.remove(lua.table_from({"name": "iron-plate", "count": 9999}))  # the freeplay kit's plates are normal too
inv.insert(lua.table_from({"name": "iron-plate", "count": 10}))
inv.insert(lua.table_from({"name": "iron-plate", "count": 20, "quality": "uncommon"}))
send({"t": "xfer", "from": "main", "fi": g.find_slot(inv, "iron-plate", "normal"), "k": "all", "u": box.unit_number})
tick(2)
check(plates(chest, "normal") == 10 and plates(chest, "uncommon") == 0 and plates(inv, "uncommon") == 20,
      f"QL0 Ctrl: Ctrl+click on normal plates moves only the normal ones ({plates(chest, 'normal')}, {plates(inv, 'uncommon')})")
send({"t": "xfer", "from": "main", "fi": g.find_slot(inv, "iron-plate", "uncommon"), "k": "all", "u": box.unit_number})
tick(2)
check(plates(inv, "uncommon") == 0 and plates(chest, "uncommon") == 20 and plates(chest, "normal") == 10,
      "QL0 Ctrl: Ctrl+click on uncommon plates in the character moves only them to the chest")
send({"t": "xfer", "from": "chest", "fi": g.find_slot(chest, "iron-plate", "uncommon"), "k": "all", "u": box.unit_number})
tick(2)
check(plates(inv, "uncommon") == 20 and plates(chest, "uncommon") == 0 and plates(chest, "normal") == 10,
      "QL0 Ctrl: Ctrl+click on uncommon plates in the chest brings back only the uncommon ones")
box.destroy()
inv.remove(lua.table_from({"name": "iron-plate", "count": 9999}))
take()

# --- quickbar with a quickbar player (hybrid mode) ----------------------------------------------------
fresh_world(multiplayer=False)
F.make_player(spawn("character", 0.5, 0.5, force="player"))
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(10)
take()
send({"t": "qb_set", "i": 3, "item": "iron-plate", "q": "rare"})
tick(2)
qb = qb_last(take())
check(lua.eval("F.player.get_quick_bar_slot(1, 3).filter.quality") == "rare" and lua.eval("F.player.get_quick_bar_slot(1, 3).filter.name") == "iron-plate",
      "QL0 quickbar: with a player, set_quick_bar_slot gets the name and quality")
check(qb and qb["l"][2] == "iron-plate" and qb.get("lq") == [[3, "rare"]], f"QL0 quickbar: and read back as lq: {qb and qb.get('lq')}")

# --- a takeover copies the quality of the bridge's quickbar -------------------------------------------
fresh_world()
zen_hello = {"t": "hello", "v": 1, "sid": "z1", "w": 1, "pn": "zen"}
send(zen_hello)
tick(4)
take()
send({"t": "qb_set", "i": 1, "item": "transport-belt", "q": "rare"})
tick(1)
take()
zen, fresh = F.create_player(3, "zen", 0.5, 0.5)
tick(2)
take()
slot_filter = zen.get_quick_bar_slot(1, 1).filter
check(slot_filter.name == "transport-belt" and slot_filter.quality == "rare",
      f"QL0 takeover: the player's quickbar slot takes the bridge's quality: {slot_filter.quality}")

# --- QL2b: what is used is the quality asked for or held, never another -------------------------------
# (a bare name counts normal quality only, as the game's get_item_count does; `have` counts one quality)
def have(entity, name, quality):
    return entity.get_item_count(lua.table_from({"name": name, "quality": quality}))


def clear_all(entity, name):
    for q in ("normal", "uncommon", "rare"):
        entity.remove(lua.table_from({"name": name, "count": 9999, "quality": q}))


def built_at(x, y, name):
    for e in F.surface.entities.values():
        if e.name == name and abs(e.position.x - x) < 0.01 and abs(e.position.y - y) < 0.01:
            return True
    return False


fresh_world()
F.charted["0,0"] = True
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(10)
take()
puppet = g.storage.f3d.puppet
inv = puppet.get_main_inventory()
lua.execute(  # (a new runtime: the helper of the first section is gone)
    "function find_slot(inv, name, quality) for i = 1, #inv do local s = inv[i] "
    "if s.valid_for_read and s.name == name and ((s.quality and s.quality.name) or 'normal') == quality then return i end end "
    "return 0 end")
box = spawn("wooden-chest", 2.5, 2.5, force="player")
tick(2)
take()
chest = box.get_inventory(g.defines.inventory.chest)

# Z with 10 uncommon plates and no normal ones: the uncommon ones go, the hand's stack is the one used.
clear_all(inv, "iron-plate")
inv.insert(lua.table_from({"name": "iron-plate", "count": 10, "quality": "uncommon"}))
send({"t": "drop", "item": "iron-plate", "x": fixed(2.5), "y": fixed(2.5), "hs": g.find_slot(inv, "iron-plate", "uncommon")})
tick(2)
take()
check(have(chest, "iron-plate", "uncommon") == 1 and have(inv, "iron-plate", "uncommon") == 9,
      f"QL2b Z: an uncommon plate goes into the chest from the hand's stack: {have(chest, 'iron-plate', 'uncommon')}")

# Z with only uncommon plates and no slot held: nothing goes (a bare name counts normal only).
send({"t": "drop", "item": "iron-plate", "x": fixed(2.5), "y": fixed(2.5)})
tick(2)
msgs = take()
check(have(chest, "iron-plate", "uncommon") == 1 and have(inv, "iron-plate", "uncommon") == 9
      and have(chest, "iron-plate", "normal") == 0 and "You have no iron-plate" in str(msgs),
      "QL2b Z: with only uncommon plates and no slot held, nothing is dropped")

# Z asking for a normal plate when the slot named holds uncommon ones by now (the slots changed on the way): nothing.
stale = g.find_slot(inv, "iron-plate", "uncommon")
send({"t": "drop", "item": "iron-plate", "q": "normal", "x": fixed(2.5), "y": fixed(2.5), "hs": stale})
tick(2)
take()
check(have(chest, "iron-plate", "uncommon") == 1 and have(inv, "iron-plate", "uncommon") == 9,
      "QL2b Z: a normal plate asked for never takes the uncommon ones in the slot named")
box.destroy()
clear_all(inv, "iron-plate")

# A build with q of a quality that has run out builds nothing and takes nothing, though normal ones are held.
clear_all(inv, "transport-belt")
inv.insert(lua.table_from({"name": "transport-belt", "count": 5}))
send({"t": "build", "item": "transport-belt", "x": fixed(4.5), "y": fixed(6.5), "d": 0, "q": "rare"})
tick(2)
take()
check(not built_at(4.5, 6.5, "transport-belt") and have(inv, "transport-belt", "normal") == 5,
      "QL2b build: a quality asked for that has run out builds nothing and takes nothing")

# A build without q and with no stack held builds nothing when only rare belts are held.
clear_all(inv, "transport-belt")
inv.insert(lua.table_from({"name": "transport-belt", "count": 5, "quality": "rare"}))
send({"t": "build", "item": "transport-belt", "x": fixed(6.5), "y": fixed(6.5), "d": 0})
tick(2)
take()
check(not built_at(6.5, 6.5, "transport-belt") and have(inv, "transport-belt", "rare") == 5
      and have(inv, "transport-belt", "normal") == 0,
      "QL2b build: without q or a held stack, only rare belts held builds nothing")
stale = g.find_slot(inv, "transport-belt", "rare")
send({"t": "build", "item": "transport-belt", "q": "normal", "x": fixed(6.5), "y": fixed(6.5), "d": 0, "hs": stale})
tick(2)
take()
check(not built_at(6.5, 6.5, "transport-belt") and have(inv, "transport-belt", "rare") == 5,
      "QL2b build: a normal belt asked for never takes the rare ones in the slot named")
clear_all(inv, "transport-belt")

# An equipment put: slot 0 and no q find only normal pieces; with q they find the rare one.
puppet.grid = F.make_grid(10, 10)
grid = puppet.grid
clear_all(inv, "battery-equipment")
inv.insert(lua.table_from({"name": "battery-equipment", "count": 1, "quality": "rare"}))
send({"t": "eq_put", "kind": "char", "fi": 0, "i": "battery-equipment", "x": 0, "y": 0})
tick(2)
take()
check(len(grid.equipment) == 0 and have(inv, "battery-equipment", "rare") == 1,
      "QL2b equipment: without q, a rare piece in no slot named is left alone")
stale = g.find_slot(inv, "battery-equipment", "rare")
send({"t": "eq_put", "kind": "char", "fi": stale, "i": "battery-equipment", "q": "normal", "x": 0, "y": 0})
tick(2)
take()
check(len(grid.equipment) == 0 and have(inv, "battery-equipment", "rare") == 1,
      "QL2b equipment: a normal piece asked for never takes the rare one in the slot named")
send({"t": "eq_put", "kind": "char", "fi": 0, "i": "battery-equipment", "q": "rare", "x": 0, "y": 0})
tick(2)
take()
check(len(grid.equipment) == 1 and have(inv, "battery-equipment", "rare") == 0,
      "QL2b equipment: with its q, the rare piece goes into the grid")
clear_all(inv, "battery-equipment")

# --- QP0: filters without an item, requests with a quality and a comparator, conflicts by quality ------
fresh_world()
F.charted["0,0"] = True
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(10.5), "y": fixed(10.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(10)
take()

# Filters without an item: a quality and a comparator, normal with = too; kept while another slot changes.
fins = spawn("fast-inserter", 2.5, 4.5, force="player")
send(open_cmd(fins))
send({"t": "set_inserter", "u": fins.unit_number,
      "f": [["", "rare", "="], ["copper-plate", "", ""], ["", "normal", "="]]})
tick(2)
gui = guis(take(), fins)
check(gui and gui[-1]["ins"]["fq"] == [["rare", "="], ["", ""], ["normal", "="], 0, 0]
      and gui[-1]["ins"]["f"][:3] == ["", "copper-plate", ""],
      f"QP0 filters: an item-less filter comes as fq, normal with = too: {gui[-1:]}")
q1 = fins.get_filter(1)
check(q1["name"] is None and q1["quality"] == "rare" and q1["comparator"] == "=",
      f"QP0 filters: an item-less filter is set with its quality and comparator: {q1}")
send({"t": "set_inserter", "u": fins.unit_number,
      "f": [["", "rare", "="], "iron-gear-wheel", ["", "normal", "="]]})
tick(2)
gui = guis(take(), fins)
q1, q2, q3 = fins.get_filter(1), fins.get_filter(2), fins.get_filter(3)
check(q1["name"] is None and q1["quality"] == "rare" and q3["name"] is None and q3["quality"] == "normal"
      and q2["name"] == "iron-gear-wheel" and gui and gui[-1]["ins"]["fq"] == [["rare", "="], 0, ["normal", "="], 0, 0],
      f"QP0 filters: item-less filters kept while another slot changes: {gui[-1:]}")
send({"t": "set_inserter", "u": fins.unit_number, "f": ["", "iron-gear-wheel", ["", "no-such-quality", "="]]})
tick(2)
gui = guis(take(), fins)
check(fins.get_filter(1) is None and fins.get_filter(3) is None and fins.get_filter(2)["name"] == "iron-gear-wheel"
      and gui and gui[-1]["ins"].get("fq") is None,
      f"QP0 filters: a bare \"\" clears, an unknown quality clears, a kept item stays: {gui[-1:]}")

# A splitter's item-less filter: the same rules; its priority and filter are left alone when not sent.
spl = spawn("splitter", 6.0, 2.5, force="player")
send(open_cmd(spl))
send({"t": "set_splitter", "u": spl.unit_number, "o": "right", "f": ["", "rare", ">"]})
tick(2)
gui = guis(take(), spl)
check(gui and gui[-1]["spl"] == {"i": "none", "o": "right", "f": "", "fq": ["rare", ">"]},
      f"QP0 splitter: an item-less filter comes as f \"\" and fq: {gui[-1:]}")
send({"t": "set_splitter", "u": spl.unit_number, "i": "left"})
tick(2)
gui = guis(take(), spl)
check(gui and gui[-1]["spl"] == {"i": "left", "o": "right", "f": "", "fq": ["rare", ">"]},
      f"QP0 splitter: the item-less filter stays when only the input priority is sent: {gui[-1:]}")
send({"t": "set_splitter", "u": spl.unit_number, "f": ""})
tick(2)
gui = guis(take(), spl)
check(gui and gui[-1]["spl"] == {"i": "left", "o": "right", "f": ""}, f"QP0 splitter: \"\" clears it: {gui[-1:]}")

# Requests with a quality and a comparator (the car's section 1).
vcar = spawn("car", -4.5, 4.5, force="player")  # within the character's reach, as the other entities here
send(open_cmd(vcar))
send({"t": "set_section", "u": vcar.unit_number, "i": 0})
tick(2)
take()
lp_sec = vcar.get_logistic_point(g.defines.logistic_member_index.car_requester).get_section(1)


def car_req(msgs):
    """The car's requests by slot (each its wire list), and the messages."""
    gui = guis(msgs, vcar)
    lc = gui[-1].get("lc", {}) if gui else {}
    slots = {f_[6]: f_ for f_ in (lc.get("sec") or [{"f": []}])[0]["f"]}
    return slots, texts(msgs)


send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 1, "item": "iron-plate", "min": 2, "q": "rare"})
tick(2)
slots, msgs = car_req(take())
check(slots.get(1) == ["iron-plate", "rare", 2, -1, "", -1, 1],
      f"QP0 requests: a request for rare comes with its quality and =: {slots.get(1)}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 2, "item": "iron-plate", "min": 0, "q": "normal", "c": ">"})
tick(2)
slots, msgs = car_req(take())
check(2 not in slots and "Slot 1 already asks for that" in msgs,
      f"QP0 conflicts: rare against normal with > conflicts: {msgs}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 2, "item": "iron-plate", "q": "normal"})
tick(2)
slots, msgs = car_req(take())
check(slots.get(2, [None, None])[1] == "normal" and "Slot 1 already asks for that" not in msgs,
      f"QP0 conflicts: rare against normal = does not conflict: {slots.get(2)}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 2})
tick(2)
take()

# An edit that changes only the quality keeps the minimum delivery count (set here by the fake's API).
lp_sec.set_slot(1, lua.table_from({"value": lua.table_from({"type": "item", "name": "iron-plate", "quality": "rare",
                                                             "comparator": "="}),
                                    "min": 2, "minimum_delivery_count": 3}))
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 1, "item": "iron-plate", "min": 2, "q": "uncommon"})
tick(2)
slots, msgs = car_req(take())
check(slots.get(1) == ["iron-plate", "uncommon", 2, -1, "", 3, 1],
      f"QP0 requests: an edit that changes only the quality keeps the minimum delivery count: {slots.get(1)}")

# Any quality: the minimum is 0. Then any against rare conflicts.
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 3, "item": "copper-plate", "min": 4, "q": ""})
tick(2)
slots, msgs = car_req(take())
check(slots.get(3) == ["copper-plate", "", 0, -1, "", -1, 3],
      f"QP0 requests: any quality is a request with no quality and minimum 0: {slots.get(3)}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 4, "item": "copper-plate", "min": 1, "q": "rare"})
tick(2)
slots, msgs = car_req(take())
check(4 not in slots and "Slot 3 already asks for that" in msgs, f"QP0 conflicts: any quality against rare conflicts: {msgs}")

# A comparator other than = asks for no minimum: >= uncommon at 0.
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 5, "item": "iron-gear-wheel", "min": 5,
      "q": "uncommon", "c": "≥"})
tick(2)
slots, msgs = car_req(take())
check(slots.get(5) == ["iron-gear-wheel", "uncommon", 0, -1, "", -1, 5, "≥"],
      f"QP0 requests: >= uncommon comes with its comparator, and its minimum is 0: {slots.get(5)}")

# An unknown quality or comparator is refused and changes nothing.
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 6, "item": "firearm-magazine", "q": "no-such-quality"})
tick(2)
slots, msgs = car_req(take())
check(6 not in slots and "No such quality" in msgs, f"QP0 requests: an unknown quality is refused: {msgs}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 6, "item": "firearm-magazine", "q": "rare", "c": "~"})
tick(2)
slots, msgs = car_req(take())
check(6 not in slots and "No such comparator" in msgs, f"QP0 requests: an unknown comparator is refused: {msgs}")

# Rare against rare with < (no conflict, the two overlap nowhere).
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 6, "item": "firearm-magazine", "min": 2, "q": "rare"})
tick(2)
take()
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 7, "item": "firearm-magazine", "q": "rare", "c": "<"})
tick(2)
slots, msgs = car_req(take())
check(slots.get(7) == ["firearm-magazine", "rare", 0, -1, "", -1, 7, "<"] and "Slot 6 already asks for that" not in msgs,
      f"QP0 conflicts: < rare against rare does not conflict: {slots.get(7)} {msgs}")

# A swap of a rare and a normal slot of one item succeeds.
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 8, "item": "wood", "min": 1, "q": "rare"})
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 9, "item": "wood", "min": 1, "q": "normal"})
tick(2)
take()
send({"t": "swap_requests", "u": vcar.unit_number, "i": 1, "a": 8, "b": 9})
tick(2)
slots, msgs = car_req(take())
check(slots.get(8, [None, None])[1] == "normal" and slots.get(9, [None, None])[1] == "rare" and not msgs,
      f"QP0 conflicts: a swap of a rare and a normal slot of one item succeeds: {slots.get(8)} {slots.get(9)} {msgs}")

# Every quality hidden (no quality mod): normal is still compared, so two requests for one item conflict.
# The fake's qualities are put back afterwards.
lua.execute("hidden_saved = {} for n, q in pairs(prototypes.quality) do hidden_saved[n] = q.hidden; q.hidden = true end")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 10, "item": "transport-belt", "min": 1, "q": "normal"})
tick(2)
slots, msgs = car_req(take())
check(slots.get(10, [None, None])[1] == "normal",
      f"QP0 conflicts, all hidden: a normal request is kept: {slots.get(10)}")
# Normal beside normal, with a comparator: >= normal takes normal too, so it conflicts with = normal (the fake
# refuses only an identical pair, so this one shows the bridge's rule).
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 11, "item": "transport-belt", "q": "normal", "c": "≥"})
tick(2)
slots, msgs = car_req(take())
check(11 not in slots and "Slot 10 already asks for that" in msgs,
      f"QP0 conflicts, all hidden: normal >= against normal = conflicts: {msgs}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 12, "item": "transport-belt", "min": 1, "q": "normal"})
tick(2)
slots, msgs = car_req(take())
check(12 not in slots and "Slot 10 already asks for that" in msgs,
      f"QP0 conflicts, all hidden: the same normal request twice conflicts: {msgs}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 13, "item": "transport-belt", "min": 1, "q": ""})
tick(2)
slots, msgs = car_req(take())
check(13 not in slots and "Slot 10 already asks for that" in msgs,
      f"QP0 conflicts, all hidden: any quality against normal conflicts: {msgs}")
send({"t": "set_request", "u": vcar.unit_number, "i": 1, "s": 14, "item": "pipe", "min": 1, "q": "normal"})
tick(2)
slots, msgs = car_req(take())
check(slots.get(14, [None, None])[0] == "pipe" and "already asks for that" not in msgs,
      f"QP0 conflicts, all hidden: an ordinary request for another item still works: {slots.get(14)} {msgs}")
lua.execute("for n, q in pairs(prototypes.quality) do q.hidden = hidden_saved[n] end")
