-- An unleashed-bridge addition (not in the Zenith bridge). Sends `u.sp`: each working crafting
-- machine's current crafting speed, so the client animates it as fast as the game does. The speed
-- includes modules, beacons and quality (LuaEntity.crafting_speed), which the client can't work out
-- itself. Called from movers.lua's state rounds, with the states they found.

local transport = require("scripts.transport")

local M = {}

-- The machines whose speed is sent: crafting machines with a crafting speed.
local CRAFTING = { ["assembling-machine"] = true, ["furnace"] = true, ["rocket-silo"] = true }
-- How often a working machine's speed is read again.
local CHECK_TICKS = 300
-- How often an unchanged speed is sent again, for a client that has resynced.
local RESEND_TICKS = 1800

--- Notes one found entity's state for this client (`s`, as movers.lua's), appending
--- `unit, speed in thousandths` to `out` when its speed should go to the client.
function M.note(s, e, unit, on, out)
  s.u2d_speed = s.u2d_speed or {}
  local known = s.u2d_speed
  if on ~= 1 then
    known[unit] = nil
    return
  end
  if not CRAFTING[e.type] then
    return
  end
  local now = game.tick
  local k = known[unit]
  if k and now - k.read < CHECK_TICKS then
    return
  end
  local ok, v = pcall(function()
    return e.crafting_speed
  end)
  if not ok or type(v) ~= "number" then
    return
  end
  local milli = math.floor(v * 1000 + 0.5)
  if not k or k.milli ~= milli or now - k.sent >= RESEND_TICKS then
    out[#out + 1] = unit
    out[#out + 1] = milli
    known[unit] = { milli = milli, read = now, sent = now }
  else
    k.read = now
  end
end

--- Sends `out` as one `u.sp` message, when it isn't empty.
function M.send(out)
  if #out > 0 then
    transport.send_reliable({ t = "u.sp", l = out })
  end
end

return M
