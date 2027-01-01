-- The character's inventories slot by slot, moving stacks between slots (its own, or an open
-- machine screen's), sorting, and a quickbar. Everything Factorio's inventory window needs. The
-- older `inv` message (totals, puppet.lua) is still sent: today's client fills its inventory from
-- it only until the first `slots` arrives (ui_model.gd set_inventory_totals), clients before
-- `slots` have nothing else.
--
-- The quickbar lives in storage and changes only from client commands, so it is deterministic.
-- A player-less character has no quickbar of its own; this one outlives client restarts.

local transport = require("scripts.transport")
local puppet = require("scripts.puppet")
local screens = require("scripts.screens")

local M = {}

local SLOTS_INTERVAL = 30
local QUICKBAR_SIZE = 100 -- 10 pages of 10
local QUICKBAR_ROWS = 4 -- the rows of the quickbar a client can show, each with its own page

-- Character inventories by role, with the defines.inventory name of each.
local ROLES = {
  { "main", "character_main" },
  { "guns", "character_guns" },
  { "ammo", "character_ammo" },
  { "armor", "character_armor" },
  { "trash", "character_trash" },
}

local function character_inventory(c, role)
  if role == "main" then
    return c.get_main_inventory()
  end
  for _, pair in ipairs(ROLES) do
    if pair[1] == role then
      local ok, index = pcall(function() return defines.inventory[pair[2]] end)
      return ok and index and c.get_inventory(index) or nil
    end
  end
  return nil
end

-- N3: "vammo", the ammo of the car or spidertron the character sits in (the tool bar's ammo slots
-- while driving).
local VEHICLE_AMMO = { car = "car_ammo", ["spider-vehicle"] = "spider_ammo" }
local function vehicle_ammo(c)
  local v = puppet.vehicle(c)
  local name = v and v.valid and VEHICLE_AMMO[v.type]
  local ok, inv = pcall(function() return name and v.get_inventory(defines.inventory[name]) end)
  return ok and inv or nil
end

-- A character inventory, the vehicle's ammo, or the open machine screen's inventory with that
-- role (chest, input...).
local function inventory_for(c, role, cmd)
  if role == "vammo" then
    return vehicle_ammo(c)
  end
  return character_inventory(c, role) or screens.inventory(role, cmd)
end

local function quality_of(stack)
  local ok, q = pcall(function() return stack.quality.name end)
  return ok and q or "normal"
end

-- A quality as its name when it is one that isn't normal (a prototype or its name), else nil: what the wire
-- and the quickbar's qualities keep, where nil is normal.
local function non_normal(q)
  if type(q) == "table" then
    q = q.name
  end
  if type(q) == "string" and q ~= "" and q ~= "normal" then
    return q
  end
  return nil
end

-- The quality a command names: a known quality that isn't normal, else nil (normal, or unknown).
local function quality_in(q)
  local name = non_normal(q and tostring(q) or nil)
  return name and prototypes.quality[name] and name or nil
end

local function same_item(a, b)
  return a.name == b.name and quality_of(a) == quality_of(b)
end

local function take_from(src, n)
  if n >= src.count then
    src.clear()
  else
    src.count = src.count - n
  end
end

-- Moves up to `n` from one stack into another (as much as fits), keeping the item's own data
-- (ammo, health, spoilage) where the game allows. LuaItemStack::transfer_stack takes an amount
-- in 2.x; if it doesn't, a part is moved by counts.
local function transfer(dst, src, n)
  if n >= src.count then
    dst.transfer_stack(src)
    return
  end
  if pcall(function() dst.transfer_stack(src, n) end) then
    return
  end
  if dst.valid_for_read then
    local room = math.min(n, dst.prototype.stack_size - dst.count)
    if room > 0 then
      dst.count = dst.count + room
      take_from(src, room)
    end
  elseif dst.set_stack({ name = src.name, count = n, quality = quality_of(src) }) then
    take_from(src, n)
  end
end

---------------------------------------------------------------------------------------------
-- State sent to the client

local function signature(lists)
  local parts = {}
  for role, list in pairs(lists) do
    local slots = {}
    for i, slot in ipairs(list) do
      slots[i] = slot == 0 and "" or table.concat(slot, "/")
    end
    parts[#parts + 1] = role .. "=" .. table.concat(slots, ",")
  end
  table.sort(parts)
  return table.concat(parts, ";")
end

-- The main inventory's slot filters (Factorio's middle click): [[slot, item]], or [slot, item, quality] for a
-- quality that isn't normal.
local function filter_list(inventory)
  local out = {}
  local ok, supports = pcall(function() return inventory.supports_filters() end)
  if not (ok and supports) then
    return out
  end
  for i = 1, #inventory do
    local f = inventory.get_filter(i)
    local name = type(f) == "table" and f.name or f
    local quality = type(f) == "table" and non_normal(f.quality) or nil
    if type(name) == "table" then
      name = name.name
    end
    if type(name) == "string" then
      out[#out + 1] = quality and { i, name, quality } or { i, name }
    end
  end
  return out
end

-- Whether a stack with an item is a blueprint, a book or a planner, a mod's own too.
local function is_planner(stack)
  return stack.is_blueprint or stack.is_blueprint_book or stack.is_deconstruction_item or stack.is_upgrade_item
end

-- The levels of books a held page may be down through (a book in a book in ...).
local HELD_DEPTH = 8

-- What a hand holds for a stack: a book's active page, followed down through books in books (at most
-- HELD_DEPTH deep); any other stack itself. Nil when a book has no active page, or it is empty.
function M.held_of(stack, depth)
  if not (stack and stack.valid_for_read) then
    return nil
  end
  if not stack.is_blueprint_book then
    return stack
  end
  depth = (depth or 0) + 1
  if depth > HELD_DEPTH then
    return nil
  end
  local ok, page = pcall(function()
    return stack.get_inventory(defines.inventory.item_main)[stack.active_index]
  end)
  if not (ok and page and page.valid_for_read) then
    return nil
  end
  return M.held_of(page, depth)
end

-- The icons the player gave each blueprint, book and planner in the main inventory, which Factorio
-- draws over the item: [[slot, [[type, name], ...], item?], ...] in their order, and a signature of them.
-- A book with no icons of its own has those of its held page, and the page's item name as the third entry.
local function planner_icons(inventory)
  local out, sig = {}, {}
  for i = 1, #inventory do
    local stack = inventory[i]
    if stack.valid_for_read and is_planner(stack) then
      local ok, icons = pcall(function() return stack.preview_icons end)
      local list = {}
      for _, icon in pairs(ok and icons or {}) do
        local signal = icon.signal or {}
        if signal.name then
          list[#list + 1] = { icon.index or #list + 1, signal.type or "item", signal.name }
        end
      end
      table.sort(list, function(a, b) return a[1] < b[1] end)
      local item = nil
      if #list == 0 and stack.is_blueprint_book then
        local held = M.held_of(stack)
        if held then
          item = held.name
          local okh, held_icons = pcall(function() return held.preview_icons end)
          for _, icon in pairs(okh and held_icons or {}) do
            local signal = icon.signal or {}
            if signal.name then
              list[#list + 1] = { icon.index or #list + 1, signal.type or "item", signal.name }
            end
          end
          table.sort(list, function(a, b) return a[1] < b[1] end)
        end
      end
      if #list > 0 or item then
        local pairs_ = {}
        for j, l in ipairs(list) do
          pairs_[j] = { l[2], l[3] }
          sig[#sig + 1] = i .. ":" .. l[2] .. ":" .. l[3]
        end
        if item then
          sig[#sig + 1] = i .. ":item:" .. item
          out[#out + 1] = { i, pairs_, item }
        else
          out[#out + 1] = { i, pairs_ }
        end
      end
    end
  end
  return out, table.concat(sig, ",")
end

-- The game's own numbers of the blueprints, planners and books in the main inventory, [[slot, number], ...]: a
-- number stays its item's when the inventory is sorted, so a window can follow it. Also a signature of them.
local function planner_numbers(inventory)
  local out, sig = {}, {}
  for i = 1, #inventory do
    local stack = inventory[i]
    if stack.valid_for_read and is_planner(stack) then
      local ok, number = pcall(function() return stack.item_number end)
      if ok and number then
        out[#out + 1] = { i, number }
        sig[#sig + 1] = i .. ":" .. number
      end
    end
  end
  return out, table.concat(sig, ",")
end

local function send_slots(c, s)
  local lists = {}
  for _, pair in ipairs(ROLES) do
    local inventory = character_inventory(c, pair[1])
    if inventory then
      lists[pair[1]] = screens.slot_list(inventory)
    end
  end
  local main = character_inventory(c, "main")
  local filters = main and filter_list(main) or {}
  local fsig = {}
  for i, f in ipairs(filters) do
    fsig[i] = table.concat(f, "=")
  end
  local icons, isig = {}, ""
  local numbers, nsig = {}, ""
  if main then
    icons, isig = planner_icons(main)
    numbers, nsig = planner_numbers(main)
  end
  local sig = signature(lists) .. "|" .. table.concat(fsig, ",") .. "|" .. isig .. "|" .. nsig
  if sig ~= s.slots_sig then
    s.slots_sig = sig
    local msg = { t = "slots", l = lists }
    if #filters > 0 then
      msg.fl = filters
    end
    if #icons > 0 then
      msg.ic = icons
    end
    if #numbers > 0 then
      msg.num = numbers
    end
    transport.send_reliable_priority(msg)
  end
end

-- The quickbar: 10 pages of 10. In single-player (hybrid mode) the character's player has a real
-- one, which the Factorio window shows too, so the bridge reads and writes that; for a player-less
-- character the bridge keeps its own in storage. The selected slot is the bridge's either way.
local function quickbar()
  local s = storage.f3d
  s.quickbar = s.quickbar or { page = 1, sel = 0, items = {} }
  -- The qualities (slot -> quality, only those that aren't normal); saves from before qualities have none.
  s.quickbar.quality = s.quickbar.quality or {}
  return s.quickbar
end

-- The player whose quickbar this is: the one playing the character, or the one the bridge's
-- character stands in for on a server (their quickbar stays with them while they're away).
local function quickbar_player()
  local c = puppet.get()
  return c and (puppet.player_of(c) or puppet.held_for())
end

local function page_and_slot(i)
  return math.ceil(i / 10), (i - 1) % 10 + 1
end

-- The item in the player's slot i and its quality (nil for normal): "" and nil when empty, or when it is
-- something that isn't an item filter.
local function player_slot(p, i)
  local ok, slot = pcall(p.get_quick_bar_slot, page_and_slot(i))
  if not (ok and slot) then
    return "", nil
  end
  local ok2, name = pcall(function() return slot.filter and slot.filter.name end)
  if not (ok2 and name) then
    return "", nil
  end
  local ok3, quality = pcall(function() return slot.filter.quality end)
  return name, ok3 and non_normal(quality) or nil
end

-- The page each of the quickbar's rows shows (`pg`, rows 1 to 4). With a quickbar player the game answers
-- for every row, shown or not; without one, or where it doesn't answer, a row follows the first row's page.
local function quickbar_pages(p, page)
  local pages = {}
  for row = 1, QUICKBAR_ROWS do
    local ok, active = false, nil
    if p then
      ok, active = pcall(p.get_active_quick_bar_page, row)
    end
    pages[row] = (ok and active) or ((page + row - 2) % 10 + 1)
  end
  return pages
end

-- The names, the qualities (nil for normal) and the page of the quickbar, and the page each row shows.
local function quickbar_state()
  local qb = quickbar()
  local p = quickbar_player()
  local list, quals = {}, {}
  for i = 1, QUICKBAR_SIZE do
    if p then
      list[i], quals[i] = player_slot(p, i)
    else
      list[i], quals[i] = qb.items[i] or "", non_normal(qb.quality[i])
    end
    if list[i] == "" then
      quals[i] = nil
    end
  end
  local page = qb.page
  if p then
    local ok, active = pcall(p.get_active_quick_bar_page, 1)
    page = ok and active or page
  end
  return list, quals, page, quickbar_pages(p, page)
end

-- What the quickbar looks like to the client: when it changes, `qb` is sent again.
local function quickbar_sig(list, quals, pages, sel)
  local q = {}
  for i = 1, QUICKBAR_SIZE do
    q[i] = quals[i] or ""
  end
  return table.concat(list, ",") .. "|" .. table.concat(q, ",") .. "|" .. table.concat(pages, ",") .. "|" .. sel
end

local function send_quickbar()
  local qb = quickbar()
  local list, quals, page, pages = quickbar_state()
  qb.sig = quickbar_sig(list, quals, pages, qb.sel)
  -- `lq`: [[slot, quality], ...] for the slots whose item isn't normal quality; absent when there are none.
  local lq = {}
  for i = 1, QUICKBAR_SIZE do
    if quals[i] then
      lq[#lq + 1] = { i, quals[i] }
    end
  end
  local msg = { t = "qb", p = page, pg = pages, sel = qb.sel, held = list[qb.sel] or "", l = list }
  if #lq > 0 then
    msg.lq = lq
  end
  transport.send_reliable_priority(msg)
end

-- The slots now, if they changed (ui_actions.lua's Ctrl+clicks: the client's hand and its sound
-- follow them, I1, I3).
function M.send_slots_now()
  local c = puppet.get()
  if c then
    send_slots(c, storage.f3d)
  end
end

-- And after the character mined something (J20: the hand's count and the quickbar follow at once).
puppet.mined_listeners[#puppet.mined_listeners + 1] = function(c)
  send_slots(c, storage.f3d)
end

-- Right after a command: the client sees the result on the next tick instead of within half a
-- second.
local function changed()
  local c = puppet.get()
  if c then
    send_slots(c, storage.f3d)
  end
  puppet.send_inventory_now()
  screens.refresh()
end

---------------------------------------------------------------------------------------------
-- Commands

-- Moves the stack in slot `fi` of inventory `from` to slot `ti` of inventory `to`, like clicking
-- in Factorio: into an empty slot or onto the same item (as much as fits), or swapping with a
-- different item. `n` moves only that many (0 or absent: the whole stack). Roles are the
-- character's (main, guns, ammo, armor, trash), the ridden vehicle's ammo (vammo) or the open
-- screen's (chest, input, output, fuel, burnt, modules), which also need `u`.
function M.move(cmd)
  local c = puppet.get()
  if not c then
    return
  end
  local from = inventory_for(c, tostring(cmd.from or ""), cmd)
  local to = inventory_for(c, tostring(cmd.to or ""), cmd)
  local fi, ti = math.floor(tonumber(cmd.fi) or 0), math.floor(tonumber(cmd.ti) or 0)
  if not (from and to and fi >= 1 and fi <= #from and ti >= 1 and ti <= #to) then
    return
  end
  local src, dst = from[fi], to[ti]
  if not src.valid_for_read or (from == to and fi == ti) then
    return
  end
  local before = src.count
  local n = math.floor(tonumber(cmd.n) or 0)
  if n <= 0 or n > before then
    n = before
  end
  local moved
  if dst.valid_for_read and not same_item(src, dst) then
    moved = n == before and src.swap_stack(dst)
  else
    transfer(dst, src, n)
    moved = not src.valid_for_read or src.count < before
  end
  if not moved then
    puppet.message("Can't put that there")
  end
  changed()
end

-- Factorio's Shift and Ctrl clicks on a slot (LuaPlayer::stack_transfers' four actions): `k`
-- "stack" (Shift+click: this stack), "half" (Shift+right click: half of it), "all" (Ctrl+click:
-- every stack of the item, or of everything from an empty slot with a screen open) or "allhalf"
-- (Ctrl+right click: half of each). They go to "the other inventory": from the character to the
-- open screen's entity (wherever the game puts it, like an inserter: fuel to fuel, ingredients to
-- the input), from the screen to the character, or with no screen open from the main inventory to
-- the gun, ammo and armour slots, and what those don't take, and everything else, to the trash.
-- Back from them, and from the trash, to the main inventory. With a player playing the character
-- (hybrid mode) the game does it itself, unless its answer is an empty list (nothing moved).
local XFER_ACTIONS = { stack = "stack_transfer", half = "stack_split", all = "inventory_transfer", allhalf = "inventory_split" }
local TOOLBELT = { gun = "guns", ammo = "ammo", armor = "armor" }

-- What Shift+right and Ctrl+right clicks move of a stack: the smaller half, the bigger one staying
-- (37 moves 18, as 2.1.23's stack_transfers does; the cursor's right click takes the bigger half).
local function half_of(n)
  return math.max(1, math.floor(n / 2))
end

-- Where a stack from the character goes with no screen open: the gun, ammo or armour slots for
-- those, back to the main inventory from them.
local function toolbelt_target(c, role, stack)
  if role ~= "main" then
    return character_inventory(c, "main")
  end
  local ok, kind = pcall(function() return stack.prototype.type end)
  local to = ok and TOOLBELT[kind]
  return to and character_inventory(c, to) or nil
end

-- Puts up to `n` of stack `st` into the entity or character `inv`, as much as fits; returns what went
-- in. The source loses those items. (The character's own inventories use put_slots, which keeps the
-- items' data.)
local function put(inv, st, n)
  local before = st.count
  local ok, inserted = pcall(function()
    return inv.insert(n == before and st or { name = st.name, count = n, quality = quality_of(st) })
  end)
  if not ok then
    return 0
  end
  -- Inserting a LuaItemStack itself (to keep its spoilage and the like) already takes the
  -- items out of it in 2.1.23; a table doesn't.
  if st.valid_for_read and st.count == before then
    take_from(st, inserted)
  end
  return inserted
end

-- Moves up to `n` of stack `st` into the slots of the character's inventory `inv`: first into slots
-- with the same item and room, then into empty ones. transfer_stack keeps the item's own data
-- (spoilage, health...) for each part, which `put` by counts would lose. Returns what moved.
local function put_slots(inv, st, n)
  local moved = 0
  for pass = 1, 2 do
    for i = 1, #inv do
      local left = n - moved
      if left <= 0 or not st.valid_for_read then
        return moved
      end
      local to = inv[i]
      local fits = (pass == 1 and to.valid_for_read and same_item(to, st)) or (pass == 2 and not to.valid_for_read)
      if fits then
        local before = st.count
        if pcall(function() to.transfer_stack(st, math.min(left, before)) end) then
          moved = moved + before - (st.valid_for_read and st.count or 0)
        end
      end
    end
  end
  return moved
end

function M.xfer(cmd)
  local c = puppet.get()
  local kind = tostring(cmd.k or "")
  local role = tostring(cmd.from or "")
  if not (c and XFER_ACTIONS[kind]) then
    return
  end
  local mine = character_inventory(c, role)
  local from = mine or screens.inventory(role, cmd)
  local fi = math.floor(tonumber(cmd.fi) or 0)
  if not (from and fi >= 1 and fi <= #from) then
    return
  end
  local e = cmd.u and screens.entity(cmd) or nil
  if not mine and not e then
    return
  end
  local p = puppet.player_of(c)
  if p then
    local ok, answer = pcall(function()
      return p.stack_transfers({ source_inventory = from, index = fi, target = (mine and e) or p,
        transfer_type = defines.inventory_actions[XFER_ACTIONS[kind]] })
    end)
    -- An empty list: the game moved nothing (a belt has no place in its slots), so the bridge does it below.
    if ok and not (type(answer) == "table" and next(answer) == nil) then
      changed()
      return
    end
  end
  local first = from[fi]
  local slots = {}
  if kind == "stack" or kind == "half" then
    if first.valid_for_read then
      slots[1] = fi
    end
  elseif first.valid_for_read or e then
    -- Ctrl+click on an empty slot takes everything, but only into an open screen (nothing otherwise).
    for i = 1, #from do
      local st = from[i]
      if st.valid_for_read and (not first.valid_for_read or same_item(st, first)) then
        slots[#slots + 1] = i
      end
    end
  end
  local moved = 0
  for _, i in ipairs(slots) do
    local st = from[i]
    local n = (kind == "half" or kind == "allhalf") and half_of(st.count) or st.count
    local got = 0
    if mine and e then
      got = put(e, st, n)
    elseif not mine then
      got = put(c, st, n)
    else
      local to = toolbelt_target(c, role, st)
      got = to and put_slots(to, st, n) or 0
      -- What the gun, ammo or armour slots didn't take goes to the trash (from the main inventory).
      local rest = math.min(n - got, st.valid_for_read and st.count or 0)
      local trash = role == "main" and rest > 0 and character_inventory(c, "trash")
      if trash then
        got = got + put_slots(trash, st, rest)
      end
    end
    moved = moved + got
  end
  if moved == 0 and #slots > 0 then
    puppet.message(mine and e and "Can't put that in there" or (mine and "Nowhere to put that" or "Inventory full"))
  end
  changed()
end

-- {i, item, q?}: sets the filter of slot i of the character's main inventory ("" clears it), in quality q
-- (normal when absent or unknown), like Factorio's middle click on a slot.
function M.set_filter(cmd)
  local c = puppet.get()
  local main = c and c.get_main_inventory()
  local i = math.floor(tonumber(cmd.i) or 0)
  if not (main and i >= 1 and i <= #main) then
    return
  end
  local item = tostring(cmd.item or "")
  local quality = quality_in(cmd.q) or "normal"
  local ok, set = pcall(function()
    if item == "" then
      return main.set_filter(i, nil)
    end
    return main.set_filter(i, { name = item, quality = quality, comparator = "=" })
  end)
  if not (ok and set ~= false) then
    puppet.message("Can't filter that slot")
  end
  changed()
end

-- Sorts and merges an inventory: the character's main one, or the open chest.
function M.sort(cmd)
  local c = puppet.get()
  local inventory = c and inventory_for(c, tostring(cmd.inv or "main"), cmd)
  if inventory then
    inventory.sort_and_merge()
    changed()
  end
end

-- {i, item, q?}: puts an item in quickbar slot i (1-100), in quality q (normal when absent or unknown), or
-- clears it with "".
function M.qb_set(cmd)
  local qb = quickbar()
  local i = math.floor(tonumber(cmd.i) or 0)
  local item = tostring(cmd.item or "")
  if i < 1 or i > QUICKBAR_SIZE or (item ~= "" and not prototypes.item[item]) then
    return
  end
  local quality = item ~= "" and quality_in(cmd.q) or nil
  local p = quickbar_player()
  if p then
    local page, slot = page_and_slot(i)
    -- The filter is required but may be nil (clears the slot). The game takes a table as a whole quickbar slot
    -- (QuickBarSlot), so it needs its type; a bare {name, quality} is refused.
    local filter = item ~= "" and { type = "filter", filter = { name = item, quality = quality or "normal" } } or nil
    local ok, err = pcall(p.set_quick_bar_slot, page, slot, filter)
    if not ok then
      puppet.message("Can't set the quickbar: " .. tostring(err))
    end
  else
    qb.items[i] = item ~= "" and item or nil
    qb.quality[i] = quality
  end
  send_quickbar()
end

-- Selects a quickbar slot (0 for none), kept and sent back in `qb` (sel, held); nothing in the game
-- uses it, and no client sends it since the Factorio-style quickbar (kept for tests).
function M.qb_sel(cmd)
  local qb = quickbar()
  local i = math.floor(tonumber(cmd.i) or 0)
  if i >= 0 and i <= QUICKBAR_SIZE then
    qb.sel = i
    send_quickbar()
  end
end

-- Shows quickbar page p (1-10) on row r (1 to 4, the first when absent). Only the first row's page is
-- the bridge's own; the other rows change with a quickbar player only, as the game's rows do.
function M.qb_page(cmd)
  local qb = quickbar()
  local p = math.floor(tonumber(cmd.p) or 0)
  local row = math.floor(tonumber(cmd.r) or 1)
  local player = quickbar_player()
  if p >= 1 and p <= QUICKBAR_SIZE / 10 and row >= 1 and row <= QUICKBAR_ROWS and (row == 1 or player) then
    if row == 1 then
      qb.page = p
    end
    if player then
      pcall(player.set_active_quick_bar_page, row, p)
    end
    send_quickbar()
  end
end

---------------------------------------------------------------------------------------------

function M.tick()
  local c = puppet.get()
  if c and game.tick % SLOTS_INTERVAL == 0 then
    send_slots(c, storage.f3d)
    -- In hybrid mode the player can change the quickbar in the Factorio window too.
    if quickbar_player() then
      local list, quals, _, pages = quickbar_state()
      local qb = quickbar()
      if quickbar_sig(list, quals, pages, qb.sel) ~= qb.sig then
        send_quickbar()
      end
    end
  end
end

-- The slots again, also when nothing changed: a click that was refused is answered too.
function M.resend_slots(c)
  storage.f3d.slots_sig = nil
  send_slots(c, storage.f3d)
end

-- After a handshake: everything again for the new client.
function M.send_initial()
  storage.f3d.slots_sig = nil
  local c = puppet.get()
  if c then
    send_slots(c, storage.f3d)
  end
  send_quickbar()
end

return M
