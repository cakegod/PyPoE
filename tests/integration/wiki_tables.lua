-- Load the catalog and each generated data page through the packaged Scribunto reader.
local dir = arg[2] .. '/'
local hashes = {}
mw = {
    loadData = function(name)
        if name == 'Module:PyPoE/catalog' then return dofile(dir .. 'catalog.lua') end
        local hash = assert(name:match('^Module:PyPoE/data/(%x+)$'))
        hashes[hash] = true
        return dofile(dir .. 'data/' .. hash .. '.lua')
    end,
}
local reader = dofile(arg[1])
local catalog = mw.loadData('Module:PyPoE/catalog')
local function load(hash) return mw.loadData('Module:PyPoE/data/' .. hash) end
for name, entry in pairs(catalog.tables) do
    local header = load(entry[1])
    assert(header.count == entry[2] and header.key == entry[3], name)
    for _, part in ipairs(header.parts or {}) do assert(load(part[2])) end
    for _, part in ipairs(header.keyParts or {}) do assert(load(part[2])) end
end
local count = 0
for _ in pairs(hashes) do count = count + 1 end
assert(count == 1836)

local get = reader.get
assert(get('WeaponTypes', '2216', 'BaseItemType.Name') == 'Crude Bow')
assert(get('WeaponTypes', '2216', 'DamageMin') == 6 and get('WeaponTypes', '2216', 'DamageMax') == 9)
assert(get('Mods', 'Strength1', 'Stat1.Id') == 'additional_strength')
assert(get('WorldAreas', 'G1_5', 'Connections.Id')[1] == 'G1_4')
assert(get('WorldAreas', 'G1_5', 'IsTown') == false)
assert(get('PassiveSkills', 'RedDivinityNotable', 'Name') == 'Divine Power')
assert(get('GemTags', 'cold', 'LocalLevelStat.Id') == 'cold_spell_skill_gem_level_+')
assert(get('HeistDoors', 'CounterThaumaturgeDoorIn', 'Id') == nil)
assert(get('HeistDoors', nil, 'Id', 10) == 'CounterThaumaturgeDoorIn')
