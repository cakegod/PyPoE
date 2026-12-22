-- Module:PyPoE. One manifest selects immutable tables for all article readers.
local p = {}
local manifest
local function catalog()
    if not manifest then
        manifest = mw.loadData('Module:PyPoE/catalog')
        if manifest.format ~= 1 then error('Unsupported PyPoE data format') end
    end
    return manifest
end

function p.version() return '1' end

local function load(hash)
    return mw.loadData('Module:PyPoE/data/' .. hash)
end

local function dataset(name)
    local entry = catalog().tables[name]
    if entry then return load(entry[1]), entry[4] end
end

-- Shard bounds are inclusive. mw.loadData proxies don't support #parts.
local function find(inline, parts, key)
    if inline then return inline[key] end
    local lo, hi = 1, 1
    while parts[hi] and parts[hi][1] < key do lo, hi = hi + 1, hi * 2 end
    while lo < hi do
        local mid = math.floor((lo + hi) / 2)
        local part = parts[mid]
        if part and part[1] < key then lo = mid + 1 else hi = mid end
    end
    if not parts[lo] then return end
    if type(key) == 'number' and lo > 1 then key = key - parts[lo-1][1] end
    return load(parts[lo][2])[key]
end

-- DAT lists can contain nil slots. ipairs stops at the first one, and neither
-- the length operator nor the iteration order of mw.loadData is reliable here.
local function sortedKeys(list)
    local keys = {}
    for i in pairs(list) do keys[#keys+1] = i end
    table.sort(keys)
    return ipairs(keys)
end

local function mapList(list, transform)
    local result = {}
    for _, i in sortedKeys(list) do result[#result+1] = transform(list[i]) end
    return result
end

local columns = {}
local function lookup(name, id, row)
    local data, build = dataset(name)
    if not data then return end
    local index = tonumber(row)
    if index then
        index = index + 1
    elseif row == nil and id ~= nil then
        index = find(data.ids, data.keyParts, tostring(id))
    end
    if not index or index < 1 or index > data.count or index % 1 ~= 0 then return end
    return find(data.rows, data.parts, index), data, build
end

local function value(name, values, data, build, path)
    -- The manifest pins one schema per table for the lifetime of this reader.
    local offsets = columns[name]
    if not offsets then
        offsets = {}
        for i, key in ipairs(data.fields) do offsets[key] = i end
        columns[name] = offsets
    end
    local field, rest = path:match('^([^.]+)%.(.+)$')
    local index = offsets[field or path]
    local source = index and values[index]
    if not rest or source == nil then return source end
    local link = data.links[field]
    if not link then return end
    local target = catalog().tables[link[1]]
    local function read(ref)
        if not target or target[4] ~= build then return end
        if link[3] ~= '' then
            if target[3] == link[3] then return p.get(link[1], ref, rest) end
        elseif type(ref) == 'number' then
            return p.get(link[1], nil, rest, ref - link[2])
        end
    end
    if type(source) ~= 'table' then return read(source) end
    return mapList(source, read)
end

-- Return zero-based DAT row numbers, never choose between duplicate IDs.
-- An explicit empty string selects the group with no usable ID.
function p.rowsForKey(name, id)
    local data = dataset(name)
    if not data or data.key == '' or id == nil then return {} end
    local matches = data.unindexed and data.unindexed[tostring(id)]
    if matches then
        local rows = {}
        for i, number in ipairs(matches) do rows[i] = number end
        return rows
    end
    local index = find(data.ids, data.keyParts, tostring(id))
    if index and index > 0 then return {index - 1} end
    return {}
end

-- Lua callers receive typed fields, including false and zero.
function p.get(name, id, field, row)
    local values, data, build = lookup(name, id, row)
    if not values then return end
    if field then return value(name, values, data, build, field) end
    local record = {}
    for i, key in ipairs(data.fields) do record[key] = values[i] end
    return record
end

local function display(v)
    if type(v) == 'table' then
        return table.concat(mapList(v, display), ', ')
    end
    if v == nil then return '' end
    return mw.text.nowiki(tostring(v))
end

local function grid(frame, headers)
    local sheet = mw.html.create('table'):addClass('wikitable pypoe-data')
    local tr = sheet:tag('tr')
    for _, name in ipairs(headers) do tr:tag('th'):attr('scope', 'col'):wikitext(name) end
    return sheet, frame:extensionTag{name='templatestyles',args={src='Template:Game data/styles.css'}}
end

local function listTables(frame)
    local tables = catalog().tables
    local sheet, styles = grid(frame, {'Client table', 'Rows', 'Lookup key', 'Build'})
    sheet:addClass('sortable')
    for _, name in sortedKeys(tables) do
        local info = tables[name]
        local tr = sheet:tag('tr')
        tr:tag('th'):attr('scope','row'):wikitext(display(name))
        tr:tag('td'):wikitext(tostring(info[2]))
        tr:tag('td'):wikitext(info[3] ~= '' and display(info[3]) or 'Row')
        tr:tag('td'):wikitext(display(info[4]))
    end
    return styles .. tostring(sheet)
end

function p.main(frame)
    local args = frame.args
    if not (args[1] or args.table or args.view) and frame:getParent() then args = frame:getParent().args end
    if args.view == 'catalog' then return listTables(frame) end
    local name = args.table or args[1]
    if not name and args.view == 'build' then return catalog().build end
    local info = catalog().tables[name]
    if not info then return args.default or '' end
    if args.view == 'build' then return info[4] end
    if args.view == 'count' then return tostring(info[2]) end
    if args.view == 'rows' then return display(p.rowsForKey(name, args.id or args[2])) end
    if args.view == 'fields' then return display(load(info[1]).fields) end
    local values, data, build = lookup(name, args.id or args[2], args.row)
    if not values then return args.default or '' end
    local field = args.field or args[3]
    if field then
        local v = value(name, values, data, build, field)
        if v == nil then return args.default or '' end
        return display(v)
    end
    local sheet, styles = grid(frame, {'Field', 'Value'})
    sheet:tag('caption'):wikitext(display(name) .. ' · ' .. build)
    local keys = data.fields
    if args.fields then keys = mw.text.split(args.fields, ',', true) end
    for _, key in ipairs(keys) do
        key = mw.text.trim(key)
        local v = value(name, values, data, build, key)
        if v ~= nil then
            local tr = sheet:tag('tr')
            tr:tag('th'):attr('scope','row'):wikitext(display(key))
            tr:tag('td'):wikitext(display(v))
        end
    end
    return styles .. tostring(sheet)
end

return p
