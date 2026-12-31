-- Item filters (an inserter's, loader's or splitter's ItemFilter) read the same way wherever they go:
-- on the wire for the open window (entity_ui.lua: `fq`, `f`) and in Alt-mode's views (alt_mode.lua).
-- A filter is a name, a quality ("" for any quality, nil when not given) and a comparator. A string
-- is an item in the normal quality.

local M = {}

-- The name, quality and comparator of a filter: name "" when there is none, quality nil when the
-- filter gives none. nil name and quality for a filter that isn't there.
function M.parts(f)
  if type(f) == "string" then
    return f, "normal", "="
  end
  if type(f) ~= "table" then
    return "", nil, "="
  end
  local name, quality = f.name, f.quality
  if type(name) == "table" then -- a prototype (LuaObjects aren't tables)
    name = name.name
  end
  if type(quality) == "table" then
    quality = quality.name
  end
  if type(name) ~= "string" then
    name = ""
  end
  if type(quality) ~= "string" then
    quality = nil
  end
  return name, quality, f.comparator or "="
end

-- The item's name of a filter, "" for none.
function M.name(f)
  local name = M.parts(f)
  return name
end

-- A filter as the wire has it (`fq`): 0 for no filter, or the normal quality with "=", ["", ""] for any
-- quality, else [quality, comparator]. A filter with a quality and no item is always [quality,
-- comparator], also normal with "=".
function M.wire(f)
  local name, quality, comparator = M.parts(f)
  if name == "" and type(f) == "table" and quality and quality ~= "" then
    return { quality, comparator }
  end
  if name == "" then
    return 0
  end
  quality = quality or ""
  if quality == "" then
    return { "", "" }
  end
  if quality == "normal" and comparator == "=" then
    return 0
  end
  return { quality, comparator }
end

-- A filter as Alt-mode's views have it: the item's name when it is normal with "=", else
-- [name, quality, comparator] ("" for any quality; "" as the name for a quality alone). nil when the
-- slot holds nothing.
function M.view(f)
  local name, quality, comparator = M.parts(f)
  if name == "" and (quality == nil or quality == "") then
    return nil
  end
  if name ~= "" and quality == "normal" and comparator == "=" then
    return name
  end
  return { name, quality or "", comparator }
end

return M
