-- The character's gear: its armour's equipment grid (and the grid of the vehicle it sits in or has
-- open), putting, taking and moving equipment, Factorio's personal roboport (Alt+F) and
-- exoskeleton (Alt+E) toggles, and the character screen's info tab (bonuses and distances).
--
-- Commands change the game only from on_udp_packet_received, and what is sent depends only on the
-- game, so this stays deterministic in multiplayer.

local transport = require("scripts.transport")
local puppet = require("scripts.puppet")
local inventory = require("scripts.inventory")

local M = {}

local GRID_INTERVAL = 30   -- grids twice a second (energy and shields change all the time)
local INFO_INTERVAL = 60
local RESEND_TICKS = 300   -- unchanged data again every 5 s, as these are sent unreliably

local function get(obj, key)
  local ok, v = pcall(function() return obj[key] end)
  if ok then
    return v
  end
  return nil
end

-- An entity's equipment grid (a character's is its armour's), or nil.
function M.grid_of(e)
  if not (e and e.valid) then
    return nil
  end
  local g = get(e, "grid")
  return (g and g.valid) and g or nil
end

-- The vehicle whose grid the client sees: the open screen's, else the one the character sits in.
local function vehicle_of(c)
  local sc = storage.f3d.screen
  if sc and sc.entity and sc.entity.valid and M.grid_of(sc.entity) and sc.entity.type ~= "character" then
    return sc.entity
  end
  local v = puppet.vehicle(c)
  if v and M.grid_of(v) then
    return v
  end
  return nil
end

local function round(v)
  return math.floor((tonumber(v) or 0) + 0.5)
end

-- The roboports the grid holds, for the owner's logistic cell: {out, limit, spots, side}, or nil when
-- there is no cell or no roboport. Robots out and the limit come from the cell's network (0 without one).
local function roboport_info(owner, g)
  local cell = get(owner, "logistic_cell")
  if not cell then
    return nil
  end
  local found, spots = false, 0
  for _, eq in pairs(g.equipment) do
    if eq.type == "roboport-equipment" then
      found = true
      local proto = get(eq, "prototype")
      local lp = proto and get(proto, "logistic_parameters")
      spots = spots + (tonumber(lp and get(lp, "charging_station_count")) or 0)
    end
  end
  if not found then
    return nil
  end
  local out, limit = 0, 0
  local net = get(cell, "logistic_network")
  if net then
    limit = round(get(net, "robot_limit"))
    out = math.max(0, round(get(net, "all_construction_robots")) - round(get(cell, "stationed_construction_robot_count")))
  end
  return { out = out, limit = limit, spots = spots, side = round(2 * (tonumber(get(cell, "construction_radius")) or 0)) }
end

-- {t = "eq", ...}: the grid's size and every piece of equipment with its energy and shield, and
-- the grid's totals. A missing grid is w = h = 0. With a grid: the solar output (sol, W), the owner's
-- logistics-while-moving switch (lm, when it has one) and the roboports (rp, see roboport_info).
local function grid_message(kind, owner, g)
  local msg = { t = "eq", kind = kind, u = owner and owner.unit_number or 0, w = 0, h = 0, l = {} }
  if not g then
    return msg
  end
  msg.w, msg.h = g.width, g.height
  msg.sol = round((tonumber(get(g, "max_solar_energy")) or 0) * 60)
  local lm = get(owner, "enable_logistics_while_moving")
  if type(lm) == "boolean" then
    msg.lm = lm and 1 or 0
  end
  msg.rp = roboport_info(owner, g)
  local night = 0
  for _, eq in pairs(g.equipment) do
    local name = eq.name
    local ghost = 0
    if eq.type == "equipment-ghost" then
      name = get(eq, "ghost_name") or name
      ghost = 1
    end
    local shape = eq.shape or {}
    local q = get(eq, "quality")
    local rec = {
      name, eq.position.x, eq.position.y, shape.width or 1, shape.height or 1,
      q and q.name or "normal",
      round(get(eq, "energy")), round(get(eq, "max_energy")),
      round(get(eq, "shield")), round(get(eq, "max_shield")), ghost,
    }
    msg.l[#msg.l + 1] = rec
    if eq.type == "night-vision-equipment" and ghost == 0 and (get(eq, "energy") or 0) > 0 then
      night = 1
    end
  end
  msg.sh, msg.msh = round(g.shield), round(g.max_shield)
  msg.bat, msg.mbat = round(g.available_in_batteries), round(g.battery_capacity)
  local ok, gen = pcall(g.get_generator_energy)
  msg.gen = ok and round((gen or 0) * 60) or 0 -- watts
  msg.mv = round((get(g, "movement_bonus") or 0) * 1000)
  msg.inv = round(get(g, "inventory_bonus") or 0)
  msg.mvon = get(g, "inhibit_movement_bonus") and 0 or 1
  msg.nv = night
  if owner then
    local rb = get(owner, "allow_dispatching_robots")
    if rb ~= nil then
      msg.rb = rb and 1 or 0
    end
  end
  return msg
end

-- What changes the picture: energy and shields in hundredths of their maximum.
local function signature(msg)
  local rp = msg.rp
  local rps = rp and table.concat({ rp.out, rp.limit, rp.spots, rp.side }, "/") or ""
  local parts = { msg.kind, msg.u, msg.w, msg.h, msg.sh or "", msg.msh or "", msg.mvon or "", msg.rb or "", msg.nv or "",
    msg.mv or "", msg.mbat or "", msg.sol or "", msg.lm or "", rps,
    math.floor((msg.bat or 0) * 100 / math.max(1, msg.mbat or 1)) }
  for _, r in ipairs(msg.l) do
    parts[#parts + 1] = table.concat({ r[1], r[2], r[3], r[6], r[11],
      math.floor(r[7] * 100 / math.max(1, r[8])), r[9] }, "/")
  end
  return table.concat(parts, ",")
end

local function send_if_changed(s, key, msg, sig)
  s.eq_sent = s.eq_sent or {}
  local last = s.eq_sent[key]
  if last and last.sig == sig and game.tick - last.tick < RESEND_TICKS then
    return
  end
  s.eq_sent[key] = { sig = sig, tick = game.tick }
  transport.send_now(msg)
end

local function send_grids(c, s)
  local own = grid_message("char", c, M.grid_of(c))
  send_if_changed(s, "char", own, signature(own))
  local v = vehicle_of(c)
  local veh = grid_message("veh", v, v and M.grid_of(v))
  send_if_changed(s, "veh", veh, signature(veh))
end

---------------------------------------------------------------------------------------------
-- Character info: Factorio's character tab

local function number(v)
  return tonumber(v) or 0
end

local function send_info(c, s)
  local f = c.force
  local g = M.grid_of(c)
  local mhp = get(c, "max_health") or 0
  local info = {
    t = "cinfo",
    -- Multipliers in thousandths (1000 = 100 %): Factorio's character tab shows them as bonuses.
    craft = round(1000 * (1 + number(get(c, "character_crafting_speed_modifier")) + number(get(f, "manual_crafting_speed_modifier")))),
    mine = round(1000 * (1 + number(get(c, "character_mining_speed_modifier")) + number(get(f, "manual_mining_speed_modifier")))),
    run = round(1000 * (1 + number(get(c, "character_running_speed_modifier")) + number(get(f, "character_running_speed_modifier")))),
    -- The character's speed now (tiles per tick, x1000), with exoskeletons, tiles and stickers.
    speed = round(1000 * number(get(c, "character_running_speed"))),
    eqmv = g and round(1000 * number(get(g, "movement_bonus"))) or 0,
    -- Distances in tenths of a tile.
    reach = round(10 * number(get(c, "reach_distance"))),
    build = round(10 * number(get(c, "build_distance"))),
    rreach = round(10 * number(get(c, "resource_reach_distance"))),
    pick = round(10 * number(get(c, "item_pickup_distance"))),
    loot = round(10 * number(get(c, "loot_pickup_distance"))),
    drop = round(10 * number(get(c, "drop_item_distance"))),
    invb = round(number(get(c, "character_inventory_slots_bonus")) + number(get(f, "character_inventory_slots_bonus"))),
    eqinv = g and round(number(get(g, "inventory_bonus"))) or 0,
    trash = round(number(get(f, "character_trash_slot_count")) + number(get(c, "character_trash_slot_count_bonus"))),
    hp = round(mhp),
    hpb = round(number(get(c, "character_health_bonus")) + number(get(f, "character_health_bonus"))),
    robots = round(number(get(c, "character_maximum_following_robot_count_bonus")) + number(get(f, "maximum_following_robot_count"))),
    -- Whether the force may mine with fluid (the "Uranium mining" research's effect): a drill with a fluid input over
    -- uranium ore is refused until then, as the build cursor shows it.
    mwf = get(f, "mining_with_fluid") and 1 or 0,
  }
  local main = c.get_main_inventory()
  info.slots = main and #main or 0
  local parts = {}
  for _, k in ipairs({ "craft", "mine", "run", "speed", "eqmv", "reach", "build", "rreach", "pick", "loot", "drop",
      "invb", "eqinv", "trash", "hp", "hpb", "robots", "slots", "mwf" }) do
    parts[#parts + 1] = info[k]
  end
  local sig = table.concat(parts, ",")
  if s.info_sig == sig and game.tick - (s.info_tick or 0) < RESEND_TICKS then
    return
  end
  s.info_sig, s.info_tick = sig, game.tick
  transport.send_now(info)
end

---------------------------------------------------------------------------------------------
-- Commands

-- The grid a command names: kind "char" (the character's armour) or "veh" with the vehicle's unit.
local function grid_for(cmd)
  local c = puppet.get()
  if not c then
    return nil
  end
  if tostring(cmd.kind or "char") == "veh" then
    local v = vehicle_of(c)
    if not (v and v.unit_number == tonumber(cmd.u)) then
      return nil
    end
    if puppet.vehicle(c) ~= v and not puppet.can_reach(c, v) then
      puppet.message("Out of reach")
      return nil
    end
    return c, M.grid_of(v), v
  end
  return c, M.grid_of(c), c
end

local function position_of(cmd, xk, yk)
  local x, y = tonumber(cmd[xk]), tonumber(cmd[yk])
  if x and y then
    return { x = math.floor(x), y = math.floor(y) }
  end
  return nil
end

local function changed()
  storage.f3d.eq_sent = {}
  storage.f3d.info_sig = nil
end

-- The name of a stack's or piece's quality ("normal" when it has none).
local function quality_name(obj)
  local q = get(obj, "quality")
  return q and q.name or "normal"
end

-- Takes one from a main inventory stack.
local function take_one(stack)
  if stack.count > 1 then
    stack.count = stack.count - 1
  else
    stack.clear()
  end
end

-- Half of n, rounded down, at least 1.
local function half(n)
  return math.max(1, math.floor(n / 2))
end

-- The main inventory slot an equipment command means: slot fi when it holds the item named (any
-- item when none is named; with q, only in that quality), else the first slot that does. Without q
-- the search takes the item in normal quality only. nil when there is none.
local function slot_for(main, fi, name, q)
  local function holds(k, quality)
    return k >= 1 and k <= #main and main[k].valid_for_read and (not name or main[k].name == name)
      and (not quality or quality_name(main[k]) == quality)
  end
  if holds(fi, q) then
    return fi
  end
  if name then
    for k = 1, #main do
      if holds(k, q or "normal") then
        return k
      end
    end
  end
  return nil
end

-- m 2 to 5: the whole stack of slot fi (2), half of it (3), all of its item and quality in the main
-- inventory (4) or half of those (5). Pieces go in one at a time at the first place each fits, from
-- slot fi first, then the other slots with the same item and quality; it stops at the first that
-- has no room. Returns how many went in.
local function put_stack(g, main, fi, eq_name, m)
  local st = main[fi]
  local name, q = st.name, quality_name(st)
  local slots, total = { fi }, st.count
  for k = 1, #main do
    if k ~= fi and main[k].valid_for_read and main[k].name == name and quality_name(main[k]) == q then
      slots[#slots + 1] = k
      total = total + main[k].count
    end
  end
  local want = total
  if m == 2 then
    want = st.count
  elseif m == 3 then
    want = half(st.count)
  elseif m == 5 then
    want = half(total)
  end
  local done = 0
  for _, k in ipairs(slots) do
    local s = main[k]
    while done < want and s.valid_for_read and s.name == name and quality_name(s) == q do
      local ok, placed = pcall(g.put, { name = eq_name, quality = q })
      if not (ok and placed) then
        return done
      end
      take_one(s)
      done = done + 1
    end
  end
  return done
end

-- {kind, u?, fi, i?, q?, x?, y?, m?}: equipment from main inventory slot fi into the grid at x, y
-- (without a position: the first place it fits, like Shift+click in Factorio). With i (an item's
-- name) the slot is the first one holding it when fi doesn't. q: the item's quality when it isn't
-- normal; the slot must hold it in that quality (slot_for). m: 1 (or absent) one piece; 2 to 5 the
-- stack, half, all or half of all (put_stack), x and y ignored.
function M.put(cmd)
  local c, g = grid_for(cmd)
  if not g then
    return puppet.message("No equipment grid")
  end
  local main = c.get_main_inventory()
  if not main then
    return
  end
  local name = cmd.i and tostring(cmd.i) or nil
  local q = cmd.q and tostring(cmd.q) or nil
  local fi = slot_for(main, math.floor(tonumber(cmd.fi) or 0), name, q)
  if not fi then
    return
  end
  local stack = main[fi]
  local eq = get(stack.prototype, "place_as_equipment_result")
  if not eq then
    return puppet.message("That isn't equipment")
  end
  local m = math.floor(tonumber(cmd.m) or 1)
  if m >= 2 and m <= 5 then
    if put_stack(g, main, fi, eq.name, m) == 0 then
      return puppet.message("No room for that in the grid")
    end
  else
    local spec = { name = eq.name, quality = quality_name(stack) }
    spec.position = position_of(cmd, "x", "y")
    local ok, placed = pcall(g.put, spec)
    if not (ok and placed) then
      return puppet.message("No room for that in the grid")
    end
    take_one(stack)
  end
  changed()
  puppet.send_inventory_now()
  inventory.send_slots_now()
end

-- The pieces of the clicked one's name and quality, the clicked one first, then by y and then x.
-- Ghosts are left out.
local function same_pieces(g, clicked)
  local name, q = clicked.name, quality_name(clicked)
  local rest = {}
  for _, eq in ipairs(g.equipment) do
    local same_spot = eq.position.x == clicked.position.x and eq.position.y == clicked.position.y
    if eq.type ~= "equipment-ghost" and not same_spot and eq.name == name and quality_name(eq) == q then
      rest[#rest + 1] = eq
    end
  end
  table.sort(rest, function(a, b)
    if a.position.y ~= b.position.y then
      return a.position.y < b.position.y
    end
    return a.position.x < b.position.x
  end)
  table.insert(rest, 1, clicked)
  return rest
end

-- Takes one piece out of the grid into the main inventory (slot ti when it is empty, else wherever
-- it fits; what doesn't fit goes on the ground). With `check`, only while the inventory can take
-- its item (the prototype's take_result). Returns whether it went out.
local function take_piece(c, g, eq, ti, check)
  local proto = get(eq, "prototype")
  local result = proto and get(proto, "take_result")
  if check and not c.can_insert({ name = result and result.name or eq.name, count = 1, quality = quality_name(eq) }) then
    return false
  end
  local ok, item = pcall(g.take, { equipment = eq })
  if not (ok and item) then
    return false
  end
  local stack = { name = item.name, count = item.count or 1, quality = item.quality or "normal" }
  local main = c.get_main_inventory()
  local done = 0
  if main and ti >= 1 and ti <= #main and not main[ti].valid_for_read and main[ti].set_stack(stack) then
    done = stack.count
  end
  if done < stack.count then
    stack.count = stack.count - done
    local n = c.insert(stack)
    if n < stack.count then
      stack.count = stack.count - n
      pcall(function() c.surface.spill_item_stack({ position = c.position, stack = stack }) end)
    end
  end
  return true
end

-- {kind, u?, x, y, m?, ti?}: takes the equipment at x, y into the main inventory. m absent: as
-- before. m 1: that piece, only while the inventory can take it (into slot ti when it is empty).
-- m 2: every piece of its name and quality; m 3: half of them, rounded up. Ghosts are left out, and
-- with m a piece is taken only while the inventory can take it; "Inventory full" when none came out.
function M.take(cmd)
  local c, g = grid_for(cmd)
  local at = position_of(cmd, "x", "y")
  if not (g and at) then
    return
  end
  local clicked = g.get(at)
  if not clicked then
    return
  end
  local ti = math.floor(tonumber(cmd.ti) or 0)
  if cmd.m == nil then
    if not take_piece(c, g, clicked, ti, false) then
      return puppet.message("Can't take that out")
    end
  else
    local m = math.floor(tonumber(cmd.m) or 1)
    if clicked.type == "equipment-ghost" then
      return
    end
    local list = { clicked }
    local n = 1
    if m == 2 or m == 3 then
      list = same_pieces(g, clicked)
      n = m == 2 and #list or math.floor((#list + 1) / 2)
    end
    local done = 0
    for k = 1, n do
      if not take_piece(c, g, list[k], m == 1 and ti or 0, true) then
        break
      end
      done = done + 1
    end
    if done == 0 then
      puppet.message("Inventory full")
    end
  end
  changed()
  puppet.send_inventory_now()
  inventory.send_slots_now()
end

-- {kind, u?, x, y, tx, ty}: moves the equipment at x, y so its top left is at tx, ty.
function M.move(cmd)
  local _, g = grid_for(cmd)
  local from, to = position_of(cmd, "x", "y"), position_of(cmd, "tx", "ty")
  if not (g and from and to) then
    return
  end
  local eq = g.get(from)
  if not eq then
    return
  end
  -- 2.1 takes a table; older builds took (equipment, position).
  local ok, moved = pcall(g.move, { equipment = eq, position = to })
  if not ok then
    ok, moved = pcall(g.move, eq, to)
  end
  if not (ok and moved) then
    puppet.message("Can't put that there")
  end
  changed()
end

-- {what = "roboport" | "movement" | "logistics", on = 0/1}: Factorio's Alt+F and Alt+E toggles, on the
-- character (or the vehicle the command names with kind "veh"). "logistics" is the owner's
-- enable_logistics_while_moving.
function M.toggle(cmd)
  local c, g, owner = grid_for(cmd)
  if not c then
    return
  end
  local on = tonumber(cmd.on) == 1
  local what = tostring(cmd.what or "")
  if what == "roboport" then
    pcall(function() owner.allow_dispatching_robots = on end)
  elseif what == "movement" and g then
    pcall(function() g.inhibit_movement_bonus = not on end)
  elseif what == "logistics" then
    pcall(function() owner.enable_logistics_while_moving = on end)
  end
  changed()
end

---------------------------------------------------------------------------------------------

function M.tick()
  local s = storage.f3d
  local c = puppet.get()
  if not c then
    return
  end
  if game.tick % GRID_INTERVAL == 0 or not s.eq_sent or not next(s.eq_sent) then
    send_grids(c, s)
  end
  -- Its own phase: the bridge's periodic jobs all fell on the same tick once a second (budget.lua).
  if (game.tick + 53) % INFO_INTERVAL == 0 or not s.info_sig then
    send_info(c, s)
  end
end

function M.send_initial()
  local s = storage.f3d
  s.eq_sent = {}
  s.info_sig = nil
end

return M
