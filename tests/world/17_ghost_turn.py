# Bridge test slice 17_ghost_turn.py: a ghost build over a ghost of the same belt turns it (a mid-drag turn), and a
# ghost facing the same way again changes nothing (building.lua's build_ghost). Its own slice, last, so no raw
# F.take_sent() in another slice can drain its messages.
fresh_world()
F.charted["0,0"] = True  # remote building needs charted ground (as 03 charts it)
send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
take()
puppet = g.storage.f3d.puppet
# A tile a few tiles from the character, which is charted (a fresh world's far tiles are not).
TX, TY = math.floor(puppet.position.x) + 3.5, math.floor(puppet.position.y) + 3.5
spot = (fixed(TX), fixed(TY))


def belt_ghosts():
    return [e for e in F.surface.entities.values() if e.name == "entity-ghost" and e.position.x == TX and e.position.y == TY]


send({"t": "build", "item": "transport-belt", "x": spot[0], "y": spot[1], "d": 4, "ghost": 1})
tick(2)
take()
send({"t": "build", "item": "transport-belt", "x": spot[0], "y": spot[1], "d": 0, "ghost": 1})
tick(2)
ghosts = belt_ghosts()
check(len(ghosts) == 1 and ghosts[0].direction == 0,
      f"a ghost build facing north turns the ghost belt there: {[g.direction for g in ghosts]}")
send({"t": "build", "item": "transport-belt", "x": spot[0], "y": spot[1], "d": 0, "ghost": 1})
tick(2)
ghosts = belt_ghosts()
check(len(ghosts) == 1 and ghosts[0].direction == 0,
      f"a ghost build facing the same way again changes nothing: {[g.direction for g in ghosts]}")
# Mined by the bridge, as a right click removes a ghost, so no ghost is left standing.
send({"t": "mine", "u": ghosts[0].unit_number or 0, "p": eid["entity-ghost"], "x": fixed(TX), "y": fixed(TY)})
tick(1)
take()
