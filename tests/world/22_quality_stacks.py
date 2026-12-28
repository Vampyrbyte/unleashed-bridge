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
