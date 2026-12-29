-- Entity record serialization and wire-signature helpers for world.lua.
-- Reads game entities and writes `storage.f3d.stock_ghosts` for rolling stock ghosts.

local registry = require("scripts.registry")
local transport = require("scripts.transport")
local alt_mode = require("scripts.alt_mode")
local belt_switch = require("scripts.belt_switch")
local entity_ui = require("scripts.entity_ui")
local perf = require("scripts.perf")
local u2d_variants = require("scripts.u2d_variants") -- unleashed: tree and rock variants

local M = {}

local function fixed(v)
  return math.floor(v * 256 + 0.5)
end

-- Which sides a pipe connects on, as a bitmask: 1 north, 2 east, 4 south, 8 west. Only ordinary
-- connections to something (a pipe-to-ground's underground side isn't one).
local function pipe_mask(entity)
  local mask = 0
  local p = entity.position
  -- 2.1 has no LuaEntity.fluidbox: fluid boxes are counted by fluids_count.
  for i = 1, entity.fluids_count do
    for _, c in pairs(entity.get_fluid_box_pipe_connections(i) or {}) do
      if c.target and c.connection_type == "normal" then
        local dx, dy = c.target_position.x - p.x, c.target_position.y - p.y
        if math.abs(dy) >= math.abs(dx) then
          mask = bit32.bor(mask, dy < 0 and 1 or 4)
        else
          mask = bit32.bor(mask, dx > 0 and 2 or 8)
        end
      end
    end
  end
  return mask
end

-- The four sides, as the bits of `pc` and `jn` (1 north, 2 east, 4 south, 8 west), with the offset of the tile beside
-- each and whether the side runs north-south.
local SIDES = {
  { bit = 1, dx = 0, dy = -1, vertical = true },
  { bit = 2, dx = 1, dy = 0, vertical = false },
  { bit = 4, dx = 0, dy = 1, vertical = true },
  { bit = 8, dx = -1, dy = 0, vertical = false },
}
local SIDE_BIT = { north = 1, east = 2, south = 4, west = 8 }

-- Whether a direction (defines.direction, 16 of them) leads north or south.
local function runs_north_south(direction)
  return direction == defines.direction.north or direction == defines.direction.south
end

-- Which sides a wall or gate (or a ghost of one) joins, as bits (jn): a wall 1, 2, 4, 8 (north, east, south, west),
-- a gate 16, 32, 64, 128. A real one asks the game. A ghost looks at the tiles beside it: a wall counts on every
-- side, a gate only along its line, and a gate ghost has only the two sides along its own line.
local function wall_sides(entity)
  local bits = 0
  if entity.type ~= "entity-ghost" then
    local nb = entity.wall_neighbours
    for name, bit in pairs(SIDE_BIT) do
      local o = nb[name]
      if o and o.unit_number ~= entity.unit_number then
        local kind = o.type == "entity-ghost" and o.ghost_type or o.type
        bits = bit32.bor(bits, kind == "gate" and bit * 16 or bit)
      end
    end
    return bits
  end
  local kind = entity.ghost_type
  local line = runs_north_south(entity.direction)
  local p = entity.position
  local px, py = math.floor(p.x), math.floor(p.y)
  -- One search over the tile and the ring around it; each wall, gate or ghost in the ring goes onto the side it stands
  -- on (its tile is one step from this one's). The first found on a side counts.
  local found = {}
  for _, o in pairs(entity.surface.find_entities_filtered({
      area = { { px - 1, py - 1 }, { px + 2, py + 2 } }, type = { "wall", "gate", "entity-ghost" } })) do
    local okind = o.type == "entity-ghost" and o.ghost_type or o.type
    local dx, dy = math.floor(o.position.x) - px, math.floor(o.position.y) - py
    if registry.is_wall(okind) then
      for i, side in ipairs(SIDES) do
        if side.dx == dx and side.dy == dy and not found[i] then
          found[i] = { o = o, kind = okind }
        end
      end
    end
  end
  for i, side in ipairs(SIDES) do
    local f = found[i]
    if f and (kind ~= "gate" or side.vertical == line) then
      if f.kind == "wall" then
        bits = bit32.bor(bits, side.bit)
      elseif side.vertical == runs_north_south(f.o.direction) then
        bits = bit32.bor(bits, side.bit * 16)
      end
    end
  end
  return bits
end

-- Whether the tile centre (cx, cy) lies in the box of the heat neighbour `n`, rounded outwards to whole tiles. The one
-- test heat_sides and heat_mask share.
local function in_heat_box(n, cx, cy)
  local b = n.bounding_box
  local l, t = math.floor(b.left_top.x), math.floor(b.left_top.y)
  local r, bt = math.ceil(b.right_bottom.x), math.ceil(b.right_bottom.y)
  return cx >= l and cx <= r and cy >= t and cy <= bt
end

-- Which sides a heat pipe (or a ghost of one) joins, as bits (jn): the sides whose neighbouring tile's centre lies
-- in a heat neighbour's box.
local function heat_sides(entity)
  local p = entity.position
  local neighbours = entity.heat_neighbours  -- read once: each read builds a new list
  local bits = 0
  for _, side in ipairs(SIDES) do
    for _, n in ipairs(neighbours) do
      if in_heat_box(n, p.x + side.dx, p.y + side.dy) then
        bits = bit32.bor(bits, side.bit)
        break
      end
    end
  end
  return bits
end

-- A prototype position as x and y: `{x = , y = }` or `{[1] = , [2] = }`.
local function xy(v)
  return v.x or v[1], v.y or v[2]
end

-- The tile step of each cardinal direction (defines.direction: north 0, east 4, south 8, west 12).
local STEP = {
  [0] = { 0, -1 }, [4] = { 1, 0 }, [8] = { 0, 1 }, [12] = { -1, 0 },
}
-- How many heat connections a reactor's bits (hc) can name.
local HEAT_CONNECTIONS_MAX = 32

-- The heat connections of an entity's prototype (a ghost's ghost_prototype), or none.
local function heat_connections(entity)
  local proto = entity.type == "entity-ghost" and entity.ghost_prototype or entity.prototype
  local hb = proto.heat_buffer_prototype
  return hb and hb.connections or {}
end

-- Whether the reactor `n` (a neighbour) has a connection on the tile (tx, ty) that faces back along `dir`.
local function leads_back(n, tx, ty, dir)
  local back = (dir + 8) % 16
  local np = n.position
  for _, c in ipairs(heat_connections(n)) do
    local ox, oy = xy(c.position)
    if c.direction == back and math.floor(np.x + ox) == math.floor(tx) and math.floor(np.y + oy) == math.floor(ty) then
      return true
    end
  end
  return false
end

-- Whether the tile (tx, ty), beyond a reactor's connection facing `dir`, is joined: a heat neighbour's box holds it,
-- and a neighbour that is a reactor too leads back to it with a connection of its own.
local function heat_joined_at(neighbours, tx, ty, dir)
  for _, n in ipairs(neighbours) do
    local kind = n.type == "entity-ghost" and n.ghost_type or n.type
    if in_heat_box(n, tx, ty) and (kind ~= "reactor" or leads_back(n, tx, ty, dir)) then
      return true
    end
  end
  return false
end

-- Which heat connections of a reactor (or a ghost of one) are joined, as bits (hc): bit i - 1 for connection i of its
-- prototype's heat_buffer_prototype. A connection is joined when the tile beyond it is joined (heat_joined_at).
local function heat_mask(entity)
  local p = entity.position
  local neighbours = entity.heat_neighbours  -- read once: each read builds a new list
  if #neighbours == 0 then
    return 0
  end
  local mask = 0
  local conns = heat_connections(entity)
  for i = 1, math.min(#conns, HEAT_CONNECTIONS_MAX) do
    local c = conns[i]
    local step = STEP[c.direction]
    if step then
      local ox, oy = xy(c.position)
      local tx, ty = p.x + ox + step[1], p.y + oy + step[2]
      if heat_joined_at(neighbours, tx, ty, c.direction) then
        mask = bit32.bor(mask, bit32.lshift(1, i - 1))
      end
    end
  end
  return mask
end

-- Which pipe connections of a fluid entity are joined to something (fk) and which are open (fo), as
-- offsets from its position in 1/256 tiles, flat [x1, y1, x2, y2, ...]. Only ordinary connections count
-- (a pipe-to-ground's underground side isn't one). Nil when it has neither.
local function fluid_ends(entity)
  local p = entity.position
  local fk, fo = {}, {}
  for i = 1, entity.fluids_count do
    for _, c in ipairs(entity.get_fluid_box_pipe_connections(i) or {}) do
      if c.connection_type == "normal" then
        local list = c.target and fk or fo
        list[#list + 1] = fixed(c.target_position.x - p.x)
        list[#list + 1] = fixed(c.target_position.y - p.y)
      end
    end
  end
  if #fk == 0 and #fo == 0 then
    return nil
  end
  local out = {}
  if #fk > 0 then
    out.fk = fk
  end
  if #fo > 0 then
    out.fo = fo
  end
  return out
end

-- Adds an entity's fk / fo (fluid_ends) to the extras `x` (made when needed), or returns `x` unchanged.
local function with_ends(x, entity)
  local ok, ends = pcall(fluid_ends, entity)
  if ok and ends then
    x = x or {}
    for k, v in pairs(ends) do
      x[k] = v
    end
  end
  return x
end

-- Adds a pipe's (or a pipe ghost's) pc to the extras `x` (made when needed), or returns `x` unchanged.
local function with_mask(x, entity)
  local ok, mask = pcall(pipe_mask, entity)
  if ok then
    x = x or {}
    x.pc = mask
  end
  return x
end

-- Adds the sides a wall, gate or heat pipe (or a ghost of one) joins (jn) to `x`, when there are any.
local function with_joins(x, entity, t)
  local kind = t == "entity-ghost" and entity.ghost_type or t
  local sides
  if registry.is_wall(kind) then
    sides = wall_sides
  elseif kind == "heat-pipe" then
    sides = heat_sides
  else
    return x
  end
  local ok, bits = pcall(sides, entity)
  if ok and bits and bits ~= 0 then
    x = x or {}
    x.jn = bits
  end
  return x
end

-- Adds the heat connections a reactor (or a ghost of one) has joined (hc, heat_mask) to `x`, when there are any.
local function with_heat(x, entity, t)
  local kind = t == "entity-ghost" and entity.ghost_type or t
  if kind ~= "reactor" then
    return x
  end
  local ok, mask = pcall(heat_mask, entity)
  if ok and mask and mask ~= 0 then
    x = x or {}
    x.hc = mask
  end
  return x
end

-- Types whose colour the player sets (the client tints their paint with it).
local PAINTED = { locomotive = true, ["cargo-wagon"] = true, ["fluid-wagon"] = true, ["artillery-wagon"] = true,
  ["train-stop"] = true, ["character-corpse"] = true }

-- Lightweight lamp colour hint for chunk snapshots (same encoding as movers.lua's `lc`),
-- returning 0xRRGGBB or -1 for Factorio's plain white.
local function lamp_color_rgb(e)
  local c
  local okb, cb = pcall(function() return e.get_control_behavior() end)
  if okb and cb then
    local okc, v = pcall(function() return cb.use_colors and cb.color or nil end)
    c = okc and v or nil
  end
  if type(c) ~= "table" then
    local okc, v = pcall(function() return e.color end)
    c = okc and v or nil
  end
  if type(c) ~= "table" then
    return -1
  end
  local r, g, b = tonumber(c.r or c[1]) or 1, tonumber(c.g or c[2]) or 1, tonumber(c.b or c[3]) or 1
  local scale = (r > 1 or g > 1 or b > 1) and 1 or 255
  local function part(v)
    return math.max(0, math.min(255, math.floor(v * scale + 0.5)))
  end
  local R, G, B = part(r), part(g), part(b)
  if R == 255 and G == 255 and B == 255 then
    return -1
  end
  return R * 65536 + G * 256 + B
end

-- Snapshot hint for distant lamps past `focus.r`: bit 0 powered/connected, bit 1 Always on, plus
-- optional `lc` (0xRRGGBB) when non-white. Omitted on unpowered/unplugged/disabled lamps.
local function lamp_extra(entity)
  local status = entity.status
  local net = entity.electric_network_id
  local st = defines.entity_status
  local powered = net ~= nil and status ~= st.no_power and status ~= st.not_plugged_in_electric_network
    and status ~= st.disabled_by_control_behavior
  if not powered then
    return nil
  end
  local oka, ao = pcall(function() return entity.always_on end)
  local out = { lp = (oka and ao == true) and 3 or 1 }
  local okc, col = pcall(lamp_color_rgb, entity)
  if okc and col and col >= 0 then
    out.lc = col
  end
  return out
end

-- Snapshot hint for distant rail signals past `focus.r`: 1 green, 2 yellow, 3 red, 4 blue
-- (same encoding as movers.lua's `st`), so signals glow and tint accurately at any view distance.
local sig_state_names, chain_state_names
local function signal_colour(entity)
  if not sig_state_names then
    sig_state_names = {}
    for k, v in pairs(defines.signal_state or {}) do
      sig_state_names[v] = k
    end
  end
  local ok, state = pcall(function() return sig_state_names[entity.signal_state] end)
  if ok and state == "reserved" then
    return 2
  end
  if entity.type == "rail-chain-signal" then
    if not chain_state_names then
      chain_state_names = {}
      for k, v in pairs(defines.chain_signal_state or {}) do
        chain_state_names[v] = k
      end
    end
    local ok2, chain = pcall(function() return chain_state_names[entity.chain_signal_state] end)
    if ok2 and chain == "partially_open" then
      return 4
    elseif ok2 and chain == "none_open" then
      return 3
    end
  end
  if ok and (state == "closed" or state == "reserved_by_circuit_network") then
    return 3
  end
  return 1
end

-- What a type's record carries of its own (the extras of extra_of_type, but not its fluid ends).
local function own_extra(entity, t)
  if t == "transport-belt" then
    return { s = string.sub(entity.belt_shape, 1, 1) }
  elseif t == "underground-belt" then
    return { u = string.sub(entity.belt_to_ground_type, 1, 1) }
  elseif t == "linked-belt" then
    return { u = string.sub(entity.linked_belt_type, 1, 1) }
  elseif t == "corpse" or t == "rail-remnants" then
    -- What the remnants were (the client draws its model broken).
    local of = registry.remnant_of(entity.name)
    return of and { rm = of } or nil
  elseif t == "resource" then
    return { a = entity.amount }
  elseif t == "entity-ghost" then
    if entity.ghost_type == "underground-belt" then
      return { gh = registry.entity_id(entity.ghost_name), u = string.sub(entity.belt_to_ground_type, 1, 1) }
    end
    return { gh = registry.entity_id(entity.ghost_name) }
  elseif t == "tile-ghost" then
    return { tg = registry.tile_id(entity.ghost_name) }
  elseif t == "train-stop" then
    return { n = entity.backer_name }
  elseif t == "cliff" then
    -- Which piece of a cliff chain this is ("west-to-east", "none-to-north", ...).
    return { co = entity.cliff_orientation }
  elseif t == "lamp" then
    local ok, lp = pcall(lamp_extra, entity)
    return ok and lp or nil
  elseif t == "rail-signal" or t == "rail-chain-signal" then
    local ok, sg = pcall(signal_colour, entity)
    local out = (ok and sg and sg >= 1 and sg <= 4) and { sg = sg } or nil
    -- On elevated rails (el = 1): the client stands it at the elevated track's height.
    local okl, elevated = pcall(function() return entity.rail_layer == defines.rail_layer.elevated end)
    if okl and elevated then
      out = out or {}
      out.el = 1
    end
    return out
  end
  return nil
end

local function extra_of_type(entity, t)
  if registry.is_pipe(t) then
    local ok, mask = pcall(pipe_mask, entity)
    if not ok then
      return nil
    end
    local x = { pc = mask }
    -- A pipe to ground also says which ordinary connections are joined (fk) and open (fo): the client
    -- draws its pipe cover on an open end. Plain pipes draw their ends with their own pictures.
    if t == "pipe-to-ground" then
      x = with_ends(x, entity)
    end
    return x
  end
  local x = own_extra(entity, t)
  -- Machines and other non-pipe fluid entities say which connections are joined (fk) and open (fo), so
  -- the client draws their pipe covers from the game's state (FL1).
  if registry.is_fluid(t) then
    x = with_ends(x, entity)
  end
  if t == "entity-ghost" then
    -- A ghost of such an entity says the same, as the real one would (its pipes and pipes-to-ground too, but not
    -- a plain pipe's: those have neither fk nor fo).
    if registry.ghost_has_ends(entity.ghost_type) then
      x = with_ends(x, entity)
    end
    -- A ghost of a pipe says which sides it joins (pc), as its real one does.
    if registry.is_pipe(entity.ghost_type) then
      x = with_mask(x, entity)
    end
  end
  x = with_joins(x, entity, t)
  return with_heat(x, entity, t)
end

local function quality_of(entity)
  return entity.quality.name
end

-- Marked for deconstruction (d = 1) or for an upgrade (up = the target's prototype id, uq = its quality when it
-- isn't normal, QW0).
local function marks(entity)
  local out
  if entity.to_be_deconstructed() then
    out = { d = 1 }
  end
  if entity.to_be_upgraded() then
    out = out or {}
    local target, quality = entity.get_upgrade_target()
    out.up = registry.entity_id(target.name)
    local qname = quality and quality.name
    if qname and qname ~= "normal" then
      out.uq = qname
    end
  end
  return out
end

-- Copper and circuit wires from this entity, by the unit numbers at their other end:
-- {w = copper, r = red, g = green}, or nil without any. 2.x keeps wires on wire connectors.
local WIRE_KEYS
local function wires(entity)
  if not WIRE_KEYS then
    WIRE_KEYS = { [defines.wire_type.copper] = "w", [defines.wire_type.red] = "r", [defines.wire_type.green] = "g" }
  end
  local out
  for _, connector in pairs(entity.get_wire_connectors(false)) do
    local key = WIRE_KEYS[connector.wire_type]
    for _, connection in pairs(connector.connections) do
      local unit = connection.target.owner.unit_number
      if key and unit then
        out = out or {}
        out[key] = out[key] or {}
        table.insert(out[key], unit)
      end
    end
  end
  return out
end

-- The entity's wires as a string, to notice when one is added or removed (no event for that).
function M.wire_signature(entity)
  local ok, w = pcall(wires, entity)
  if not ok or not w then
    return ""
  end
  local parts = {}
  for _, key in ipairs({ "w", "r", "g" }) do
    local units = w[key] or {}
    table.sort(units)
    parts[#parts + 1] = key .. table.concat(units, ",")
  end
  return table.concat(parts, ";")
end

-- Quality (2.x) only when it isn't normal, so most records stay short.
local function quality_extra(entity)
  local q = quality_of(entity)
  return q ~= "normal" and { q = q } or nil
end

-- Quality, marks and, for entities with a unit number, wires: the client draws a wire when
-- either end lists the other.
local function all_extras(entity, has_unit)
  local out = quality_extra(entity) or {}
  for k, v in pairs(marks(entity) or {}) do
    out[k] = v
  end
  if has_unit then
    for k, v in pairs(wires(entity) or {}) do
      out[k] = v
    end
  end
  return out
end

-- Read by pcall in extra: a plain function, so no closure is made per record.
local function get_mirroring(entity)
  return entity.mirroring
end

-- What a record carries beyond its id, place and direction; painted things add their colour.
local function extra(entity, t)
  local x = extra_of_type(entity, t)
  if PAINTED[t] then
    -- The colour the player gave it (H21: trains and stops were drawn in their models' grey).
    local ok, c = pcall(function()
      -- A stop nobody painted still wears its prototype's red, as Factorio draws it.
      return entity.color or (t == "train-stop" and entity.prototype.color) or nil
    end)
    if ok and c then
      x = x or {}
      x.col = entity_ui.color_out(c)
    end
  end
  -- Flipped (H / V, `mirroring`): the client mirrors the picture of its fluid connections (FL3).
  local okm, mirrored = pcall(get_mirroring, entity)
  if okm and mirrored == true then
    x = x or {}
    x.mr = 1
  end
  return x
end

-- Ghosts of rolling stock (issue #13). Their `direction` stays north whichever way they face, so
-- the record gets the nearest of 16 directions to their orientation. And a train the robots build
-- is a mover, never `add`ed, so the client can't drop its ghost on seeing it built there, as it
-- does for buildings: the ghost is registered for on_object_destroyed when it is sent, and its
-- going sends `del` (tracker.on_object_destroyed). Kept per client, in storage.f3d.stock_ghosts.
local STOCK = { locomotive = true, ["cargo-wagon"] = true, ["fluid-wagon"] = true, ["artillery-wagon"] = true }

local function stock_ghost(entity, rec)
  local ok, orientation = pcall(function() return entity.orientation end)
  if ok and type(orientation) == "number" then
    rec[5] = math.floor(orientation * 16 + 0.5) % 16
  end
  local s = storage.f3d
  local ok_reg, reg = pcall(script.register_on_object_destroyed, entity)
  if s and ok_reg and reg then
    s.stock_ghosts = s.stock_ghosts or {}
    s.stock_ghosts[reg] = { u = rec[1], p = rec[2], x = rec[3], y = rec[4], s = entity.surface.index }
  end
end

-- A cliff has no unit number, so it is registered for on_object_destroyed when its record is made, as
-- the stock ghosts are: its going sends `del`, and the cliffs beside it `upd` (tracker.on_object_destroyed).
-- The game gives an entity the same number each time, so a chunk sent again adds nothing. Kept per
-- client, in storage.f3d.cliffs.
local function cliff_seen(entity, rec)
  local s = storage.f3d
  local ok_reg, reg = pcall(script.register_on_object_destroyed, entity)
  if s and ok_reg and reg then
    s.cliffs = s.cliffs or {}
    s.cliffs[reg] = { u = rec[1], p = rec[2], x = rec[3], y = rec[4], s = entity.surface.index }
  end
end

-- records_by_prototype (perf.lua): what a record needs of its entity's prototype, read once a name
-- ({type, id, natural}; from prototypes alone, so module-local is fine), not entity.type five or six
-- times a record. Natural entities (trees, rocks, ore, cliffs, fish: most of a chunk away from a base)
-- have no quality, upgrade or wires to read: only their deconstruction mark.
local NATURAL = { tree = true, ["simple-entity"] = true, resource = true, cliff = true, fish = true }
local proto_info = {}

local function info_of(entity)
  local name = entity.name
  local info = proto_info[name]
  if not info then
    local t = entity.type
    info = { t, registry.entity_id(name), NATURAL[t] or false }
    proto_info[name] = info
  end
  return info
end

local function natural_record(entity, info)
  local p = entity.position
  local t = info[1]
  local rec = { entity.unit_number or 0, info[2], fixed(p.x), fixed(p.y), entity.direction or 0 }
  if t == "cliff" then
    cliff_seen(entity, rec)
  end
  local x = extra_of_type(entity, t)
  x = u2d_variants.add(entity, t, x) -- unleashed: tree and rock variants
  local ok, marked = pcall(entity.to_be_deconstructed)
  if ok and marked then
    x = x or {}
    x.d = 1
  end
  if x then
    rec[6] = x
  end
  return rec
end

-- combat.lua's note_hurt, set when it loads (combat requires world, which requires this module, so it can't be required
-- here). Each entity read for a record goes to it: a damaged building away from the focus is remembered then.
M.note_hurt = nil

-- [unit_number or 0, prototype id, x, y, direction, extra?]
-- Entities without a unit number (trees, rocks, ore) are identified by prototype + position.
local record_of
function M.record(entity)
  if M.note_hurt then
    M.note_hurt(entity)
  end
  if perf.on("records_by_prototype") then
    local info = info_of(entity)
    if info[3] then
      return natural_record(entity, info)
    end
    return record_of(entity, info[1], info[2])
  end
  return record_of(entity, entity.type, registry.entity_id(entity.name))
end

record_of = function(entity, t, id)
  local p = entity.position
  local rec = { entity.unit_number or 0, id, fixed(p.x), fixed(p.y), entity.direction or 0 }
  if t == "entity-ghost" and STOCK[entity.ghost_type] then
    stock_ghost(entity, rec)
  elseif t == "cliff" then
    cliff_seen(entity, rec)
  end
  local x = extra(entity, t)
  x = u2d_variants.add(entity, t, x) -- unleashed: tree and rock variants
  -- Quality, marks and wires (2.x API) in one protected call: a record is made for every entity
  -- in a chunk snapshot, so this is the bridge's busiest path. If it fails, each is tried alone
  -- so one missing API doesn't lose the others.
  local ok, more = pcall(all_extras, entity, rec[1] ~= 0)
  if not ok then
    more = {}
    for _, f in ipairs({ quality_extra, marks, rec[1] ~= 0 and wires or nil }) do
      local ok2, part = pcall(f, entity)
      if ok2 and part then
        for k, v in pairs(part) do
          more[k] = v
        end
      end
    end
  end
  if more and next(more) then
    x = x or {}
    for k, v in pairs(more) do
      x[k] = v
    end
  end
  -- Alt-mode's icon (issue #9): with the record, so every loaded machine has it, no scanning.
  -- and its machine or pump arrows (part 2, extra.fa).
  if alt_mode.av() then
    -- A client that asks for views (`av`) gets extra.av in place of the three.
    if rec[1] ~= 0 then
      x = alt_mode.record_view(entity, x)
    end
  elseif rec[1] ~= 0 and alt_mode.TYPES[t] then
    local icon, arrows = alt_mode.state(entity)
    if icon then
      x = x or {}
      x.ai = icon
    end
    if arrows then
      x = x or {}
      x.fa = arrows
      -- Which fluid each connection takes or gives (L10).
      x.fc = alt_mode.connections(entity)
    end
    alt_mode.recorded(entity, icon, x, arrows)
  end
  if rec[1] ~= 0 and belt_switch.TYPES[t] then
    belt_switch.recorded(entity, x)
  end
  if x then
    rec[6] = x
  end
  return rec
end

-- A record as JSON text (chunk_text, perf.lua): its five numbers (integers all) by table.concat, its
-- extras key by key (transport.json_object). Read by the client as what helpers.table_to_json wrote,
-- at a tenth of the cost.
local concat = table.concat
function M.record_text(rec)
  local x = rec[6]
  if x then
    return "[" .. concat(rec, ",", 1, 5) .. "," .. transport.json_object(x) .. "]"
  end
  return "[" .. concat(rec, ",", 1, 5) .. "]"
end

return M
