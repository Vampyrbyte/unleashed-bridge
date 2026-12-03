-- An unleashed-bridge addition (not in the Zenith bridge). Sends `u.ss`: each machine's status as a
-- small code, so the client can light the machine's status light. The codes are the game's own
-- statuses grouped into a few kinds. Called from movers.lua's state rounds, with the states they found.

local transport = require("scripts.transport")

local M = {}

-- The machines whose status is sent: those with graphics that depend on their status.
local STATUS_TYPES = {
  ["assembling-machine"] = true, furnace = true, ["mining-drill"] = true, lab = true, ["rocket-silo"] = true,
  beacon = true, radar = true,
}
-- The code for each defines.entity_status name (2.x). A status not listed is idle (code 1). A name
-- the game lacks is simply not found.
local CODE_OF_NAME = {
  working = 0,
  no_power = 2,
  low_power = 3,
  no_fuel = 4,
  no_ingredients = 5, no_input_fluid = 5, item_ingredient_shortage = 5, fluid_ingredient_shortage = 5,
  low_input_fluid = 5, missing_required_fluid = 5,
  full_output = 6, full_burnt_result_output = 6, not_enough_space_in_output = 6,
  no_minable_resources = 7,
  disabled = 8, disabled_by_control_behavior = 8, disabled_by_script = 8, marked_for_deconstruction = 8,
}
-- How often an unchanged status is sent again, for a client that has resynced.
local RESEND_TICKS = 1800

-- The code for each defines.entity_status value, built on first use.
local code_of_value
local function code_of(status)
  if not code_of_value then
    code_of_value = {}
    for name, code in pairs(CODE_OF_NAME) do
      local value = defines.entity_status[name]
      if value ~= nil then
        code_of_value[value] = code
      end
    end
  end
  return code_of_value[status] or 1
end

--- Notes one found entity's status for this client (`s`, as movers.lua's). `on` is not used here; it is
--- taken for the same signature as u2d_speeds.note. Appends `unit, code` to `out` when the code should
--- go to the client: when it changed, or RESEND_TICKS have passed since it was sent. An idle machine's
--- status is sent too.
function M.note(s, e, unit, on, out)
  if not STATUS_TYPES[e.type] then
    return
  end
  s.u2d_status = s.u2d_status or {}
  local known = s.u2d_status
  local code = code_of(e.status)
  local now = game.tick
  local k = known[unit]
  if not k or k.code ~= code or now - k.sent >= RESEND_TICKS then
    out[#out + 1] = unit
    out[#out + 1] = code
    known[unit] = { code = code, sent = now }
  end
end

--- Forgets a unit's status for this client (`s`): called when the round no longer finds the unit, so
--- its status goes again when it comes back.
function M.forget(s, unit)
  if s.u2d_status then
    s.u2d_status[unit] = nil
  end
end

--- Sends `out` as one `u.ss` message, when it isn't empty.
function M.send(out)
  if #out > 0 then
    transport.send_reliable({ t = "u.ss", l = out })
  end
end

return M
