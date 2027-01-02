-- Blueprints and planners: place a blueprint's ghosts, mark an area for deconstruction or upgrade
-- or cancel that, super-forced building, and moving blueprints, books and planners to and from
-- the client as Factorio's exchange strings (LuaItemStack.export_stack / import_stack), which is
-- how the client's blueprint library, blueprint editor, book window and planner windows read and
-- write them. A player-less character has no cursor, so the client names the main inventory slot
-- holding the planner (`i`), or -1 for the stack it took from its library (the mod keeps that one
-- in a script inventory, like the clipboard). Robots do the building and removing, as they do for
-- a player. Undo entries go to history.lua.

local puppet = require("scripts.puppet")
local map = require("scripts.map")
local world = require("scripts.world")
local transport = require("scripts.transport")
local history = require("scripts.history")
local tracker = require("scripts.tracker")
local ui_actions = require("scripts.ui_actions")
local registry = require("scripts.registry")
local inventory = require("scripts.inventory")

local M = {}

-- Strings go to the client in parts of this many characters (reliable messages; a datagram can't
-- carry more than 64 KB, and a player's book can be several hundred).
local PART = 16000

-- The stack the client took from its library (i = -1): a blueprint, book or planner that isn't in
-- the inventory, as a library record in Factorio's cursor isn't.
local function cursor_stack()
  local s = storage.f3d
  if not (s.lib_cursor and s.lib_cursor.valid) then
    s.lib_cursor = game.create_inventory(1)
  end
  return s.lib_cursor[1]
end

-- The stack at `i` (main inventory slot, or -1 for the library one); with `empty`, also an empty one.
local function stack_at(c, i, empty)
  i = math.floor(tonumber(i) or 0)
  local stack
  if i == -1 then
    stack = cursor_stack()
  else
    local inventory = c.get_main_inventory()
    if not inventory or i < 1 or i > #inventory then
      return nil
    end
    stack = inventory[i]
  end
  if empty or stack.valid_for_read then
    return stack
  end
  return nil
end
-- ui_actions.copy writes a reselected blueprint through this (planners requires ui_actions).
ui_actions.blueprint_stack = stack_at

-- The places a command's `pt` may list: a page, in a book, in a book, ... at most this many deep.
local PATH_MAX = 8

-- The stack at `i` and, down the places `pt` lists (each a page of the book before it), the page there. With
-- no `pt` (or an empty one) the stack at `i` itself. Nil when `pt` isn't a list or has more than PATH_MAX
-- places, a place isn't a whole number from 1 to the book's places, something on the way isn't a book, or
-- the page is empty.
local function stack_on(c, i, pt)
  local stack = stack_at(c, i)
  if pt == nil or (type(pt) == "table" and #pt == 0) then
    return stack
  end
  if type(pt) ~= "table" or #pt > PATH_MAX then
    return nil
  end
  for k = 1, #pt do
    if not (stack and stack.valid_for_read and stack.is_blueprint_book) then
      return nil
    end
    local pages = stack.get_inventory(defines.inventory.item_main)
    local n = tonumber(pt[k])
    if not (n and n == math.floor(n) and n >= 1 and n <= #pages) then
      return nil
    end
    stack = pages[n]
    if not stack.valid_for_read then
      return nil
    end
  end
  return stack
end

-- The stack a command names: its `i` and `pt` (see stack_on).
local function stack_for(c, cmd)
  return stack_on(c, cmd.i, cmd.pt)
end

-- A list of places without its last one (the book a page is in), or nil when `pt` isn't a non-empty list.
local function path_parent(pt)
  if type(pt) ~= "table" or #pt < 1 then
    return nil
  end
  local out = {}
  for k = 1, #pt - 1 do
    out[k] = pt[k]
  end
  return out
end

-- Puts the stack into the empty place `place` of a book's `pages`, which may be past its last page: a book ends
-- at its last page and `insert` fills the first empty place, so empty blueprints go into the empty places below
-- it first, and are cleared again. True when it went (the stack is then empty).
local function put_at(pages, place, stack)
  if place <= #pages then
    if pages[place].valid_for_read then
      return false
    end
    return pages[place].swap_stack(stack) and true or false
  end
  local used = 0
  for k = 1, #pages do
    if pages[k].valid_for_read then
      used = used + 1
    end
  end
  local added = {}
  while used < place - 1 do
    local at = #pages + 1
    for k = 1, #pages do
      if not pages[k].valid_for_read then
        at = k
        break
      end
    end
    if pages.insert({ name = "blueprint", count = 1 }) == 0 then
      break
    end
    added[#added + 1] = at
    used = used + 1
  end
  local went = used >= place - 1 and pages.insert(stack) == 1
  -- From the last one down: clearing the last page shortens the book.
  for k = #added, 1, -1 do
    pages[added[k]].clear()
  end
  if went then
    stack.clear()
  end
  return went
end

-- The number Factorio gives an item and keeps wherever it is moved to, or nil when it has none.
local function number_of(stack)
  local ok, number = pcall(function() return stack.item_number end)
  return ok and number or nil
end

-- Puts the stack back into the book it was taken out of (lib_from: the slot `i`, the places `pt` with the page's
-- last, and the number `id` of the book in the slot). When that book is in another slot by now (the inventory was
-- sorted), it is looked for. True when it went (the stack is then empty).
local function back_in_book(c, from, stack)
  local place = type(from.pt) == "table" and from.pt[#from.pt]
  local i = from.i
  if from.id and i >= 1 then
    local main = c.get_main_inventory()
    local function is_it(k)
      return main[k].valid_for_read and main[k].is_blueprint_book and number_of(main[k]) == from.id
    end
    if not main then
      return false
    elseif i > #main or not is_it(i) then
      i = nil
      for k = 1, #main do
        if is_it(k) then
          i = k
          break
        end
      end
    end
  end
  local book = place and i and stack_on(c, i, path_parent(from.pt))
  if not (book and book.valid_for_read and book.is_blueprint_book) then
    return false
  end
  return put_at(book.get_inventory(defines.inventory.item_main), place, stack)
end

-- The hand lets go of the library stack. A page taken out of a book goes back into its place (back_in_book).
-- Otherwise a kept one (a copy made with `keep`, lib_keep) moves to the main inventory's first empty slot;
-- anything else is cleared. False when a kept one can't go (full).
local function put_away(c)
  local s = storage.f3d
  local stack = cursor_stack()
  if not stack.valid_for_read then
    return true
  end
  if s.lib_from and back_in_book(c, s.lib_from, stack) then
    s.lib_keep = nil
    s.lib_from = nil
    puppet.send_inventory_now()
    return true
  end
  if s.lib_keep then
    local inventory = c.get_main_inventory()
    local slot = inventory and inventory.find_empty_stack()
    if not slot then
      puppet.message("Inventory full")
      return false
    end
    slot.set_stack(stack)
    stack.clear()
    puppet.send_inventory_now()
  else
    stack.clear()
  end
  s.lib_keep = nil
  s.lib_from = nil
  return true
end
-- ui_actions.copy puts the library stack away through this before it writes a new blueprint there.
ui_actions.blueprint_put = put_away

-- The command's area, or nil (and the reason said) when it is bigger than world.MAX_AREA a side.
local function area_of(cmd)
  local area, why = world.area_in(cmd)
  if not area then
    puppet.message(why)
  end
  return area
end

local function centre_of(area)
  return { x = (area[1][1] + area[2][1]) / 2, y = (area[1][2] + area[2][2]) / 2 }
end

-- Factorio's three ways of placing a blueprint: a click (normal: only where nothing is in the
-- way), Shift+click (forced: trees and rocks in the way are marked for deconstruction), and
-- Ctrl+Shift+click (super-forced). `bm` 0, 1, 2; without it forced, as older clients expect.
local function build_mode(cmd)
  local bm = tonumber(cmd.bm)
  if cmd.sf == 1 or bm == 2 then
    return defines.build_mode.superforced
  elseif bm == 0 then
    return defines.build_mode.normal
  end
  return defines.build_mode.forced
end

---------------------------------------------------------------------------------------------
-- Commands

-- Flipping a held blueprint (H / V): build_blueprint has no mirror, so the blueprint's entities and
-- tiles are mirrored into a copy (east-west: x to -x, directions reflected, Factorio's `mirror`
-- flag on the machines that flip, splitter sides swapped, custom inserter vectors mirrored). A
-- vertical flip is this turned half way round (the client adds 8 to the direction). Rails mirror
-- to other directions of the same rail (found in the real game: tools/live_check.py check_flips).
-- Signals, train stops and rolling stock are refused (FLIP_REFUSED): which side of the track they
-- stand on changes, and that hasn't been checked against the game.
-- Types whose prototypes have use_mirroring (crafting machines, mining drills, inserters): reading it on
-- another type may raise.
local USE_MIRRORING_TYPES = { ["assembling-machine"] = true, furnace = true, ["rocket-silo"] = true,
  ["mining-drill"] = true, inserter = true }
local FLIP_REFUSED = { ["rail-signal"] = true, ["rail-chain-signal"] = true, ["train-stop"] = true, ["locomotive"] = true,
  ["cargo-wagon"] = true, ["fluid-wagon"] = true, ["artillery-wagon"] = true }
local RAIL_MIRROR = {
  ["straight-rail"] = function(d) return (16 - d) % 8 end, ["elevated-straight-rail"] = function(d) return (16 - d) % 8 end,
  ["half-diagonal-rail"] = function(d) return (18 - d) % 8 end, ["elevated-half-diagonal-rail"] = function(d) return (18 - d) % 8 end,
  ["curved-rail-a"] = function(d) return (18 - d) % 16 end, ["elevated-curved-rail-a"] = function(d) return (18 - d) % 16 end,
  ["curved-rail-b"] = function(d) return (18 - d) % 16 end, ["elevated-curved-rail-b"] = function(d) return (18 - d) % 16 end,
}

local function flip_side(v)
  if v == "left" then
    return "right"
  elseif v == "right" then
    return "left"
  end
  return v
end

local function mirror_vector(v)
  if type(v) ~= "table" then
    return v
  end
  if v.x then
    return { x = -v.x, y = v.y }
  end
  return { -v[1], v[2] }
end

-- A copy of bp mirrored east-west in the history's scratch stack, or nil and why not.
local function mirrored(bp)
  local entities = bp.get_blueprint_entities() or {}
  for _, e in pairs(entities) do
    local proto = prototypes.entity[e.name]
    local t = proto and proto.type or ""
    if FLIP_REFUSED[t] then
      return nil, "Blueprints with " .. t .. " can't be flipped here"
    end
    e.position = mirror_vector(e.position)
    local d = e.direction or 0
    if RAIL_MIRROR[t] then
      e.direction = RAIL_MIRROR[t](d)
    elseif t == "storage-tank" and proto.two_direction_only and (d % 8 == 0 or d % 8 == 4) then
      -- Such a tank faces north or east only, so a flip swaps the two in place of a reflection: 0 and 4, and 8
      -- and 12 (the same pair in the other half turn). Generators have two_direction_only too, but their
      -- direction is reflected as any other's (a steam engine facing north looks the same flipped, seen in the game).
      e.direction = d + 4 - 2 * (d % 8)
    else
      e.direction = (16 - d) % 16
    end
    -- An inserter with its own pickup or drop place keeps its mirror flag; the places are reflected.
    local own_places = t == "inserter" and (e.pickup_position or e.drop_position)
    if USE_MIRRORING_TYPES[t] and proto.use_mirroring and not own_places then
      e.mirror = not e.mirror or nil
    end
    if t == "splitter" or t == "lane-splitter" then
      e.input_priority = flip_side(e.input_priority)
      e.output_priority = flip_side(e.output_priority)
    elseif t == "inserter" then
      e.pickup_position = e.pickup_position and mirror_vector(e.pickup_position) or nil
      e.drop_position = e.drop_position and mirror_vector(e.drop_position) or nil
    end
  end
  local tiles = bp.get_blueprint_tiles() or {}
  for _, tile in pairs(tiles) do
    local x = tile.position.x or tile.position[1]
    local y = tile.position.y or tile.position[2]
    tile.position = { x = -x - 1, y = y }
  end
  local copy = history.scratch()
  copy.set_stack({ name = "blueprint", count = 1 })
  copy.set_blueprint_entities(entities)
  if #tiles > 0 then
    copy.set_blueprint_tiles(tiles)
  end
  return copy
end
-- ui_actions.paste (Ctrl+V with `bm` and `m`) uses these (planners requires ui_actions).
ui_actions.build_mode = build_mode
ui_actions.mirrored = mirrored

-- {i (main inventory slot, -1 the library one), x, y (fixed), d, sf? (1: super-forced), bm? (0
-- normal, 1 forced, 2 super-forced), m? (1: flipped east-west)}: the blueprint's ghosts, centred
-- there.
function M.blueprint(cmd)
  local c = puppet.get()
  local stack = c and stack_at(c, cmd.i)
  local bp = inventory.held_of(stack)
  if not (bp and bp.valid_for_read and bp.is_blueprint and bp.is_blueprint_setup()) then
    return puppet.message("That isn't a blueprint")
  end
  local fx, fy = tonumber(cmd.x), tonumber(cmd.y)
  if not fx or not fy then
    return
  end
  if not map.check_charted(c, { x = fx / 256, y = fy / 256 }) then
    return
  end
  local flipped
  if cmd.m == 1 then
    local why
    flipped, why = mirrored(bp)
    if not flipped then
      return puppet.message(why)
    end
    bp = flipped
  end
  local ghosts = history.place(c, bp, { fx / 256, fy / 256 }, math.floor(tonumber(cmd.d) or 0) % 16, build_mode(cmd))
  if flipped then
    flipped.clear()
  end
  if #ghosts == 0 then
    puppet.message("Nothing to place there")
  end
end

-- What a hand holds for a stack, as `clip`'s `b` names it: "blueprint" (a set up one), "deconstruction",
-- "upgrade", or "none" (an empty blueprint, or nothing).
local function hand_kind(stack)
  if not stack then
    return "none"
  end
  if stack.is_blueprint then
    return stack.is_blueprint_setup() and "blueprint" or "none"
  end
  if stack.is_deconstruction_item then
    return "deconstruction"
  end
  if stack.is_upgrade_item then
    return "upgrade"
  end
  return "none"
end

-- The answer for slot `i` (-1 the library one): the blueprint there as a `clip` with `i` in every part, so the
-- client can draw it on the hand. A slot with no blueprint, or an empty one, answers an empty `clip`. A book
-- (and the library stack, for any stack) also says what the hand holds: `b` (hand_kind of its active page,
-- "gone" for an empty library stack) and `bk` 1 for a book.
local function look_at(c, i)
  local stack = c and stack_at(c, i)
  if not stack then
    if i == -1 then
      return transport.send_reliable_priority({ t = "clip", l = {}, i = -1, b = "gone" })
    end
    return transport.send_reliable_priority({ t = "clip", l = {}, i = i })
  end
  local book = stack.is_blueprint_book
  if not (book or i == -1) then
    if stack.is_blueprint and stack.is_blueprint_setup() then
      return ui_actions.send_clip(stack, i)
    end
    return transport.send_reliable_priority({ t = "clip", l = {}, i = i })
  end
  local held = stack
  if book then
    held = inventory.held_of(stack)
  end
  local b = hand_kind(held)
  local bk = book and 1 or nil
  if b == "blueprint" then
    return ui_actions.send_clip(held, i, nil, { b = b, bk = bk })
  end
  transport.send_reliable_priority({ t = "clip", l = {}, i = i, b = b, bk = bk })
end

-- {i}: the answer for the slot `i` (see look_at).
function M.look(cmd)
  look_at(puppet.get(), math.floor(tonumber(cmd.i) or 0))
end

-- {to?, rec?}: the hand lets go of the library stack (see put_away). With `to`, a main slot that is empty, a kept
-- library stack goes there instead, and the library stack with its kept mark and `lib_from` is gone. In a slot with
-- another blueprint, planner or book the two are swapped, as a click with the hand does it: what was there is in the
-- library stack now, kept, and goes back into the book's place as the page would have (so does the game's).
-- Answered then as look does for -1. `rec` 1 says the library stack is a copy of a record (a shelf's): with `to` it
-- goes into the slot as a kept one does, and what comes out of a swap is kept. Without `to` it changes nothing.
function M.put(cmd)
  local c = puppet.get()
  if not c then
    return
  end
  local to = math.floor(tonumber(cmd.to) or 0)
  local kept = (storage.f3d.lib_keep or (to >= 1 and tonumber(cmd.rec) == 1)) and cursor_stack()
  if to >= 1 and kept and kept.valid_for_read then
    local main = c.get_main_inventory()
    local slot = main and to <= #main and main[to]
    -- A slot with a filter refuses it: then it is put away as without `to`.
    if slot and not slot.valid_for_read and slot.set_stack(kept) then
      kept.clear()
      storage.f3d.lib_keep = nil
      storage.f3d.lib_from = nil
      puppet.send_inventory_now()
      return
    end
    local there = slot and slot.valid_for_read and slot
    if there and (there.is_blueprint or there.is_blueprint_book
      or there.is_deconstruction_item or there.is_upgrade_item) then
      if there.swap_stack(kept) then
        -- What came out is the character's own, so it is kept. A copy of a record has no page to go back to (lib_from
        -- is nil for it, as put_away leaves it); a page that came out goes back to its place, as before.
        storage.f3d.lib_keep = true
      else
        put_away(c)
      end
      puppet.send_inventory_now()
      return look_at(c, -1)
    end
  end
  put_away(c)
end

-- {item, x, y, d, q?, m?}: Ctrl+Shift+click, Factorio's super-forced build: a ghost of the held
-- item's entity, and whatever stands in the way (trees, rocks, buildings) marked for
-- deconstruction. Built through a one-entity blueprint, which is how the game does it.
function M.superforced(cmd)
  local c = puppet.get()
  if not c then
    return
  end
  local item = prototypes.item[tostring(cmd.item or "")]
  local proto = item and item.place_result
  local fx, fy = tonumber(cmd.x), tonumber(cmd.y)
  if not proto or not fx or not fy then
    return puppet.message("That can't be built")
  end
  local at = { fx / 256, fy / 256 }
  if not map.check_charted(c, { x = at[1], y = at[2] }) then
    return
  end
  local stack = history.scratch()
  stack.set_stack({ name = "blueprint", count = 1 })
  local e = { entity_number = 1, name = proto.name, position = { x = 0, y = 0 }, direction = math.floor(tonumber(cmd.d) or 0) % 16 }
  if cmd.q and cmd.q ~= "normal" then
    e.quality = tostring(cmd.q)
  end
  if cmd.m == 1 then
    e.mirror = true
  end
  stack.set_blueprint_entities({ e })
  local ghosts = history.place(c, stack, at, 0, defines.build_mode.superforced)
  stack.clear()
  if #ghosts == 0 then
    puppet.message("Can't build there")
  end
end

-- {i (slot of a deconstruction planner, -1 the library one, or 0 for everything), x1, y1, x2, y2,
-- cancel, nh? (1: not remembered for undo)}: marks the area for deconstruction, or with cancel = 1 unmarks it. Without a planner it
-- works like Factorio's deconstruction shortcut, on everything of the character's force and trees
-- and rocks.
function M.decon(cmd)
  local c = puppet.get()
  if not c then
    return
  end
  local spec = { surface = puppet.surface(c), force = c.force, area = area_of(cmd) }
  if not spec.area or not map.check_charted(c, centre_of(spec.area)) then
    return
  end
  local cancel = cmd.cancel == 1 or cmd.cancel == true
  local stack
  if (tonumber(cmd.i) or 0) ~= 0 then
    -- A book stands for its active page.
    stack = inventory.held_of(stack_at(c, cmd.i))
    if not (stack and stack.is_deconstruction_item) then
      return puppet.message("That isn't a deconstruction planner")
    end
  end
  local before = cancel and history.marked(puppet.surface(c), spec.area, false) or history.unmarked(puppet.surface(c), spec.area, false)
  if cancel then
    if stack then
      stack.cancel_deconstruct_area(spec)
    else
      spec.surface = nil
      puppet.surface(c).cancel_deconstruct_area(spec)
    end
  elseif (tonumber(cmd.u) or 0) > 0 then
    -- One entity by its unit number (a train mined from the remote view: not the rail under it).
    local at = centre_of(spec.area)
    local e = puppet.find_target(puppet.surface(c), { x = world.fixed(at.x), y = world.fixed(at.y), u = cmd.u, p = cmd.p })
    if e and e.valid and e.force == c.force then
      e.order_deconstruction(c.force)
    end
  else
    tracker.deconstructing(puppet.surface(c), spec.area, c.force, function()
      if stack then
        stack.deconstruct_area(spec)
      else
        spec.surface = nil
        puppet.surface(c).deconstruct_area(spec)
      end
    end)
  end
  -- nh: the client's own undo of a building sends this; it isn't an action of its own.
  if cmd.nh ~= 1 then
    history.marks(c, before, false, cancel)
  end
end

-- A copy of an upgrade planner with every mapping the other way round (in the history's scratch
-- stack): Factorio's downgrade, its right-drag. The "to" side becomes the "from" side with exactly its
-- quality (normal when it has none), and the target gets the "from" side's quality without its
-- comparator (normal when it has none). Nothing else of a mapping is carried over.
local function reversed(stack)
  local copy = history.scratch()
  copy.set_stack({ name = "upgrade-planner", count = 1 })
  for i = 1, stack.mapper_count do
    local from, to = stack.get_mapper(i, "from"), stack.get_mapper(i, "to")
    if from and from.name and to and to.name then
      copy.set_mapper(i, "from", { type = to.type, name = to.name, quality = to.quality or "normal", comparator = "=" })
      copy.set_mapper(i, "to", { type = from.type, name = from.name, quality = from.quality or "normal" })
    end
  end
  return copy
end

-- Whether a planner's mappings include one whole pair (both names).
local function has_complete_mapping(stack)
  for i = 1, stack.mapper_count do
    local from, to = stack.get_mapper(i, "from"), stack.get_mapper(i, "to")
    if from and from.name and to and to.name then
      return true
    end
  end
  return false
end

-- The upgrade pairs the prototypes give, once per load: each entity prototype with a next_upgrade
-- maps back from that target to itself (`from` the target, `to` the entity). Where several share one
-- target, the first by order and then name wins. Sorted by the target's name.
local downgrade_pairs
local function prototype_pairs()
  if downgrade_pairs then
    return downgrade_pairs
  end
  local list = {}
  for name, p in pairs(prototypes.entity) do
    local target = p.next_upgrade
    if target then
      list[#list + 1] = { from = target.name, to = name, order = p.order, name = name }
    end
  end
  table.sort(list, function(a, b)
    if a.order ~= b.order then
      return a.order < b.order
    end
    return a.name < b.name
  end)
  local seen, out = {}, {}
  for _, pair in ipairs(list) do
    if not seen[pair.from] then
      seen[pair.from] = true
      out[#out + 1] = { from = pair.from, to = pair.to }
    end
  end
  table.sort(out, function(a, b) return a.from < b.from end)
  downgrade_pairs = out
  return out
end

-- The qualities a prototype stands in the area with, as entities and as ghosts: each name once, in the
-- order of the qualities' level and then name (normal first).
local function qualities_standing(surface, area, force, name)
  local seen, list = {}, {}
  for _, filter in ipairs({ { name = name }, { ghost_name = name } }) do
    filter.area, filter.force = area, force
    for _, e in ipairs(surface.find_entities_filtered(filter)) do
      local qname = e.quality and e.quality.name or "normal"
      if not seen[qname] then
        seen[qname] = true
        list[#list + 1] = qname
      end
    end
  end
  table.sort(list, function(a, b)
    local la, lb = prototypes.quality[a].level, prototypes.quality[b].level
    if la ~= lb then
      return la < lb
    end
    return a < b
  end)
  return list
end

-- Fills the scratch planner `copy` with the prototype pairs whose target stands in the area (as an
-- entity, or as a ghost of it): one mapping per quality standing there, with that quality on both sides,
-- so a downgrade keeps the quality. Stops at the first mapping the game refuses.
local function fill_from_prototypes(c, copy, area)
  local surface = puppet.surface(c)
  local n = 0
  for _, pair in ipairs(prototype_pairs()) do
    for _, quality in ipairs(qualities_standing(surface, area, c.force, pair.from)) do
      n = n + 1
      local ok, err = pcall(function()
        copy.set_mapper(n, "from", { type = "entity", name = pair.from, quality = quality, comparator = "=" })
        copy.set_mapper(n, "to", { type = "entity", name = pair.to, quality = quality })
      end)
      if not ok then
        log("[unleashed-bridge] downgrade: stopped at mapping " .. n .. ": " .. tostring(err))
        return
      end
    end
  end
end

-- The planner to mark a downgrade with: the planner's own mappings the other way round, or, when it
-- has no whole mapping (an empty planner, `empty`: the scratch one itself), the prototypes' pairs.
-- The scratch stack is used for the copy, so the planner itself is never it unless `empty`.
local function downgrade(c, stack, area, empty)
  if not empty and has_complete_mapping(stack) then
    return reversed(stack)
  end
  local copy = history.scratch()
  copy.set_stack({ name = "upgrade-planner", count = 1 })
  fill_from_prototypes(c, copy, area)
  return copy
end

-- {i (slot of an upgrade planner, -1 the library one, or 0 for an empty planner the game would
-- upgrade each entity of by its next_upgrade), x1, y1, x2, y2, cancel, down? (1: the mappings the
-- other way round, Factorio's right-drag downgrade)}: marks the area for upgrade by the planner's
-- mappings, or with cancel = 1 unmarks it.
function M.upgrade(cmd)
  local c = puppet.get()
  if not c then
    return
  end
  local empty = (tonumber(cmd.i) or 0) == 0
  local stack
  if not empty then
    -- A book stands for its active page.
    stack = inventory.held_of(stack_at(c, cmd.i))
    if not (stack and stack.is_upgrade_item) then
      return puppet.message("That isn't an upgrade planner")
    end
  end
  -- Unlike deconstruction planners, upgrade planners have no area methods (2.1): the surface
  -- takes the planner as `item`.
  local spec = { force = c.force, area = area_of(cmd) }
  if not spec.area or not map.check_charted(c, centre_of(spec.area)) then
    return
  end
  if empty then
    stack = history.scratch()
    stack.set_stack({ name = "upgrade-planner", count = 1 })
  end
  spec.item = stack
  local cancel = cmd.cancel == 1 or cmd.cancel == true
  local down = cmd.down == 1 and not cancel
  local before = cancel and history.marked(puppet.surface(c), spec.area, true) or history.unmarked(puppet.surface(c), spec.area, true)
  if cancel then
    puppet.surface(c).cancel_upgrade_area(spec)
  elseif down then
    spec.item = downgrade(c, stack, spec.area, empty)
    -- A planner with no whole mapping would upgrade each entity, so only a complete one marks.
    if has_complete_mapping(spec.item) then
      puppet.surface(c).upgrade_area(spec)
    end
    spec.item.clear()
  else
    puppet.surface(c).upgrade_area(spec)
  end
  history.marks(c, before, true, cancel)
  if empty then
    stack.clear()
  end
end

-- {i}: the planner window's delete button: the blueprint, book or planner at slot `i` (-1 the
-- library one) is destroyed, as Factorio's red trash button does.
function M.delete(cmd)
  local c = puppet.get()
  local stack = c and stack_for(c, cmd)
  if stack and (stack.is_blueprint or stack.is_blueprint_book or stack.is_deconstruction_item or stack.is_upgrade_item) then
    stack.clear()
  end
  -- The library stack is gone, so its kept mark goes with it (not when only a page of it was).
  if tonumber(cmd.i) == -1 and not (type(cmd.pt) == "table" and #cmd.pt > 0) then
    storage.f3d.lib_keep = nil
    storage.f3d.lib_from = nil
  end
end

-- {u, p, x, y, rev}: R over an entity, remembered for undo.
function M.rotate(cmd)
  local c = puppet.get()
  local e = c and puppet.find_target(puppet.surface(c), cmd)
  local was = e and e.direction
  puppet.rotate(cmd)
  if e and e.valid and e.direction ~= was then
    history.rotate(e, cmd.rev == 1 or cmd.rev == true)
  end
end

-- Shift+left click (ui_actions.paste_settings), with the target's settings before and after kept
-- for undo.
function M.paste_settings(cmd)
  local c = puppet.get()
  local e = c and puppet.find_target(puppet.surface(c), cmd)
  local before = e and history.snapshot(e) or ""
  ui_actions.paste_settings(cmd)
  if e and e.valid then
    history.settings(c, e, before, history.snapshot(e))
  end
end

-- Refuses a save: the message (when there is one) and `bp_ok` with `no`, so the client stays in its window.
local function save_refused(q, i, why)
  if why then
    puppet.message(why)
  end
  transport.send_reliable_priority({ t = "bp_ok", q = q, i = i, item = "", no = 1 })
end

---------------------------------------------------------------------------------------------
-- Exchange strings: the client's library and editors

-- Sends a string in parts: `bp` {q, part, parts, s, item, i, ...extra}.
local function send_string(q, data, item, i, extra)
  local n = math.max(1, math.ceil(#data / PART))
  for k = 1, n do
    local msg = { t = "bp", q = q, part = k, parts = n, s = data:sub((k - 1) * PART + 1, k * PART), item = item or "", i = i or 0 }
    for key, v in pairs(extra or {}) do
      msg[key] = v
    end
    transport.send_reliable(msg)
  end
end

-- The library's shelves: a book that can't be changed, at slot -2 ("My blueprints", the owner's records) and -3
-- ("Game blueprints"). A path (`pt`) from a shelf leads down to its records as from a book's slot. The records are
-- read only: a copy is made of one, and the record stays where it is.
local MY_SHELF, GAME_SHELF = -2, -3

local function is_shelf(i)
  return i == MY_SHELF or i == GAME_SHELF
end

-- A field of a record, or nil when it can't be read (a record has only some of the fields a stack has).
local function record_key(rec, key)
  local ok, value = pcall(function() return rec[key] end)
  return ok and value or nil
end

-- The records of a shelf as a list: the owner's for -2 (nil with no owner), the game's for -3.
local function library_of(i)
  local list
  if i == MY_SHELF then
    local owner = puppet.owner()
    local ok, records = pcall(function() return owner and owner.blueprints end)
    list = ok and records or nil
  else
    local ok, records = pcall(function() return game.blueprints end)
    list = ok and records or nil
  end
  return list
end

-- The record at the path `pt` from the shelf `i`: nil for an empty path, an unknown place, more than PATH_MAX places,
-- a place that isn't a whole number, or a place on the way that isn't a book. `contents` is sparse, so it is indexed,
-- never counted.
local function record_for(i, pt)
  if type(pt) ~= "table" or #pt == 0 or #pt > PATH_MAX then
    return nil
  end
  local list = library_of(i)
  local rec = nil
  for k = 1, #pt do
    if k > 1 then
      if record_key(rec, "type") ~= "blueprint-book" then
        return nil
      end
      list = record_key(rec, "contents")
    end
    local n = tonumber(pt[k])
    if not (list and n and n == math.floor(n) and n >= 1) then
      return nil
    end
    rec = list[n]
    if not rec then
      return nil
    end
  end
  return rec
end

-- The exchange string of a record, or nil when it can't be had (nothing there, a preview whose contents haven't come
-- from its player yet, an error, or an empty string).
local function record_string(rec)
  if not rec or record_key(rec, "is_preview") then
    return nil
  end
  local ok, data = pcall(function() return rec.export_record() end)
  return ok and type(data) == "string" and data ~= "" and data or nil
end

-- Imports `data` into the empty `stack`, as a copy of a record. A string that can't be had or doesn't import leaves
-- the stack empty, with the message. True when the copy is there.
local function copy_into(data, stack)
  local ok, result = false, nil
  if data then
    ok, result = pcall(function() return stack.import_stack(data) end)
  end
  if ok and (result == 0 or result == -1) and stack.valid_for_read then
    if result == -1 then
      puppet.message("Imported, with errors (some of it isn't in this game)")
    end
    return true
  end
  if stack.valid_for_read then
    stack.clear()
  end
  puppet.message("That blueprint can't be read")
  return false
end

-- {q, i (a shelf), pt, k}: a copy of the record at `pt`, which stays on the shelf. k 0 puts it into the hand, after the
-- hand has let go of what it held (refused: `bp_ok` no 1 for the shelf, then the hand as it was). k 1 puts it into the
-- first empty main slot. The copy isn't kept, so letting go of it clears it. Any other `k`, and 2, answer `bkw` with
-- no 1, as an unknown `k` does.
local function shelf_take(c, q, i, how, pt)
  if how ~= 0 and how ~= 1 then
    return transport.send_reliable_priority({ t = "bkw", q = q, i = i, no = 1 })
  end
  if not c then
    return
  end
  if how == 1 then
    local main = c.get_main_inventory()
    local slot = main and main.find_empty_stack()
    if not slot then
      return puppet.message("Inventory full")
    end
    if copy_into(record_string(record_for(i, pt)), slot) then
      puppet.send_inventory_now()
    end
    return
  end
  if not put_away(c) then
    save_refused(q, i)
    return look_at(c, -1)
  end
  local stack = cursor_stack()
  if not copy_into(record_string(record_for(i, pt)), stack) then
    save_refused(q, -1)
    return look_at(c, -1)
  end
  storage.f3d.lib_keep = nil
  storage.f3d.lib_from = nil
  transport.send_reliable_priority({ t = "bp_ok", q = q, i = -1, item = stack.name })
  look_at(c, -1)
end

-- {q, i, pt?}: the blueprint, book or planner at slot `i` (-1 the library one), or the page at `pt` in that book, as an
-- exchange string. A shelf's record at `pt` is the same; a shelf itself is an error.
function M.get(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local shelf = math.floor(tonumber(cmd.i) or 0)
  if is_shelf(shelf) then
    local rec = record_for(shelf, cmd.pt)
    local data = record_string(rec)
    if not data then
      return send_string(q, "", "", shelf, { err = "Nothing to export there" })
    end
    return send_string(q, data, record_key(rec, "name") or "", shelf)
  end
  local stack = c and stack_for(c, cmd)
  local ok, data = false, nil
  if stack and (stack.is_blueprint or stack.is_blueprint_book or stack.is_deconstruction_item or stack.is_upgrade_item) then
    ok, data = pcall(function() return stack.export_stack() end)
  end
  if not ok or type(data) ~= "string" or data == "" then
    return send_string(q, "", "", math.floor(tonumber(cmd.i) or 0), { err = "Nothing to export there" })
  end
  send_string(q, data, stack.name, math.floor(tonumber(cmd.i)))
end

-- Parts of a string the client sends (`bp_set` with id, part, parts, d): kept until all have arrived.
-- The client cuts them 8000 characters long; longer parts are refused, so an upload never kept
-- in storage stays under UP_PARTS x UP_PART (32 MB) instead of 4096 whole datagrams (about 260 MB).
local UP_PARTS, UP_PART = 4096, 8192
local function assemble(cmd)
  if type(cmd.s) == "string" then
    return cmd.s
  end
  local s = storage.f3d
  local id = math.floor(tonumber(cmd.id) or 0)
  local n = math.floor(tonumber(cmd.parts) or 0)
  local k = math.floor(tonumber(cmd.part) or 0)
  if n < 1 or k < 1 or k > n or n > UP_PARTS or type(cmd.d) ~= "string" or #cmd.d > UP_PART then
    return nil
  end
  if not (s.bp_up and s.bp_up.id == id) then
    s.bp_up = { id = id, n = n, got = 0, parts = {} }
  end
  local up = s.bp_up
  if not up.parts[k] then
    up.parts[k] = cmd.d
    up.got = up.got + 1
  end
  if up.got < up.n then
    return nil
  end
  s.bp_up = nil
  return table.concat(up.parts)
end

-- Imports a string into a stack: into slot `i`, an empty slot of the main inventory (i = 0), or the
-- library one (-1). Returns the slot it went to, or nil.
local function import_into(c, i, data)
  i = math.floor(tonumber(i) or 0)
  local stack, slot = nil, i
  if i == 0 then
    local inventory = c.get_main_inventory()
    if inventory then
      stack, slot = inventory.find_empty_stack()
    end
    if not stack then
      puppet.message("Inventory full")
      return nil
    end
  else
    -- A kept blueprint in the library stack goes away first; when it can't, nothing is imported. A library
    -- stack that isn't kept is written over as it is, so a string that doesn't import leaves it there.
    if i == -1 and storage.f3d.lib_keep and not put_away(c) then
      return nil
    end
    stack = stack_at(c, i, true)
  end
  if not stack then
    return nil
  end
  -- import_stack turns any stack into the string's item; a stack of something else is left alone.
  if stack.valid_for_read and not (stack.is_blueprint or stack.is_blueprint_book or stack.is_deconstruction_item
      or stack.is_upgrade_item) then
    puppet.message("That slot holds something else")
    return nil
  end
  local ok, result = pcall(function() return stack.import_stack(data) end)
  if not ok or result == 1 then
    puppet.message("That isn't a blueprint string Factorio can import")
    return nil
  end
  if result == -1 then
    puppet.message("Imported, with errors (some of it isn't in this game)")
  end
  if i ~= -1 then
    puppet.send_inventory_now()
  else
    -- A library record is not a kept one: the hand's put-away clears it.
    storage.f3d.lib_keep = nil
    storage.f3d.lib_from = nil
  end
  return slot
end

-- {q, data}: the string goes into the hand (the library stack, as `bp_set` with `keep` 1 and `i` -1: the client's
-- Import). The hand lets go of what it held first (put_away); when that is refused, the hand is answered as look does
-- for -1, with `no` 1. The string then imports kept, as a copy does (lib_keep). One that doesn't import leaves the hand
-- empty and is answered with `no` 2 and no text: the client shows the game's words.
local function import_kept(c, q, data)
  if not put_away(c) then
    save_refused(q, -1)
    return look_at(c, -1)
  end
  local stack = cursor_stack()
  local ok, result = pcall(function() return stack.import_stack(data) end)
  if ok and (result == 0 or result == -1) and stack.valid_for_read then
    if result == -1 then
      puppet.message("Imported, with errors (some of it isn't in this game)")
    end
    storage.f3d.lib_keep = true
    storage.f3d.lib_from = nil
    transport.send_reliable_priority({ t = "bp_ok", q = q, i = -1, item = stack.name })
    return look_at(c, -1)
  end
  stack.clear()
  storage.f3d.lib_keep = nil
  storage.f3d.lib_from = nil
  transport.send_reliable_priority({ t = "bp_ok", q = q, i = -1, item = "", no = 2 })
end

-- {q, i, s} or {q, i, id, part, parts, d} (the string in parts): writes the string into slot `i` (0: a new
-- one in the main inventory, -1: the library one in the cursor). Answers `bp_ok` {q, i, item}. With `i` -1 and
-- `keep` 1 it goes into the hand instead (import_kept).
function M.set(cmd)
  local c = puppet.get()
  local data = assemble(cmd)
  if not (c and data) then
    return
  end
  if math.floor(tonumber(cmd.i) or 0) == -1 and tonumber(cmd.keep) == 1 then
    return import_kept(c, math.floor(tonumber(cmd.q) or 0), data)
  end
  local slot = import_into(c, cmd.i, data)
  if slot then
    local stack = stack_at(c, slot)
    transport.send_reliable_priority({ t = "bp_ok", q = math.floor(tonumber(cmd.q) or 0), i = slot, item = stack and stack.name or "" })
  end
end

---------------------------------------------------------------------------------------------
-- The blueprint's window: its name, description, icons, grid and contents (bp_open, bp_save), and
-- what "Select new contents" keeps of the blueprint it replaces (ui_actions.copy).

-- The prototype class each signal type names, and whether a signal of that type and name exists.
local SIGNAL_CLASS = {
  item = "item", fluid = "fluid", virtual = "virtual_signal", entity = "entity", recipe = "recipe",
  ["space-location"] = "space_location", ["asteroid-chunk"] = "asteroid_chunk", quality = "quality",
}
local function known_signal(kind, name)
  local class = SIGNAL_CLASS[kind]
  local protos = class and prototypes[class]
  return type(name) == "string" and protos ~= nil and protos[name] ~= nil
end

-- The icons among `rows` ([index, type, name, quality?], as the window sends them) that name a signal
-- Factorio has, as preview_icons. The others are left out.
local function known_icons(rows)
  local out = {}
  for _, row in ipairs(type(rows) == "table" and rows or {}) do
    local kind, name = row[2], row[3]
    if known_signal(kind, name) then
      local signal = { type = kind, name = name }
      if type(row[4]) == "string" and row[4] ~= "" then
        signal.quality = row[4]
      end
      out[#out + 1] = { index = math.floor(tonumber(row[1]) or 0), signal = signal }
    end
  end
  return out
end

-- A blueprint's icons as the window reads them: [index, type, name, quality?] by index. The quality is
-- left out when normal; a signal with no type is an item.
local function window_icons(stack)
  local out = {}
  local ok, icons = pcall(function() return stack.preview_icons end)
  for _, icon in pairs(ok and icons or {}) do
    local sig = icon.signal or {}
    if sig.name then
      local row = { icon.index or 0, sig.type or "item", sig.name }
      if sig.quality and sig.quality ~= "normal" then
        row[4] = sig.quality
      end
      out[#out + 1] = row
    end
  end
  table.sort(out, function(a, b) return a[1] < b[1] end)
  return out
end

-- A pair [x, y] from a JSON list (or an object with x and y); nil when it isn't one.
local function pair_of(v)
  if type(v) ~= "table" then
    return nil
  end
  return { math.floor(tonumber(v[1] or v.x) or 0), math.floor(tonumber(v[2] or v.y) or 0) }
end

-- Whether n is in one of the ranges [a, b, c, d, ...] (both ends included).
local function in_ranges(list, n)
  if type(list) ~= "table" then
    return false
  end
  for k = 1, #list, 2 do
    local a = tonumber(list[k]) or 0
    local b = tonumber(list[k + 1]) or a
    if n >= a and n <= b then
      return true
    end
  end
  return false
end

-- A list from a Factorio call, or {} when it fails or is nil.
local function list_of(fn)
  local ok, list = pcall(fn)
  return ok and list or {}
end

-- A field of a stack, or nil when it can't be read.
local function field_of(stack, key)
  local ok, value = pcall(function() return stack[key] end)
  return ok and value or nil
end

-- The grid as the window reads it: `snap` [w, h] (nil when there is no grid), `abs` 1 when absolute and
-- `pos` [x, y] when the grid has a position.
local function grid_state(stack, state)
  local snap = field_of(stack, "blueprint_snap_to_grid")
  if snap then
    state.snap = { snap.x or snap[1], snap.y or snap[2] }
    state.abs = field_of(stack, "blueprint_absolute_snapping") and 1 or nil
  end
  local pos = field_of(stack, "blueprint_position_relative_to_grid")
  if pos then
    state.pos = { pos.x or pos[1], pos.y or pos[2] }
  end
  return state
end
-- ui_actions.send_clip puts the grid into the clip's first part with this.
ui_actions.grid_state = grid_state

-- A blueprint's icons and grid as the window reads them (bpw's ic, snap, abs and pos).
local function window_state(stack)
  return grid_state(stack, { ic = window_icons(stack) })
end

-- Writes the icons (preview_icons, from known_icons) and the grid. A nil `snap` is no grid; with `abs` 1 the
-- position is `pos`, or 0, 0 when there is none.
local function apply_icons(stack, icons)
  stack.preview_icons = icons
end
local function apply_grid(stack, snap, abs, pos)
  if not snap then
    stack.blueprint_snap_to_grid = nil
    return
  end
  stack.blueprint_snap_to_grid = { x = snap[1], y = snap[2] }
  stack.blueprint_absolute_snapping = abs == 1
  if abs == 1 then
    stack.blueprint_position_relative_to_grid = { x = pos and pos[1] or 0, y = pos and pos[2] or 0 }
  end
end

-- The entities of a blueprint kept after a removal, numbered anew 1, 2, 3 in order. Their wires' rows
-- [number, connector, number, connector] follow the new numbers; a row naming a removed entity is dropped.
-- A locomotive's or wagon's stock_connections is one table {stock, front, back} that names entities by
-- number, its own `stock` included: a neighbour taken out becomes nil, so a table with no neighbour
-- keeps only `stock`.
local function renumbered(kept)
  local new = {}
  for k, b in ipairs(kept) do
    new[b.entity_number] = k
  end
  for k, b in ipairs(kept) do
    b.entity_number = k
    if type(b.wires) == "table" then
      local rows = {}
      for _, w in ipairs(b.wires) do
        local from, to = new[w[1]], new[w[3]]
        if from and to then
          rows[#rows + 1] = { from, w[2], to, w[4] }
        end
      end
      b.wires = #rows > 0 and rows or nil
    end
    if type(b.stock_connections) == "table" then
      local c = b.stock_connections
      b.stock_connections = {
        stock = c.stock and new[c.stock],
        front = c.front and new[c.front],
        back = c.back and new[c.back],
      }
    end
  end
  return kept
end

-- The item a prototype places, as {name, count}; nil when it places none.
local function first_item(proto)
  local ok, items = pcall(function() return proto.items_to_place_this end)
  local first = ok and items and items[1]
  return first and first.name and { first.name, first.count or 1 } or nil
end

-- A request's count: the sum over its inventories (1 each when no count), or the grid's count.
local function request_count(r)
  local items = type(r.items) == "table" and r.items or {}
  if items.in_inventory then
    local n = 0
    for _, p in ipairs(items.in_inventory) do
      n = n + (p.count or 1)
    end
    return n
  end
  return items.grid_count or 0
end

-- The largest `bpw` the client gets whole; a bigger one leaves its modules out and sends `cut`.
local WINDOW_BYTES = 40000

-- Sends `bpw` for the blueprint `stack` at slot `i`: its name, description, icons, grid, the items its
-- prototypes place (`pl` and `tpl`) and its modules (`mods`, left out with `cut` when too big).
local function send_window(q, i, stack)
  local state = window_state(stack)
  local msg = { t = "bpw", q = q, i = i, ic = state.ic, snap = state.snap, abs = state.abs, pos = state.pos }
  local name, text = field_of(stack, "label"), field_of(stack, "blueprint_description")
  if type(name) == "string" and name ~= "" then
    msg.name = name
  end
  if type(text) == "string" and text ~= "" then
    msg.text = text
  end
  local pl, tpl, mods = {}, {}, {}
  local seen, seen_tiles = {}, {}
  for _, b in ipairs(list_of(function() return stack.get_blueprint_entities() end)) do
    if not seen[b.name] then
      seen[b.name] = true
      local id = registry.entity_id(b.name)
      local proto = id > 0 and prototypes.entity[b.name]
      local first = proto and first_item(proto)
      if first then
        pl[#pl + 1] = { id, first[1], first[2] }
      end
    end
    for _, r in ipairs(type(b.items) == "table" and b.items or {}) do
      local id = type(r.id) == "table" and r.id or {}
      if id.name then
        local row = { b.entity_number, id.name, request_count(r) }
        if type(id.quality) == "string" and id.quality ~= "" and id.quality ~= "normal" then
          row[4] = id.quality
        end
        mods[#mods + 1] = row
      end
    end
  end
  for _, t in ipairs(list_of(function() return stack.get_blueprint_tiles() end)) do
    if not seen_tiles[t.name] then
      seen_tiles[t.name] = true
      local first = prototypes.tile[t.name] and first_item(prototypes.tile[t.name])
      if first then
        tpl[#tpl + 1] = { t.name, first[1], first[2] }
      end
    end
  end
  msg.pl, msg.tpl = pl, tpl
  -- The bytes the rows and the name and description take (the client's limit, see WINDOW_BYTES).
  local size = #(msg.name or "") + #(msg.text or "")
  for _, row in ipairs(pl) do
    size = size + #row[2] + 30
  end
  for _, row in ipairs(tpl) do
    size = size + #row[2] + #row[1] + 30
  end
  for _, row in ipairs(mods) do
    size = size + #row[2] + 30
  end
  if size > WINDOW_BYTES then
    msg.cut = 1
  else
    msg.mods = mods
  end
  transport.send_reliable_priority(msg)
end

-- {q, i}: the window of the blueprint at slot `i` (-1 the library one): `bpw` first, then its contents as
-- `clip` with `en` and `tn` (the entity numbers and tile places), so the window can show and take out each
-- thing. Not a blueprint: `bpw` with `no` and a message.
function M.open(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local stack = c and stack_for(c, cmd)
  if not (stack and stack.is_blueprint) then
    puppet.message("That isn't a blueprint")
    transport.send_reliable_priority({ t = "bpw", q = q, i = i, no = 1 })
    return
  end
  send_window(q, i, stack)
  ui_actions.send_clip(stack, i, true)
end

-- The planner windows (pl_open, pl_set, pl_copy). Both planners are one kind of window with their own
-- fields; the kind is "d" (deconstruction) or "u" (upgrade) in every message.
local FILTER_MODE = defines.deconstruction_item.entity_filter_mode
local TILE_FILTER_MODE = defines.deconstruction_item.tile_filter_mode
local TILE_SELECTION = defines.deconstruction_item.tile_selection_mode
-- The tile selection as the window's `ts`: normal 0, always 1, never 2, only 3.
local TILE_MODE_NUMBER = {
  [TILE_SELECTION.normal] = 0, [TILE_SELECTION.always] = 1, [TILE_SELECTION.never] = 2, [TILE_SELECTION.only] = 3,
}
local TILE_MODE_BY_NUMBER = {
  [0] = TILE_SELECTION.normal, TILE_SELECTION.always, TILE_SELECTION.never, TILE_SELECTION.only,
}

-- "d" for a deconstruction planner, "u" for an upgrade planner, nil for anything else (or no stack).
local function planner_kind(stack)
  if not stack then
    return nil
  end
  if stack.is_deconstruction_item then
    return "d"
  end
  if stack.is_upgrade_item then
    return "u"
  end
  return nil
end

-- The result of a method call on a stack, or nil when it fails (an index out of range, say).
local function call_of(stack, key, ...)
  local ok, value = pcall(function(...) return stack[key](...) end, ...)
  return ok and value or nil
end

-- A string from a message, or nil when it is missing or empty.
local function text_of(v)
  return type(v) == "string" and v ~= "" and v or nil
end

-- A quality as its name: a string, or a LuaQualityPrototype's name; nil when there is none.
local function quality_name(q)
  if type(q) == "table" then
    q = q.name
  end
  return text_of(q)
end

-- A place in a planner's filter or mapping list: a whole number from 1 to 1000, else nil.
local function place_of(v)
  local n = tonumber(v)
  if n and n == math.floor(n) and n >= 1 and n <= 1000 then
    return math.floor(n)
  end
  return nil
end

-- An entity filter as a row of `ef`: [index, name, quality?, comparator?]. With no quality it is any
-- quality, and the comparator comes only with a quality.
local function ef_row(index, f)
  local row = { index, f.name }
  local q = quality_name(f.quality)
  if q then
    row[3] = q
    row[4] = f.comparator or "="
  end
  return row
end

-- A mapping's "from" side as the window reads it: [type, name, quality?, comparator?], or 0 when empty.
local function source_row(m)
  if not (m and m.name) then
    return 0
  end
  local row = { m.type or "item", m.name }
  local q = quality_name(m.quality)
  if q then
    row[3] = q
    row[4] = m.comparator or "="
  end
  return row
end

-- A mapping's "to" side as the window reads it: [type, name, quality?], or 0 when empty. No quality is
-- normal here.
local function target_row(m)
  if not (m and m.name) then
    return 0
  end
  local row = { m.type or "item", m.name }
  local q = quality_name(m.quality)
  if q then
    row[3] = q
  end
  return row
end

-- Sends `plw` for the planner `stack` at slot `i`: its kind, label and description, icons and what its
-- window shows. The lists are left out when empty (Factorio's JSON writes an empty table as an object).
-- A deconstruction planner's filters are read by place, gaps included (`ef`, `tf`); an upgrade planner's
-- mappings by place, with an empty side as 0 (`maps`).
local function send_planner(q, i, stack)
  local kind = planner_kind(stack)
  local msg = { t = "plw", q = q, i = i, kind = kind }
  local name, text = field_of(stack, "label"), field_of(stack, "planner_description")
  if type(name) == "string" and name ~= "" then
    msg.name = name
  end
  if type(text) == "string" and text ~= "" then
    msg.text = text
  end
  local ic = window_icons(stack)
  if #ic > 0 then
    msg.ic = ic
  end
  if kind == "d" then
    if field_of(stack, "trees_and_rocks_only") then
      msg.trees = 1
    end
    if field_of(stack, "entity_filter_mode") == FILTER_MODE.blacklist then
      msg.em = 1
    end
    if field_of(stack, "tile_filter_mode") == TILE_FILTER_MODE.blacklist then
      msg.tm = 1
    end
    msg.ts = TILE_MODE_NUMBER[field_of(stack, "tile_selection_mode")] or 0
    local ef, tf = {}, {}
    for k = 1, field_of(stack, "entity_filter_count") or 0 do
      local f = call_of(stack, "get_entity_filter", k)
      if f and f.name then
        ef[#ef + 1] = ef_row(k, f)
      end
    end
    for k = 1, field_of(stack, "tile_filter_count") or 0 do
      local tile = call_of(stack, "get_tile_filter", k)
      if tile then
        tf[#tf + 1] = { k, tile }
      end
    end
    if #ef > 0 then
      msg.ef = ef
    end
    if #tf > 0 then
      msg.tf = tf
    end
  else
    local maps = {}
    for k = 1, field_of(stack, "mapper_count") or 0 do
      local a = source_row(call_of(stack, "get_mapper", k, "from"))
      local b = target_row(call_of(stack, "get_mapper", k, "to"))
      if a ~= 0 or b ~= 0 then
        maps[#maps + 1] = { k, a, b }
      end
    end
    if #maps > 0 then
      msg.maps = maps
    end
  end
  transport.send_reliable_priority(msg)
end

-- Writes the deconstruction planner's `set` (`trees`, `em`, `tm`, `ts`, `ef`, `tf`). Returns whether it
-- wrote anything: a value out of range or an unknown name changes nothing.
local function set_deconstruction(stack, set, cmd)
  if set == "trees" or set == "em" or set == "tm" then
    local v = tonumber(cmd.v)
    if v ~= 0 and v ~= 1 then
      return false
    end
    if set == "trees" then
      stack.trees_and_rocks_only = v == 1
    elseif set == "em" then
      stack.entity_filter_mode = v == 1 and FILTER_MODE.blacklist or FILTER_MODE.whitelist
    else
      stack.tile_filter_mode = v == 1 and TILE_FILTER_MODE.blacklist or TILE_FILTER_MODE.whitelist
    end
    return true
  end
  if set == "ts" then
    local mode = TILE_MODE_BY_NUMBER[tonumber(cmd.v)]
    if not mode then
      return false
    end
    stack.tile_selection_mode = mode
    return true
  end
  local n = place_of(cmd.n)
  if not n then
    return false
  end
  local name = text_of(cmd.name)
  if set == "ef" then
    if cmd.name == nil then
      stack.set_entity_filter(n, nil)
      return true
    end
    if not (name and prototypes.entity[name]) then
      return false
    end
    local filter = { name = name }
    local quality = text_of(cmd.quality)
    if quality then
      filter.quality = quality
      filter.comparator = text_of(cmd.cmp) or "="
    end
    return stack.set_entity_filter(n, filter) == true
  end
  if set == "tf" then
    if cmd.name == nil then
      stack.set_tile_filter(n, nil)
      return true
    end
    if not (name and prototypes.tile[name]) then
      return false
    end
    return stack.set_tile_filter(n, name) == true
  end
  return false
end

-- Writes the upgrade planner's mapping `n` (`map`): one side, with its type, name and quality, and with
-- the comparator on a "from" side only. The same type and name on that side keep its module settings.
local function set_mapping(stack, cmd)
  local n = place_of(cmd.n)
  local side = cmd.side
  if not n or (side ~= "from" and side ~= "to") then
    return false
  end
  local name = text_of(cmd.name)
  if cmd.name == nil then
    stack.set_mapper(n, side, nil)
    return true
  end
  local typ = cmd.type
  local protos = (typ == "item" and prototypes.item) or (typ == "entity" and prototypes.entity) or nil
  if not (name and protos and protos[name]) then
    return false
  end
  local old = n <= (stack.mapper_count or 0) and stack.get_mapper(n, side) or nil
  local mapper = { type = typ, name = name }
  local quality = text_of(cmd.quality)
  if quality then
    mapper.quality = quality
    if side == "from" then
      mapper.comparator = text_of(cmd.cmp) or "="
    end
  end
  if old and old.type == typ and old.name == name then
    if side == "from" then
      mapper.module_filter = old.module_filter
    else
      mapper.module_limit = old.module_limit
      mapper.module_slots = old.module_slots
    end
  end
  stack.set_mapper(n, side, mapper)
  return true
end

-- Writes one change of `pl_set` to the planner `stack` (kind "d" or "u"). Returns whether it wrote
-- something. A setting of the other kind changes nothing, as does a set the bridge doesn't know.
local function set_planner(stack, kind, cmd)
  local set = cmd.set
  if set == "label" then
    -- The icons first: only they can be refused, and then the label and description stay too.
    apply_icons(stack, known_icons(cmd.ic))
    stack.label = type(cmd.name) == "string" and cmd.name or ""
    stack.planner_description = type(cmd.text) == "string" and cmd.text or ""
    return true
  end
  if kind == "d" then
    return set_deconstruction(stack, set, cmd)
  end
  if set == "map" then
    return set_mapping(stack, cmd)
  end
  return false
end

-- {q, i}: the planner window's opening: `plw` for the planner at slot `i` (-1 the library one). Not a
-- planner: a message and `plw` with `no`.
function M.planner_open(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local stack = c and stack_for(c, cmd)
  if not planner_kind(stack) then
    puppet.message("That isn't a planner")
    return transport.send_reliable_priority({ t = "plw", q = q, i = i, no = 1 })
  end
  send_planner(q, i, stack)
end

-- {q, i, set, ...}: one change by the planner window (see set_planner), then `plw` with the planner as it
-- is now, also after a refusal. Not a planner: as planner_open.
function M.planner_set(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local stack = c and stack_for(c, cmd)
  local kind = planner_kind(stack)
  if not kind then
    puppet.message("That isn't a planner")
    return transport.send_reliable_priority({ t = "plw", q = q, i = i, no = 1 })
  end
  local ok, changed = pcall(set_planner, stack, kind, cmd)
  if not ok then
    log("[unleashed-bridge] planner change: " .. tostring(changed))
    puppet.message("Can't change this planner")
  elseif changed then
    puppet.send_inventory_now()
  end
  send_planner(q, i, stack)
end

-- {q, i, pt?}: the planner window's copy button: the planner at slot `i` (1 or more, or its page at `pt`) goes
-- into the library stack, kept, as a blueprint's copy does, and the slot keeps it. Answers `bp_ok` (no clip).
-- A book is copied the same way, and then answers as look does for the library stack.
function M.planner_copy(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local stack = c and i >= 1 and stack_for(c, cmd) or nil
  local book = stack and stack.is_blueprint_book
  if not (planner_kind(stack) or book) then
    return save_refused(q, i, "That isn't a planner")
  end
  local item = stack.name
  if not put_away(c) then
    return save_refused(q, i)
  end
  cursor_stack().set_stack(stack)
  storage.f3d.lib_keep = true
  storage.f3d.lib_from = nil
  puppet.send_inventory_now()
  transport.send_reliable_priority({ t = "bp_ok", q = q, i = -1, item = item })
  if book then
    look_at(c, -1)
  end
end

-- {q, item}: the shortcut bar's book button: a new, empty blueprint book of the item `item` goes into the library
-- stack. It isn't kept, so letting go of it clears it, as a copy of a library record is. Without a book item the
-- library stack stays (`bp_ok` no 1 with a message). A kept stack the inventory can't take stays too (see put_away).
function M.book_new(cmd)
  local c = puppet.get()
  if not c then
    return
  end
  local q = math.floor(tonumber(cmd.q) or 0)
  local item = tostring(cmd.item or "")
  local proto = prototypes.item[item]
  if not (proto and proto.type == "blueprint-book") then
    return save_refused(q, -1, "That isn't a blueprint book")
  end
  if not put_away(c) then
    save_refused(q, -1)
    return look_at(c, -1)
  end
  cursor_stack().set_stack({ name = item })
  storage.f3d.lib_keep = nil
  storage.f3d.lib_from = nil
  puppet.send_inventory_now()
  transport.send_reliable_priority({ t = "bp_ok", q = q, i = -1, item = item })
  look_at(c, -1)
end

---------------------------------------------------------------------------------------------
-- The blueprint book's window (bk_open, bk_label, bk_page, bk_take, bk_put): the book's name, description and
-- icons, and its pages as `bkw`. A page is named by the main slot `i` and `pt`, the places down to it.

-- The bytes of a `bkw` part's rows (as clip's rows are counted: the strings, and 30 a row and an icon).
local BOOK_PART_BYTES = 20000
-- A page's description is cut to this many bytes, on a whole character.
local BOOK_TEXT_BYTES = 200

-- The first `BOOK_TEXT_BYTES` bytes of `s`, without a character cut in two.
local function cut_text(s)
  if #s <= BOOK_TEXT_BYTES then
    return s
  end
  local k = BOOK_TEXT_BYTES + 1
  while k > 1 and s:byte(k) >= 0x80 and s:byte(k) < 0xC0 do
    k = k - 1
  end
  return s:sub(1, k - 1)
end

-- A page's label ("" when none) and description (a blueprint's or a planner's, cut), as `bkw` has them.
local function page_label(page)
  local name = field_of(page, "label")
  return type(name) == "string" and name or ""
end
local function page_text(page)
  local text = field_of(page, "blueprint_description") or field_of(page, "planner_description")
  return type(text) == "string" and cut_text(text) or ""
end

-- A page's icons: its own, or for a book with none, those of the page its hand would hold.
local function page_icons(page)
  local ic = window_icons(page)
  if #ic == 0 and page.is_blueprint_book then
    local held = inventory.held_of(page)
    if held then
      ic = window_icons(held)
    end
  end
  return ic
end

-- Sends `bkw` for a book or a shelf at slot `i`, from its rows (`l`, see send_book) and its head: `name`, `text` and
-- `ic` (each left out when empty), `a` (the active place) and `size`. The rows go in parts of BOOK_PART_BYTES: `p` and
-- `n`, with the head in part 1.
local function send_parts(q, i, rows, head)
  local parts, part, bytes = {}, nil, 0
  for _, row in ipairs(rows) do
    local size = 30 + #row[2] + #row[3] + #row[4]
    for _, icon in ipairs(row[5]) do
      size = size + 30 + #icon[2] + #icon[3]
    end
    if not part or bytes + size > BOOK_PART_BYTES then
      part = {}
      parts[#parts + 1] = part
      bytes = 0
    end
    part[#part + 1] = row
    bytes = bytes + size
  end
  if #parts == 0 then
    parts[1] = {}
  end
  for p, list in ipairs(parts) do
    local msg = { t = "bkw", q = q, i = i, l = list }
    if p == 1 then
      if type(head.name) == "string" and head.name ~= "" then
        msg.name = head.name
      end
      if type(head.text) == "string" and head.text ~= "" then
        msg.text = head.text
      end
      if head.ic and #head.ic > 0 then
        msg.ic = head.ic
      end
      msg.a = head.a
      msg.size = head.size
    end
    if #parts > 1 then
      msg.p = p
      msg.n = #parts
    end
    transport.send_reliable_priority(msg)
  end
end

-- Sends `bkw` for the book `stack` at slot `i`: its rows (a page of it with its place, see send_parts), the head from
-- the book's own name, description and icons, its active place and its places.
local function send_book(q, i, stack)
  local pages = stack.get_inventory(defines.inventory.item_main)
  local rows = {}
  for n = 1, #pages do
    local page = pages[n]
    if page.valid_for_read then
      local set = 1
      if page.is_blueprint and not page.is_blueprint_setup() then
        set = 0
      end
      rows[#rows + 1] = { n, page.name, page_label(page), page_text(page), page_icons(page), set }
    end
  end
  send_parts(q, i, rows, {
    name = field_of(stack, "label"),
    text = field_of(stack, "blueprint_description"),
    ic = window_icons(stack),
    a = math.floor(tonumber(field_of(stack, "active_index")) or 1),
    size = #pages,
  })
end

-- Refuses a book command that names no book: a message, and `bkw` with `no`.
local function book_refused(q, i)
  puppet.message("That isn't a blueprint book")
  transport.send_reliable_priority({ t = "bkw", q = q, i = i, no = 1 })
end

-- The shelves' windows. A record is read with record_key, and its icons, places and active place are read as a
-- book's are, but from the record: page_icons and held_of read stacks only.

-- A record's whole description: a blueprint's and a book's, or a planner's; nil when none.
local function record_description(rec)
  return record_key(rec, "blueprint_description") or record_key(rec, "planner_description")
end

-- A record's description ("" when none), cut as a page's is.
local function record_text(rec)
  local text = record_description(rec)
  return type(text) == "string" and cut_text(text) or ""
end

-- A record book's places: its last place used (`contents_size`), 0 when it can't be read.
local function record_size(book)
  return math.floor(tonumber(record_key(book, "contents_size")) or 0)
end

-- The active place of a record book, as `owner` has it (1 when it can't be read, as a stack's is).
local function record_active(book, owner)
  local ok, a = pcall(function() return book.get_active_index(owner) end)
  return ok and math.floor(tonumber(a) or 1) or 1
end

-- The record at a record book's active place, or nil.
local function record_page(book, owner)
  local contents = record_key(book, "contents")
  return contents and contents[record_active(book, owner)] or nil
end

-- A record's icons: its own, or for a book with none, those of its active page, and of that page's in turn when it is
-- a book too, at most PATH_MAX deep.
local function record_icons(rec, owner, depth)
  local ic = window_icons(rec)
  if #ic == 0 and depth < PATH_MAX and record_key(rec, "type") == "blueprint-book" then
    local page = record_page(rec, owner)
    if page then
      return record_icons(page, owner, depth + 1)
    end
  end
  return ic
end

-- The row of a record at place `n`, as send_book's rows: its item, label, description, icons and set (0 for a blueprint
-- that isn't set up).
local function record_row(n, rec, owner)
  local set = 1
  if record_key(rec, "type") == "blueprint" then
    local ok, setup = pcall(function() return rec.is_blueprint_setup() end)
    if ok and not setup then
      set = 0
    end
  end
  local label = record_key(rec, "label")
  return { n, record_key(rec, "name") or "", type(label) == "string" and label or "", record_text(rec),
    record_icons(rec, owner, 0), set }
end

-- The rows of a record book: its records by place. `contents` is sparse, so each place up to the size is looked at.
local function record_rows(book, owner)
  local rows, contents = {}, record_key(book, "contents") or {}
  for n = 1, record_size(book) do
    if contents[n] then
      rows[#rows + 1] = record_row(n, contents[n], owner)
    end
  end
  return rows
end

-- The rows of a shelf: its records in order, each at its own place.
local function shelf_rows(i, owner)
  local rows, list = {}, library_of(i)
  for n = 1, list and #list or 0 do
    if list[n] then
      rows[#rows + 1] = record_row(n, list[n], owner)
    end
  end
  return rows
end

-- The head of a record book's `bkw`: its label, description and own icons (none from its pages, as a book's).
local function record_head(book, owner)
  return {
    name = record_key(book, "label"),
    text = record_description(book),
    ic = window_icons(book),
    a = record_active(book, owner),
    size = record_size(book),
  }
end

-- {q, i (a shelf), pt?}: the shelf (no path, or an empty one) as its records, with `a` 0 and `size` their number, and
-- no name, text or icons. A record book at the path as a book's window is. Anything else: `bkw` with `no` 1 and no
-- message.
local function shelf_open(q, i, pt)
  local owner = puppet.owner()
  if pt == nil or (type(pt) == "table" and #pt == 0) then
    local rows = shelf_rows(i, owner)
    return send_parts(q, i, rows, { a = 0, size = #rows })
  end
  local rec = record_for(i, pt)
  if not rec or record_key(rec, "type") ~= "blueprint-book" then
    return transport.send_reliable_priority({ t = "bkw", q = q, i = i, no = 1 })
  end
  send_parts(q, i, record_rows(rec, owner), record_head(rec, owner))
end

-- {q, i, pt?}: the window of the book at `i` (and `pt`): `bkw`. Not a book: `bkw` with `no` and a message. A shelf at
-- -2 or -3 is a book that can't be changed (shelf_open).
function M.book_open(cmd)
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  if is_shelf(i) then
    return shelf_open(q, i, cmd.pt)
  end
  local c = puppet.get()
  local stack = c and stack_for(c, cmd)
  if not (stack and stack.is_blueprint_book) then
    return book_refused(q, i)
  end
  send_book(q, i, stack)
end

-- {q, i, pt?, name?, text?, ic}: the book's name, description and icons, all or nothing (as pl_set's label): the
-- icons first, so a refusal leaves the name and the description as they were. Answers `bkw`.
function M.book_label(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local stack = c and stack_for(c, cmd)
  if not (stack and stack.is_blueprint_book) then
    return book_refused(q, i)
  end
  local ok, err = pcall(function()
    apply_icons(stack, known_icons(cmd.ic))
    stack.label = type(cmd.name) == "string" and cmd.name or ""
    stack.blueprint_description = type(cmd.text) == "string" and cmd.text or ""
  end)
  if ok then
    puppet.send_inventory_now()
  else
    log("[unleashed-bridge] book label: " .. tostring(err))
    puppet.message("Can't change this book")
  end
  send_book(q, i, stack)
end

-- {i, pt?, d, q?}: the active page moves on: d 1 the next place that holds a page, -1 the one before, over the
-- empty places and round the ends. Nothing when no other page is there. With `q`, answers `bkw`; without, as look
-- does for `i`.
function M.book_page(cmd)
  local c = puppet.get()
  local has_q = cmd.q ~= nil
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local stack = c and stack_for(c, cmd)
  if not (stack and stack.is_blueprint_book) then
    if has_q then
      transport.send_reliable_priority({ t = "bkw", q = q, i = i, no = 1 })
    end
    return
  end
  local pages = stack.get_inventory(defines.inventory.item_main)
  local size = #pages
  local step = tonumber(cmd.d) == -1 and -1 or 1
  -- A book with no other page: the hand keeps what it holds, its turn too, so there is no answer without `q`.
  local moved = false
  local active = math.min(math.max(math.floor(tonumber(stack.active_index) or 1), 1), size)
  for n = 1, size - 1 do
    local k = (active - 1 + step * n) % size + 1
    if pages[k].valid_for_read then
      stack.active_index = k
      moved = true
      break
    end
  end
  if has_q then
    send_book(q, i, stack)
  elseif moved then
    look_at(c, i)
  end
end

-- {q, i, pt, k}: takes the page at the end of `pt` out of its book: k 0 into the library stack (kept, and
-- remembered as lib_from for Q), 1 into the main inventory, 2 every page of that book with the same item into
-- the main inventory (until it is full). Answers `bkw` for the book (`pt` without its last place), and for k 0
-- `bp_ok` with i -1 and the item, then as look does for -1.
function M.book_take(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local how = math.floor(tonumber(cmd.k) or -1)
  if is_shelf(i) then
    return shelf_take(c, q, i, how, cmd.pt)
  end
  local parent = path_parent(cmd.pt)
  local book = c and parent and stack_for(c, { i = i, pt = parent })
  local page = c and stack_for(c, cmd)
  if not (book and book.is_blueprint_book and how >= 0 and how <= 2) then
    return transport.send_reliable_priority({ t = "bkw", q = q, i = i, no = 1 })
  end
  if not page then
    -- The book is there and the page isn't (a second quick click on it): nothing to take, and the book as it is.
    if how == 0 then
      save_refused(q, i)
    end
    return send_book(q, i, book)
  end
  if how == 0 then
    -- A book in the library stack can't be put into it beside itself.
    if i == -1 then
      return save_refused(q, i, "Put the book away first")
    end
    local id = number_of(stack_at(c, i))
    if not put_away(c) then
      return save_refused(q, i)
    end
    local lib = cursor_stack()
    page.swap_stack(lib)
    local from_pt = {}
    for k = 1, #cmd.pt do
      from_pt[k] = math.floor(tonumber(cmd.pt[k]))
    end
    storage.f3d.lib_keep = true
    storage.f3d.lib_from = { i = i, pt = from_pt, id = id }
    puppet.send_inventory_now()
    transport.send_reliable_priority({ t = "bp_ok", q = q, i = -1, item = lib.name })
    look_at(c, -1)
    return send_book(q, i, book)
  end
  local main = c.get_main_inventory()
  -- One page into the main inventory: a copy, then the page is cleared. False when the inventory is full.
  local function into_main(src)
    if main.insert(src) ~= 1 then
      puppet.message("Inventory full")
      return false
    end
    src.clear()
    return true
  end
  if how == 1 then
    into_main(page)
  else
    local pages = book.get_inventory(defines.inventory.item_main)
    local item = page.name
    for n = 1, #pages do
      local p = pages[n]
      if p.valid_for_read and p.name == item and not into_main(p) then
        break
      end
    end
  end
  puppet.send_inventory_now()
  send_book(q, i, book)
end

-- {q, i, pt?, n, s}: the stack `s` (a main slot, or -1 the library one) goes into place `n` of the book (the
-- place is `i` and `pt`): swapped with the page there (which comes out into `s`) for a place up to the book's
-- last, or put in as a new page for `n` 0 (the first empty place, or a new one) and one past the last. Refused
-- (with a message, and nothing changes): `s` empty, `s` not a blueprint, planner or book, `s` the book itself,
-- `n` past the last place plus one, or the book refuses it. Answers `bkw` for the book, and with `s` -1 first
-- as look does for -1.
function M.book_put(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local s = math.floor(tonumber(cmd.s) or 0)
  local n = math.floor(tonumber(cmd.n) or -1)
  local book = c and stack_for(c, cmd)
  if not (book and book.is_blueprint_book) then
    if c and s >= 1 then
      inventory.resend_slots(c)
    end
    return book_refused(q, i)
  end
  local src = stack_at(c, s)
  local pages = book.get_inventory(defines.inventory.item_main)
  local why, done = nil, false
  if not src then
    why = "Nothing to put there"
  elseif not (src.is_blueprint or src.is_blueprint_book or planner_kind(src)) then
    why = "Only Blueprints can be inserted here, not " .. src.name
  elseif s == i then
    why = "A book can't go into itself"
  elseif n < 0 or n > #pages + 1 then
    why = "Can't put that in this book"
  elseif n >= 1 and n <= #pages then
    done = pages[n].swap_stack(src)
  elseif n > #pages then
    done = put_at(pages, n, src)
  else
    done = pages.insert(src) == 1
    if done then
      src.clear()
    end
  end
  if not done and not why then
    why = "Can't put that in this book"
  end
  if why then
    puppet.message(why)
  end
  if done then
    puppet.send_inventory_now()
    -- The library stack: empty now, or with the page that came out of the place (then it stays kept, but is no
    -- longer a page to go back to).
    if s == -1 then
      local lib = cursor_stack()
      -- The page is the character's own, also when what went in was a copy of a library record (not kept).
      storage.f3d.lib_keep = lib.valid_for_read and true or nil
      storage.f3d.lib_from = nil
    end
  end
  if s == -1 then
    look_at(c, -1)
  elseif s >= 1 then
    -- The client's hand waits for what the slot holds now, refused or not.
    inventory.resend_slots(c)
  end
  send_book(q, i, book)
end

-- {q, i, to?, name?, text?, ic, snap?, abs?, pos?, re?, rt?, mv?}: the window's save. `re` and `rt` are ranges of
-- entity numbers and tile places taken out; `mv` [dx, dy] moves the kept things by whole tiles. The blueprint is written only when the whole copy is made:
-- with `to` -1 and a slot (the copy button) the copy goes to the library stack and the slot stays as it
-- was; with `i` -1 it goes to the library stack; otherwise the slot is written. Answers `bp_ok`, after the
-- clip when the library stack was written.
function M.save(cmd)
  local c = puppet.get()
  local q = math.floor(tonumber(cmd.q) or 0)
  local i = math.floor(tonumber(cmd.i) or 0)
  local stack = c and stack_for(c, cmd)
  if not (stack and stack.is_blueprint) then
    return save_refused(q, i, "That isn't a blueprint")
  end
  local icons = known_icons(cmd.ic)
  if #icons == 0 then
    return save_refused(q, i, "Blueprint has to have at least one icon")
  end
  local entities = list_of(function() return stack.get_blueprint_entities() end)
  local tiles = list_of(function() return stack.get_blueprint_tiles() end)
  local kept, kept_tiles = {}, {}
  for _, b in ipairs(entities) do
    if not in_ranges(cmd.re, b.entity_number) then
      kept[#kept + 1] = b
    end
  end
  for n, t in ipairs(tiles) do
    if not in_ranges(cmd.rt, n) then
      kept_tiles[#kept_tiles + 1] = t
    end
  end
  if #kept == 0 and #kept_tiles == 0 then
    return save_refused(q, i, "Blueprint is empty")
  end
  local name = type(cmd.name) == "string" and cmd.name or nil
  local text = type(cmd.text) == "string" and cmd.text or ""
  -- `mv` moves what is kept by whole tiles (the grid's position moved the contents' origin).
  local mv = pair_of(cmd.mv)
  local moved = mv and (mv[1] ~= 0 or mv[2] ~= 0)
  local function shifted(list)
    if moved then
      for _, row in ipairs(list) do
        row.position = { x = row.position.x + mv[1], y = row.position.y + mv[2] }
      end
    end
    return list
  end
  local copy = history.scratch()
  local ok, err = pcall(function()
    copy.set_stack(stack)
    if #kept ~= #entities or (moved and #kept > 0) then
      copy.set_blueprint_entities(renumbered(shifted(kept)), false)
    end
    if #kept_tiles ~= #tiles or (moved and #kept_tiles > 0) then
      copy.set_blueprint_tiles(shifted(kept_tiles))
    end
    -- Icons and grid last: setting the entities may reset them.
    copy.label = name or "" -- the game refuses nil here
    copy.blueprint_description = text
    apply_icons(copy, icons)
    apply_grid(copy, pair_of(cmd.snap), math.floor(tonumber(cmd.abs) or 0), pair_of(cmd.pos))
  end)
  if not ok then
    log("[unleashed-bridge] blueprint save: " .. tostring(err))
    copy.clear()
    return save_refused(q, i, "Can't save this blueprint")
  end
  local to_library = tonumber(cmd.to) == -1
  if to_library and i ~= -1 and not put_away(c) then
    copy.clear()
    return save_refused(q, i)
  end
  local target, written = stack, i
  if i == -1 or to_library then
    target, written = cursor_stack(), -1
    if to_library then
      storage.f3d.lib_keep = true
      storage.f3d.lib_from = nil
    end
  end
  -- Writing the active page over moves its book to the next page; the game's own save doesn't.
  local parent = written == i and path_parent(cmd.pt)
  local book = parent and stack_for(c, { i = i, pt = parent })
  local active = book and book.active_index
  target.set_stack(copy)
  if book and book.active_index ~= active then
    book.active_index = active
  end
  copy.clear()
  puppet.send_inventory_now()
  if written == -1 then
    ui_actions.send_clip(cursor_stack(), -1)
  end
  transport.send_reliable_priority({ t = "bp_ok", q = q, i = written, item = "blueprint" })
end

-- ui_actions.copy keeps a blueprint's icons and grid through "Select new contents": read before its
-- contents change (nil when it isn't set up), written after. Each part in its own pcall, so one failing
-- leaves the other.
ui_actions.window_read = function(stack)
  local ok, set_up = pcall(function() return stack.is_blueprint_setup() end)
  if ok and set_up then
    return window_state(stack)
  end
  return nil
end
ui_actions.window_write = function(stack, state)
  local icons = known_icons(state.ic)
  if #icons > 0 then
    pcall(apply_icons, stack, icons)
  end
  if state.snap then
    pcall(apply_grid, stack, state.snap, state.abs, state.pos)
  end
end

-- {i, a}: a book's active page (1-based), as Factorio's book cycling sets it.
function M.page(cmd)
  local c = puppet.get()
  local stack = c and stack_at(c, cmd.i)
  if not (stack and stack.is_blueprint_book) then
    return
  end
  local inventory = stack.get_inventory(defines.inventory.item_main)
  local a = math.floor(tonumber(cmd.a) or 1)
  if inventory and a >= 1 and a <= #inventory and inventory[a].valid_for_read then
    stack.active_index = a
  end
end

-- The blueprint library records the mod can read: the game's ("game blueprints", kept in the
-- save) and, when the bridge plays a save's own player (takeover.lua), that player's library,
-- which a multiplayer save keeps for offline players (checked in 2.1.23: readable and exportable).
local function libraries()
  local out = {}
  local ok, game_records = pcall(function() return game.blueprints end)
  out[#out + 1] = { src = "game", who = "", records = ok and game_records or {} }
  local owner = puppet.owner()
  if owner then
    local ok_p, records = pcall(function() return owner.blueprints end)
    out[#out + 1] = { src = "player", who = owner.name, records = ok_p and records or {} }
  end
  return out
end

local function record_of(src, ix)
  for _, lib in pairs(libraries()) do
    if lib.src == src then
      return lib.records[ix]
    end
  end
  return nil
end

local function icons_of(r)
  local out = {}
  local ok, icons = pcall(function() return r.preview_icons end)
  for _, icon in pairs(ok and icons or {}) do
    local sig = icon.signal or {}
    if sig.name then
      out[#out + 1] = { sig.type or "item", sig.name }
    end
  end
  return out
end

-- {}: lists those libraries: `bpl` {src, who, l: [[index, type, label, icons]]} each.
function M.library(_)
  for _, lib in pairs(libraries()) do
    local l = {}
    for ix, r in pairs(lib.records) do
      local ok, t = pcall(function() return r.type end)
      if ok then
        local ok_l, label = pcall(function() return r.label end)
        l[#l + 1] = { ix, t, ok_l and label or "", icons_of(r) }
      end
    end
    transport.send_reliable({ t = "bpl", src = lib.src, who = lib.who, l = l })
  end
end

-- {q, src, ix, to?}: one of those records as an exchange string (`bp` with src and ix); with
-- to = -1 it also goes straight into the library stack in the cursor, without the round trip.
function M.record(cmd)
  local c = puppet.get()
  local r = record_of(tostring(cmd.src or ""), math.floor(tonumber(cmd.ix) or 0))
  local q = math.floor(tonumber(cmd.q) or 0)
  local ok, data = false, nil
  if r then
    ok, data = pcall(function() return r.export_record() end)
  end
  if not ok or type(data) ~= "string" then
    return send_string(q, "", "", 0, { err = "That record can't be read" })
  end
  if c and tonumber(cmd.to) == -1 then
    local slot = import_into(c, -1, data)
    if slot then
      local stack = cursor_stack()
      transport.send_reliable_priority({ t = "bp_ok", q = q, i = -1, item = stack.valid_for_read and stack.name or "" })
    end
    return
  end
  send_string(q, data, "", 0, { src = cmd.src, ix = cmd.ix })
end

-- The qualities in Factorio's order and whether the force has them (cycling the held item's
-- quality), at the handshake and after research: `quals` {l: [[name, level, unlocked, colour "rrggbb"]]}.
function M.send_initial()
  local c = puppet.get()
  local force = c and c.force or game.forces.player
  local list = {}
  for name, q in pairs(prototypes.quality) do
    if name ~= "quality-unknown" and not q.hidden then
      local ok, unlocked = pcall(function() return force.is_quality_unlocked(name) end)
      local okc, col = pcall(function() return q.color end)
      local function hex(v)
        v = v or 1
        return string.format("%02x", math.floor((v > 1 and v / 255 or v) * 255 + 0.5))
      end
      col = okc and col or {}
      list[#list + 1] = { name, q.level, (ok and unlocked) and 1 or 0, hex(col.r) .. hex(col.g) .. hex(col.b) }
    end
  end
  table.sort(list, function(a, b) return a[2] < b[2] end)
  transport.send_reliable({ t = "quals", l = list })
end


return M
