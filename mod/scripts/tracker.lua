-- Turns game events into add / remove / update deltas for chunks the client is watching.

local registry = require("scripts.registry")
local transport = require("scripts.transport")
local world = require("scripts.world")
local rate = require("scripts.rate")
local alt_mode = require("scripts.alt_mode")
local belt_switch = require("scripts.belt_switch")
local perf = require("scripts.perf")
local budget = require("scripts.budget")
local profile = require("scripts.profile")
local corpses = require("scripts.corpses")

local M = {}

local WIRE_INTERVAL = 30

-- Belt shapes depend on their neighbours, so a change to one belt can bend the ones next to it.
local BELT_TYPES = registry.BELT_SET

local function watched(entity)
  return entity and entity.valid and registry.is_static(entity.type) and world.is_subscribed(entity.surface, entity.position)
end

-- The wires the client was just sent with an entity's record, as the wire look's last look
-- (s.wire_sigs): without it the strips' first look at a new pole (up to 4 s later) was taken as the
-- start, so a wire a script, a blueprint or another player's hand changed in between was never sent
-- (live_check's two poles, disconnected and wired again by script, passed only when their strip came
-- round in time). Wired types from the prototypes alone (registry), the same on every peer.
local wired_set
local function note_wires(entity)
  local s = storage.f3d
  local unit = entity.unit_number
  if not (s.wire_sigs and unit) then
    return
  end
  if not wired_set then
    wired_set = {}
    for _, t in pairs(registry.wired_types()) do
      wired_set[t] = true
    end
  end
  if wired_set[entity.type] then
    s.wire_sigs[unit] = world.wire_signature(entity)
  end
end

local function send_entity(t, e)
  local p = e.position
  transport.send_reliable_priority({ t = t, e = world.record(e) }, math.floor(p.x / 32), math.floor(p.y / 32))
end

local function refresh_neighbour_belts(entity)
  local p = entity.position
  local belts = entity.surface.find_entities_filtered({
    area = { { p.x - 1.5, p.y - 1.5 }, { p.x + 1.5, p.y + 1.5 } },
    type = "transport-belt",
  })
  for _, belt in pairs(belts) do
    if belt ~= entity and watched(belt) then
      send_entity("upd", belt)
    end
  end
end

-- The type whose joined sides an entity has: its ghost's type for a ghost, its own otherwise.
local function joined_type_of(entity)
  if entity.type == "entity-ghost" then
    return entity.ghost_type
  end
  return entity.type
end

-- The joined types that are walls and gates (`wall`), or the others.
local function joined_of(wall)
  local out = {}
  for _, t in ipairs(registry.joined_types()) do
    if registry.is_wall(t) == wall then
      out[#out + 1] = t
    end
  end
  return out
end

-- Joined entities next to an entity whose sides changed (pipes that connect to it, the fluid entities beside it, its
-- fk / fo, heat pipes beside a reactor, the walls and gates beside a wall) have their records changed: they are sent
-- again. `wall` says what changed is a wall or gate, so only walls and gates are sent again, as a wall beside a pipe
-- doesn't change the pipe. Ghosts of the same types are sent too, as a ghost connects as a real entity does. Removals
-- are looked at next tick, once the entity is gone. `except` (the entity that changed, while it still exists) is left
-- out: its own record is sent by the caller, as refresh_neighbour_belts does. `sent` (by unit number) keeps one pass
-- from sending an entity twice: the tick's pass over several changes sends each neighbour once.
local function refresh_joined_near(surface, box, except, wall, sent)
  -- An entry saved before `wall` existed has none: it is a fluid type's.
  wall = wall == true
  local types = joined_of(wall)
  if #types == 0 then
    return
  end
  sent = sent or {}
  local wanted = {}
  for _, t in ipairs(types) do
    wanted[t] = true
  end
  local area = { { box.left_top.x - 1, box.left_top.y - 1 }, { box.right_bottom.x + 1, box.right_bottom.y + 1 } }
  -- A wall's or gate's neighbours are the ones sharing an edge with its tile: the diagonal ones don't join it.
  local cx, cy = (box.left_top.x + box.right_bottom.x) / 2, (box.left_top.y + box.right_bottom.y) / 2
  local function send_once(e)
    local key = e.unit_number or e
    if wall and math.abs(e.position.x - cx) + math.abs(e.position.y - cy) > 1.5 then
      return
    end
    if e ~= except and not sent[key] and watched(e) then
      sent[key] = true
      send_entity("upd", e)
    end
  end
  for _, e in pairs(surface.find_entities_filtered({ area = area, type = types })) do
    send_once(e)
  end
  for _, ghost in pairs(surface.find_entities_filtered({ area = area, type = "entity-ghost" })) do
    if wanted[ghost.ghost_type] then
      send_once(ghost)
    end
  end
end

-- What a joined entity's neighbours are looked at with, next tick (`pipe_refresh`): its surface, box and whether it
-- is a wall or gate. Nil when nothing is to be looked at. Only with a client: tick() empties `pipe_refresh` only then,
-- and the list is saved with the game (on a server nobody plays through, it grew with every pipe removed). Only
-- entities the client watches are sent (watched: a client, its surface), so an entity elsewhere is left out too:
-- without this, every fluid entity removed on a server with no client connected was queued until the next handshake.
local function refresh_entry(entity)
  local s = storage.f3d
  if not (s.client and entity and entity.valid and registry.is_joined(joined_type_of(entity))
      and entity.surface.index == s.surface_index) then
    return nil
  end
  local b = entity.bounding_box
  return {
    surface = entity.surface.index,
    box = { left_top = { x = b.left_top.x, y = b.left_top.y }, right_bottom = { x = b.right_bottom.x, y = b.right_bottom.y } },
    wall = registry.is_wall(joined_type_of(entity)),
  }
end

local function queue_refresh(entry)
  local s = storage.f3d
  s.pipe_refresh[#s.pipe_refresh + 1] = entry
end

-- Whether an entity's neighbours are looked at next tick rather than at once: a ghost's, and a wall's or gate's (their
-- looks come in one pass, where the sent set sends each neighbour once for a row of them built in one tick).
local function looked_later(entity)
  return entity.type == "entity-ghost" or registry.is_wall(entity.type)
end

local function joined_neighbours_changed(entity, later)
  if later then
    local entry = refresh_entry(entity)
    if entry then
      queue_refresh(entry)
    end
  elseif refresh_entry(entity) then
    refresh_joined_near(entity.surface, entity.bounding_box, entity, registry.is_wall(joined_type_of(entity)))
  end
end

-- Functions called with each entity built, changed or removed (map.lua forgets its charts there).
M.listeners = {}
-- Functions called with an entity whose settings were set again (pasted, its window closed, Zenith's own screen):
-- belt_sim.lua wakes the belts after a splitter (quiet_pc).
M.configure_listeners = {}

function M.configured(entity)
  if entity and entity.valid then
    for _, f in ipairs(M.configure_listeners) do
      f(entity)
    end
  end
end

local function tell(entity)
  world.touched(entity)
  for _, f in ipairs(M.listeners) do
    f(entity)
  end
end

-- events_enqueue (perf.lua, the bridge UPS plan's step 5): a game event about an entity the client watches
-- (built, marked, cancelled, flipped, rotated, recoloured) only tells the listeners and queues the entity;
-- its record (`add` / `upd`), its wires, the belts and pipes beside it and the decoratives under it are read
-- from on_tick (M.tick), nearest the focus first, EVENT_PRICE units each from the work budget (at least
-- EVENT_LEAST a tick). A thousand deconstruction marks in one tick made a 132 ms tick on the megabase.
-- The queue lives in storage.f3d.evq {pend = {key -> item}, list = {item...}, seq, sorted}: one item an
-- entity (key: unit number, or surface:name:x,y for those without one), its kind "add" or "upd" ("add" wins).
-- Order per entity is kept: an entity removed while queued has its record sent first (M.removed, still
-- valid), then its `del`, and nothing of it stays queued; one gone without M.removed (died, revived ghost)
-- is invalid by the drain and skipped. A direct call (the client's own actions) sends at once and takes
-- the entity off the queue (an `add` still queued goes out as `add`). Written only from events and
-- on_tick; the order from the focus in storage and a sequence number, so the same on every peer.
-- Off: each event does all of it at once, as before.
local EVENT_PRICE = 2
local EVENT_SHARE = 0.5
local EVENT_LEAST = 8
local EVENT_SORT_MIN = 32  -- shorter queues go oldest first, unsorted

local function event_key(entity)
  local u = entity.unit_number
  if u then
    return u
  end
  local p = entity.position
  return entity.surface.index .. ":" .. entity.name .. ":" .. p.x .. "," .. p.y
end

local function event_queue()
  local s = storage.f3d
  local q = s.evq
  if not q then
    q = { pend = {}, list = {}, seq = 0, sorted = true }
    s.evq = q
  end
  return q
end

-- Takes an entity off the queue: its kind ("add" or "upd"), or nil when it wasn't queued; and whether its neighbours
-- must still be looked at (false only for queued marks).
local function take_pending(entity)
  local q = storage.f3d and storage.f3d.evq
  if not (q and entity and entity.valid) then
    return nil
  end
  local key = event_key(entity)
  local item = q.pend[key]
  if not item then
    return nil
  end
  q.pend[key] = nil
  item.done = true  -- left in the list, dropped when the drain reaches it
  return item.k, not item.nl
end

-- `look` false: the event changes nothing about the sides (a mark), so the entity's own record goes out and its
-- neighbours aren't looked at (`nl`, kept only while every event queued for it is such).
local function enqueue(entity, kind, look)
  local q = event_queue()
  local key = event_key(entity)
  local item = q.pend[key]
  if item then
    if kind == "add" then
      item.k = "add"
      item.e = entity
      item.nl = false
    end
    if look ~= false then
      item.nl = false
    end
    return
  end
  q.seq = q.seq + 1
  local p = entity.position
  item = { e = entity, k = kind, key = key, x = p.x, y = p.y, n = q.seq, nl = look == false }
  q.pend[key] = item
  q.list[#q.list + 1] = item
  q.sorted = false
end

-- Entities queued (/f3d-status, the budget's `wb`, tests).
function M.event_queue_length()
  local q = storage.f3d and storage.f3d.evq
  if not q then
    return 0
  end
  local n = 0
  for _ in pairs(q.pend) do
    n = n + 1
  end
  return n
end
budget.register_queue("events", M.event_queue_length)

local added_work, changed_work

function M.added(entity)
  tell(entity)
  added_work(entity, take_pending(entity))
end

added_work = function(entity)
  joined_neighbours_changed(entity, looked_later(entity))
  -- Building removes the decoratives under the entity: in every chunk its box reaches (a rocket
  -- silo by a chunk's edge cleared its neighbour's too, which wasn't sent again).
  if entity and entity.valid then
    world.decoratives_changed_in(entity.surface, entity.bounding_box)
  end
  if watched(entity) then
    send_entity("add", entity)
    note_wires(entity)
    if BELT_TYPES[entity.type] then
      refresh_neighbour_belts(entity)
    end
  end
end

local RECOLOURED = { locomotive = true, ["cargo-wagon"] = true, ["fluid-wagon"] = true, ["artillery-wagon"] = true,
  ["train-stop"] = true }

-- `look` false: nothing about the sides changed (a mark), so only the entity's own record goes out. Queued marks
-- for it count too.
function M.changed(entity, look)
  tell(entity)
  local pending, need = take_pending(entity)
  changed_work(entity, pending, look ~= false or need == true)
end

-- `pending`: what was still queued for it ("add": the client hasn't had it yet). `look` false: its neighbours are not
-- looked at (nor the belts beside it: a mark changes no belt's shape).
changed_work = function(entity, pending, look)
  if look ~= false then
    joined_neighbours_changed(entity, looked_later(entity))
  end
  if watched(entity) then
    send_entity(pending == "add" and "add" or "upd", entity)
    note_wires(entity)
    if look ~= false and BELT_TYPES[entity.type] then
      refresh_neighbour_belts(entity)
    end
  end
end

-- An entity turned (the client's R, a player's in the game, undo): its record, and an underground
-- belt's other end's too. LuaEntity.rotate and flip turn a connected pair together, both swapping
-- entrance and exit (measured in 2.1.24), and nothing tells of the other end (J23: the client drew
-- only the one turned). A ghost underground pair does the same, and so does a ghost joined to a
-- real one (measured), so the other end is sent for ghosts too.
local function rotated(entity, changed)
  changed(entity)
  if not (entity and entity.valid) then
    return
  end
  local underground = entity.type == "underground-belt"
    or (entity.type == "entity-ghost" and entity.ghost_type == "underground-belt")
  if not underground then
    return
  end
  local ok, other = pcall(function() return entity.underground_belt_neighbour end)
  if not ok then
    ok, other = pcall(function() return entity.neighbours end) -- 2.0's name for it
  end
  if ok and other and other.valid then
    changed(other)
  end
end

function M.rotated(entity)
  rotated(entity, M.changed)
end

-- The events' side (events_enqueue): the listeners told now, the rest queued for M.tick. An entity the client
-- doesn't watch has nothing to queue (no record goes): the old path, which reads nothing more for it.
local function event_with(entity, kind, look)
  if not (perf.on("events_enqueue") and watched(entity)) then
    if kind == "add" then
      M.added(entity)
    else
      M.changed(entity, look)
    end
    return
  end
  tell(entity)
  enqueue(entity, kind, look)
end

function M.event_added(entity)
  event_with(entity, "add")
end

function M.event_changed(entity)
  event_with(entity, "upd")
end

-- A mark or cancelled mark (deconstruction, upgrade): the entity's record only, its neighbours aren't looked at.
function M.event_marked(entity)
  event_with(entity, "upd", false)
end

function M.event_rotated(entity)
  rotated(entity, M.event_changed)
end

-- Queued entities' work, nearest the focus first, under the budget (from on_tick, before anything else
-- reads the deltas' order: tracker is the second step).
local function drain_events(s)
  local q = s.evq
  if not q or #q.list == 0 then
    return
  end
  local list = q.list
  local n = #list
  if not q.sorted and n > EVENT_SORT_MIN then
    -- Farthest first, so the nearest is taken off the end; ties by queue order (the oldest last, taken first).
    local f = s.focus
    local fx, fy = f.x, f.y
    for i = 1, n do
      local it = list[i]
      local dx, dy = it.x - fx, it.y - fy
      it.d = dx * dx + dy * dy
    end
    table.sort(list, function(a, b)
      if a.d ~= b.d then
        return a.d > b.d
      end
      return a.n > b.n
    end)
    q.sorted = true
  end
  local tp = profile.start()
  local done = 0
  local sorted = q.sorted
  -- (A sorted queue stays nearest first, taken from the end, however short it gets; an unsorted, short
  -- queue goes oldest first.)
  local i, last = sorted and n or 1, n
  while (sorted and i >= 1) or (not sorted and i <= last) do
    local it = list[i]
    if not it.done then
      if done >= EVENT_LEAST and not budget.can(EVENT_PRICE, "events", EVENT_SHARE) then
        break
      end
      it.done = true
      q.pend[it.key] = nil
      local e = it.e
      if e and e.valid then
        if it.k == "add" then
          added_work(e)
        else
          changed_work(e, nil, not it.nl)
        end
      end
      budget.spend(EVENT_PRICE, "events")
      done = done + 1
    end
    if sorted then
      list[i] = nil
    end
    i = sorted and i - 1 or i + 1
  end
  if sorted then
    -- Taken off the end: what is left is list[1..i].
    if next(q.pend) == nil then
      q.list, q.sorted = {}, true
    end
  else
    -- Taken from the front: keep list[i..last].
    local rest = {}
    for j = i, last do
      if not list[j].done then
        rest[#rest + 1] = list[j]
      end
    end
    q.list = rest
    if #rest == 0 then
      q.sorted = true
    end
  end
  profile.stop("tracker.events", tp)
end

-- The "del" message for an entity, built while it is still valid. Nil if the client can't see it.
function M.removal_message(entity)
  if not watched(entity) then
    return nil
  end
  local p = entity.position
  return {
    t = "del",
    u = entity.unit_number or 0,
    p = registry.entity_id(entity.name),
    x = world.fixed(p.x),
    y = world.fixed(p.y),
  }
end

-- (K22, /f3d-perf mined_tell) An entity the bridge itself is about to remove where Factorio raises nothing (a
-- player-less character's mining): what listens hears of it now, as M.removed's listeners do (the belt simulation
-- drops its lanes next tick). The removal message is the caller's, once it happened: should the mining fail, what
-- listened only works the place out again.
function M.removing(entity)
  if entity and entity.valid then
    tell(entity)
  end
end

-- (/f3d-perf mined_neighbours) An entity the bridge itself is about to remove where Factorio raises nothing (a
-- player-less character's mining): the pipes and belts beside it change shape once it is gone, so they are looked
-- at next tick, as M.removed has them. Should the mining fail, they are only sent again as they are.
function M.neighbours_change(entity)
  if not (entity and entity.valid) then
    return
  end
  joined_neighbours_changed(entity, true)
  if BELT_TYPES[entity.type] and watched(entity) then
    local s = storage.f3d
    local p = entity.position
    s.belt_refresh[#s.belt_refresh + 1] = { surface = entity.surface.index, x = p.x, y = p.y }
  end
end

-- Called while the entity is still valid (before it is removed).
function M.removed(entity)
  -- (events_enqueue) Still queued: its record first, while it is valid, so its `del` comes after it.
  local pending = take_pending(entity)
  if pending == "add" then
    added_work(entity)
  elseif pending then
    changed_work(entity, nil)
  end
  tell(entity)
  local s = storage.f3d
  if s.wire_sigs and entity.valid and entity.unit_number then
    s.wire_sigs[entity.unit_number] = nil
    if s.wire_at then
      s.wire_at[entity.unit_number] = nil
    end
  end
  joined_neighbours_changed(entity, true)
  local pos = entity.valid and entity.position or nil
  local msg = M.removal_message(entity)
  if msg then
    local cx = pos and math.floor(pos.x / 32) or math.floor(msg.x / 8192)
    local cy = pos and math.floor(pos.y / 32) or math.floor(msg.y / 8192)
    transport.send_reliable_priority(msg, cx, cy)
    -- Neighbouring belts only change shape once this one is gone, so look at them next tick.
    if BELT_TYPES[entity.type] then
      local s = storage.f3d
      local p = entity.position
      s.belt_refresh[#s.belt_refresh + 1] = { surface = entity.surface.index, x = p.x, y = p.y }
    end
  end
end

-- A cliff the client was sent is gone (world_chunk.lua, cliff_seen): blown up, mined or levelled. The
-- cliffs beside it may have changed piece (`co`: an end of a line now), so they are sent again.
local function cliff_gone(c)
  local surface = game.get_surface(c.s)
  if not surface then
    return
  end
  local spot = { x = c.x / 256, y = c.y / 256 }
  world.bump(surface.index, spot)
  -- A chunk being read may have had this cliff in a strip already: it is read again, so the client doesn't keep it.
  world.touched_at(surface.index, spot)
  if world.is_subscribed(surface, spot) then
    transport.send_reliable_priority({ t = "del", u = c.u, p = c.p, x = c.x, y = c.y },
      math.floor(c.x / 8192), math.floor(c.y / 8192))
  end
  for _, e in pairs(surface.find_entities_filtered({ position = spot, radius = 6, type = "cliff" })) do
    world.touched(e)
    if watched(e) then
      send_entity("upd", e)
    end
  end
end

-- A rolling stock ghost the client was sent is gone (world.lua, stock_ghost): built by robots,
-- mined or cancelled, none of which the client otherwise hears of for a ghost of a mover.
function M.on_object_destroyed(event)
  local s = storage.f3d
  local g = s and s.stock_ghosts and s.stock_ghosts[event.registration_number]
  if g then
    s.stock_ghosts[event.registration_number] = nil
    local surface = game.get_surface(g.s)
    if surface and world.is_subscribed(surface, { x = g.x / 256, y = g.y / 256 }) then
      transport.send_reliable_priority({ t = "del", u = g.u, p = g.p, x = g.x, y = g.y },
        math.floor(g.x / 8192), math.floor(g.y / 8192))
    end
  end
  local c = s and s.cliffs and s.cliffs[event.registration_number]
  if c then
    s.cliffs[event.registration_number] = nil
    cliff_gone(c)
  end
end

-- Deconstructing an area (planner, shortcut, cut) deletes the ghosts in it at once and raises no
-- event for them, so `act` runs between a look at the ghosts before and after: those gone get `del`.
function M.deconstructing(surface, area, force, act)
  local before, fluid = {}, {}
  for _, g in pairs(surface.find_entities_filtered({ area = area, type = { "entity-ghost", "tile-ghost" }, force = force })) do
    -- A fluid ghost's neighbours are looked at next tick, if act removes it: its box is kept now, while it is valid.
    local entry = refresh_entry(g)
    if entry then
      fluid[#fluid + 1] = { g, entry }
    end
    local msg = M.removal_message(g)
    if msg then
      local p = g.position
      before[#before + 1] = { g, msg, math.floor(p.x / 32), math.floor(p.y / 32) }
    end
  end
  act()
  for _, b in ipairs(before) do
    if not b[1].valid then
      transport.send_reliable_priority(b[2], b[3], b[4])
    end
  end
  for _, f in ipairs(fluid) do
    if not f[1].valid then
      queue_refresh(f[2])
    end
  end
end

-- Wires added or removed between existing poles and combinators near the focus raise no event in
-- 2.x, so their wires are compared with the last look every half second; a change sends `upd`.
-- The last look is kept in storage (it decides what goes into the reliable stream).
local function watch_wires(s)
  local types = registry.wired_types()
  if #types == 0 then
    return
  end
  local f = s.focus
  local seen = {}
  local found = world.surface().find_entities_filtered({
    area = { { f.x - f.r, f.y - f.r }, { f.x + f.r, f.y + f.r } },
    type = types,
  })
  rate.read("wires", #found)
  for _, e in pairs(found) do
    local unit = e.unit_number
    if unit then
      local sig = world.wire_signature(e)
      local before = s.wire_sigs[unit]
      seen[unit] = sig
      if before and before ~= sig and watched(e) then
        send_entity("upd", e)
        pcall(belt_switch.rewired, e)
      end
    end
  end
  s.wire_sigs = seen
  s.wire_at, s.wire_in = nil, nil
end

-- wire_strips (perf.lua): the focus square in WIRE_STRIPS strips of rows, one each run, so each wire is
-- looked at every 4 s (8 x 30 ticks) instead of every half second; the whole square cost 13.5 ms (up to
-- 49) on one tick twice a second on the owner's base. The client's own wire tools send their change at
-- once (wiring.lua) and built or mined entities carry their wires in their records: what is left for
-- this look is another player's hand, a blueprint pasted over poles and scripts, now up to 4 s late.
-- An entity belongs to the strip its centre is in. Each strip's signatures are merged into
-- s.wire_sigs (unit -> signature); s.wire_at (unit -> strip) and s.wire_in (strip -> {unit = true})
-- forget the ones a strip no longer finds. All in storage, from on_tick.
local WIRE_STRIPS = 8

local function watch_wire_strip(s)
  local types = registry.wired_types()
  if #types == 0 then
    return
  end
  local strip = (s.wire_strip or 0) % WIRE_STRIPS + 1
  s.wire_strip = strip
  s.wire_at = s.wire_at or {}
  s.wire_in = s.wire_in or {}
  local f = s.focus
  local h = 2 * f.r / WIRE_STRIPS
  local ya = f.y - f.r + (strip - 1) * h
  local yb = strip == WIRE_STRIPS and f.y + f.r or ya + h
  local found = world.surface().find_entities_filtered({
    area = { { f.x - f.r, ya }, { f.x + f.r, yb } },
    type = types,
  })
  rate.read("wires", #found)
  local sigs, at = s.wire_sigs, s.wire_at
  local mine = {}
  for _, e in pairs(found) do
    local unit = e.unit_number
    local y = unit and e.position.y
    if unit and y >= ya and (y < yb or strip == WIRE_STRIPS) then
      local sig = world.wire_signature(e)
      local before = sigs[unit]
      sigs[unit], at[unit], mine[unit] = sig, strip, true
      if before and before ~= sig and watched(e) then
        send_entity("upd", e)
        pcall(belt_switch.rewired, e)
      end
    end
  end
  -- Gone from this strip, and not found in another since: forgotten (as the whole look's replace did).
  for unit in pairs(s.wire_in[strip] or {}) do
    if not mine[unit] and at[unit] == strip then
      sigs[unit], at[unit] = nil, nil
    end
  end
  s.wire_in[strip] = mine
end

function M.tick()
  local s = storage.f3d
  drain_events(s)
  if rate.due("wires", WIRE_INTERVAL) then
    if perf.on("wire_strips") then
      watch_wire_strip(s)
    else
      watch_wires(s)
    end
  end
  if #s.pipe_refresh > 0 then
    local pending = s.pipe_refresh
    s.pipe_refresh = {}
    -- One set for the whole pass: each entity or ghost is sent at most once, however many neighbours changed.
    local sent = {}
    for _, at in pairs(pending) do
      local surface = game.get_surface(at.surface)
      if surface then
        refresh_joined_near(surface, at.box, nil, at.wall, sent)
      end
    end
  end
  if #s.belt_refresh == 0 then
    return
  end
  local pending = s.belt_refresh
  s.belt_refresh = {}
  for _, at in pairs(pending) do
    local surface = game.get_surface(at.surface)
    if surface then
      local belts = surface.find_entities_filtered({
        area = { { at.x - 1.5, at.y - 1.5 }, { at.x + 1.5, at.y + 1.5 } },
        type = "transport-belt",
      })
      for _, belt in pairs(belts) do
        if watched(belt) then
          send_entity("upd", belt)
        end
      end
    end
  end
end

-- puppet.lua hands over the owner of a dead spectator's corpse (puppet.lua loads after this module,
-- and requires it, so it can't be required back). Called first in the post-death handler.
local corpse_owner
function M.bind_corpse_owner(fn)
  corpse_owner = fn
end

function M.register()
  local function on_added(event)
    M.event_added(event.entity or event.destination)
  end
  script.on_event({
    defines.events.on_built_entity,
    defines.events.on_robot_built_entity,
    defines.events.on_space_platform_built_entity,
    defines.events.script_raised_built,
    defines.events.script_raised_revive,
    defines.events.on_entity_cloned,
  }, on_added)

  script.on_event({
    defines.events.on_player_mined_entity,
    defines.events.on_robot_mined_entity,
    defines.events.on_space_platform_mined_entity,
    defines.events.script_raised_destroy,
    defines.events.on_resource_depleted,
  }, function(event)
    M.removed(event.entity)
  end)
  -- A player's planner removes a ghost (before it is gone): the pipes beside it are looked at next tick. Item
  -- request proxies come here too; neighbours_change does nothing for them.
  script.on_event(defines.events.on_pre_ghost_deconstructed, function(event)
    M.neighbours_change(event.ghost)
  end)
  -- on_entity_died is registered by combat.lua, which also tells the client about the death.
  -- What a building leaves when destroyed: its remnants, sent like a new entity.
  -- A character's corpse too (corpses.lua).
  script.on_event(defines.events.on_post_entity_died, function(event)
    if corpse_owner then
      local ok_owner, err_owner = pcall(corpse_owner, event)
      if not ok_owner then
        log("[unleashed-bridge] corpse owner: " .. tostring(err_owner))
      end
    end
    local ok, err = pcall(corpses.on_post_entity_died, event)
    if not ok then
      log("[unleashed-bridge] corpses: " .. tostring(err))
    end
    for _, corpse in pairs(event.corpses or {}) do
      if corpse.valid and registry.remnant_of(corpse.name) then
        world.bump(corpse.surface.index, corpse.position)
      end
      if corpse.valid and registry.remnant_of(corpse.name)
          and world.is_subscribed(corpse.surface, corpse.position) then
        send_entity("add", corpse)
      end
    end
  end)

  -- Alt-mode's icon (issue #9) after settings pasted in the real game or a player there closing the
  -- machine's window (where its recipe or filters are set). The bridge's own paste sends `upd`.
  script.on_event(defines.events.on_entity_settings_pasted, function(event)
    alt_mode.check(event.destination)
    if event.destination then
      belt_switch.configured(event.destination)
      M.configured(event.destination)
    end
    if event.destination and event.destination.valid then
      world.bump(event.destination.surface.index, event.destination.position)
    end
  end)
  -- A train or stop repainted, from Zenith's screen or in the real game (H21).
  script.on_event(defines.events.on_entity_color_changed, function(event)
    if event.entity and event.entity.valid and RECOLOURED[event.entity.type] then
      M.event_changed(event.entity)
    end
  end)
  script.on_event(defines.events.on_gui_closed, function(event)
    if event.entity then
      alt_mode.check(event.entity)
      belt_switch.configured(event.entity)
      M.configured(event.entity)
      if event.entity.valid then
        world.bump(event.entity.surface.index, event.entity.position)
      end
    end
  end)

  -- A player's R in the game: an underground pair turns together (M.rotated).
  script.on_event(defines.events.on_player_rotated_entity, function(event)
    M.event_rotated(event.entity)
  end)
  -- A flip in the game's window (as rotating is): an underground's other end turns with it, so it is sent too.
  script.on_event({ defines.events.on_player_flipped_entity }, function(event)
    M.event_rotated(event.entity)
  end)
  -- Marks for deconstruction and upgrade show in the record (extra.d, extra.up).
  script.on_event({
    defines.events.on_marked_for_deconstruction,
    defines.events.on_cancelled_deconstruction,
    defines.events.on_marked_for_upgrade,
    defines.events.on_cancelled_upgrade,
  }, function(event)
    M.event_marked(event.entity)
  end)

  local function on_tiles(event)
    local surface = game.get_surface(event.surface_index)
    if not surface then
      return
    end
    local positions = {}
    for _, t in pairs(event.tiles) do
      positions[#positions + 1] = t.position
    end
    world.tiles_changed(surface, positions)
  end
  script.on_event({
    defines.events.on_player_built_tile,
    defines.events.on_robot_built_tile,
    defines.events.on_space_platform_built_tile,
    defines.events.on_player_mined_tile,
    defines.events.on_robot_mined_tile,
    defines.events.on_space_platform_mined_tile,
    defines.events.script_raised_set_tiles,
  }, on_tiles)

  script.on_event(defines.events.on_chunk_generated, function(event)
    world.on_chunk_generated(event.surface, event.position)
  end)
end

return M
