-- Validate the actual data returned to Scribunto, including one-based lookups.
local modules = {}
for _, path in ipairs(arg) do
    local name = assert(path:match('lua_module_(%w[%w_]*)%.lua$'))
    modules[name] = assert(dofile(path))
end
local function find(rows, id)
    for _, row in ipairs(rows) do
        if row.id == id then return row end
    end
    error('Missing ' .. id)
end

for _, stats in ipairs({modules.character_stats, modules.monster_stats}) do
    local regen = find(stats, 'energy_shield_recharge_rate_per_minute_%')
    assert(regen.value == 750 and regen.stat_text == '12.5% of maximum Energy Shield Recharged per second')
end
assert(modules.minimap_icons[modules.minimap_icons_lookup.Portal].id == 'Portal')
local physical = modules.keywords[modules.keywords_lookup.Physical]
assert(physical.title == 'Physical Damage' and physical.desc:find('%[Armour%]'))
assert(modules.tags.fire.name == 'Fire')
assert(modules.gem_tags.tags[modules.gem_tags.lookup.Cold].id == 2)

local zombie = find(modules.monster_types, 'EliteZombie')
assert(table.concat(zombie.monster_resistance_ids, ',') == 'MinorColdResist,MinorFireResist')
local resistance = find(modules.monster_resistances, 'MinorColdResist')
assert(resistance.cold1[1] == 30 and resistance.cold4[4] == 45 and resistance.cold5[4] == 76)
local stats = modules.monster_base_stats[67]
assert(stats.level == 67 and stats.life == 7646 and stats.summon_life == 6708)
local maps = modules.monster_map_multipliers
assert(maps[1].level == 1 and maps[1].life == nil and maps[1].boss_life == 0)
assert(maps[66].level == 66 and maps[66].life == 0 and maps[66].boss_life == 0)
local pack = modules.monster_packs['expedition-kalguur-dungeon-faction1-elite1']
assert(pack.min_count == 2 and pack.max_count == 4 and pack.boss_count == 1)
assert(pack.boss_monsters[1].monster_id == 'Metadata/Monsters/LeagueExpeditionNew/BoneCultist/ExpeditionBoneCultist')
assert(pack.areas[1].area_id == 'ExpeditionSubArea_Kalguur_Act3')
assert(pack.areas[2].area_id == 'ExpeditionSubArea_Kalguur')
assert(pack.additional_monsters[1].count == 1)

local missing, unpaired = 0, 0
for _, row in pairs(modules.monster_packs) do
    missing = missing + #(row.unresolved_monsters or {})
    if row.unpaired_additional_counts then
        assert(#row.unpaired_additional_counts ~= #row.additional_monsters)
        for _, entry in ipairs(row.additional_monsters) do assert(entry.count == nil) end
        unpaired = unpaired + 1
    end
end
assert(missing == 31 and unpaired == 8)
local absent = modules.monster_packs['G3-whiptonguechimeral'].unresolved_monsters[1]
assert(absent.entry_id == '109' and absent.weight == 100)
assert(modules.keywords[modules.keywords_lookup.Hit].default == 'Hit')
assert(modules.keywords[modules.keywords_lookup.Surpassing].default == 'Surpassing chance')
