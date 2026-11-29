# Bridge test slice 10_u2d_speeds.py: `u.sp`, a working crafting machine's live crafting speed (u2d_speeds.lua).
# --- crafting speed -----------------------------------------------------------------------------------
def speed_msgs(n):
    """Runs n ticks and returns the (unit, speed in thousandths) pairs of the `u.sp` messages sent meanwhile.
    A hello first, as lamp_colors does: it keeps the test client alive (the
    bridge drops a client silent for 600 ticks, session.lua TIMEOUT; a real client says hello every second)."""
    send({"t": "hello", "v": 1, "sid": "s1", "w": 1})
    tick(n)
    pairs = []
    for m in of_type(take(), "u.sp"):
        l = m["l"]
        pairs += [(l[i], l[i + 1]) for i in range(0, len(l), 2)]
    return pairs


asm = spawn("assembling-machine-1", 18.5, 2.5, force="player")
asm.status = g.defines.entity_status.working
asm.crafting_speed = 1.25
sp = speed_msgs(120)
check((asm.unit_number, 1250) in sp, f"u.sp: a working machine's crafting speed is sent in thousandths: {sp}")
asm.crafting_speed = 2.0
sp = speed_msgs(400)
check((asm.unit_number, 2000) in sp, f"u.sp: a changed speed is sent again once read: {sp}")
asm.status = g.defines.entity_status.no_power
speed_msgs(120)
asm.status = g.defines.entity_status.working
sp = speed_msgs(120)
check((asm.unit_number, 2000) in sp, f"u.sp: a machine that stops and starts again sends its speed again: {sp}")
drill = spawn("electric-mining-drill", 22.5, 2.5, force="player")
drill.status = g.defines.entity_status.working
sp = speed_msgs(120)
check(all(u != drill.unit_number for u, _ in sp), f"u.sp: a mining drill is not a crafting machine, sends none: {sp}")
asm.destroy()
drill.destroy()
take()
