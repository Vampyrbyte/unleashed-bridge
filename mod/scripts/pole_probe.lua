-- Which poles a pole of an item would wire to at a spot (`pole_wires`, client's preview). The client
-- draws the copper wires a pole would make; the game chooses them, so the bridge asks it. The probe
-- makes a ghost of the pole there, reads the ghost's copper wires and destroys the ghost, all in one
-- tick: it raises no events and adds no undo entry, and nothing stays on the surface. (Measured: a
-- ghost made by create_entity gets the same copper wires a real pole built there gets.)

local registry = require("scripts.registry")
local transport = require("scripts.transport")
local puppet = require("scripts.puppet")

local M = {}

-- Odd sizes centre on a tile, even sizes on a tile corner, like the game. Rails sit on a two-tile
-- grid with their centres on odd coordinates (as building.lua does).
local function snap(v, size, grid)
  if grid == 2 then
    return math.floor(v / 2) * 2 + 1
  end
  if size % 2 == 1 then
    return math.floor(v) + 0.5
  end
  return math.floor(v + 0.5)
end

local function grid_size(proto)
  local ok, g = pcall(function() return proto.build_grid_size end)
  return ok and g or 1
end

-- The unit numbers of the real entities a ghost's copper wires join (ghosts of other ghosts are
-- skipped). Reads are in pcall at the caller, so the ghost is always destroyed.
local function wired_units(ghost)
  local units = {}
  local connector = ghost.get_wire_connector(defines.wire_connector_id.pole_copper, false)
  for _, conn in ipairs(connector and connector.connections or {}) do
    local o = conn.target.owner
    if o.type ~= "entity-ghost" and o.unit_number then
      units[#units + 1] = o.unit_number
    end
  end
  return units
end

-- cmd {item, x, y (1/256 tiles, the cursor), i (request id)}: answers `pwr` with the request's `i`,
-- the snapped position `x`, `y` (1/256 tiles) and `w`, the unit numbers of the poles it would wire
-- to. A blocked spot (no ghost) gives an empty `w`. Anything but an electric pole gets no reply.
function M.wires(cmd)
  local c = puppet.get()
  if not c then
    return
  end
  local item_name = tostring(cmd.item or "")
  local item = prototypes.item[item_name]
  local proto = item and registry.place_result(item)
  if not proto or proto.type ~= "electric-pole" then
    return
  end
  local fx, fy = tonumber(cmd.x), tonumber(cmd.y)
  if not fx or not fy then
    return
  end
  local w, h = proto.tile_width, proto.tile_height
  local grid = grid_size(proto)
  local sx = snap(fx / 256, w, grid)
  local sy = snap(fy / 256, h, grid)
  local surface = puppet.surface(c)
  local units = {}
  local ok, ghost = pcall(function()
    return surface.create_entity({ name = "entity-ghost", inner_name = proto.name,
      position = { x = sx, y = sy }, force = c.force })
  end)
  if ok and ghost then
    local read, found = pcall(wired_units, ghost)
    if read then
      units = found
    end
    ghost.destroy()
  end
  transport.send_text("pwr", ',"i":' .. math.floor(tonumber(cmd.i) or 0) .. ',"x":' .. math.floor(sx * 256 + 0.5)
    .. ',"y":' .. math.floor(sy * 256 + 0.5) .. ',"w":[' .. table.concat(units, ",") .. "]")
end

return M
