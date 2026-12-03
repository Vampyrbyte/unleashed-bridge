# Bridge test slice 11_u2d_status_modules.py: `u.ss`, a machine's status code (u2d_status.lua), and `u.md`, the
# modules in a machine's or beacon's slots (u2d_modules.lua).
# --- helpers ------------------------------------------------------------------------------------------
def sent_lists(n, t):
    """Runs n ticks and returns the `l` lists of the `t` messages sent meanwhile. A hello first, as
    speed_msgs in 10 does: it keeps the test client alive (session.lua TIMEOUT)."""
    send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
    tick(n)
    return [m["l"] for m in of_type(take(), t)]


def pairs_of(lists):
    """The (unit, value) pairs of flat `[unit, value, ...]` lists."""
    return [(l[i], l[i + 1]) for l in lists for i in range(0, len(l), 2)]


def modules_of(lists):
    """The slot lists of `u.md` messages: unit -> [item id per slot]."""
    out = {}
    for l in lists:
        i = 0
        while i < len(l):
            n = l[i + 1]
            out[l[i]] = l[i + 2:i + 2 + n]
            i += 2 + n
    return out


speed_id = lua.eval('function() return package.loaded["scripts.registry"].item_id("speed-module") end')()

# --- status codes -------------------------------------------------------------------------------------
asm = spawn("assembling-machine-1", 18.5, 2.5, force="player")
asm.status = g.defines.entity_status.working
ss = pairs_of(sent_lists(120, "u.ss"))
check((asm.unit_number, 0) in ss, f"u.ss: a working machine sends code 0: {ss}")
asm.status = g.defines.entity_status.no_power
ss = pairs_of(sent_lists(120, "u.ss"))
check((asm.unit_number, 2) in ss, f"u.ss: no power sends code 2 within 120 ticks: {ss}")
ss = pairs_of(sent_lists(400, "u.ss"))
check(all(u != asm.unit_number for u, _ in ss), f"u.ss: an unchanged status is not sent again in 400 ticks: {ss}")
asm.status = g.defines.entity_status.no_ingredients
ss = pairs_of(sent_lists(120, "u.ss"))
check((asm.unit_number, 5) in ss, f"u.ss: no ingredients sends code 5: {ss}")
asm.status = g.defines.entity_status.working  # (code 5 to code 5 sends nothing: the change is to 0 first)
sent_lists(120, "u.ss")
asm.status = g.defines.entity_status.item_ingredient_shortage
ss = pairs_of(sent_lists(120, "u.ss"))
check((asm.unit_number, 5) in ss, f"u.ss: item ingredient shortage (2.x) sends code 5: {ss}")
asm.status = g.defines.entity_status.missing_science_packs
ss = pairs_of(sent_lists(120, "u.ss"))
check((asm.unit_number, 1) in ss, f"u.ss: a status not listed is idle, code 1: {ss}")
asm.status = g.defines.entity_status.disabled_by_control_behavior
ss = pairs_of(sent_lists(120, "u.ss"))
check((asm.unit_number, 8) in ss, f"u.ss: disabled by control behaviour sends code 8: {ss}")
# A resync clears what was sent: the statuses come again, without waiting for a change.
send({"t": "resync", "full": 1})
ss = pairs_of(sent_lists(120, "u.ss"))
check((asm.unit_number, 8) in ss, f"u.ss: a resync sends the statuses again within 120 ticks: {ss}")
# A destroyed machine's entry is forgotten (movers.lua's sweep, u2d_status.forget).
asm_unit = asm.unit_number
check(g.storage.f3d.u2d_status[asm_unit] is not None, "u.ss: the machine's entry is kept while it stands")
asm.destroy()
sent_lists(120, "u.ss")
check(g.storage.f3d.u2d_status[asm_unit] is None, "u.ss: a destroyed machine's entry is forgotten")
take()

# --- module slots -------------------------------------------------------------------------------------
# A beacon with two speed modules, one in each slot: its slot list goes out, and removing one sends it again.
bcn = spawn("beacon", 26.5, 2.5, force="player")
mods = F.inventories[bcn]["modules"]
mods[1].set_stack(lua.table_from({"name": "speed-module", "count": 1}))
mods[2].set_stack(lua.table_from({"name": "speed-module", "count": 1}))
md = modules_of(sent_lists(120, "u.md"))
check(md.get(bcn.unit_number) == [speed_id, speed_id], f"u.md: a beacon's two module slots: {md}")
mods[2].clear()
md = modules_of(sent_lists(320, "u.md"))  # (read every 300 ticks, u2d_modules.lua)
check(md.get(bcn.unit_number) == [speed_id, 0], f"u.md: a removed module sends its empty slot as 0: {md}")
md = modules_of(sent_lists(400, "u.md"))
check(bcn.unit_number not in md, f"u.md: unchanged modules are not sent again in 400 ticks: {md}")
send({"t": "resync", "full": 1})
md = modules_of(sent_lists(320, "u.md"))
check(md.get(bcn.unit_number) == [speed_id, 0], f"u.md: a resync sends the modules again within 320 ticks: {md}")
bcn_unit = bcn.unit_number
bcn.destroy()
sent_lists(320, "u.md")
check(g.storage.f3d.u2d_modules[bcn_unit] is None, "u.md: a destroyed beacon's entry is forgotten")
take()
