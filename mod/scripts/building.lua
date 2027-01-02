-- Building from the character's inventory, as a player does: snapped to the grid (rails to their
-- two-tile grid), fast-replace (a faster belt over a belt, the same belt turned), rolling stock
-- put on the nearest rail, and the quality of the stack it is built from.

local registry = require("scripts.registry")
local transport = require("scripts.transport")
local tracker = require("scripts.tracker")
local as_player = require("scripts.as_player")
local puppet = require("scripts.puppet")
local history = require("scripts.history")
local map = require("scripts.map")
local space = require("scripts.space")
local perf = require("scripts.perf")
local inventory_slots = require("scripts.inventory")

local M = {}

local REACH_SLACK = 1.5 -- reach is measured to the entity's edge in-game; we measure to its centre
local RAIL_SEARCH = 3   -- how far from the cursor rolling stock looks for a rail
local ROLLING_STOCK = {
  locomotive = true, ["cargo-wagon"] = true, ["fluid-wagon"] = true, ["artillery-wagon"] = true,
}

local function distance(a, b)
  local dx, dy = a.x - b.x, a.y - b.y
  return math.sqrt(dx * dx + dy * dy)
end

-- Odd sizes centre on a tile, even sizes on a tile corner, like the game. Rails sit on a two-tile
-- grid with their centres on odd coordinates.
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

-- An underground belt becomes the exit of the nearest underground of its kind behind it facing the
-- same way (or its ghost) when that one is an entrance, otherwise an entrance, as when a player
-- builds one. A build with `ex = 1` is always an exit and one with `ex = 0` always an entrance: the
-- client decides, as a held underground pairs only with the entrance the player has just placed.
-- With no `ex` the pick above is used. create_entity makes every underground an entrance unless
-- told (checked in 2.1.23).
local BEHIND = { [0] = { 0, 1 }, [4] = { -1, 0 }, [8] = { 0, -1 }, [12] = { 1, 0 } }
local function underground_type(surface, proto, position, direction)
  local back = BEHIND[direction]
  local ok, reach = pcall(function() return proto.max_underground_distance end)
  if not back or not ok or not reach then
    return "input"
  end
  for i = 1, reach do
    local at = { x = position.x + back[1] * i, y = position.y + back[2] * i }
    local other = surface.find_entities_filtered({ name = proto.name, position = at })[1]
      or surface.find_entities_filtered({ ghost_name = proto.name, position = at })[1]
    if other and other.direction == direction then
      return other.belt_to_ground_type == "input" and "output" or "input"
    end
  end
  return "input"
end

local function quality_name(e)
  local ok, q = pcall(function() return e.quality.name end)
  return ok and q or "normal"
end

-- L7: Factorio builds out of the cursor's stack, so the stack the client's hand holds the item from (`hs`,
-- a main inventory slot) is the one that empties (and its quality the one built), and the client's hand
-- moves on to the next stack when it has; without it any stack of the item pays (puppet.take_held).

-- Rolling stock goes on the nearest straight rail, facing along it (the client's direction picks
-- which way along).
local function on_rail(surface, position, direction)
  local types = registry.rail_types()
  if #types == 0 then
    return nil
  end
  local best, best_d = nil, RAIL_SEARCH
  for _, rail in pairs(surface.find_entities_filtered({
    area = { { position.x - RAIL_SEARCH, position.y - RAIL_SEARCH }, { position.x + RAIL_SEARCH, position.y + RAIL_SEARCH } },
    type = types,
  })) do
    local d = distance(position, rail.position)
    if d <= best_d then
      best, best_d = rail, d
    end
  end
  if not best then
    return nil
  end
  local axis = best.direction % 8
  local facing = direction
  if axis ~= direction % 8 then
    facing = axis
  end
  return { x = best.position.x, y = best.position.y }, facing
end

-- The entity of the same prototype standing exactly there, if any.
local function same_entity(surface, proto, position)
  for _, e in pairs(surface.find_entities_filtered({
    area = { { position.x - 0.1, position.y - 0.1 }, { position.x + 0.1, position.y + 0.1 } },
    name = proto.name,
  })) do
    if e.position.x == position.x and e.position.y == position.y then
      return e
    end
  end
  return nil
end

-- A ghost of this entity standing exactly there, if any.
local function ghost_at(surface, proto, position)
  for _, g in pairs(surface.find_entities_filtered({
    area = { { position.x - 0.1, position.y - 0.1 }, { position.x + 0.1, position.y + 0.1 } },
    type = "entity-ghost",
  })) do
    if g.ghost_name == proto.name and g.position.x == position.x and g.position.y == position.y then
      return g
    end
  end
  return nil
end

-- What a fast-replace would remove: the entities under the new one's footprint (w x h tiles) of the
-- same fast-replaceable group. Under the whole footprint, not its middle (J9): a splitter stands on a
-- tile edge between the two belts it replaces, and a search round that point found neither (or one,
-- whose neighbour then went without its removal sent or its items given back).
local function replaced_entities(surface, proto, position, w, h)
  local group = proto.fast_replaceable_group
  local out = {}
  if not group or group == "" then
    return out
  end
  local hx, hy = math.max(w / 2 - 0.1, 0.1), math.max(h / 2 - 0.1, 0.1)
  for _, e in pairs(surface.find_entities_filtered({
    area = { { position.x - hx, position.y - hy }, { position.x + hx, position.y + hy } },
  })) do
    if e.prototype.fast_replaceable_group == group then
      out[#out + 1] = e
    end
  end
  return out
end

-- Items go to the character; what doesn't fit is spilled at its feet, as the game does.
local function give(c, stack)
  local inserted = c.insert(stack)
  if inserted < stack.count then
    stack.count = stack.count - inserted
    pcall(function() c.surface.spill_item_stack({ position = c.position, stack = stack }) end)
  end
end

-- UM1: a drag moves its exit past a gap, so the old exit (`old`, the position the client sends as rx, ry) goes before the
-- new one is built. A real underground belt of the same name there is mined by the character, its item back in the
-- inventory; a ghost of it is destroyed. Only an exit: an entrance there, anything else, and the spot the build is
-- for (`at`) are left alone. Callers remove it only once the new build can go ahead, so a refused build loses nothing.
local function remove_old_exit(c, proto, old, at)
  if proto.type ~= "underground-belt" or (old.x == at.x and old.y == at.y) then
    return
  end
  local surface = puppet.surface(c)
  local real = same_entity(surface, proto, old)
  if real then
    if real.belt_to_ground_type == "output" then
      puppet.mine_for_build(c, { real })
    end
    return
  end
  local ghost = ghost_at(surface, proto, old)
  local ok, kind = pcall(function() return ghost and ghost.belt_to_ground_type end)
  if ghost and ok and kind == "output" then
    local removal = tracker.removal_message(ghost)
    local act = history.took(ghost)
    ghost.destroy()
    history.took_done(act)
    if removal then
      transport.send_reliable_priority(removal, math.floor(old.x / 32), math.floor(old.y / 32))
    end
  end
end

-- GR1: a new build replaces the ghosts under its footprint (any inner entity), as the game's own build does. The
-- ghosts are found first (`keep`, a ghost the caller handles itself, is spared) and destroyed, each removal sent like
-- other removals. A ghost build clears them just before it is created, since the game won't create a ghost over a
-- ghost, and only once the game's check has passed. A real build still replaces them only after it has succeeded,
-- so a refused build loses none.
local function ghosts_under(surface, proto, position, direction, keep)
  local w, h = proto.tile_width, proto.tile_height
  if direction == defines.direction.east or direction == defines.direction.west then
    w, h = h, w
  end
  local hx, hy = math.max(w / 2 - 0.1, 0.1), math.max(h / 2 - 0.1, 0.1)
  local out = {}
  for _, g in pairs(surface.find_entities_filtered({
    area = { { position.x - hx, position.y - hy }, { position.x + hx, position.y + hy } },
    type = "entity-ghost",
  })) do
    if g ~= keep then
      out[#out + 1] = g
    end
  end
  return out
end

-- Destroys the ghosts a build replaces. `c` and the `proto` built at `position` are given for a real build, whose
-- replaced ghosts are recorded for undo (UR1; a ghost of the very thing built is filled, not recorded). Without
-- them (a ghost build) nothing is recorded here: record_build records the ones fill_spot listed.
local function destroy_ghosts(ghosts, c, proto, position)
  for _, g in ipairs(ghosts) do
    if g.valid then
      local removal = tracker.removal_message(g)
      local gp = g.position
      local same = proto and g.ghost_name == proto.name and gp.x == position.x and gp.y == position.y
      local act = c and not same and g.force == c.force and history.took(g) or nil
      -- A ghost of a fluid entity: the pipes beside it are looked at next tick (as for a removed real one).
      tracker.neighbours_change(g)
      g.destroy()
      history.took_done(act)
      if removal then
        transport.send_reliable_priority(removal, math.floor(gp.x / 32), math.floor(gp.y / 32))
      end
    end
  end
end

---------------------------------------------------------------------------------------------

-- M2 (the owner: placing undergrounds over belts should remove the belts between them). Factorio's own rule, its
-- tips and tricks ("Fast replace belt & underground belt", base.cfg): "Any belts in between the entrance and exit of
-- the underground belt will be mined automatically. This fast replace feature also applies to pipe and
-- pipe-to-ground." What its developers have said of when (forum answers): only "simple" belts, the underground's
-- way and straight, with "no incoming side connections"; every tile between holding a pipe and none of them with a
-- perpendicular connection. So all or none: a gap, a curve, a belt the other way, a splitter, a ghost or a side-load
-- anywhere between and nothing goes. A player's build does it; a script's create_entity doesn't, with or without
-- `character` (measured in 2.1.24: the run stayed both ways), so for its player-less character the bridge mines them
-- into the character itself, items and all, as LuaControl.mine_entity does (measured: a belt's items come too; full,
-- forced, they spill), and says each at once.
local UNDERGROUND = { ["underground-belt"] = true, ["pipe-to-ground"] = true }

local function on(e)
  return e and e.valid and e or nil
end

-- The other end of an underground belt or pipe-to-ground as the game connected it, or nil. (2.1's
-- underground_belt_neighbour, 2.0's neighbours; a pipe-to-ground's underground pipe connection's target.)
local function partner_of(e)
  if e.type == "underground-belt" then
    local ok, other = pcall(function() return e.underground_belt_neighbour end)
    if not ok then
      ok, other = pcall(function() return e.neighbours end)
    end
    return ok and on(other) or nil
  end
  local ok, conns = pcall(function() return e.get_fluid_box_pipe_connections(1) end)
  for _, conn in pairs(ok and conns or {}) do
    if conn.connection_type == "underground" and on(conn.target) then
      return conn.target
    end
  end
  return nil
end

-- What stands on the tile at `at` of `type` (one, or nil when none or several).
local function only_one(surface, at, type)
  local found = surface.find_entities_filtered({ position = at, type = type })
  if #found ~= 1 then
    return nil
  end
  return found[1]
end

-- A plain belt of the run: the run's way, straight, fed by nothing but `behind` (the belt before it in the run, or
-- the entrance, which feeds nothing on the surface).
local function plain_belt(b, way, behind)
  if b.direction ~= way or b.belt_shape ~= "straight" then
    return false
  end
  for _, input in pairs(b.belt_neighbours.inputs) do
    if not (input.valid and input.unit_number == behind.unit_number) then
      return false
    end
  end
  return true
end

-- A plain pipe of the run: whatever it connects to lies on the run's line (`horizontal`: its row).
local function plain_pipe(p, at, horizontal)
  local ok, conns = pcall(function() return p.get_fluid_box_pipe_connections(1) end)
  if not ok then
    return false
  end
  for _, conn in pairs(conns or {}) do
    if conn.target then
      local t = conn.target_position
      if (horizontal and t.y ~= at.y) or (not horizontal and t.x ~= at.x) then
        return false
      end
    end
  end
  return true
end

-- The belts (pipes) between `e`, just built, and its other end when every tile between holds a plain one of the
-- character's force; nil when there is none between or anything breaks the run.
local function run_between(c, e)
  local other = partner_of(e)
  if not other then
    return nil
  end
  local belt = e.type == "underground-belt"
  -- Walked from the entrance (a belt's input end) to the exit; a pipe's either way.
  local from, to = e, other
  if belt and e.belt_to_ground_type ~= "input" then
    from, to = other, e
  end
  local a, b = from.position, to.position
  local dx, dy = b.x - a.x, b.y - a.y
  if (dx ~= 0) == (dy ~= 0) then
    return nil
  end
  local n = math.floor(math.abs(dx + dy) + 0.5)
  local sx, sy = dx > 0 and 1 or dx < 0 and -1 or 0, dy > 0 and 1 or dy < 0 and -1 or 0
  local list, behind = {}, from
  for i = 1, n - 1 do
    local at = { x = a.x + sx * i, y = a.y + sy * i }
    local x = only_one(e.surface, at, belt and "transport-belt" or "pipe")
    if not (x and x.force == c.force) then
      return nil
    end
    if belt then
      if not plain_belt(x, from.direction, behind) then
        return nil
      end
    elseif not plain_pipe(x, at, sy == 0) then
      return nil
    end
    list[i] = x
    behind = x
  end
  return #list > 0 and list or nil
end

-- After the character built `e` (not over another underground, `upgrade`: that completes no new pair): the plain run
-- between its ends mined into the character, as Factorio's player build does.
local function clear_between(c, e, upgrade)
  if upgrade or not (perf.on("under_clear") and e and e.valid and UNDERGROUND[e.type]) then
    return
  end
  local ok, list = pcall(run_between, c, e)
  if not ok then
    log("[unleashed-bridge] under_clear: " .. tostring(list))
    return
  end
  if list then
    puppet.mine_for_build(c, list)
  end
end

---------------------------------------------------------------------------------------------

-- Whether a tile under the footprint is one the entity can't stand on (empty space round a
-- platform, water): the script check below doesn't look at tiles (2.1.23 answers true over space).
local function on_bad_tiles(surface, proto, position, direction)
  local ok, mask = pcall(function() return proto.collision_mask end)
  local layers = ok and mask and mask.layers
  if not layers or next(layers) == nil then
    return false
  end
  local w, h = proto.tile_width, proto.tile_height
  if direction == defines.direction.east or direction == defines.direction.west then
    w, h = h, w
  end
  local okc, n = pcall(function()
    return surface.count_tiles_filtered({
      area = { { position.x - w / 2 + 0.1, position.y - h / 2 + 0.1 }, { position.x + w / 2 - 0.1, position.y + h / 2 - 0.1 } },
      collision_mask = layers, limit = 1,
    })
  end)
  return okc and n > 0
end

-- Factorio's manual check, and where the force hasn't charted the chunk (a headless server charts
-- nothing by itself) the script check, which leaves out what manual checks for: the tiles and the
-- surface's conditions (a chest needs gravity, so not on a platform) are checked here instead.
-- Without them ghosts went onto empty space or broke a platform's rules and never got built (F6).
local function can_place(surface, proto, position, direction, force, check)
  local spec = { name = proto.name, position = position, direction = direction, force = force, build_check_type = check }
  if surface.can_place_entity(spec) then
    return true
  end
  if force.is_chunk_charted(surface, { math.floor(position.x / 32), math.floor(position.y / 32) }) then
    return false
  end
  if space.cant_build(surface, proto) or on_bad_tiles(surface, proto, position, direction) then
    return false
  end
  spec.build_check_type = defines.build_check_type.script
  return surface.can_place_entity(spec)
end

-- Why Factorio refused to build `proto` at `position`, in its words where the bridge can tell: the planet's conditions
-- (Space Age), or a drill with a fluid input whose mining area holds a resource that needs fluid (uranium ore) while the
-- force can't mine with fluid yet ("Uranium mining not researched.", 2.1.24's cant-build-reason: refused even with other
-- ore beside it, allowed once researched). Otherwise "Can't place that there".
local function refusal(surface, proto, position, force)
  local planet = space.cant_build(surface, proto)
  if planet then
    return planet
  end
  if proto.type == "mining-drill" and not force.mining_with_fluid then
    local okr, r = pcall(function() return proto.mining_drill_radius end)
    local okc, cats = pcall(function() return proto.resource_categories end)
    local okf, boxes = pcall(function() return proto.fluidbox_prototypes end)
    local wet = false
    for _, box in ipairs(okf and boxes or {}) do
      local okd, flow = pcall(function() return box.production_type end)
      wet = wet or not (okd and flow == "output")
    end
    if okr and r and okc and type(cats) == "table" and wet then
      local area = { { position.x - r, position.y - r }, { position.x + r, position.y + r } }
      for _, res in pairs(surface.find_entities_filtered({ area = area, type = "resource" })) do
        local rp = res.prototype
        local okm, fluid = pcall(function() return rp.mineable_properties.required_fluid end)
        if okm and fluid and cats[rp.resource_category] then
          return "Uranium mining not researched."
        end
      end
    end
  end
  return "Can't place that there"
end

-- The quality a building is marked to be upgraded to, as `proto` in `quality`: true when it already is.
local function marked_for(e, proto, quality)
  local ok, target, q = pcall(function() return e.get_upgrade_target() end)
  return ok and target ~= nil and target.name == proto.name and (q and q.name or "normal") == quality
end

-- The area a building of `proto` covers at `position` in `direction` (the footprint's inner edge, as ghosts_under reads it).
local function footprint(proto, position, direction)
  local w, h = proto.tile_width, proto.tile_height
  if direction == defines.direction.east or direction == defines.direction.west then
    w, h = h, w
  end
  local hx, hy = w / 2 - 0.05, h / 2 - 0.05
  return { { position.x - hx, position.y - hy }, { position.x + hx, position.y + hy } }
end

-- QW0: a ghost build over the same building in another quality, of the character's force. The building is marked
-- for an upgrade to `quality` (once for that quality; an upgrade planner's mark, recorded for undo when `record`) and
-- turned to `direction` when it can turn (an underground keeps its way, read back). A splitter that faces neither
-- `direction` nor its opposite is refused, and so is a mark the game won't take: refused builds change nothing.
-- Returns true when it went through.
local function mark_other_quality(c, surface, proto, real, position, direction, quality, record)
  if real.type == "splitter" and direction ~= real.direction and direction ~= (real.direction + 8) % 16 then
    puppet.message(refusal(surface, proto, position, c.force))
    return false
  end
  if not marked_for(real, proto, quality) then
    local area = footprint(proto, position, direction)
    local before = record and history.unmarked(surface, area, true) or nil
    local ok, done = pcall(function()
      return real.order_upgrade({ target = { name = proto.name, quality = quality }, force = c.force })
    end)
    if not (ok and done) then
      puppet.message(refusal(surface, proto, position, c.force))
      return false
    end
    if before then
      history.marks(c, before, true, false)
    end
  end
  if real.direction ~= direction and real.rotatable and real.type ~= "underground-belt" then
    pcall(function() real.direction = direction end)
    if real.direction == direction then
      tracker.rotated(real)
    end
  end
  return true
end

-- A ghost of the entity for robots to build (Shift+click, or a pipette with none in the
-- inventory), like a player's; no reach limit and no item needed. Super-forced (Ctrl+Shift+click)
-- marks what stands in the way for deconstruction and puts the ghost there anyway, as 2.x does. `quality` is the
-- ghost's (normal, or nil, leaves it out). `record`: the build is recorded for undo (a `a` came with it).
local function build_ghost(c, proto, position, direction, mirror, super, old, ex, quality, record)
  local surface = puppet.surface(c)
  local want = quality or "normal"
  -- UM1: when the new exit's tile already holds the underground (or its ghost), that one is the exit: the old one
  -- still goes, so the pair isn't left with two.
  local real = same_entity(surface, proto, position)
  if real then
    -- Vehicles and rolling stock are not marked or replaced in another quality (as before QW0): the build is left out.
    if quality_name(real) ~= want and real.force == c.force and not history.VEHICLES[proto.type] then
      -- QW0: another quality of the same building is marked for this one (and turned), as a player's build does.
      if mark_other_quality(c, surface, proto, real, position, direction, want, record) and old then
        remove_old_exit(c, proto, old, position)
      end
      return
    end
    if old then
      remove_old_exit(c, proto, old, position)
    end
    return
  end
  -- A ghost of it already here is turned to the new way (a mid-drag turn of a ghost head belt), else
  -- left as it is. Undergrounds keep their entrance and exit, so they are not turned. Whether the
  -- ghost turns is read back, not asked of its prototype: a ghost that can't turn keeps its direction.
  -- A ghost in another quality is replaced below, as a build over a ghost of it is (QW0).
  local ghost = ghost_at(surface, proto, position)
  if ghost and quality_name(ghost) == want then
    if old then
      remove_old_exit(c, proto, old, position)
    end
    if ghost.direction ~= direction and proto.type ~= "underground-belt" then
      pcall(function() ghost.direction = direction end)
      if ghost.direction == direction then
        tracker.rotated(ghost)
      end
    end
    return
  end
  if not map.check_charted(c, position) then
    return
  end
  local placeable = can_place(surface, proto, position, direction, c.force, defines.build_check_type.manual)
  if old and (placeable or super) then
    remove_old_exit(c, proto, old, position)
  end
  local spec = { name = "entity-ghost", inner_name = proto.name, position = position, direction = direction,
    force = c.force, raise_built = true }
  if mirror then
    spec.mirror = true
  end
  if quality and quality ~= "normal" then
    spec.quality = quality
  end
  if proto.type == "underground-belt" then
    if ex == 1 then
      spec.type = "output"
    elseif ex == 0 then
      spec.type = "input"
    else
      spec.type = underground_type(surface, proto, position, direction)
    end
  end
  if super and not can_place(surface, proto, position, direction, c.force, defines.build_check_type.manual_ghost) then
    local w, h = proto.tile_width, proto.tile_height
    if direction == defines.direction.east or direction == defines.direction.west then
      w, h = h, w
    end
    surface.deconstruct_area({ area = { { position.x - w / 2 + 0.1, position.y - h / 2 + 0.1 },
      { position.x + w / 2 - 0.1, position.y + h / 2 - 0.1 } }, force = c.force })
    local under = ghosts_under(surface, proto, position, direction, nil)
    if surface.create_entity(spec) then
      destroy_ghosts(under)
      return
    end
  end
  if not placeable then
    puppet.message(refusal(surface, proto, position, c.force))
    return
  end
  -- The game's check has passed with these ghosts there, so they go before the ghost is created over them.
  destroy_ghosts(ghosts_under(surface, proto, position, direction, nil))
  if not surface.create_entity(spec) then
    puppet.message(refusal(surface, proto, position, c.force))
  end
end

-- UR1: a removal read for undo into spot.before. A failure is logged and leaves that one entity out of undo.
local function note_before(spot, e)
  local ok, act = pcall(history.removal, e)
  if ok then
    spot.before[#spot.before + 1] = { e = e, action = act }
  else
    log("[unleashed-bridge] undo: " .. tostring(act))
  end
end

-- UR1: the force's plain belts (pipes) on the line through an underground belt or pipe-to-ground at `position`, both
-- ways along its axis, up to its reach: the run the game mines when the pair is made (clear_between). Read before the
-- build, so the ones that go are recorded, and the ones left standing are not. Stops at the first tile without one.
local function line_candidates(surface, c, proto, position, direction)
  local belt = proto.type == "underground-belt"
  local horizontal = direction % 8 == 4
  local sx, sy = horizontal and 1 or 0, horizontal and 0 or 1
  local out = {}
  for _, sign in ipairs({ 1, -1 }) do
    for i = 1, proto.max_underground_distance or 5 do
      local at = { x = position.x + sign * sx * i, y = position.y + sign * sy * i }
      local x = only_one(surface, at, belt and "transport-belt" or "pipe")
      if not (x and x.force == c.force) then
        break
      end
      local plain
      if belt then
        plain = x.belt_shape == "straight" and x.direction == direction
      else
        plain = plain_pipe(x, at, horizontal)
      end
      if not plain then
        break
      end
      out[#out + 1] = x
    end
  end
  return out
end

-- UR1: what a build finds where it goes, read before anything changes, for undo (history.lua): the entities of
-- the force under the footprint that an item places (each with its removal, read now), the ghosts of the force
-- there (replaced by a real build), and whether the entity or a ghost of this one stands there already (`had`).
-- An entity of this very name, quality and spot (only turned, if anything) is not read. An underground belt or
-- pipe-to-ground that isn't a ghost also reads the plain run on its line that the game may mine. Filled into `spot` by build_now.
local function fill_spot(spot, c, proto, position, w, h, direction, quality, ghost)
  local surface = puppet.surface(c)
  spot.proto, spot.position = proto, position
  spot.before = {}
  local hx, hy = w / 2 - 0.05, h / 2 - 0.05
  for _, e in pairs(surface.find_entities_filtered({
    area = { { position.x - hx, position.y - hy }, { position.x + hx, position.y + hy } },
  })) do
    if e.type ~= "character" and e.type ~= "item-entity" and e.type ~= "tile-ghost" and e.force == c.force then
      if e.type == "entity-ghost" then
        if not (e.ghost_name == proto.name and e.position.x == position.x and e.position.y == position.y) then
          note_before(spot, e)
        end
      else
        local items = e.prototype.items_to_place_this
        local kept = e.name == proto.name and e.position.x == position.x and e.position.y == position.y
          and quality_name(e) == quality
        if items and #items > 0 and not kept then
          note_before(spot, e)
        end
      end
    end
  end
  if not ghost and (proto.type == "underground-belt" or proto.type == "pipe-to-ground") then
    local ok, list = pcall(line_candidates, surface, c, proto, position, direction)
    if ok then
      for _, x in ipairs(list) do
        note_before(spot, x)
      end
    else
      log("[unleashed-bridge] undo: " .. tostring(list))
    end
  end
  local real = same_entity(surface, proto, position)
  spot.had = { real = real ~= nil and real.force == c.force, ghost = ghost_at(surface, proto, position) ~= nil }
end

-- Whether a list of actions has one for this name and position already.
local function has_action(list, act)
  for _, x in ipairs(list) do
    if x.name == act.name and x.position.x == act.position.x and x.position.y == act.position.y then
      return true
    end
  end
  return false
end

-- UR1: the "built" action of an entity or ghost, or nil (logged) when it can't be read.
local function built_action(e)
  local ok, act = pcall(history.built, e)
  if ok then
    return act
  end
  log("[unleashed-bridge] undo: " .. tostring(act))
  return nil
end

-- UR1: the actions of one build (history.build_actions): what it took away (`taken`), then what the spot held
-- that is gone now and wasn't taken already, then what now stands there as "built": a real entity of the force when
-- none of this name stood there or one of the removed did, else a ghost of the force when none stood. Turning the
-- same entity, or a refused build, makes none. Vehicles aren't recorded.
local function record_build(c, a, spot, taken)
  local actions = taken
  local proto = spot.proto
  if proto and spot.had and not history.VEHICLES[proto.type] then
    for _, b in ipairs(spot.before) do
      if b.action and not b.e.valid and not has_action(actions, b.action) then
        actions[#actions + 1] = b.action
      end
    end
    local surface = puppet.surface(c)
    local removed_here = false
    for _, act in ipairs(actions) do
      if act.kind == "removed" and act.name == proto.name and act.position.x == spot.position.x
          and act.position.y == spot.position.y then
        removed_here = true
      end
    end
    local real = same_entity(surface, proto, spot.position)
    if real and real.force ~= c.force then
      real = nil
    end
    local ghost = ghost_at(surface, proto, spot.position)
    if ghost and ghost.force ~= c.force then
      ghost = nil
    end
    local now = nil
    if real and (not spot.had.real or removed_here) then
      now = built_action(real)
    elseif ghost and not spot.had.ghost then
      now = built_action(ghost)
    end
    if now then
      actions[#actions + 1] = now
    end
  end
  history.build_actions(c, a, actions)
end

-- {item, x, y (fixed cursor position), d, q? (quality), ghost? (1: a ghost), sf? (1: super-forced
-- ghost), m? (1: flipped), hs? (the main inventory slot the client's hand holds it from: that stack
-- pays, L7), rx?, ry? (1/256 tiles: the old exit a drag moves, UM1, removed before the build),
-- ex? (1: an underground exit, 0: an entrance, absent: picked from what is behind)}: places
-- one of the item's entity. `spot`: a table build_now fills in for undo (see fill_spot), or nil.
local function build_now(cmd, spot)
  local c = puppet.get()
  if not c then
    return
  end
  local item_name = tostring(cmd.item or "")
  local item = prototypes.item[item_name]
  local proto = item and registry.place_result(item)
  if not proto then
    return puppet.message("Can't build " .. item_name)
  end
  -- UM1: the old exit goes first, before the item is looked for, so a move with no spare underground still
  -- builds (the old exit's comes back). Only when the new one is in reach and can be placed there (or fills a
  -- ghost of it), so a refused build leaves the old exit standing.
  local rx, ry = tonumber(cmd.rx), tonumber(cmd.ry)
  local old = rx and ry and { x = rx / 256, y = ry / 256 } or nil
  local fx, fy = tonumber(cmd.x), tonumber(cmd.y)
  if old and fx and fy and cmd.ghost ~= 1 and proto.type == "underground-belt" then
    local grid = grid_size(proto)
    local at = { x = snap(fx / 256, proto.tile_width, grid), y = snap(fy / 256, proto.tile_height, grid) }
    local surface = puppet.surface(c)
    local direction = math.floor(tonumber(cmd.d) or 0) % 16
    if distance(c.position, at) <= c.build_distance + REACH_SLACK
        and (ghost_at(surface, proto, at)
          or can_place(surface, proto, at, direction, c.force, defines.build_check_type.manual)) then
      remove_old_exit(c, proto, old, at)
    end
  end
  local inventory = c.get_main_inventory()
  local quality
  if cmd.ghost == 1 then
    -- A ghost is in the quality asked for (normal when that is absent or unknown), never the one the hand holds.
    local asked = cmd.q and tostring(cmd.q)
    quality = asked and prototypes.quality[asked] and asked or "normal"
  else
    -- The quality asked for, else the one the hand holds, else normal. Only that quality is built: when the main
    -- inventory has none of it (an unknown quality counts as none), nothing is built or taken.
    local wanted = (cmd.q and tostring(cmd.q)) or puppet.held_quality(inventory, cmd.hs, item_name) or "normal"
    local known = wanted == "normal" or prototypes.quality[wanted] ~= nil
    if known and inventory and inventory.get_item_count({ name = item_name, quality = wanted }) > 0 then
      quality = wanted
    end
  end
  local held = quality and inventory and puppet.held_stack(inventory, cmd.hs, item_name, quality) or nil
  if not quality and cmd.ghost ~= 1 then
    return puppet.message("You have no " .. item_name)
  end
  if not fx or not fy then
    return
  end
  local direction = math.floor(tonumber(cmd.d) or 0) % 16
  local w, h = proto.tile_width, proto.tile_height
  if direction == defines.direction.east or direction == defines.direction.west then
    w, h = h, w
  end
  local grid = grid_size(proto)
  local position = { x = snap(fx / 256, w, grid), y = snap(fy / 256, h, grid) }
  local surface = puppet.surface(c)
  if ROLLING_STOCK[proto.type] then
    position, direction = on_rail(surface, { x = fx / 256, y = fy / 256 }, direction)
    if not position then
      return puppet.message("Rolling stock goes on rails")
    end
  end
  -- A real build out of reach is refused below, so it records nothing: the spot is read only for a ghost or in reach.
  if spot and (cmd.ghost == 1 or distance(c.position, position) <= c.build_distance + REACH_SLACK) then
    local ok, err = pcall(fill_spot, spot, c, proto, position, w, h, direction, quality, cmd.ghost == 1)
    if not ok then
      log("[unleashed-bridge] undo: " .. tostring(err))
    end
  end
  -- UB1: a belt drag's ghost underground pair round an obstacle takes back the real belt on the entrance tile, as the
  -- game leaves none there.
  if cmd.ghost == 1 and cmd.tb == 1 and proto.type == "underground-belt" then
    local belts = surface.find_entities_filtered{
      area = { { position.x - 0.4, position.y - 0.4 }, { position.x + 0.4, position.y + 0.4 } },
      type = "transport-belt", force = c.force }
    if #belts > 0 then
      puppet.mine_for_build(c, belts)
    end
  end
  if cmd.ghost == 1 then
    return build_ghost(c, proto, position, direction, cmd.m == 1, cmd.sf == 1, old, cmd.ex, quality, spot ~= nil)
  end
  if distance(c.position, position) > c.build_distance + REACH_SLACK then
    return puppet.message("Out of reach")
  end

  -- With a player to act as, build from their cursor, so Factorio raises on_built_entity for other
  -- mods and applies its own rules (fast-replace, ghosts, undergrounds); see as_player.lua.
  -- build_from_cursor made an entrance here (seen live, 2.1.25), so an exit goes the script way. That
  -- way raises script_raised_built (raise_built) but not the player's events (on_pre_build,
  -- on_built_entity), makes no undo entry for the player and no build sound. Those are the price of
  -- getting the exit's type right, as the cursor can only make the entrance.
  local exit = proto.type == "underground-belt"
    and (cmd.ex == 1 or (cmd.ex ~= 0 and underground_type(surface, proto, position, direction) == "output"))
  local same_first = same_entity(surface, proto, position)
  if not exit and not (same_first and quality_name(same_first) == quality) and not ROLLING_STOCK[proto.type] then
    local built = as_player.build(c, item_name, quality, position, direction, cmd.m == 1, surface, held)
    if built ~= nil then
      -- SB1: the player's cursor build took the item too.
      inventory_slots.send_slots_now()
      if not built then
        puppet.message(refusal(surface, proto, position, c.force))
      end
      return
    end
  end

  -- Building over a ghost of it fills the ghost in (keeping its settings), like a player does. Only a ghost in the
  -- quality built is filled in (QW0): another quality's is destroyed with the other ghosts under the build.
  local ghost = ghost_at(surface, proto, position)
  if ghost and quality_name(ghost) == quality then
    local removal = tracker.removal_message(ghost)
    local ok, collided, revived = pcall(function() return ghost.revive({ raise_revive = true }) end)
    if ok and revived then
      if removal then
        transport.send_reliable_priority(removal, math.floor(position.x / 32), math.floor(position.y / 32))
      end
      -- What lay in the way (array[ItemWithQualityCount] in 2.1) goes to the character.
      for _, it in pairs(collided or {}) do
        give(c, { name = it.name, count = it.count, quality = it.quality })
      end
      puppet.take_held(inventory, cmd.hs, item_name, 1, quality)
      -- SB1: the client's hand follows the count at once (it empties when the last one is built).
      inventory_slots.send_slots_now()
      clear_between(c, revived, false)
      return
    end
  end
  -- The ghost the build keeps (in the quality built), if any; the others under it go once it has gone through.
  local kept = ghost and quality_name(ghost) == quality and ghost or nil

  -- The same entity already there: turn it (like building a belt over itself), costing nothing.
  local same = same_entity(surface, proto, position)
  if same and quality_name(same) == quality then
    if same.direction ~= direction and same.rotatable and same.force == c.force then
      same.direction = direction
      tracker.changed(same)
    end
    return
  end

  local spec = { name = proto.name, position = position, direction = direction, force = c.force, raise_built = true }
  if cmd.m == 1 then
    spec.mirror = true
  end
  if proto.type == "underground-belt" then
    spec.type = exit and "output" or "input"
  end
  if quality ~= "normal" then
    spec.quality = quality
  end
  -- Fast-replace first: can_place_entity also answers true where the entity would replace what
  -- stands there (2.1), but create_entity without fast_replace then builds nothing.
  local olds = replaced_entities(surface, proto, position, w, h)
  -- QW0: the same building in another quality of the force is replaced whatever its group (a chest may have none),
  -- and can_fast_replace isn't asked, as it says no to the same direction; create_entity decides.
  -- Vehicles and rolling stock are left out (as before QW0): a car of another quality is refused, not replaced.
  local same_other = same ~= nil and same.force == c.force and not history.VEHICLES[proto.type]
  if same_other then
    local listed = false
    for _, o in ipairs(olds) do
      listed = listed or o == same
    end
    if not listed then
      olds[#olds + 1] = same
    end
  end
  local entity
  local upgrade = false
  if #olds > 0 and (same_other or surface.can_fast_replace({ name = proto.name, position = position, direction = direction, force = c.force })) then
    -- Fast-replace without a player: the old entities' items are ours to hand back, and their
    -- removal ours to report (the game raises no destroy event for them).
    local gone = {}
    for i, old in ipairs(olds) do
      gone[i] = { old = old, removal = tracker.removal_message(old), quality = quality_name(old),
        products = old.prototype.mineable_properties.products or {} }
      upgrade = upgrade or UNDERGROUND[old.type] == true
    end
    spec.fast_replace = true
    -- M2: an underground over a belt (a pipe-to-ground over a pipe) as the character's own fast-replace: the game
    -- hands the belt and the items on it to the character (2.1.24, measured), where spill = false deleted the items.
    local as_character = perf.on("under_clear") and UNDERGROUND[proto.type] and not upgrade
    if as_character then
      spec.character = c
    else
      spec.spill = false
    end
    local under = ghosts_under(surface, proto, position, direction, kept)
    entity = surface.create_entity(spec)
    if entity then
      destroy_ghosts(under, c, proto, position)
      for _, g in ipairs(gone) do
        if not g.old.valid then
          if g.removal then
            transport.send_reliable_priority(g.removal, math.floor(g.removal.x / 8192), math.floor(g.removal.y / 8192))
          end
          for _, product in pairs(as_character and {} or g.products) do
            if product.type == "item" then
              local stack = { name = product.name, count = product.amount or product.amount_min or 1 }
              if g.quality ~= "normal" then
                stack.quality = g.quality
              end
              give(c, stack)
            end
          end
        end
      end
    end
  elseif surface.can_place_entity({
    name = proto.name, position = position, direction = direction, force = c.force,
    build_check_type = defines.build_check_type.manual,
  }) then
    local under = ghosts_under(surface, proto, position, direction, kept)
    entity = surface.create_entity(spec)
    if entity then
      destroy_ghosts(under, c, proto, position)
    end
  else
    -- Space Age: the planet's pressure, gravity or magnetic field may be what forbids it.
    return puppet.message(refusal(surface, proto, position, c.force))
  end
  if not entity then
    return puppet.message(refusal(surface, proto, position, c.force))
  end
  puppet.take_held(inventory, cmd.hs, item_name, 1, quality)
  inventory_slots.send_slots_now()
  clear_between(c, entity, upgrade)
end

-- {a?}: the build is recorded for undo with its number (history.lua); without it, nothing is.
function M.build(cmd)
  local a = history.number(cmd.a)
  local c = a and puppet.get()
  if not c then
    return build_now(cmd, nil)
  end
  local spot = {}
  history.begin_taking()
  local ok, err = pcall(build_now, cmd, spot)
  local taken = history.end_taking()
  local rok, rerr = pcall(record_build, c, a, spot, taken)
  if not rok then
    log("[unleashed-bridge] undo: " .. tostring(rerr))
  end
  if not ok then
    error(err, 0)
  end
end

return M
