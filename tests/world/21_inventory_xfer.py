# Bridge test slice 21_inventory_xfer.py: Shift and Ctrl clicks with a player playing the character (hybrid mode,
# IV0). The game's stack_transfers answers an empty list when it moved nothing (a belt has no place in the
# gun slots), and then the bridge does the move itself: belts go to the trash and back. Any other answer
# ends it there, with the bridge's own path left alone.
fresh_world(multiplayer=False)
F.make_player(spawn("character", 0.5, 0.5, force="player"))
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
send({"t": "focus", "x": fixed(45.5), "y": fixed(30.5), "r": 32})
send({"t": "sub", "c": [[0, 0], [0, 1], [1, 0], [1, 1]]})
tick(10)
take()

puppet = g.storage.f3d.puppet
inv = puppet.get_main_inventory()
trash = puppet.get_inventory(g.defines.inventory.character_trash)


def main_slots():
    g.storage.f3d.slots_sig = None
    tick(31)
    msgs = of_type(take(), "slots")
    return msgs[-1]["l"]["main"] if msgs else []


def trash_list():
    g.storage.f3d.slots_sig = None
    tick(31)
    msgs = of_type(take(), "slots")
    return msgs[-1]["l"]["trash"] if msgs else []


def slot_of(slots, name):
    return next((i + 1 for i, v in enumerate(slots) if v != 0 and v[0] == name), None)


def calls():
    return lua.eval("(F.stack_transfer_calls and #F.stack_transfer_calls) or 0")


def xfer_now(role, fi, kind):
    send({"t": "xfer", "from": role, "fi": fi, "k": kind})
    tick(2)
    return take()


inv.insert(lua.table_from({"name": "transport-belt", "count": 30}))
belts0, trash0 = inv.get_item_count("transport-belt"), trash.get_item_count("transport-belt")
belt_at = slot_of(main_slots(), "transport-belt")
belt_n = main_slots()[belt_at - 1][1]
calls0 = calls()
xfer_now("main", belt_at, "stack")
check(calls() == calls0 + 1, "IV0 player: the game is asked (stack_transfers) first")
check(trash.get_item_count("transport-belt") == trash0 + belt_n and inv.get_item_count("transport-belt") == belts0 - belt_n,
      f"IV0 player: an empty answer, so the bridge moves the belts to the trash: {belt_n}")
xfer_now("trash", slot_of(trash_list(), "transport-belt"), "stack")
check(inv.get_item_count("transport-belt") == belts0 and trash.get_item_count("transport-belt") == trash0,
      "IV0 player: and back from the trash")

# An answer that isn't empty ends it: the game is taken to have moved the stack, so the bridge leaves it be.
lua.execute("F.stack_transfers = function(args) return { args } end")
calls0 = calls()
xfer_now("main", slot_of(main_slots(), "transport-belt"), "stack")
check(calls() == calls0 + 1 and inv.get_item_count("transport-belt") == belts0,
      "IV0 player: an answer that isn't empty ends it, the bridge moves nothing")
lua.execute("F.stack_transfers = nil")
inv.remove(lua.table_from({"name": "transport-belt", "count": 9999}))
trash.remove(lua.table_from({"name": "transport-belt", "count": 9999}))
