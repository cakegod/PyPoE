-- Run the real Module:Skill progression entry point with stubbed Scribunto and Cargo.
local labels = setmetatable({stat_id = 'id', stat_value = 'value'}, {__index = function(_, key) return key end})
local function split(text, sep)
    local result = {}
    while true do
        local from, to = text:find(sep, 1, true)
        if not from then
            result[#result+1] = text
            return result
        end
        result[#result+1] = text:sub(1, from-1)
        text = text:sub(to+1)
    end
end

local nodes = {}
local function html(tag, parent)
    return setmetatable({name = tag, children = {}, parent = parent}, nodes)
end
nodes.__index = nodes
function nodes:tag(name)
    local node = html(name, self)
    self:node(node)
    return node
end
function nodes:node(node)
    self.children[#self.children+1] = node
    return self
end
function nodes:wikitext(value) return self:node(tostring(value)) end
function nodes:addClass() return self end
function nodes:attr() return self end
function nodes:done() return self.parent end
function nodes:__tostring()
    local children = {}
    for i, child in ipairs(self.children) do children[i] = tostring(child) end
    return '<' .. self.name .. '>' .. table.concat(children) .. '</' .. self.name .. '>'
end

local game = {
    units = {seconds = {short_lower = 's'}},
    constants = {skill = {cost_types = {ManaPerMinute = {long_upper = 'Mana/min'}, Mana = {long_lower = 'mana'}, Life = {long_lower = 'life'}}}},
}
local config = {
    wrappers = {},
    i18n = {
        files = {skill_icon = '%s', skill_screenshot = '%s'},
        parameters = {
            skill = labels,
            progression = setmetatable({column = 'c'}, getmetatable(labels)),
        },
        progression = labels,
        infobox = labels,
        categories = {broken_progression_table = 'Broken progression'},
        errors = {progression = {argument_unspecified = 'Missing %s'}},
    },
}
_G.mw = {
    loadData = function(name)
        if name == 'Module:Game' then return game end
        assert(name == 'Module:Skill/config')
        return config
    end,
    language = {getContentLanguage = function() return {} end},
    html = {create = html},
    text = {trim = function(value) return (value:gsub('^%s*(.-)%s*$', '%1')) end},
    title = {new = function() return {exists = false} end, getCurrentTitle = function() return {fullText = 'Falling Thunder'} end},
    logObject = function() end,
}
package.preload.strict = function() end
package.preload['Module:Util'] = function()
    return {
        cast = {
            table = function(input, options)
                if type(input) == 'table' then return input end
                local values = {}
                for part in (input or ''):gmatch('[^,]+') do
                    local value = mw.text.trim(part)
                    if options and options.callback then value = options.callback(value) end
                    values[#values+1] = value
                end
                return values
            end,
            number = tonumber,
            text = tostring,
            boolean = function(value) return value == true or value == 'True' end,
        },
        html = {
            abbr = function(_, header) return header end,
            table_cell = function() return '<td>NA</td>' end,
            format_value = function(_, value)
                if value.min == value.max then return tostring(value.min) end
                return value.min .. '-' .. value.max
            end,
        },
        string = {split = split},
        misc = {
            maybe_sandbox = function() return false end,
            add_category = function(cats)
                return type(cats) == 'table' and table.concat(cats) or cats
            end,
            invoker_factory = function(func) return func end,
        },
    }
end

local stat_id = 'energy_generated_+%'
local stat_queries = 0
local highest_level = 3
local stored_quality = nil
local rows = {
    {level = '3', id = stat_id, value = '-9'},
    {level = '2', id = stat_id, value = '0'},
}
local progression = {
    {level = '0'},
    {level = '1'},
    {level = '2', stat_text = '0% increased Energy gained'},
    {level = '3', stat_text = '-9% increased Energy gained'},
}
package.preload['Module:Cargo'] = function()
    return {
        declare_factory = function() end,
        store = function(row)
            if not stored_quality then error('progression must not store data') end
            stored_quality[#stored_quality+1] = {row._table, row.set_id, row.id, row.value, row.stat_text}
        end,
        query = function(tables, fields, query)
            if tables[1] == 'skill' then return {{_pageID = '42'}} end
            if tables[1] == 'skill_levels' then return progression end
            assert(tables[1] == 'skill_stats_per_level')
            assert(table.concat(fields, ',') == 'level,id,value')
            assert(query.where == "_pageID=42 AND level > 0 AND level <= " .. highest_level .. " AND id IN ('" .. stat_id .. "')")
            assert(query.limit == highest_level + 1)
            stat_queries = stat_queries + 1
            return rows
        end,
    }
end

local skill = dofile(arg[1])
assert(loadfile(arg[2])) -- compile the entire Item module
local art = {gem_format='3', gem_effect_id='Variant', gem_level_count='20'}
local box = html('span')
local attrs = {}
box.attr = function(self, key, value) attrs[key] = value; return self end
mw.title.makeTitle = function(namespace, name)
    assert(namespace == 6)
    return {prefixedText='File:' .. name, file={exists=name == 'Thunder.png'}}
end
for _, cover in ipairs({'Missing.png', 'Thunder.png|x', '[[Other]].png'}) do
    art.skill_card_cover = cover
    skill.decorate_gem(box, art)
    assert(not art._has_gem_cover and #box.children == 0)
end
art.skill_card_cover = 'Thunder.png'
skill.decorate_gem(box, art)
assert(art._has_gem_cover and tostring(box):find('[[File:Thunder.png|360px|link=|alt=]]', 1, true))
assert(attrs['data-gem-format']=='3' and attrs['data-gem-effect-id']=='Variant' and attrs['data-gem-level-count']=='20')
local function args(overrides)
    local base = {page = 'Cast on Critical', c1_header = 'Energy', c1_abbr = 'Energy', c1_pattern_value = '%d%%'}
    for key, value in pairs(overrides) do base[key] = value end
    return base
end
local pattern = '(-?%d+)%% increased Energy gained'
local old = skill.progression(args{c1_pattern_extract = pattern})
assert(stat_queries == 0)
assert(old:find('<td>1</td><td>NA</td>', 1, true))
assert(old:find('<td>2</td><td>0%</td>', 1, true))
assert(old:find('<td>3</td><td>-9%</td>', 1, true))
assert(skill.progression(args{c1_stat_id = stat_id}) == old)
assert(stat_queries == 1)
progression[3].stat_text = 'Wording changed'
assert(skill.progression(args{c1_stat_id = stat_id}) == old)
local mixed = skill.progression(args{
    c1_stat_id = stat_id,
    c2_header = 'Legacy', c2_abbr = 'Legacy', c2_pattern_extract = pattern, c2_pattern_value = '%d%%',
})
assert(mixed:find('<td>2</td><td>0%</td><td>NA</td>', 1, true))
assert(mixed:find('<td>3</td><td>-9%</td><td>-9%</td>', 1, true))
assert(stat_queries == 3)

local function fails(options, message)
    local ok, err = pcall(skill.progression, args(options))
    assert(not ok and err:find(message, 1, true), tostring(err))
end
fails({c1_stat_id = stat_id, c1_pattern_extract = pattern}, 'cannot be combined')
fails({c1_stat_id = "bad'id"}, 'Invalid skill stat ID')
assert(stat_queries == 3)
rows[3] = {level = '3', id = stat_id, value = '9'}
fails({c1_stat_id = stat_id}, 'Duplicate stored skill stat')
rows = {}
assert(skill.progression(args{c1_stat_id = stat_id}):find('Broken progression', 1, true))


local old_export = {
    test = true, skill_id = 'FallingThunderPlayer', max_level = '2',
    level1 = 'True', level1_damage_multiplier = '140',
    level2 = 'True', level2_damage_multiplier = '154',
}
local rendered = skill.process_skill_data(old_export)
assert(rendered:find('[[Falling Thunder|FallingThunderPlayer]]', 1, true))
for _, args in ipairs({{test = true}, {test = true, skill_id = ''}}) do
    local unnamed = skill.process_skill_data(args)
    assert(not unnamed:find('[[Falling Thunder|', 1, true))
end
assert(old_export.max_level == 2)
local invalid_cap = {test = true, skill_id = 'Missing', max_level = '99'}
skill.process_skill_data(invalid_cap)
assert(invalid_cap.max_level == 0)

local packed = {
    test = true, skill_id = 'FallingThunderPlayer', gem_format = '1',
    gem_levels = 'level; level_requirement; damage_multiplier\n1; 0; 140\n2; ; 154',
    gem_stats = 'level; slot; stat; value\n0; 1; known_+%; 0\n2; 1; another; -9',
    level2_stat_text = '[[Linked|word]]; not read as a table cell',
}
assert(skill.process_skill_data(packed) == skill.process_skill_data{
    test = true, skill_id = 'FallingThunderPlayer', level1 = 'True', level2 = 'True',
    level1_level_requirement = '0', level1_damage_multiplier = '140', level2_damage_multiplier = '154',
    static_stat1_id = 'known_+%', static_stat1_value = '0', level2_stat1_id = 'another', level2_stat1_value = '-9',
    level2_stat_text = packed.level2_stat_text,
})
assert(packed.skill_levels[1].level_requirement == 0 and packed.skill_levels[2].level_requirement == nil)
assert(packed.skill_levels[2].stats[1].value == -9 and packed.skill_levels[0].stats[1].id == 'known_+%')
local function invalid_compact(args, message)
    args.test, args.gem_format = true, '1'
    local ok, err = pcall(skill.process_skill_data, args)
    assert(not ok and err:find(message, 1, true), tostring(err))
end
invalid_compact({gem_levels = 'level; level_requirement\n2; 0'}, 'expected level 1')
invalid_compact({gem_levels = 'level; stat_text\n1; 0'}, 'Invalid gem_levels column')
invalid_compact({gem_levels = 'level; cost_amounts\n1; 1,'}, 'Invalid cost_amounts at level 1')
invalid_compact({gem_levels = 'level; damage_multiplier\n1; 140', level1_damage_multiplier = '0'}, 'Duplicate gem field')
invalid_compact({gem_stats = 'level; slot; stat; value\n4; 1; some_stat; 0'}, 'Unknown gem_stats level')

local function project_extra(args)
    args.test = true
    stored_quality = {}
    skill.process_skill_data(args)
    local quality_row, stat_row = stored_quality[1], stored_quality[2]
    local quality = args.skill_quality[1]
    assert(#stored_quality == 2 and quality_row[2] == 1 and quality_row[5] == 'Extra<br>quality text')
    assert(stat_row[3] == 'quality_bonus' and stat_row[4] == 0)
    assert(quality.stats[1].id == 'quality_bonus' and quality.stats[1].value == 0)
    assert(args.skill_levels[0].spirit_reservation_flat == 100)
    assert(args.skill_levels[1].stat_text == '[[Energy|energy]]; includes a semicolon')
    stored_quality = nil
end
project_extra{
    gem_format = '2', gem_levels = 'level\n1',
    gem_static = 'field; value\nspirit_reservation_flat; 100',
    gem_quality_stats = 'type; slot; stat; value\n1; 1; quality_bonus; 0',
    gem_level_text = 'level; text\n1; [[Energy|energy]]; includes a semicolon',
    quality_type1_stat_text = 'Extra<br>\n        quality text',
}
project_extra{
    level1 = 'True', static_spirit_reservation_flat = '100',
    quality_type1_stat1_id = 'quality_bonus', quality_type1_stat1_value = '0',
    level1_stat_text = '[[Energy|energy]]; includes a semicolon',
    quality_type1_stat_text = 'Extra<br>quality text',
}
invalid_compact({gem_static = 'field; value\nspirit_reservation_flat; unknown'}, 'Invalid gem_static row')
invalid_compact({gem_static = 'field; value\nstat_text; 1'}, 'Invalid gem_static row')
invalid_compact({gem_quality_stats = 'type; slot; stat; value\n1; 1; some_stat; 0', quality_type1_stat1_id = 'other'}, 'Duplicate gem field')
invalid_compact({gem_level_text = 'level; text\n2; unknown level'}, 'Invalid gem_level_text row')

local grouped = {
    test = true, gem_format = '2', skill_id = 'FallingThunderPlayer',
    gem_levels = 'level\n1\n2',
    gem_stats = 'stat_id\nlevel;slot;value\nflag\nstatic;1;0\ncold\n1;1;-3\n2;2;4\nfire\n2;1;8',
}
assert(skill.process_skill_data(grouped) == skill.process_skill_data{
    test = true, gem_format = '2', skill_id = grouped.skill_id, gem_levels = grouped.gem_levels,
    gem_stats = 'level; slot; stat; value\n0;1;flag;0\n1;1;cold;-3\n2;1;fire;8\n2;2;cold;4',
})
assert(grouped.skill_levels[0].stats[1].value == 0)
assert(grouped.skill_levels[1].stats[1].value == -3)
assert(grouped.skill_levels[2].stats[2].id == 'cold' and grouped.skill_levels[2].stats[2].value == 4)
local header = 'stat_id\nlevel;slot;value\n'
invalid_compact({gem_stats = header .. 'static;1;0'}, 'Invalid gem_stats row')
invalid_compact({gem_stats = header .. 'flag\n2;1;0'}, 'Unknown gem_stats level')
invalid_compact({gem_stats = header .. 'flag\nother\nstatic;1;1'}, 'Empty gem_stats group')
invalid_compact({gem_stats = header .. 'a\nstatic;1;0\nb\nstatic;1;3'}, 'Duplicate gem field')

-- Run the non-preview path and capture full Cargo rows before the module
-- mutates its temporary tables. Never permit a partial write on a bad edit.
config.i18n.templates = {cargo_attach = 'Attach %s'}
mw.getCurrentFrame = function() return {expandTemplate = function() end} end
local writes = {}
require('Module:Cargo').store = function(row)
    local copy = {}
    for key, value in pairs(row) do
        copy[key] = type(value) == 'table' and table.concat(value, ',') or value
    end
    writes[#writes+1] = copy
end
local function reject(fields, message)
    fields.gem_format = fields.gem_format or '3'
    fields.quality_type1_stat_text = 'Must not be stored'
    local ok, err = pcall(skill.process_skill_data, fields)
    assert(not ok and err:find(message, 1, true), tostring(err))
    assert(#writes == 0)
end
local flat_header = 'level;slot;value;stat_id\n'
reject({gem_format = '4', _gem_tables_expanded = 'true'}, 'Unsupported gem_format')
reject({gem_format = '2', gem_stats = 'level;slot;stat;value\n0;1;a;0\n0;3;b;1'}, 'Missing stat slot')
reject({gem_static = 'field;value\ncost_types;Bogus'}, 'unknown cost type')
reject({gem_format = '2', gem_level_count = '1'}, 'requires gem_format')
reject({gem_stats = flat_header .. 'static;1;0.5;flag'}, 'integer stat value')
reject({gem_static = 'field;value\ncost_amounts;1,0.5'}, 'gem_static row 1')
reject({gem_level_count = '1', gem_levels = 'level;field;value\n1;level_requirement;1.4'}, 'gem_levels row 1')
reject({gem_level_count = '201'}, 'gem_level_count')
reject({gem_fixed_level = '8'}, 'gem_fixed_level')
reject({gem_fixed_level = '8', gem_level_count = '2'}, 'gem_fixed_level')
reject({gem_fixed_level = '8', gem_level_count = '1', gem_min_level = '2'}, 'gem_fixed_level')
reject({gem_fixed_level = '8', gem_level_count = '1', gem_levels = 'level;field;value\n1;duration;1'}, 'unknown level 1')
reject({gem_levels = 'level;field;value\n1;duration;1'}, 'gem_levels row 1')
reject({gem_static = 'field;value\nduration;0\nduration;1'}, 'gem_static row 2')
reject({gem_level_count = '1', gem_stats = flat_header .. '1;1;0;a\n1;3;1;b'}, 'expected slot 2, found 3')
reject({gem_stats = flat_header .. 'static;1;0;a\nstatic;2;1;a'}, 'duplicate stat')
reject({gem_stats = flat_header .. 'static;1;0;a\nstatic;1;1;b'}, 'duplicate slot')
reject({gem_stats = flat_header .. 'static;1;0x42;a'}, 'gem_stats row 1')
reject({gem_stats = flat_header .. 'static;1;0;'}, 'missing cell')
reject({gem_level_count = '2', level1 = 'True'}, 'legacy field')
reject({gem_quality_stats = 'quality_type;slot;value;stat_id\n1;2;1;a'}, 'expected slot 1')
reject({gem_level_text = 'level;text\nlevel;text'}, 'gem_level_text row 1')

local function compare_storage(a,b)
    writes = {}
    local old = skill.process_skill_data(a)
    local previous = writes
    writes = {}
    assert(skill.process_skill_data(b) == old)
    assert(#previous > 0 and #previous == #writes)
    for i, row in ipairs(writes) do
        for k,v in pairs(row) do assert(previous[i][k] == v, k) end
        for k,v in pairs(previous[i]) do assert(row[k] == v, k) end
    end
end
compare_storage({
    gem_format = '2', gem_levels = 'level;duration;cost_amounts\n1;0;7,0\n2;;',
    gem_static = 'field;value\ncost_types;Mana,Life',
    gem_stats = 'level;slot;stat;value\n0;1;flag;0\n1;1;a;5\n1;2;b;-3',
    gem_level_text = 'level;text\n1;A<br> sentence; literal<br>',
    gem_quality_stats = 'type;slot;stat;value\n1;1;bonus;0',
}, {
    gem_format = '3', gem_level_count = '2', gem_levels = 'level;field;value\n1;duration;0\n1;cost_amounts;7,0',
    gem_static = 'field;value\ncost_types;Mana,Life',
    gem_stats = flat_header .. '1;2;-3;b\nstatic;1;0;flag\n1;1;5;a',
    gem_level_text = 'level;text\n1;A<br> sentence; literal<br>',
    gem_quality_stats = 'quality_type;slot;value;stat_id\n1;1;0;bonus',
})
assert(writes[2].id == 'bonus' and writes[2].value == 0)
assert(writes[3].cost_amounts == '7,0' and writes[3].duration == 0)

-- Skill stores its own HTML before Item renders the tooltip. The minimum
-- changes the displayed range, never the underlying level or Cargo rows.
local function check_cost(fields, expected)
    writes = {}
    local rendered = skill.process_skill_data(fields)
    local saved = writes[#writes]
    assert(saved._table == 'skill' and saved.html == rendered)
    assert(saved.html:find('<th>cost</th><td>' .. expected .. ' mana</td>', 1, true), saved.html)
    return saved.html
end
local mana = 'field;value\ncost_types;Mana'
local function scalable(min, cost)
    return {
        gem_format = '3', gem_level_count = '3', gem_min_level = min,
        gem_static = mana,
        gem_levels = 'level;field;value\n1;cost_amounts;5\n2;cost_amounts;' .. (cost or 17) .. '\n3;cost_amounts;29',
    }
end
local tiered = scalable('2')
for _, multiplier in ipairs({'90', '100', '110'}) do
    local support = scalable('2')
    support.class_id = 'Support Skill Gem'
    support.reservation_multiplier = multiplier
    local text = skill.process_skill_data(support)
    if multiplier == '100' then
        assert(not text:find('reservation_multiplier', 1, true))
    else
        assert(text:find('<th>reservation_multiplier</th><td>' .. multiplier .. '%</td>', 1, true))
    end
end
tiered.gem_levels = tiered.gem_levels .. '\n1;level_requirement;0\n2;level_requirement;13\n3;level_requirement;21'
local saved = check_cost(tiered, '17-29')
assert(saved:find('<th>level_requirement</th><td>13-21</td>', 1, true), saved)
for i, cost in ipairs({5, 17, 29}) do
    assert(tiered.skill_levels[i].cost_Mana == cost)
    assert(writes[i]._table == 'skill_levels' and writes[i].level == i and tonumber(writes[i].cost_amounts) == cost)
end
check_cost(scalable(), '5-29')
check_cost(scalable('3'), '29')
check_cost(scalable('2', 0), '0-29')
check_cost({
    gem_format = '3', gem_level_count = '3', gem_min_level = '2',
    gem_static = mana .. '\ncost_amounts;0',
}, '0')
for _, min in ipairs({'0', '1', '1.5', '4', 'bad'}) do check_cost(scalable(min), '5-29') end
local capped = scalable('3')
capped.max_level = '2'
check_cost(capped, '5-17')
check_cost({
    gem_format = '2', gem_min_level = '2', gem_static = mana,
    gem_levels = 'level;cost_amounts\n1;5\n2;17\n3;29',
}, '5-29')

local fixed = {
    gem_format = '3', gem_level_count = '1', gem_fixed_level = '14',
    gem_static = mana,
    gem_levels = 'level;field;value\n14;level_requirement;58\n14;cost_amounts;30',
    gem_stats = flat_header .. '14;1;123;flag',
}
check_cost(fixed, '30')
assert(fixed.max_level == 14 and not fixed.skill_levels[1])
assert(fixed.skill_levels[14].level_requirement == 58)
assert(writes[1].level == 14 and writes[2].level == 14)
skill.decorate_gem(box, fixed)
assert(attrs['data-gem-fixed-level'] == '14')

highest_level = 14
progression = {{level = '14'}, {level = '0'}}
rows = {{level = '14', id = stat_id, value = '123'}}
local single = skill.progression(args{c1_stat_id = stat_id})
assert(single:find('<td>14</td><td>123%</td>', 1, true))
assert(not single:find('<td>1</td>', 1, true))
