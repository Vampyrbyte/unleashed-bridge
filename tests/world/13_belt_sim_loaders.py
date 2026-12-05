# Bridge test slice 13_belt_sim_loaders.py: loader lanes' mode (lm extra) and state (la) for a belt-simulating client.
def bs_la(msgs):
    """Every `la` record in msgs' bs parts, in order: [key, active, item, stack]."""
    out = []
    for m in of_type(msgs, "bs"):
        la = m.get("la", [])
        out += [la[i:i + 4] for i in range(0, len(la), 4)]
    return out


fresh_world()
ld_item = lua.eval('function(n) return package.loaded["scripts.registry"].item_id(n) end')
lx, ly = 400.5, 400.5
# An output loader on an infinity chest, a belt, an input loader on a wooden chest.
ld_src = spawn("infinity-chest", lx - 1, ly, force="player")
ld_src.get_inventory(g.defines.inventory.chest).insert(lua.table_from({"name": "iron-plate", "count": 100}))
ld_out = spawn("loader", lx, ly, force="player", direction=4, loader_type="output")
ld_belt = spawn("transport-belt", lx + 1, ly, force="player", direction=4)
ld_in = spawn("loader", lx + 2, ly, force="player", direction=4, loader_type="input")
ld_dst = spawn("wooden-chest", lx + 3, ly, force="player")
ld_out.loader_container = ld_src
ld_in.loader_container = ld_dst
F.link_belts(ld_out, ld_belt)
F.link_belts(ld_belt, ld_in)
lo_u, lb_u, li_u = (int(e.unit_number) for e in (ld_out, ld_belt, ld_in))
send({"t": "hello", "v": 1, "sid": "s1", "w": 1, "z": 1, "bl": 1, "bs": 1})
send({"t": "focus", "x": fixed(lx), "y": fixed(ly), "r": 48})
send({"t": "bfar", "r": 0, "n": 16, "m": 0})
say(z=1, bl=1, bs=1)
alive(14)
first = take()
fbs = bs_of(first)
check(all(fbs["lm"].get(u * 8 + i, [0] * 11)[0] == 7 for u in (lo_u, li_u) for i in (1, 2))
      and [fbs["lm"][lo_u * 8 + i][9] for i in (1, 2)] == [2, 2] and [fbs["lm"][li_u * 8 + i][9] for i in (1, 2)] == [1, 1]
      and fbs["lm"][lb_u * 8 + 1][9] == 0,
      f"la: a loader's lanes are kind 7, their extra 2 (output) and 1 (input), a belt's 0: {fbs['lm'].get(lo_u * 8 + 1)} {fbs['lm'].get(li_u * 8 + 1)}")
first_la = bs_la(first)
by_key = {r[0]: r[1:] for r in first_la}
check(set(by_key) == {lo_u * 8 + 1, lo_u * 8 + 2, li_u * 8 + 1, li_u * 8 + 2} and len(first_la) == 4
      and by_key[lo_u * 8 + 1] == [1, ld_item("iron-plate"), 1] and by_key[lo_u * 8 + 2] == [1, ld_item("iron-plate"), 1]
      and by_key[li_u * 8 + 1] == [1, 0, 0] and by_key[li_u * 8 + 2] == [1, 0, 0],
      f"la: the first update has a record a loader lane (an output loader puts iron plates, an input one with room takes): {first_la}")
alive(24)
check(not bs_la(take()), "la: an update with nothing changed sends none")
# The stack size setting changes what an output loader puts.
ld_out.loader_belt_stack_size_override = 2
alive(12)
stack_la = bs_la(take())
check(sorted(r[0] for r in stack_la) == [lo_u * 8 + 1, lo_u * 8 + 2] and all(r[1:] == [1, ld_item("iron-plate"), 2] for r in stack_la),
      f"la: a new stack size is sent for the output loader's lanes only: {stack_la}")
# Without a setting of its own: the prototype's largest (3 here) the force's bonus allows, 1 + bonus.
ld_out.loader_belt_stack_size_override = 0
alive(12)
none_la = bs_la(take())
check(len(none_la) == 2 and all(r[1:] == [1, ld_item("iron-plate"), 1] for r in none_la),
      f"la: no override and no bonus: stack 1, still active: {none_la}")
g.game.forces.player.belt_stack_size_bonus = 1
alive(12)
bonus_la = bs_la(take())
check(sorted(r[0] for r in bonus_la) == [lo_u * 8 + 1, lo_u * 8 + 2] and all(r[1:] == [1, ld_item("iron-plate"), 2] for r in bonus_la),
      f"la: no override, bonus 1, prototype 3: stack min(3, 1 + 1) = 2: {bonus_la}")
g.game.forces.player.belt_stack_size_bonus = 5
alive(12)
cap_la = bs_la(take())
check(all(r[1:] == [1, ld_item("iron-plate"), 3] for r in cap_la) and len(cap_la) == 2,
      f"la: a bonus past the prototype's largest stack is held to it: {cap_la}")
# An empty source chest: the output loader's lanes go inactive.
ld_src.get_inventory(g.defines.inventory.chest).remove(lua.table_from({"name": "iron-plate", "count": 100}))
alive(12)
empty_la = bs_la(take())
check(sorted(r[0] for r in empty_la) == [lo_u * 8 + 1, lo_u * 8 + 2] and all(r[1:] == [0, 0, 0] for r in empty_la),
      f"la: emptying the source chest sends active 0 (item, stack 0) for its lanes: {empty_la}")
# An input loader's lane whose front item its filters refuse.
ld_in.loader_filter_mode = "blacklist"
ld_in.set_filter(1, "iron-plate")
F.put_on_belt(ld_in, 1, "iron-plate", 0.1, 9701)
alive(12)
refused = {r[0]: r[1:] for r in bs_la(take())}
check(refused.get(li_u * 8 + 1) == [0, 0, 0] and li_u * 8 + 2 not in refused,
      f"la: an input loader lane whose front item the blacklist refuses is inactive, the other lane unchanged: {refused}")
# The lane's meta sent again brings its state again.
send({"t": "bre", "l": [li_u * 8 + 1]})
alive(12)
again = take()
check(li_u * 8 + 1 in bs_of(again)["lm"] and [r for r in bs_la(again) if r[0] == li_u * 8 + 1] == [[li_u * 8 + 1, 0, 0, 0]],
      f"la: a lane's state goes again with its lm: {bs_la(again)}")
