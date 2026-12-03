-- An unleashed-bridge addition (not in the Zenith bridge). Sends `u.md`: the modules in each machine's
-- and beacon's module slots, so the client can draw them. Called from movers.lua's state rounds, with
-- the states they found.

local transport = require("scripts.transport")
local registry = require("scripts.registry")

local M = {}

-- The machines and beacons with a module inventory.
local MODULE_TYPES = {
  ["assembling-machine"] = true, furnace = true, ["rocket-silo"] = true, lab = true, ["mining-drill"] = true,
  beacon = true,
}
-- How often a machine's modules are read again.
local CHECK_TICKS = 300
-- How often unchanged modules are sent again, for a client that has resynced.
local RESEND_TICKS = 1800

-- The item id of each slot's module, in slot order: 0 for an empty slot. Nil when the entity has no
-- module inventory.
local function read_modules(e)
  local ok, list = pcall(function()
    local inv = e.get_module_inventory()
    if inv == nil then
      return nil
    end
    local ids = {}
    for i = 1, #inv do
      local stack = inv[i]
      ids[i] = stack.valid_for_read and registry.item_id(stack.name) or 0
    end
    return ids
  end)
  if ok then
    return list
  end
  return nil
end

local function same_list(a, b)
  if #a ~= #b then
    return false
  end
  for i = 1, #a do
    if a[i] ~= b[i] then
      return false
    end
  end
  return true
end

--- Notes one found entity's module slots for this client (`s`, as movers.lua's). `on` is not used here;
--- it is taken for the same signature as u2d_speeds.note. Appends `unit, n, item id x n` to `out` when
--- the slots should go to the client: when they changed, or RESEND_TICKS have passed since they were sent.
--- Read again every CHECK_TICKS.
function M.note(s, e, unit, on, out)
  s.u2d_modules = s.u2d_modules or {}
  local known = s.u2d_modules
  if e.valid == false then
    known[unit] = nil
    return
  end
  if not MODULE_TYPES[e.type] then
    return
  end
  local now = game.tick
  local k = known[unit]
  if k and now - k.read < CHECK_TICKS then
    return
  end
  local ids = read_modules(e)
  if not ids then
    return
  end
  if not k or not same_list(k.ids, ids) or now - k.sent >= RESEND_TICKS then
    out[#out + 1] = unit
    out[#out + 1] = #ids
    for _, id in ipairs(ids) do
      out[#out + 1] = id
    end
    known[unit] = { ids = ids, read = now, sent = now }
  else
    k.read = now
  end
end

--- Sends `out` as one `u.md` message, when it isn't empty.
function M.send(out)
  if #out > 0 then
    transport.send_reliable({ t = "u.md", l = out })
  end
end

return M
