-- Factorio's fluid system of an entity, for the storage tank and pipe windows ("Pipeline contents"
-- and "Fluid system contents"): the fluid segments and fluid boxes joined to the entity's first fluid
-- box, walked with the game's own segment and neighbour queries. A pipeline is one step however many
-- pipes it has, and a machine's other box is not part of the system.

local M = {}

-- Most entities looked at in one walk (each time the area searches find them); past it the walk gives up.
local LIMIT = 300
-- Types that make up a pipeline themselves: they are reached through their segments, never by an area search.
local PIPES = { pipe = true, ["pipe-to-ground"] = true, ["storage-tank"] = true, ["infinity-pipe"] = true }

-- The names of the entities an area search looks for: every prototype with a fluid box, but for the pipes. The
-- prototypes don't change while the game runs, so the list is made once a load.
local searched
local function searched_names()
  if not searched then
    searched = {}
    for name, proto in pairs(prototypes.entity) do
      local ok, boxes = pcall(function() return proto.fluidbox_prototypes end)
      if ok and boxes and #boxes > 0 and not PIPES[proto.type] then
        searched[#searched + 1] = name
      end
    end
  end
  return searched
end

-- The id of the fluid segment box i of an entity is in, or nil when it has none.
local function segment_of(ent, i)
  local ok, has = pcall(function() return ent.has_fluid_segment(i) end)
  if ok and has then
    return ent.get_fluid_segment_id(i)
  end
  return nil
end

-- How many fluid boxes an entity has.
local function box_count(ent)
  local ok, n = pcall(function() return ent.fluids_count end)
  return ok and tonumber(n) or 0
end

local function neighbours(ent, i)
  local ok, list = pcall(function() return ent.get_fluid_box_neighbours(i) end)
  return ok and list or {}
end

-- Whether box i of `ent` (one with no segment) joins the segment `seg`: one of its neighbours is in it.
local function joins(ent, i, seg)
  for _, n in ipairs(neighbours(ent, i)) do
    if n.entity and n.entity.valid and segment_of(n.entity, n.index) == seg then
      return true
    end
  end
  return false
end

-- The fluid a walked entry holds: its pipeline's when it is one, else its box's. Nil when empty.
local function fluid_of(ent, i)
  if segment_of(ent, i) then
    return ent.get_fluid_segment_fluid(i)
  end
  return ent.get_fluid(i)
end

-- The fluid system of `e`'s fluid box 1: a list of {e = entity, i = box index}, one entry for each
-- pipeline and one for each box outside a pipeline. Nil without fluid boxes or past the limit.
function M.walk(e)
  if box_count(e) < 1 then
    return nil
  end
  local names = searched_names()
  local seen, queue, out = {}, {}, {}
  local looked = 0
  -- Adds box i of `ent` once: a pipeline by its segment's id, a box by its unit number and index.
  local function add(ent, i)
    local seg = segment_of(ent, i)
    local key = seg and ("s" .. tostring(seg)) or ("b" .. tostring(ent.unit_number) .. ":" .. i)
    if seen[key] then
      return
    end
    seen[key] = true
    out[#out + 1] = { e = ent, i = i }
    queue[#queue + 1] = { e = ent, i = i, seg = seg }
  end
  add(e, 1)
  local head = 1
  while head <= #queue do
    local node = queue[head]
    head = head + 1
    if node.seg then
      -- A pipeline joins the boxes beside it (widened by a tile) that have no segment of their own.
      if #names > 0 then
        local bb = node.e.get_fluid_segment_extent_bounding_box(node.i)
        local area = { { bb.left_top.x - 1, bb.left_top.y - 1 }, { bb.right_bottom.x + 1, bb.right_bottom.y + 1 } }
        local found = node.e.surface.find_entities_filtered({ area = area, name = names, limit = LIMIT - looked + 1 })
        looked = looked + #found
        if looked > LIMIT then
          return nil
        end
        for _, other in ipairs(found) do
          if other.valid then
            for j = 1, box_count(other) do
              if not segment_of(other, j) and joins(other, j, node.seg) then
                add(other, j)
              end
            end
          end
        end
      end
    else
      -- A box outside a pipeline joins its neighbours: their pipelines, or their boxes.
      for _, n in ipairs(neighbours(node.e, node.i)) do
        if n.entity and n.entity.valid then
          add(n.entity, n.index)
        end
      end
    end
  end
  return out
end

-- Rounds an amount to thousandths.
local function milli(x)
  return math.floor((tonumber(x) or 0) * 1000 + 0.5)
end

-- The fluid system's contents: [[fluid, amount in thousandths], ...], the amounts of equal fluids
-- added up, the most first (ties by name). Nil when the walk gives nil.
function M.contents(e)
  local list = M.walk(e)
  if not list then
    return nil
  end
  local sums = {}
  for _, node in ipairs(list) do
    local f = fluid_of(node.e, node.i)
    if f and f.name and f.amount and f.amount > 0 then
      sums[f.name] = (sums[f.name] or 0) + milli(f.amount)
    end
  end
  local out = {}
  for name, amount in pairs(sums) do
    out[#out + 1] = { name, amount }
  end
  table.sort(out, function(a, b)
    if a[2] ~= b[2] then
      return a[2] > b[2]
    end
    return a[1] < b[1]
  end)
  return out
end

-- Empties the system's pipelines and boxes that hold `fluid` (every one that holds any when nil).
function M.clear(e, fluid)
  local list = M.walk(e)
  if not list then
    return
  end
  for _, node in ipairs(list) do
    local f = fluid_of(node.e, node.i)
    if f and (fluid == nil or f.name == fluid) then
      if segment_of(node.e, node.i) then
        node.e.clear_fluid_segment_fluid(node.i)
      else
        node.e.clear_fluid(node.i)
      end
    end
  end
end

return M
