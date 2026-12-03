-- An unleashed-bridge addition (not in the Zenith bridge). Sends `u.wd`: the wind of the client's
-- surface, its speed and the way it blows towards, so the client sways trees as the game does. Noted
-- once a state round, from movers.lua.

local transport = require("scripts.transport")

local M = {}

-- Units: the speed in 1/100000 tile a tick, the orientation in thousandths of a turn (0 north, clockwise).
local SPEED_UNITS = 100000
local TURN_UNITS = 1000
-- The wind is sent again when its speed moves by more than this share of the last sent, or its
-- orientation by more than this many units.
local SPEED_SHARE = 0.02
local TURN_CHANGE = 5
-- How often an unchanged wind is sent again, for a client that has resynced.
local RESEND_TICKS = 1800

-- The field `k` of the surface, or nil when the game errors on it or it is nil.
local function read(surface, k)
  local ok, v = pcall(function()
    return surface[k]
  end)
  if ok and type(v) == "number" then
    return v
  end
  return nil
end

-- Whether the wind (`speed`, `turn` in units) has moved on from what was last sent (`k`).
local function moved(k, speed, turn)
  local along = math.abs(turn - k.o)
  along = math.min(along, TURN_UNITS - along)
  return math.abs(speed - k.s) > SPEED_SHARE * k.s or along > TURN_CHANGE
end

--- Notes the client's wind (`s`, as movers.lua's storage): sends `u.wd` when it isn't sent yet, when it
--- has changed (see SPEED_SHARE and TURN_CHANGE), or RESEND_TICKS have passed since it was sent.
function M.note_round(s)
  local surface = game.get_surface(s.surface_index)
  local speed, turn = surface and read(surface, "wind_speed"), surface and read(surface, "wind_orientation")
  if not (speed and turn) then
    return
  end
  local units = math.floor(speed * SPEED_UNITS + 0.5)
  local orient = math.floor(turn * TURN_UNITS + 0.5) % TURN_UNITS
  local now = game.tick
  local k = s.u2d_wind
  if k and now - k.sent < RESEND_TICKS and not moved(k, units, orient) then
    return
  end
  s.u2d_wind = { s = units, o = orient, sent = now }
  transport.send_reliable({ t = "u.wd", s = units, o = orient })
end

return M
