-- Load the catalog and each generated data page through the packaged Scribunto reader.
local dir = arg[2] .. '/'
local hashes, cache = {}, {}
mw = {
    loadData = function(name)
        if name == 'Module:PyPoE/catalog' then return dofile(dir .. 'catalog.lua') end
        local hash = assert(name:match('^Module:PyPoE/data/(%x+)$'))
        hashes[hash] = true
        if not cache[hash] then cache[hash] = dofile(dir .. 'data/' .. hash .. '.lua') end
        return cache[hash]
    end,
}
local reader = dofile(arg[1])
local special_binary = dofile(arg[4])
local catalog = mw.loadData('Module:PyPoE/catalog')
local function load(hash) return mw.loadData('Module:PyPoE/data/' .. hash) end
-- Compare actual Lua values with the DAT stream, preserving false, nil,
-- string lengths in bytes and holes in numeric lists.
local function wire(value)
    if value == nil then return '-' end
    if type(value) == 'boolean' then return value and 'T' or 'F' end
    if type(value) == 'string' then return #value .. ':' .. value end
    if type(value) == 'number' then return string.format('#%.17g;', value) end
    local last, parts = 0, {}
    for i in pairs(value) do last = math.max(last, i) end
    for i = 1, last do parts[i] = wire(value[i]) end
    return '[' .. table.concat(parts) .. ']'
end

local expected = assert(io.open(arg[3], 'rb'))
local seen, ambiguous = {}, 0
while true do
    local name = expected:read('*l')
    if not name then break end
    assert(not seen[name], name)
    seen[name] = true
    cache = {}
    local entry = assert(catalog.tables[name], name)
    local header = load(entry[1])
    assert(header.count == entry[2] and header.key == entry[3], name)
    for _, part in ipairs(header.parts or {}) do assert(load(part[2])) end
    for _, part in ipairs(header.keyParts or {}) do assert(load(part[2])) end
    for id, rows in pairs(header.unindexed or {}) do
        assert(reader.get(name, id) == nil)
        local matches = reader.rowsForKey(name, id)
        assert(#matches == #rows)
        for i, index in ipairs(rows) do
            assert(matches[i] == index)
            local actual = reader.get(name, nil, header.key, index)
            assert(tostring(actual or '') == id)
            ambiguous = ambiguous + 1
        end
    end
    local fields = wire(header.fields)
    assert(expected:read(#fields) == fields, name .. ' fields')
    if name == 'mat_table' or name == 'languages' then
        special_binary(name, reader, entry[2], arg[5])
    else
        for i = 0, entry[2] - 1 do
            local row, parts = assert(reader.get(name, nil, nil, i)), {}
            for j, field in ipairs(header.fields) do parts[j] = wire(row[field]) end
            local actual = table.concat(parts)
            assert(expected:read(#actual) == actual, name .. ' row ' .. i)
        end
    end
end
expected:close()
for name in pairs(catalog.tables) do assert(seen[name], name) end
local count = 0
for _ in pairs(hashes) do count = count + 1 end
assert(count == 2130 and ambiguous == 5402)

local get = reader.get
assert(get('languages', '1', 'NativeName') == 'Français')
assert(get('languages', '10', 'Locale') == 'ja-JP')
assert(get('WeaponTypes', '2216', 'BaseItemType.Name') == 'Crude Bow')
assert(get('WeaponTypes', '2216', 'DamageMin') == 6 and get('WeaponTypes', '2216', 'DamageMax') == 9)
assert(get('Mods', 'Strength1', 'Stat1.Id') == 'additional_strength')
assert(get('WorldAreas', 'G1_5', 'Connections.Id')[1] == 'G1_4')
assert(get('WorldAreas', 'G1_5', 'IsTown') == false)
assert(get('PassiveSkills', 'RedDivinityNotable', 'Name') == 'Divine Power')
assert(get('GemTags', 'cold', 'LocalLevelStat.Id') == 'cold_spell_skill_gem_level_+')
assert(get('HeistDoors', 'CounterThaumaturgeDoorIn', 'Id') == nil)
assert(get('HeistDoors', nil, 'Id', 10) == 'CounterThaumaturgeDoorIn')
