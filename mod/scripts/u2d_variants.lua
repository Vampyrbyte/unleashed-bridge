-- An unleashed-bridge addition (not in the Zenith bridge). Adds what picture a tree or a rock is drawn
-- with: `tv`, its graphics variation (1-based), and a tree's `tc`, its colour index (1-based), so the
-- client draws the same one as the game. Called from world_chunk.lua for each record's extra.

local M = {}

local function read(entity, k)
  return entity[k]
end

-- The field `k` of `entity`, or nil when the game errors on it or it is nil. A plain function given
-- to pcall's arguments, so a call makes no closure.
local function field(entity, k)
  local ok, v = pcall(read, entity, k)
  if ok then
    return v
  end
  return nil
end

-- `x` with `k` set to `v` (x is made when nil), or `x` as it is when `v` is nil.
local function put(x, k, v)
  if v == nil then
    return x
  end
  x = x or {}
  x[k] = v
  return x
end

--- Adds the variation fields of `entity` (of type `t`) to `x`, made when nil, and returns it: a tree
--- has `tv` and `tc`, a rock (simple entity) and a cliff have `tv`, anything else is left as it is. A field
--- the game doesn't give is left out.
function M.add(entity, t, x)
  if t == "tree" then
    x = put(x, "tv", field(entity, "graphics_variation"))
    x = put(x, "tc", field(entity, "tree_color_index"))
  elseif t == "simple-entity" or t == "cliff" then
    x = put(x, "tv", field(entity, "graphics_variation"))
  end
  return x
end

return M
