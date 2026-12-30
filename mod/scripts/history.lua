-- Undo and redo for what Factorio keeps in a player's undo queue: blueprints (and pastes) placed,
-- deconstruction and upgrade marks (and their cancelling), entity settings pasted, rotations.
-- LuaPlayer::undo_redo_stack belongs to a player and the bridge's character has none, so the mod
-- keeps its own entries here and tells the client each one's id (`hist`); the client keeps one
-- undo order for these and its own building and mining, and sends `undo` / `redo` with the id.
--
-- Entries hold the entities they touched (LuaEntity references survive in storage), so undo
-- touches exactly those, as Factorio's does: a mark this action added is removed again, a mark
-- that was there before stays.
--
-- Building and mining (`build` and `mine` with `a`, the client's number for the key press) are
-- recorded here too, since only the bridge knows what was really built or mined. Their entries
-- hold actions instead: names and positions of what went ("removed", with its settings as a
-- blueprint) and what now stands there ("built"), in the order they happened. Undo takes what was
-- built away (marks it, or destroys a ghost) and puts back what was removed (a ghost with the
-- settings); redo does the reverse. A command without `a` is not recorded: the client keeps its
-- own undo for it.

local transport = require("scripts.transport")
local tracker = require("scripts.tracker")
local puppet = require("scripts.puppet")

local M = {}

local KEEP = 100 -- entries kept; older ones can no longer be undone
local MAX_ACTIONS = 2000 -- actions a build entry holds: past that a new entry starts

-- Vehicles and rolling stock: their builds and mining aren't recorded.
M.VEHICLES = {
  car = true, tank = true, ["spider-vehicle"] = true, locomotive = true,
  ["cargo-wagon"] = true, ["fluid-wagon"] = true, ["artillery-wagon"] = true,
}

-- A command's `a`: a whole number from 1, or nil.
function M.number(v)
  local n = tonumber(v)
  if n and n >= 1 and n < 4294967296 then
    return math.floor(n)
  end
  return nil
end

local function state()
  local s = storage.f3d
  s.hist = s.hist or { next = 1, entries = {} }
  return s.hist
end

-- A stack in a script inventory for rebuilding blueprints and taking settings snapshots.
local function scratch()
  local s = storage.f3d
  if not (s.hist_scratch and s.hist_scratch.valid) then
    s.hist_scratch = game.create_inventory(1)
  end
  return s.hist_scratch[1]
end
M.scratch = scratch

-- Stores an entry and tells the client its id. `what` names it for the client's messages.
function M.record(entry)
  local h = state()
  local id = h.next
  h.next = id + 1
  h.entries[id] = entry
  h.entries[id - KEEP] = nil
  transport.send_reliable_priority({ t = "hist", h = id, what = entry.what })
  return id
end

local function valid(list)
  local out = {}
  for _, e in pairs(list or {}) do
    if e.valid then
      out[#out + 1] = e
    end
  end
  return out
end

---------------------------------------------------------------------------------------------
-- Recording

-- After build_blueprint: the ghosts it made (with what they stand for, so robots having built
-- one doesn't lose it) and the trees, rocks and buildings it marked for deconstruction.
function M.blueprint(c, ghosts, marked, data, spec)
  if #ghosts == 0 and #marked == 0 then
    return
  end
  local placed = {}
  for _, g in pairs(ghosts) do
    if g.valid then
      local name = g.type == "entity-ghost" and g.ghost_name or g.name
      placed[#placed + 1] = { e = g, name = name, position = g.position, surface = g.surface.index }
    end
  end
  M.record({ what = "blueprint", force = c.force.name, placed = placed, marked = marked, data = data, spec = spec })
end

-- Entities in an area that aren't marked for deconstruction (or upgrade) yet, to compare after.
function M.unmarked(surface, area, upgrade)
  local out = {}
  for _, e in pairs(surface.find_entities_filtered({ area = area })) do
    local marked = upgrade and e.to_be_upgraded() or (not upgrade and e.to_be_deconstructed())
    if not marked then
      out[#out + 1] = e
    end
  end
  return out
end

function M.marked(surface, area, upgrade)
  local out = {}
  for _, e in pairs(surface.find_entities_filtered({ area = area })) do
    if (upgrade and e.to_be_upgraded()) or (not upgrade and e.to_be_deconstructed()) then
      out[#out + 1] = e
    end
  end
  return out
end

-- After a deconstruction or upgrade planner: which of `before` changed their mark. `cancel`: the
-- action took marks away.
function M.marks(c, before, upgrade, cancel)
  local changed = {}
  for _, e in pairs(before) do
    if e.valid then
      local now = upgrade and e.to_be_upgraded() or (not upgrade and e.to_be_deconstructed())
      if now ~= cancel then
        local rec = { e = e }
        if upgrade and not cancel then
          local ok, proto, quality = pcall(function() return e.get_upgrade_target() end)
          if ok and proto then
            rec.target = { name = proto.name, quality = quality and quality.name or nil }
          end
        end
        changed[#changed + 1] = rec
      end
    end
  end
  if #changed > 0 then
    M.record({ what = (cancel and "cancel " or "") .. (upgrade and "upgrade" or "deconstruction"), force = c.force.name,
      upgrade = upgrade, cancel = cancel, list = changed })
  end
end

-- A one-entity blueprint of the entity's settings, as an exchange string ("" if it can't).
function M.snapshot(e)
  local stack = scratch()
  stack.set_stack({ name = "blueprint", count = 1 })
  local p = e.position
  local ok = pcall(function()
    stack.create_blueprint({ surface = e.surface, force = e.force,
      area = { { p.x - 0.05, p.y - 0.05 }, { p.x + 0.05, p.y + 0.05 } },
      include_modules = true, include_station_names = true, include_trains = false, include_fuel = false })
  end)
  if not (ok and stack.is_blueprint_setup()) then
    stack.clear()
    return ""
  end
  local data = stack.export_stack()
  stack.clear()
  return data
end

function M.settings(c, e, before, after)
  if before ~= "" and after ~= "" then
    M.record({ what = "settings", force = c.force.name, e = e, name = e.name, position = e.position,
      surface = e.surface.index, before = before, after = after })
  end
end

function M.rotate(e, reverse)
  M.record({ what = "rotation", force = e.force.name, e = e, reverse = reverse })
end

local function quality_of(e)
  local ok, q = pcall(function() return e.quality.name end)
  return ok and q or "normal"
end

-- An entity or a ghost as an action of `kind` ("built" or "removed"): the name it stands for, its
-- quality, position, direction, surface, whether it is a ghost, and for an underground its type
-- and whether it is mirrored (when it is).
local function describe(e, kind)
  local ghost = e.type == "entity-ghost"
  local act = {
    kind = kind, name = ghost and e.ghost_name or e.name, quality = quality_of(e),
    position = { x = e.position.x, y = e.position.y }, direction = e.direction,
    surface = e.surface.index, ghost = ghost,
  }
  if (ghost and e.ghost_type or e.type) == "underground-belt" then
    local ok, kind_of = pcall(function() return e.belt_to_ground_type end)
    act.utype = ok and kind_of or nil
  end
  local ok, mirrored = pcall(function() return e.mirroring end)
  if ok and mirrored then
    act.mirror = true
  end
  return act
end

-- What now stands where a build put something: the "built" action of an entity or ghost.
function M.built(e)
  return describe(e, "built")
end

-- The "removed" action of an entity about to go, its settings as a blueprint ("" when there are none).
function M.removal(e)
  local act = describe(e, "removed")
  act.data = M.snapshot(e)
  return act
end

-- The removals of the build being recorded (nil outside one): what it takes away, in order.
local taking = nil

function M.begin_taking()
  taking = {}
end

-- Ends the recording of a build's removals and gives them.
function M.end_taking()
  local list = taking or {}
  taking = nil
  return list
end

-- Before a build takes `e` away (mines it, or destroys a ghost): its removal, or nil when nothing is
-- recorded. Given to took_done once the taking has gone through.
function M.took(e)
  if not taking or not e.valid then
    return nil
  end
  local ok, act = pcall(M.removal, e)
  if ok then
    return act
  end
  log("[unleashed-bridge] undo: " .. tostring(act))
  return nil
end

function M.took_done(act)
  if taking and act then
    taking[#taking + 1] = act
  end
end

-- One build's actions, for the entry of the build with the same number `a` when it is the newest one
-- (its actions go on the same entry, and nothing is sent), else a new entry.
function M.build_actions(c, a, actions)
  if #actions == 0 then
    return
  end
  local h = state()
  local newest = h.entries[h.next - 1]
  if newest and newest.what == "build" and newest.a == a and #newest.list + #actions <= MAX_ACTIONS then
    for _, act in ipairs(actions) do
      newest.list[#newest.list + 1] = act
    end
    return
  end
  M.record({ what = "build", force = c.force.name, a = a, list = actions })
end

-- What hand mining takes: the removal of an entity (or ghost) that some item places, read before it
-- goes; nil for anything else (trees, ore, items on the ground, vehicles).
function M.mining_action(c, e)
  if not e.valid or e.force ~= c.force then
    return nil
  end
  local ok, act = pcall(function()
    local ghost = e.type == "entity-ghost"
    if M.VEHICLES[ghost and e.ghost_type or e.type] then
      return nil
    end
    local proto = ghost and e.ghost_prototype or e.prototype
    local items = proto.items_to_place_this
    if not items or #items == 0 then
      return nil
    end
    return M.removal(e)
  end)
  if ok then
    return act
  end
  log("[unleashed-bridge] undo: " .. tostring(act))
  return nil
end

-- A mined entity's entry: one action, under the number of the mine command.
function M.mined(c, a, act)
  M.record({ what = "mining", force = c.force.name, a = a, list = { act } })
end

-- A new client's hello: the newest entry's number is forgotten, so the new client's numbers don't join it.
function M.new_client()
  local h = state()
  local newest = h.entries[h.next - 1]
  if newest then
    newest.a = nil
  end
end

-- How far a blueprint reaches from where it is placed, whichever way it is turned (tiles).
local function reach_of(bp)
  local r = 1
  local ok, entities = pcall(function() return bp.get_blueprint_entities() end)
  for _, e in pairs(ok and entities or {}) do
    r = math.max(r, math.abs(e.position.x), math.abs(e.position.y))
  end
  local ok_t, tiles = pcall(function() return bp.get_blueprint_tiles() end)
  for _, t in pairs(ok_t and tiles or {}) do
    r = math.max(r, math.abs(t.position.x), math.abs(t.position.y))
  end
  return r + 6
end

-- Whether a stack has a snap to grid (read in a pcall, as field_of does in planners).
local function has_grid(bp)
  local ok, snap = pcall(function() return bp.blueprint_snap_to_grid end)
  return ok and snap ~= nil
end

-- Builds a blueprint stack as a player would, remembering it for undo. `mode`: a defines.build_mode.
-- A blueprint with a grid is built from a copy without one: the client has already worked out the
-- place on the grid, so the game must not snap it again.
function M.place(c, bp, position, direction, mode)
  local r = reach_of(bp)
  local copy
  if has_grid(bp) then
    copy = scratch()
    copy.set_stack(bp)
    copy.blueprint_snap_to_grid = nil
    bp = copy
  end
  local area = { { position[1] - r, position[2] - r }, { position[1] + r, position[2] + r } }
  local before = M.unmarked(puppet.surface(c), area, false)
  local ghosts = bp.build_blueprint({
    surface = puppet.surface(c), force = c.force, position = position, direction = direction,
    build_mode = mode, raise_built = true,
  })
  local marked = {}
  for _, e in pairs(before) do
    if e.valid and e.to_be_deconstructed() then
      marked[#marked + 1] = e
    end
  end
  local ok, data = pcall(function() return bp.export_stack() end)
  M.blueprint(c, ghosts, marked, ok and data or nil, { surface = puppet.surface(c).index, position = position,
    direction = direction, mode = mode, area = area })
  if copy then
    copy.clear()
  end
  return ghosts
end

---------------------------------------------------------------------------------------------
-- Undoing

-- Puts a settings snapshot back onto the entity: the one-entity blueprint built over it pastes
-- its settings, as building a blueprint over a matching entity does in the game.
local function apply_snapshot(entry, data)
  local e = entry.e
  if not (e and e.valid) then
    return false
  end
  local stack = scratch()
  if stack.import_stack(data) == 1 then
    return false
  end
  pcall(function()
    stack.build_blueprint({ surface = e.surface, force = e.force, position = e.position,
      build_mode = defines.build_mode.forced, raise_built = true })
  end)
  stack.clear()
  tracker.changed(e)
  return true
end

-- What an entry's ghosts became: still a ghost, or a building the robots finished.
local function placed_now(rec)
  if rec.e.valid then
    return rec.e
  end
  local surface = game.get_surface(rec.surface)
  return surface and surface.find_entity(rec.name, rec.position) or nil
end

local function rebuild_blueprint(c, entry)
  local stack = scratch()
  if stack.import_stack(entry.data) == 1 then
    return
  end
  local spec = entry.spec
  local surface = game.get_surface(spec.surface)
  local before = surface and M.unmarked(surface, spec.area, false) or {}
  local ok, ghosts = pcall(function()
    return stack.build_blueprint({ surface = surface, force = c.force, position = spec.position, direction = spec.direction,
      build_mode = spec.mode, raise_built = true })
  end)
  stack.clear()
  entry.placed = {}
  for _, g in pairs(ok and ghosts or {}) do
    if g.valid then
      local name = g.type == "entity-ghost" and g.ghost_name or g.name
      entry.placed[#entry.placed + 1] = { e = g, name = name, position = g.position, surface = g.surface.index }
    end
  end
  entry.marked = {}
  for _, e in pairs(before) do
    if e.valid and e.to_be_deconstructed() then
      entry.marked[#entry.marked + 1] = e
    end
  end
end

-- The entities (ghosts, or real ones) of a name standing exactly at `position`; `quality` nil counts any.
local function standing(surface, position, name, quality, ghost)
  local out = {}
  for _, e in pairs(surface.find_entities_filtered({
    area = { { position.x - 0.1, position.y - 0.1 }, { position.x + 0.1, position.y + 0.1 } },
  })) do
    local is_ghost = e.type == "entity-ghost"
    if is_ghost == ghost and (is_ghost and e.ghost_name or e.name) == name
        and e.position.x == position.x and e.position.y == position.y
        and (quality == nil or quality_of(e) == quality) then
      out[#out + 1] = e
    end
  end
  return out
end

-- Takes away what a build made (undo of a built, redo of a removed): a ghost of it is destroyed, else
-- a real one is marked for deconstruction.
local function take_away(act, force)
  local surface = game.get_surface(act.surface)
  if not surface then
    return
  end
  local ghost = standing(surface, act.position, act.name, act.quality, true)[1]
  if ghost then
    ghost.destroy({ raise_destroy = true })
    return
  end
  local real = standing(surface, act.position, act.name, act.quality, false)[1]
  if real then
    real.order_deconstruction(force)
  end
end

-- Whether two entity prototypes can't stand on one spot: their collision masks share a layer. A robot's shares none.
-- Track ("straight-rail" and so on, not signals) crosses track and gates, whatever their masks say.
local function collide(a, b)
  local rail_a, rail_b = a.type:find("-rail", 1, true), b.type:find("-rail", 1, true)
  if (rail_a and (rail_b or b.type == "gate")) or (rail_b and a.type == "gate") then
    return false
  end
  local ma, mb = a.collision_mask, b.collision_mask
  if ma.colliding_with_tiles_only or mb.colliding_with_tiles_only
      or (ma.not_colliding_with_itself and mb.not_colliding_with_itself) then
    return false
  end
  for layer in pairs(ma.layers) do
    if mb.layers[layer] then
      return true
    end
  end
  return false
end

-- UR1: whether a building that no deconstruction marks stands over the footprint a ghost of `act` would take (its
-- collision box turned to the direction, shrunk by 0.05), of any force. Only entities some item
-- places, that don't move and that collide with it count.
local function blocked(surface, act)
  local proto = prototypes.entity[act.name]
  if not proto then
    return false
  end
  local quarters = math.floor((act.direction or 0) % 16 / 4) % 4
  local box = proto.collision_box
  local x1, y1, x2, y2 = math.huge, math.huge, -math.huge, -math.huge
  for _, corner in ipairs({ box.left_top, box.right_bottom,
    { x = box.left_top.x, y = box.right_bottom.y }, { x = box.right_bottom.x, y = box.left_top.y } }) do
    local x, y = corner.x, corner.y
    for _ = 1, quarters do
      x, y = -y, x
    end
    x1, y1, x2, y2 = math.min(x1, x), math.min(y1, y), math.max(x2, x), math.max(y2, y)
  end
  local p = act.position
  for _, e in pairs(surface.find_entities_filtered({
    area = { { p.x + x1 + 0.05, p.y + y1 + 0.05 }, { p.x + x2 - 0.05, p.y + y2 - 0.05 } },
  })) do
    local kind = e.type
    if kind ~= "character" and kind ~= "item-entity" and kind ~= "entity-ghost" and kind ~= "tile-ghost"
        and not M.VEHICLES[kind] and not e.to_be_deconstructed() and e.prototype.items_to_place_this
        and #e.prototype.items_to_place_this > 0 and collide(proto, e.prototype) then
      return true
    end
  end
  return false
end

-- Puts back what a build removed (undo of a removed, redo of a built): a real one is unmarked if it is
-- marked, a ghost of it is left as it is; else a ghost is put there. The settings go on it through a
-- one-entity blueprint when there are some (a blueprint keeps the recipe, create_entity doesn't).
local function put_back(act, force)
  local surface = game.get_surface(act.surface)
  if not surface then
    return
  end
  local real = standing(surface, act.position, act.name, act.quality, false)[1]
  if real then
    if real.to_be_deconstructed() then
      real.cancel_deconstruction(force)
    end
    return
  end
  if standing(surface, act.position, act.name, act.quality, true)[1] then
    return
  end
  -- UR1: a building that isn't marked stands over the footprint: no ghost there, by blueprint or by create_entity.
  if blocked(surface, act) then
    return
  end
  local data = act.data or ""
  if data ~= "" then
    local stack = scratch()
    if stack.import_stack(data) ~= 1 then
      pcall(function()
        stack.build_blueprint({ surface = surface, force = force, position = act.position,
          direction = defines.direction.north, build_mode = defines.build_mode.forced, raise_built = true })
      end)
    end
    stack.clear()
  end
  if data == "" or #standing(surface, act.position, act.name, nil, true) == 0 then
    surface.create_entity({ name = "entity-ghost", inner_name = act.name, position = act.position,
      direction = act.direction, quality = act.quality, force = force, type = act.utype,
      mirror = act.mirror, raise_built = true })
  end
end

-- A build's or mining's actions: undo goes last to first and turns each round; redo goes first to
-- last as they stand.
local function reverse_actions(entry, back)
  local list, force = entry.list, entry.force
  local first, last, step = 1, #list, 1
  if back then
    first, last, step = #list, 1, -1
  end
  for i = first, last, step do
    local act = list[i]
    -- Each action on its own: one that fails is logged, and the rest still go.
    local ok, err = pcall(function()
      if (act.kind == "built") == back then
        take_away(act, force)
      else
        put_back(act, force)
      end
    end)
    if not ok then
      log("[unleashed-bridge] undo: " .. tostring(err))
    end
  end
end

local function reverse(entry, back)
  local c = puppet.get()
  local force = entry.force
  if entry.what == "blueprint" then
    if back then
      for _, rec in pairs(entry.placed) do
        local e = placed_now(rec)
        if e and e.valid then
          if e.type == "entity-ghost" or e.type == "tile-ghost" then
            e.destroy({ raise_destroy = true })
          else
            e.order_deconstruction(force)
          end
        end
      end
      for _, e in pairs(valid(entry.marked)) do
        e.cancel_deconstruction(force)
      end
    elseif c and entry.data then
      rebuild_blueprint(c, entry)
    end
  elseif entry.what == "settings" then
    apply_snapshot(entry, back and entry.before or entry.after)
  elseif entry.what == "rotation" then
    if entry.e.valid then
      local r = entry.reverse
      if back then
        r = not r
      end
      entry.e.rotate({ reverse = r })
      tracker.rotated(entry.e)
    end
  elseif entry.what == "build" or entry.what == "mining" then
    reverse_actions(entry, back)
  else -- marks
    local add = (entry.cancel == back) -- undoing a cancel puts marks back
    for _, rec in pairs(entry.list) do
      local e = rec.e
      if e.valid then
        if entry.upgrade then
          if add and rec.target then
            pcall(function() e.order_upgrade({ target = rec.target, force = force }) end)
          elseif not add then
            e.cancel_upgrade(force)
          end
        elseif add then
          e.order_deconstruction(force)
        else
          e.cancel_deconstruction(force)
        end
      end
    end
  end
end

-- {h}: undoes that entry.
function M.undo(cmd)
  local entry = state().entries[math.floor(tonumber(cmd.h) or 0)]
  if not entry then
    return puppet.message("That can no longer be undone")
  end
  entry.a = nil -- the next build or mining with this number starts its own entry
  reverse(entry, true)
end

-- {h}: does it again.
function M.redo(cmd)
  local entry = state().entries[math.floor(tonumber(cmd.h) or 0)]
  if not entry then
    return puppet.message("That can no longer be redone")
  end
  entry.a = nil -- the next build or mining with this number starts its own entry
  reverse(entry, false)
end

-- puppet.lua can't require this module (it requires puppet), so it reaches these through puppet.history.
puppet.history = {
  number = M.number, took = M.took, took_done = M.took_done, mining_action = M.mining_action, mined = M.mined,
}

return M
