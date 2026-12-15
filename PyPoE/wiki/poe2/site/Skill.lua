-------------------------------------------------------------------------------
--
--                              Module:Skill
--
-- This module implements Template:Skill and Template:Skill progression
-------------------------------------------------------------------------------

require('strict')
local m_util = require('Module:Util')
local m_cargo = require('Module:Cargo')

-- Should we use the sandbox version of our submodules?
local use_sandbox = m_util.misc.maybe_sandbox('Skill')

local m_game = use_sandbox and mw.loadData('Module:Game/sandbox') or mw.loadData('Module:Game')

-- The cfg table contains all localisable strings and configuration, to make it
-- easier to port this module to another wiki.
local cfg = use_sandbox and mw.loadData('Module:Skill/config/sandbox') or mw.loadData('Module:Skill/config')

local mwlanguage = mw.language.getContentLanguage()

local i18n = cfg.i18n
local tables = {}
local data = {}

-- ----------------------------------------------------------------------------
-- Helper functions
-- ----------------------------------------------------------------------------
local h = {}

function h.map_to_arg(tpl_args, properties, prefix_in, map, level, set_name, set_id)
    if map.fields then
        for key, row in pairs(map.fields) do
            if row.name then
                local val = tpl_args[prefix_in .. row.name]
                if row.func ~= nil then
                    val = row.func(tpl_args, val)
                end
                if val == nil and row.default ~= nil then
                    val = row.default
                end
                if val ~= nil then
                    if level ~= nil then
                        if set_name then
                            tpl_args.skill_levels[level][set_name] = tpl_args.skill_levels[level][set_name] or {}
                            tpl_args.skill_levels[level][set_name][set_id] = tpl_args.skill_levels[level][set_name][set_id] or {}
                            tpl_args.skill_levels[level][set_name][set_id][key] = val
                        else
                            tpl_args.skill_levels[level][key] = val
                        end

                        -- Nuke variables since they're remapped to skill_levels
                        tpl_args[prefix_in .. row.name] = nil
                    else
                        if set_name then
                            tpl_args[set_name] = tpl_args[set_name] or {}
                            tpl_args[set_name][set_id] = tpl_args[set_name][set_id] or {}
                            tpl_args[set_name][set_id][key] = val

                            -- Nuke variables since they're remapped to [set_name]
                            tpl_args[prefix_in .. row.name] = nil
                        else
                            tpl_args[key] = val
                        end
                    end
                    properties[row.field] = val

                    -- Deprecated parameters
                    if val and row.deprecated then
                        tpl_args._flags.has_deprecated_skill_parameters = true
                        if tpl_args.test then -- Log when testing
                            tpl_args.deprecated_parameters = tpl_args.deprecated_parameters or {}
                            tpl_args.deprecated_parameters[#tpl_args.deprecated_parameters+1] = {row.name, val}
                        end
                    end
                end
            end
        end
    end
end

function h.expand_costs_data(tpl_args, skill_levels)
    --[[
    Expand costs data so that each cost type has its own column with amounts
    Assumptions:
      Cost types are always static
      Cost amounts can either be static or leveled, but not both
    --]]
    if skill_levels[0] then
        local cost_types = m_util.cast.table(skill_levels[0].cost_types)
        if #cost_types > 0 then
            for _, level_data in pairs(skill_levels) do
                if type(level_data) == 'table' and level_data.cost_amounts then
                    local cost_amounts = m_util.cast.table(level_data.cost_amounts, {callback = m_util.cast.number})
                    for i=1, #cost_types do
                        local type = cost_types[i]
                        local amount = cost_amounts[i]
                        if amount then
                            level_data['cost_' .. type] = amount
                        end
                    end
                end
            end
        end
    end
end

function h.stats(tpl_args, prefix_in, level)
    for i=1, math.huge do -- repeat until no more stats are found
        local stat_prefix = string.format('%s%s%d_', prefix_in, i18n.parameters.skill.stat, i) -- level<level>_stat<i>_
        local stat = {
            id = tpl_args[stat_prefix .. tables.skill_stats_per_level.fields.id.name], --level<level>_stat<i>_id
            value = tpl_args[stat_prefix .. tables.skill_stats_per_level.fields.value.name], --level<level>_stat<i>_value
        }
        if stat.id == nil or stat.value == nil then
            break
        end
        local properties = {
            _table = tables.skill_stats_per_level.table,
            [tables.skill_stats_per_level.fields.level.field] = level,
        }
        h.map_to_arg(tpl_args, properties, stat_prefix, tables.skill_stats_per_level, level, 'stats', i)
        tpl_args.skill_levels.has_stats = true
        if not tpl_args.test then
            m_cargo.store(properties)
        end
    end
end

function h.int_value_or_na(tpl_args, tblrow, value, tmap)
    value = tonumber(value)
    if value == nil then
        tblrow:node(m_util.html.table_cell('na'))
    else
        -- value = mwlanguage:formatNum(value) -- Removed for now. lang:formatNum() returns a string, which causes issues for formatting
        if tmap.divisor then
            value = value / tmap.divisor
        end
        if tmap.fmt ~= nil then
            if type(tmap.fmt) == 'string' then
                value = string.format(tmap.fmt, value)
            elseif type(tmap.fmt) == 'function' then
                value = string.format(tmap.fmt(tpl_args) or '%s', value)
            end
        end
        tblrow
            :tag('td')
                :wikitext(value)
                :done()
    end
end

h.cast = {}
function h.cast.wrap(func)
    return function(tpl_args, value)
        if value == nil then
            return nil
        end
        return func(value)
    end
end

h.display = {}
h.display.factory = {}
function h.display.factory.value(args)
    return function (tpl_args)
        args.fmt = args.fmt or tables.static.fields[args.key].fmt
        local value = tpl_args[args.key]
        if args.fmt and value then
            return string.format(args.fmt, value)
        else
            return value
        end
    end
end

function h.display.factory.range_value(args)
    return function (tpl_args)
        local value = {}
        local static = tpl_args.skill_levels[0] or {}
        local first_level = tpl_args._flat_gem and tpl_args._gem_min_level or 1
        local first = tpl_args.skill_levels[first_level] or {}
        local last = tpl_args.skill_levels[tpl_args.max_level] or {}
        if args.set_name and args.set_id then
            local function field(row)
                local group = row[args.set_name]
                local set = group and group[args.set_id]
                return set and set[args.key]
            end
            value.min = field(static) or field(first)
            value.max = field(static) or field(last)
        else
            value.min = static[args.key]
            if value.min == nil or type(value.min) == 'table' and #value.min == 0 then
                value.min = first[args.key]
            end
            value.max = static[args.key]
            if value.max == nil or type(value.max) == 'table' and #value.max == 0 then
                value.max = last[args.key]
            end
            if type(value.min) == 'table' and type(value.max) == 'table' and args.key_index then
                value.min = value.min[args.key_index]
                value.max = value.max[args.key_index]
            end
        end
        if value.min == nil or value.max == nil then
            -- property not set for this skill
            return nil
        end
        local map = args.map or tables.progression
        local options = {
            fmt=args.fmt or map.fields[args.key] and map.fields[args.key].fmt,
            color=false,
        }
        if type(value.min) == 'table' and type(value.max) == 'table' then
            local formatted_values = {}
            for i=1, #value.min do
                formatted_values[i] = m_util.html.format_value(tpl_args, {min = value.min[i], max = value.max[i]}, options)
            end
            return formatted_values
        end
        return m_util.html.format_value(tpl_args, value, options)
    end
end

function h.display.factory.radius(args)
    return function (tpl_args)
        local radius = tpl_args['radius' .. args.key]
        if radius == nil then
            return
        end
        local description = tpl_args[string.format('radius%s_description', args.key)]
        if description then
            return m_util.html.abbr(radius, description)
        else
            return radius
        end
    end
end

function h.query_skill(tpl_args)
    local fields = {
        'skill._pageID=_pageID',
    }
    local query = {
        groupBy = 'skill._pageID',
    }
    local results = {}
    local search_param
    if tpl_args.skill_id then -- Query by skill id
        query.where = string.format('skill_id="%s"', tpl_args.skill_id)
        search_param = 'skill_id'
    else -- Query by page name
        local page = tpl_args.page or mw.title.getCurrentTitle().prefixedText
        query.where = string.format('_pageName="%s"', page)
        search_param = 'page'
    end
    results = m_cargo.query({tables.static.table}, fields, query)
    if #results == 0 then
        -- No results found
        error(string.format(i18n.errors.validate_skill.no_results_found, search_param, tpl_args[search_param]))
    elseif #results > 1 then
        -- More than one result found
        error(string.format(i18n.errors.validate_skill.many_results_found, search_param, tpl_args[search_param]))
    end
    return results[1]
end

-- ----------------------------------------------------------------------------
-- Cargo tables
-- ----------------------------------------------------------------------------

tables.static = {
    table = 'skill',
    fields = {
        -- GrantedEffects.dat
        skill_id = {
            name = i18n.parameters.skill.skill_id,
            field = 'skill_id',
            type = 'String',
            func = nil,
        },
        -- Active Skills.dat
        cast_time = {
            name = i18n.parameters.skill.cast_time,
            field = 'cast_time',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%.2f ' .. m_game.units.seconds.short_lower,
        },
        gem_description = {
            name = i18n.parameters.skill.gem_description,
            field = 'description',
            type = 'Text',
            func = nil,
        },
        active_skill_name = {
            name = i18n.parameters.skill.active_skill_name,
            field = 'active_skill_name',
            type = 'String',
            func = nil,
        },
        skill_icon = {
            name = i18n.parameters.skill.skill_icon,
            field = 'skill_icon',
            type = 'Page',
            func = function(tpl_args, value)
                if value then
                    value = string.format(i18n.files.skill_icon, value)
                elseif tpl_args.active_skill_name then
                    value = string.format(i18n.files.skill_icon, tpl_args.active_skill_name)
                else
                    value = nil
                end
                return value
            end,
        },
        item_class_id_restriction = {
            name = i18n.parameters.skill.item_class_id_restriction,
            field = 'item_class_id_restriction',
            type = 'List (,) of String',
            func = function(tpl_args, value)
                if value == nil then
                    return nil
                end
                value = m_util.string.split(value, ', ')
                for _, v in ipairs(value) do
                    if m_game.constants.item.classes[v] == nil then
                        error(string.format(i18n.errors.skill.invalid_item_class_id, v))
                    end
                end
                return value
            end,
        },
        item_class_restriction = {
            name = i18n.parameters.skill.item_class_restriction,
            field = 'item_class_restriction',
            type = 'List (,) of String',
            func = function(tpl_args, value)
                if tpl_args.item_class_id_restriction == nil then
                    return
                end
                -- This function makes a localized list based on ids
                local item_classes = {}
                -- Field iteration uses pairs; the ID field may not be cast yet.
                local ids = tpl_args.item_class_id_restriction
                if type(ids) == 'string' then ids = m_util.string.split(ids, ', ') end
                for _, v in ipairs(ids) do
                    item_classes[#item_classes+1] = m_game.constants.item.classes[v].full
                end

                return item_classes
            end,
        },
        -- Projectiles.dat - manually mapped to the skills
        projectile_speed = {
            name = i18n.parameters.skill.projectile_speed,
            field = 'projectile_speed',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        -- Misc data derieved from stats
        stat_text = {
            name = i18n.parameters.skill.stat_text,
            field = 'stat_text',
            type = 'Text',
            func = nil,
        },
        -- Misc data currently not from game data
        radius = {
            name = i18n.parameters.skill.radius,
            field = 'radius',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        radius_description = {
            name = i18n.parameters.skill.radius_description,
            field = 'radius_description',
            type = 'Text',
            func = h.cast.wrap(m_util.cast.text),
        },
        radius_secondary = {
            name = i18n.parameters.skill.radius_secondary,
            field = 'radius_secondary',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        radius_secondary_description = {
            name = i18n.parameters.skill.radius_secondary_description,
            field = 'radius_secondary_description',
            type = 'Text',
            func = h.cast.wrap(m_util.cast.text),
        },
        radius_tertiary = { -- not sure if any skill actually has 3 radius componets
            name = i18n.parameters.skill.radius_tertiary,
            field = 'radius_tertiary',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        radius_tertiary_description = {
            name = i18n.parameters.skill.radius_tertiary_description,
            field = 'radius_tertiary_description',
            type = 'Text',
            func = h.cast.wrap(m_util.cast.text),
        },
        skill_screenshot = {
            name = i18n.parameters.skill.skill_screenshot,
            field = 'skill_screenshot',
            type = 'Page',
            func = function(tpl_args, value)
                if tpl_args.skill_screenshot_file then
                    tpl_args._flags.has_deprecated_skill_parameters = true
                    value = string.format('File:%s', tpl_args.skill_screenshot_file)
                elseif value then
                    value = string.format(i18n.files.skill_screenshot, value)
                elseif tpl_args.active_skill_name then
                    -- When this parameter is set manually, we assume/expect it to exist, but otherwise it probably doesn't and we don't need dead links in that case
                    value = string.format(i18n.files.skill_screenshot, tpl_args.active_skill_name)
                    local page = mw.title.new(value)
                    if page == nil or not page.exists then
                        value = nil
                    end
                else
                    value = nil
                end
                return value
            end,
        },
        -- Set programmatically
        max_level = {
            name = nil,
            field = 'max_level',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        html = {
            name = nil,
            field = 'html',
            type = 'Text',
            func = nil,
        },
    },
}

tables.progression = {
    table = 'skill_levels',
    fields = {
        level = {
            name = nil,
            field = 'level',
            type = 'Integer',
            func = nil,
        },
        level_requirement = {
            name = i18n.parameters.skill.level_requirement,
            field = 'level_requirement',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        dexterity_requirement = {
            name = i18n.parameters.skill.dexterity_requirement,
            field = 'dexterity_requirement',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        strength_requirement = {
            name = i18n.parameters.skill.strength_requirement,
            field = 'strength_requirement',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        intelligence_requirement = {
            name = i18n.parameters.skill.intelligence_requirement,
            field = 'intelligence_requirement',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        cost_multiplier = {
            name = i18n.parameters.skill.cost_multiplier,
            field = 'cost_multiplier',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%s%%',
        },
        attack_time = {
            name = i18n.parameters.skill.attack_time,
            field = 'attack_time',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%.2f ' .. m_game.units.seconds.short_lower,
        },
        critical_strike_chance = {
            name = i18n.parameters.skill.critical_strike_chance,
            field = 'critical_strike_chance',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%s%%',
        },
        damage_effectiveness = {
            name = i18n.parameters.skill.damage_effectiveness,
            field = 'damage_effectiveness',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%s%%',
        },
        stored_uses = {
            name = i18n.parameters.skill.stored_uses,
            field = 'stored_uses',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        cooldown = {
            name = i18n.parameters.skill.cooldown,
            field = 'cooldown',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%.2f ' .. m_game.units.seconds.short_lower,
        },
        vaal_souls_requirement = {
            name = i18n.parameters.skill.vaal_souls_requirement,
            field = 'vaal_souls_requirement',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        vaal_stored_uses = {
            name = i18n.parameters.skill.vaal_stored_uses,
            field = 'vaal_stored_uses',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
            header = i18n.progression.vaal_stored_uses,
        },
        vaal_soul_gain_prevention_time = {
            name = i18n.parameters.skill.vaal_soul_gain_prevention_time,
            field = 'vaal_soul_gain_prevention_time',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%i ' .. m_game.units.seconds.short_lower,
        },
        damage_multiplier = {
            name = i18n.parameters.skill.damage_multiplier,
            field = 'damage_multiplier',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%s%%',
        },
        attack_speed_multiplier = {
            name = i18n.parameters.skill.attack_speed_multiplier,
            field = 'attack_speed_multiplier',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%s%%',
        },
        duration = {
            name = i18n.parameters.skill.duration,
            field = 'duration',
            type = 'Float',
            func = h.cast.wrap(m_util.cast.number),
            fmt = '%.2f ' .. m_game.units.seconds.short_lower,
        },
        cost_types = {
            name = i18n.parameters.skill.cost_types,
            field = 'cost_types',
            type = 'List (,) of String',
            func = function(tpl_args, value)
                if value == nil then
                    return nil
                end
                value = m_util.cast.table(value)
                for _, v in ipairs(value) do
                    if m_game.constants.skill.cost_types[v] == nil then
                        error(string.format(i18n.errors.skill.invalid_cost_type, v))
                    end
                end
                return value
            end,
        },
        cost_amounts = {
            name = i18n.parameters.skill.cost_amounts,
            field = 'cost_amounts',
            type = 'List (,) of Integer',
            func = function(tpl_args, value)
                if value == nil then
                    return nil
                end
                value = m_util.cast.table(value, {callback = m_util.cast.number})
                return value
            end,
        },
        mana_reservation_flat = {
            name = i18n.parameters.skill.mana_reservation_flat,
            field = 'mana_reservation_flat',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        mana_reservation_percent = {
            name = i18n.parameters.skill.mana_reservation_percent,
            field = 'mana_reservation_percent',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        life_reservation_flat = {
            name = i18n.parameters.skill.life_reservation_flat,
            field = 'life_reservation_flat',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        life_reservation_percent = {
            name = i18n.parameters.skill.life_reservation_percent,
            field = 'life_reservation_percent',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        spirit_reservation_flat = {
            name = i18n.parameters.skill.spirit_reservation_flat,
            field = 'spirit_reservation_flat',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        -- from gem experience, optional
        experience = {
            name = i18n.parameters.skill.experience,
            field = 'experience',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
        stat_text = {
            name = i18n.parameters.skill.stat_text,
            field = 'stat_text',
            type = 'Text',
            func = h.cast.wrap(m_util.cast.text),
        },
    }
}

tables.skill_stats_per_level = {
    table = 'skill_stats_per_level',
    fields = {
        level = {
            name = nil,
            field = 'level',
            type = 'Integer',
            func = nil,
        },
        id = {
            name = i18n.parameters.skill.stat_id,
            field = 'id',
            type = 'String',
            func = h.cast.wrap(m_util.cast.text),
        },
        value = {
            name = i18n.parameters.skill.stat_value,
            field = 'value',
            type = 'Integer',
            func = h.cast.wrap(m_util.cast.number),
        },
    },
}

tables.skill_quality = {
    table = 'skill_quality',
    fields = {
        set_id = {
            field = 'set_id',
            type = 'Integer',
        },
        weight = {
            field = 'weight',
            type = 'Integer',
        },
        stat_text = {
            field = 'stat_text',
            type = 'String',
        },
    },
}

tables.skill_quality_stats = {
    table = 'skill_quality_stats',
    fields = {
        set_id = {
            field = 'set_id',
            type = 'Integer',
        },
        id = {
            field = 'id',
            type = 'String',
        },
        value = {
            field = 'value',
            type = 'Integer',
        },
    },
}

-- ----------------------------------------------------------------------------
-- Data
-- ----------------------------------------------------------------------------

data.skill_progression_table = {
    {
        field = 'level',
        header = i18n.progression.level,
    },
    {
        field = 'level_requirement',
        header = i18n.progression.level_requirement,
    },
    {
        field = 'dexterity_requirement',
        header = i18n.progression.dexterity_requirement,
    },
    {
        field = 'strength_requirement',
        header = i18n.progression.strength_requirement,
    },
    {
        field = 'intelligence_requirement',
        header = i18n.progression.intelligence_requirement,
    },
    {
        field = 'cost_multiplier',
        header = i18n.progression.cost_multiplier,
        fmt = '%s%%',
    },
    {
        field = 'attack_time',
        header = i18n.progression.attack_time,
        fmt = '%.2f ' .. m_game.units.seconds.short_lower,
    },
    {
        field = 'critical_strike_chance',
        header = i18n.progression.critical_strike_chance,
        fmt = '%s%%',
    },
    {
        field = 'cost_Mana',
        header = i18n.progression.mana_cost,
    },
    {
        field = 'cost_Life',
        header = i18n.progression.life_cost,
    },
    {
        field = 'cost_ES',
        header = i18n.progression.energy_shield_cost,
    },
    {
        field = 'cost_Rage',
        header = i18n.progression.rage_cost,
    },
    {
        field = 'cost_ManaPercent',
        header = i18n.progression.mana_cost,
        fmt = '%s%%',
    },
    {
        field = 'cost_LifePercent',
        header = i18n.progression.life_cost,
        fmt = '%s%%',
    },
    {
        field = 'cost_UnreservedManaPercent',
        header = i18n.progression.mana_cost,
    },
    {
        field = 'cost_ManaPerMinute',
        header = m_game.constants.skill.cost_types.ManaPerMinute.long_upper,
        divisor = 60,
        fmt = '%.2f',
    },
    {
        field = 'cost_LifePerMinute',
        header = i18n.progression.life_cost,
    },
    {
        field = 'cost_ManaPercentPerMinute',
        header = i18n.progression.mana_cost,
        fmt = '%s%%',
    },
    {
        field = 'cost_LifePercentPerMinute',
        header = i18n.progression.life_cost,
        fmt = '%s%%',
    },
    {
        field = 'cost_ESPerMinute',
        header = i18n.progression.energy_shield_cost,
    },
    {
        field = 'cost_ESPercentPerMinute',
        header = i18n.progression.energy_shield_cost,
        fmt = '%s%%',
    },
    {
        field = 'cost_ESPercent',
        header = i18n.progression.energy_shield_cost,
        fmt = '%s%%',
    },
    {
        field = 'mana_reservation_flat',
        header = i18n.progression.mana_reserved,
    },
    {
        field = 'mana_reservation_percent',
        header = i18n.progression.mana_reserved,
        fmt = '%s%%',
    },
    {
        field = 'life_reservation_flat',
        header = i18n.progression.life_reserved,
    },
    {
        field = 'life_reservation_percent',
        header = i18n.progression.life_reserved,
        fmt = '%s%%',
    },
    {
        field = 'spirit_reservation_flat',
        header = i18n.progression.spirit_reserved,
    },
    {
        field = 'damage_effectiveness',
        header = i18n.progression.damage_effectiveness,
        fmt = '%s%%',
    },
    {
        field = 'stored_uses',
        header = i18n.progression.stored_uses,
    },
    {
        field = 'cooldown',
        header = i18n.progression.cooldown,
        fmt = '%.2f ' .. m_game.units.seconds.short_lower,
    },
    {
        field = 'vaal_souls_requirement',
        header = i18n.progression.vaal_souls_requirement,
    },
    {
        field = 'vaal_stored_uses',
        header = i18n.progression.vaal_stored_uses,
    },
    {
        field = 'vaal_soul_gain_prevention_time',
        header = i18n.progression.vaal_soul_gain_prevention_time,
        fmt = '%i ' .. m_game.units.seconds.short_lower,
    },
    {
        field = 'damage_multiplier',
        header = i18n.progression.damage_multiplier,
        fmt = '%s%%',
    },
    {
        field = 'duration',
        header = i18n.progression.duration,
        fmt = '%.2f ' .. m_game.units.seconds.short_lower,
    },
    {
        field = 'attack_speed_multiplier',
        header = i18n.progression.attack_speed_multiplier,
        fmt = '%s%%',
    },
}

data.infobox_table = {
    {
        header = i18n.infobox.active_skill_name,
        func = h.display.factory.value{key='active_skill_name'},
    },
    {
        header = i18n.infobox.skill_id,
        func = function (tpl_args)
            if tpl_args.skill_id and tpl_args.skill_id ~= '' then
                return string.format('[[%s|%s]]', mw.title.getCurrentTitle().fullText, tpl_args.skill_id)
            end
        end
    },
    {
        header = i18n.infobox.skill_icon,
        func = function (tpl_args)
            if tpl_args.skill_icon then
                return string.format('[[%s]]', tpl_args.skill_icon)
            end
        end,
    },
    {
        header = i18n.infobox.cast_time,
        func = function (tpl_args)
            local value = tpl_args.cast_time
            if value then
                if value == 0 then
                    return i18n.infobox.instant_cast_time
                end
                return string.format('%.2f %s', value, m_game.units.seconds.short_lower)
            end
            return value
        end,
    },
    {
        header = i18n.infobox.item_class_restrictions,
        func = function (tpl_args)
            if tpl_args.item_class_restriction == nil then
                return
            end
            local out = {}
            for _, class in ipairs(tpl_args.item_class_restriction) do
                out[#out+1] = string.format('[[%s]]', class)
            end
            return table.concat(out, '<br>')
        end,
    },
    {
        header = i18n.infobox.projectile_speed,
        func = h.display.factory.value{key='projectile_speed'},
    },
    {
        header = i18n.infobox.radius,
        func = h.display.factory.radius{key=''},
    },
    {
        header = i18n.infobox.radius_secondary,
        func = h.display.factory.radius{key='_secondary'},
    },
    {
        header = i18n.infobox.radius_tertiary,
        func = h.display.factory.radius{key='_tertiary'},
    },
    {
        header = i18n.infobox.level_requirement,
        func = h.display.factory.range_value{key='level_requirement'},
    },
    -- ignore attrbiutes?
    {
        header = i18n.infobox.cost_multiplier,
        func = h.display.factory.range_value{key='cost_multiplier'},
    },
    {
        header = i18n.infobox.reservation_multiplier or 'Reservation Multiplier',
        func = function(args) return args._gem_reservation_multiplier end,
    },
    {
        header = i18n.infobox.attack_time,
        func = h.display.factory.range_value{key='attack_time'},
    },
    {
        header = i18n.infobox.critical_strike_chance,
        func = h.display.factory.range_value{key='critical_strike_chance'},
    },
    {
        header = i18n.infobox.cost,
        func = function (tpl_args)
            local parts = {}
            for k, v in pairs(m_game.constants.skill.cost_types) do
                local key = 'cost_' .. k
                local fmt
                if string.find(k, 'Percent', 1, true) then
                    fmt = '%s%% %s'
                else
                    fmt = '%s %s'
                end
                local range = h.display.factory.range_value{key=key}(tpl_args)
                if range then
                    parts[#parts+1] = string.format(fmt, range, v.long_lower)
                end
            end
            return table.concat(parts, ', ')
        end,
    },
    {
        header = i18n.infobox.reservation,
        func = function (tpl_args)
            local parts = {}
            local keys = {
                {
                    key = 'mana_reservation_flat',
                    fmt = '%s ' .. m_game.constants.skill.cost_types['Mana'].long_lower,
                },
                {
                    key = 'mana_reservation_percent',
                    fmt = '%s%% ' .. m_game.constants.skill.cost_types['Mana'].long_lower,
                },
                {
                    key = 'life_reservation_flat',
                    fmt = '%s ' .. m_game.constants.skill.cost_types['Life'].long_lower,
                },
                {
                    key = 'life_reservation_percent',
                    fmt = '%s%% ' .. m_game.constants.skill.cost_types['Life'].long_lower,
                },
                {
                    key = 'spirit_reservation_flat',
                    fmt = '%s ' .. 'spirit',
                },
            }
            for _, v in ipairs(keys) do
                local range = h.display.factory.range_value{key=v.key}(tpl_args)
                if range then
                    parts[#parts+1] = string.format(v.fmt, range)
                end
            end
            return table.concat(parts, ', ')
        end,
    },
    {
        header = i18n.infobox.attack_speed_multiplier,
        func = h.display.factory.range_value{key='attack_speed_multiplier'},
        fmt = '%s ' .. i18n.infobox.of_base_stat,
    },
    {
        header = i18n.infobox.damage_multiplier,
        func = h.display.factory.range_value{key='damage_multiplier'},
        fmt = '%s ' .. i18n.infobox.of_base_stat,
    },
    {
        header = i18n.infobox.damage_effectiveness,
        func = h.display.factory.range_value{key='damage_effectiveness'},
    },
    {
        header = i18n.infobox.stored_uses,
        func = h.display.factory.range_value{key='stored_uses'},
    },
    {
        header = i18n.infobox.cooldown,
        func = h.display.factory.range_value{key='cooldown'},
    },
    {
        header = i18n.infobox.vaal_souls_requirement,
        func = h.display.factory.range_value{key='vaal_souls_requirement'},
    },
    {
        header = i18n.infobox.vaal_stored_uses,
        func = h.display.factory.range_value{key='vaal_stored_uses'},
    },
    {
        header = i18n.infobox.vaal_soul_gain_prevention_time,
        func = h.display.factory.range_value{key='vaal_soul_gain_prevention_time'},
    },
    {
        header = i18n.infobox.duration,
        func = h.display.factory.range_value{key='duration'},
    },
    {
        header = nil,
        func = h.display.factory.value{key='gem_description'},
        class = 'tc -gemdesc',
    },
    {
        header = nil,
        func = h.display.factory.value{key='stat_text'},
        class = 'tc -mod',
    },
}

-- ----------------------------------------------------------------------------
-- Main functions
-- ----------------------------------------------------------------------------

-- The compact article format is decoded once, then follows the same display
-- and Cargo path as legacy Item/Skill arguments. No second stored data source.
local function compact_rows(block, trailing_text)
    local rows = {}
    for line in (block or ''):gmatch('[^\r\n]+') do
        if mw.text.trim(line) ~= '' then
            local cells = {}
            if trailing_text then
                local left, right = line:match('^([^;]*);(.*)$')
                if left then cells = {mw.text.trim(left), mw.text.trim(right)} end
            else
                for cell in (line .. ';'):gmatch('([^;]*);') do
                    cells[#cells+1] = mw.text.trim(cell)
                end
            end
            rows[#rows+1] = cells
        end
    end
    return rows
end

local function compact_number(value)
    if value:find('[^0-9eE+%.%-]') then return false end
    local number = tonumber(value)
    return number and number == number and math.abs(number) < math.huge
end

local function compact_put(args, key, value)
    if args[key] ~= nil then error('Duplicate gem field: ' .. key, 3) end
    args[key] = value
end

local function compact_column_value(name, value, integer)
    if name ~= 'cost_amounts' and name ~= 'cost_types' then
        return compact_number(value) and (not integer or tonumber(value) % 1 == 0)
    end
    for part in (value .. ','):gmatch('([^,]*),') do
        local part = mw.text.trim(part)
        if name == 'cost_amounts' and (not compact_number(part) or (integer and tonumber(part) % 1 ~= 0)) then return false end
        if name == 'cost_types' and not part:match('^[A-Za-z0-9_]+$') then return false end
    end
    return true
end

local function compact_slot(value)
    return value:match('^[1-9]%d?%d?$')
end

local function compact_stat(args, prefix, slot, stat, value, where)
    if not compact_slot(slot) or not stat:match('^[A-Za-z0-9_.+%%-]+$') or not compact_number(value) then
        error((where or '') .. 'Invalid compact gem stat: ' .. stat, 2)
    end
    local key = prefix .. '_stat' .. slot
    compact_put(args, key .. '_id', stat)
    compact_put(args, key .. '_value', value)
end

-- Normalize grouped stat IDs to the same tuples used by existing articles.
local function grouped_stat_rows(rows)
    if #rows[1] ~= 1 or not rows[2] or table.concat(rows[2], ';') ~= 'level;slot;value' then
        error('Invalid gem_stats header', 2)
    end
    local result = {{'level', 'slot', 'stat', 'value'}}
    local stat, populated
    for i = 3, #rows do
        local row = rows[i]
        if #row == 1 then
            if stat and not populated then error('Empty gem_stats group: ' .. stat, 2) end
            stat, populated = row[1], false
        elseif stat and #row == 3 and (row[1] == 'static' or compact_slot(row[1])) then
            result[#result+1] = {row[1] == 'static' and '0' or row[1], row[2], stat, row[3]}
            populated = true
        else
            error('Invalid gem_stats row ' .. i, 2)
        end
    end
    if not populated then error('Empty gem_stats group', 2) end
    return result
end

-- Each flat row identifies its own destination. Validate the complete set
-- before the caller can store anything (including quality and item metadata).
local flat_tables = {
    {'gem_static', 'field;value', 2},
    {'gem_levels', 'level;field;value', 3},
    {'gem_stats', 'level;slot;value;stat_id', 4},
    {'gem_quality_stats', 'quality_type;slot;value;stat_id', 4},
    {'gem_level_text', 'level;text', 2},
}

local function expand_flat_gem(args, allowed)
    local count = args.gem_level_count
    if count and (not compact_slot(count) or tonumber(count) > 200) then
        error('gem_level_count must be between 1 and 200')
    end
    local fixed = args.gem_fixed_level
    if fixed and (count ~= '1' or not compact_slot(fixed) or tonumber(fixed) > 200 or args.gem_min_level) then
        error('gem_fixed_level requires exactly one level (1-200) and no gem_min_level')
    end
    local quality, groups, fields = {}, {}, {}
    for key in pairs(args) do
        if type(key) == 'string' then
            if key:match('^level%d+$') or key:match('^level%d+_') or
               (key:match('^static_') and key ~= 'static_stat_text') or
               key:match('^quality_type%d+_stat%d+_') then
                error('Unexpected legacy field in flat gem: ' .. key)
            end
            local q = key:match('^quality_type(%d+)_stat_text$')
            if q then
                if not compact_slot(q) then error('Invalid quality type: ' .. q) end
                quality[tonumber(q)] = true
            end
        end
    end
    for level = 1, tonumber(count) or 0 do fields['level' .. (fixed or level)] = 'True' end
    for _, spec in ipairs(flat_tables) do
        local name, header, width = spec[1], spec[2], spec[3]
        local rows = compact_rows(args[name], name == 'gem_level_text')
        if args[name] and (#rows < 2 or table.concat(rows[1], ';') ~= header) then
            error(name .. ': expected ' .. header .. ' and at least one row')
        end
        for i = 2, #rows do
            local row = rows[i]
            local where = name .. ' row ' .. (i - 1) .. ': '
            if #row ~= width then error(where .. 'expected ' .. header) end
            for _, cell in ipairs(row) do
                if cell == '' then error(where .. 'missing cell') end
            end
            local group, prefix = row[1], 'static'
            if name == 'gem_quality_stats' then
                if not compact_slot(group) then error(where .. 'invalid quality type') end
                quality[tonumber(group)] = true
                prefix = 'quality_type' .. group
            elseif name ~= 'gem_static' and not (name == 'gem_stats' and group == 'static') then
                prefix = 'level' .. group
                if not compact_slot(group) or not fields[prefix] then error(where .. 'unknown level ' .. group) end
            end
            if width == 4 then
                local slot, value, stat = row[2], row[3], row[4]
                local info = groups[prefix] or {slots = {}, ids = {}, max = 0}
                groups[prefix] = info
                if not compact_slot(slot) or info.slots[tonumber(slot)] then error(where .. 'invalid or duplicate slot ' .. slot) end
                if info.ids[stat] then error(where .. 'duplicate stat ' .. stat) end
                info.ids[stat] = true
                info.slots[tonumber(slot)] = where
                info.max = math.max(info.max, tonumber(slot))
                if not compact_number(value) or tonumber(value) % 1 ~= 0 then error(where .. 'expected integer stat value') end
                compact_stat(fields, prefix, slot, stat, value, where)
            else
                local field, value = row[width-1], row[width]
                if name == 'gem_level_text' then
                    field = 'stat_text'
                elseif not (allowed[field] or (name == 'gem_static' and field == 'cost_types')) or
                       not compact_column_value(field, value, allowed[field] == 'Integer' or field == 'cost_amounts') then
                    error(where .. 'invalid field or value: ' .. field .. ' = ' .. value)
                end
                if field == 'cost_types' then
                    for cost in value:gmatch('[^,]+') do
                        if not m_game.constants.skill.cost_types[mw.text.trim(cost)] then
                            error(where .. 'unknown cost type ' .. cost)
                        end
                    end
                end
                local key = prefix .. '_' .. field
                if fields[key] then error(where .. 'duplicate ' .. key) end
                fields[key] = value
            end
        end
    end
    for prefix, info in pairs(groups) do
        local expected = 1
        for slot = 1, info.max do
            if info.slots[slot] then
                if slot ~= expected then
                    error(info.slots[slot] .. prefix .. ' expected slot ' .. expected .. ', found ' .. slot)
                end
                expected = expected + 1
            end
        end
    end
    for q in pairs(quality) do
        if q > 1 and not quality[q-1] then error('Missing quality type before ' .. q) end
    end
    for key, value in pairs(fields) do args[key] = value end
end

-- Older articles can mix named and table arguments. Check their combined
-- slots before the sequential storage loops stop at the first missing pair.
local function check_legacy_slots(args)
    for key in pairs(args) do
        if type(key) == 'string' then
            local group, slot, suffix = key:match('^(.-)_stat([1-9]%d*)_(%a+)$')
            if group and (suffix == 'id' or suffix == 'value') and
               (group == 'static' or group:match('^level%d+$') or group:match('^quality_type%d+$')) then
                local prefix = group .. '_stat'
                if not args[prefix .. slot .. '_id'] or not args[prefix .. slot .. '_value'] then
                    error('Incomplete gem stat: ' .. key)
                end
                if slot ~= '1' and not args[prefix .. (tonumber(slot) - 1) .. '_id'] then
                    error('Missing stat slot before ' .. key)
                end
            end
        end
    end
end

-- Older format-1 articles have wide levels or stat IDs before values.
local function flat_gem(args)
    if args.gem_format ~= '1' then return args.gem_format == '3' end
    if args.gem_level_count or args.gem_fixed_level then return true end
    for _, spec in ipairs(flat_tables) do
        local key = spec[1]
        if key ~= 'gem_static' and key ~= 'gem_level_text' and args[key] then
            local header = args[key]:match('^%s*([^\r\n]+)') or ''
            return header:gsub('%s*;%s*', ';'):gsub('%s+$', '') == spec[2]
        end
    end
    return true
end

local function expand_compact_gem(args)
    if args._gem_tables_expanded == true then return end
    local reservation = tonumber(args.reservation_multiplier)
    if args.gem_format and args.class_id == 'Support Skill Gem' and reservation and
       reservation > 0 and reservation ~= 100 and reservation % 1 == 0 then
        args._gem_reservation_multiplier = string.format('%d%%', reservation)
    end
    if args.gem_format ~= '1' and args.gem_format ~= '3' then
        if args.gem_level_count then error('gem_level_count requires gem_format = 1 or 3') end
        if args.gem_fixed_level then error('gem_fixed_level requires gem_format = 1 or 3') end
    end
    if args.gem_format == nil then
        for _, spec in ipairs(flat_tables) do
            if args[spec[1]] then error('Missing gem_format for gem tables') end
        end
        return
    end
    if args.gem_format ~= '1' and args.gem_format ~= '2' and args.gem_format ~= '3' then
        error('Unsupported gem_format: ' .. args.gem_format, 2)
    end
    -- Ignore editor indentation after explicit line breaks, including in Cargo.
    for key, value in pairs(args) do
        if type(key) == 'string' and type(value) == 'string' and
           (key == 'stat_text' or key == 'static_stat_text' or key:match('^quality_type%d+_stat_text$') or key:match('^level%d+_stat_text$')) then
            args[key] = value:gsub('<br>\r?\n[ \t]*', '<br>')
        end
    end
    local allowed, seen = {}, {}
    for _, field in pairs(tables.progression.fields) do
        if field.name and (field.type == 'Integer' or field.type == 'Float' or field.name == 'cost_amounts') then
            allowed[field.name] = field.type
        end
    end
    args._flat_gem = flat_gem(args)
    if args._flat_gem then
        expand_flat_gem(args, allowed)
        args._gem_tables_expanded = true
        return
    end
    local levels = compact_rows(args.gem_levels)
    local columns = levels[1]
    if columns then
        if columns[1] ~= 'level' then error('gem_levels must start with a level column', 2) end
        for i = 2, #columns do
            local name = columns[i]
            if not allowed[name] or seen[name] then error('Invalid gem_levels column: ' .. name, 2) end
            seen[name] = true
        end
        if #levels > 201 then error('gem_levels has more than 200 levels', 2) end
        for i = 2, #levels do
            local row, level = levels[i], i - 1
            if row[1] ~= tostring(level) or #row ~= #columns then
                error('Invalid gem_levels row; expected level ' .. level .. ' and ' .. #columns .. ' columns', 2)
            end
            local prefix = 'level' .. level
            compact_put(args, prefix, 'True')
            for j = 2, #columns do
                if row[j] ~= '' then
                    if not compact_column_value(columns[j], row[j]) then
                        error('Invalid ' .. columns[j] .. ' at level ' .. level, 2)
                    end
                    compact_put(args, prefix .. '_' .. columns[j], row[j])
                end
            end
        end
    end
    local stats = compact_rows(args.gem_stats)
    if stats[1] and stats[1][1] == 'stat_id' then
        stats = grouped_stat_rows(stats)
    end
    if stats[1] and table.concat(stats[1], ';') ~= 'level;slot;stat;value' then
        error('gem_stats needs level; slot; stat; value', 2)
    end
    for i = 2, #stats do
        local row = stats[i]
        if #row ~= 4 or not (row[1] == '0' or compact_slot(row[1])) then
            error('Invalid gem_stats row ' .. (i - 1), 2)
        end
        if row[1] ~= '0' and not args['level' .. row[1]] then
            error('Unknown gem_stats level: ' .. row[1], 2)
        end
        compact_stat(args, row[1] == '0' and 'static' or ('level' .. row[1]), row[2], row[3], row[4])
    end

    local static = compact_rows(args.gem_static)
    if static[1] and table.concat(static[1], ';') ~= 'field;value' then
        error('gem_static needs field; value', 2)
    end
    for i = 2, #static do
        local row = static[i]
        if #row ~= 2 or not (allowed[row[1]] or row[1] == 'cost_types') or not compact_column_value(row[1], row[2]) then
            error('Invalid gem_static row ' .. (i - 1), 2)
        end
        compact_put(args, 'static_' .. row[1], row[2])
    end

    local quality = compact_rows(args.gem_quality_stats)
    if quality[1] and table.concat(quality[1], ';') ~= 'type;slot;stat;value' then
        error('gem_quality_stats needs type; slot; stat; value', 2)
    end
    for i = 2, #quality do
        local row = quality[i]
        if #row ~= 4 or not compact_slot(row[1]) then
            error('Invalid gem_quality_stats row ' .. (i - 1), 2)
        end
        compact_stat(args, 'quality_type' .. row[1], row[2], row[3], row[4])
    end

    local texts = compact_rows(args.gem_level_text, true)
    if texts[1] and table.concat(texts[1], ';') ~= 'level;text' then
        error('gem_level_text needs level; text', 2)
    end
    for i = 2, #texts do
        local row = texts[i]
        if #row ~= 2 or not compact_slot(row[1]) or not args['level' .. row[1]] or row[2] == '' then
            error('Invalid gem_level_text row ' .. (i - 1), 2)
        end
        compact_put(args, 'level' .. row[1] .. '_stat_text', row[2])
    end
    check_legacy_slots(args)
    args._gem_tables_expanded = true
end

local function _process_skill_data(tpl_args)
    --[[
    Processes skill data from tpl_args.
    Stores skill data in cargo tables.
    Attaches page to cargo tables.
    --]]

    tpl_args = tpl_args or {}
    expand_compact_gem(tpl_args)
    if not tpl_args.gem_format then check_legacy_slots(tpl_args) end
    tpl_args._flags = tpl_args._flags or {}
    tpl_args.skill_levels = {
        [0] = {},
    }

    -- Quality
    tpl_args.skill_quality = {}
    local i = 0
    repeat
        i = i + 1
        local prefix = string.format('quality_type%s', i)
        local q = {
            _table = tables.skill_quality.table,
            set_id = i,
            weight = tonumber(tpl_args[string.format('%s_weight', prefix)]),
            stat_text = tpl_args[string.format('%s_stat_text', prefix)],
        }
        local present = q.stat_text or tpl_args[prefix .. '_stat1_id']
        if present then
            tpl_args.skill_quality[#tpl_args.skill_quality+1] = q
            m_cargo.store(q)

            q.stats = {}
            q._table = nil
            local j = 0
            repeat
                j = j + 1
                local stat_prefix = string.format('%s_stat%s', prefix, j)
                local s = {
                    _table = tables.skill_quality_stats.table,
                    set_id = i,
                    id = tpl_args[string.format('%s_id', stat_prefix)],
                    value = tonumber(tpl_args[string.format('%s_value', stat_prefix)]),
                }
                if s.id and s.value then
                    q.stats[#q.stats+1] = s
                    m_cargo.store(s)
                end

                s._table = nil
            until s.id == nil or s.value == nil
        end
    until not present
    if #tpl_args.skill_quality > 1 then
        -- Gem has alternative qualtiy
        tpl_args._flags.is_alt_quality_gem = true
    end

    -- Handle level progression
    local level_count = 0
    -- Fixed gems have one row at the client level. Cargo must keep that key.
    local fixed = tonumber(tpl_args.gem_fixed_level)
    for i = fixed or 1, fixed or math.huge do
        local prefix = i18n.parameters.skill.level .. i
        local level = m_util.cast.boolean(tpl_args[prefix])
        if not level then
            break
        end
        tpl_args.skill_levels[i] = {}
        prefix = prefix .. '_'
        level_count = i
        if tpl_args[prefix .. i18n.parameters.skill.experience] ~= nil then
            -- For skill gems, max level is the highest level with experience.
            tpl_args.max_level = i
        end
        local properties = {
            _table = tables.progression.table,
            [tables.progression.fields.level.field] = i
        }
        h.map_to_arg(tpl_args, properties, prefix, tables.progression, i)
        if not tpl_args.test then
            m_cargo.store(properties)
        end
        h.stats(tpl_args, prefix, i)
    end
    local max_level = tonumber(tpl_args.max_level)
    tpl_args.max_level = max_level and tpl_args.skill_levels[max_level] and max_level or level_count

    -- Resolve the display floor after storing all levels but before Skill saves
    -- its HTML. Item uses the same validated row when it builds the tooltip.
    local min = fixed or tonumber(tpl_args.gem_min_level)
    tpl_args._gem_min_level = nil
    if tpl_args.gem_format and min and min > 1 and min <= tpl_args.max_level and tpl_args.skill_levels[min] then
        tpl_args._gem_min_level = min
    end

    -- handle static progression
    local prefix = i18n.parameters.skill.static .. '_'
    do
        local properties = {
            _table = tables.progression.table,
            [tables.progression.fields.level.field] = 0
        }
        h.map_to_arg(tpl_args, properties, prefix, tables.progression, 0)
        if not tpl_args.test then
            m_cargo.store(properties)
        end
    end

    -- Expand costs data
    h.expand_costs_data(tpl_args, tpl_args.skill_levels)

    -- Handle static arguments
    local properties = {
        _table = tables.static.table,
        [tables.static.fields.max_level.field] = tpl_args.max_level
    }
    h.map_to_arg(tpl_args, properties, '', tables.static)
    h.stats(tpl_args, prefix, 0)

    -- Build infobox
    local infobox = mw.html.create('span')
    infobox:addClass('skill-box')
    local tbl = infobox:tag('table')
    tbl:addClass('wikitable skill-box-table')
    for _, infobox_data in ipairs(data.infobox_table) do
        local display = infobox_data.func(tpl_args)
        if type(display) == 'string' and string.len(display) > 0 then
            if infobox_data.fmt ~= nil then
                if type(infobox_data.fmt) == 'string' then
                    display = string.format(infobox_data.fmt, display)
                elseif type(infobox_data.fmt) == 'function' then
                    display = string.format(infobox_data.fmt(tpl_args) or '%s', display)
                end
            end
            local tr = tbl:tag('tr')
            if infobox_data.header then
                local header_text
                if type(infobox_data.header) == 'function' then
                    header_text = infobox_data.header(tpl_args)
                else
                    header_text = infobox_data.header
                end
                tr
                    :tag('th')
                        :wikitext(header_text)
                        :done()
            end
            local td = tr:tag('td')
            td:wikitext(display)
            td:addClass(infobox_data.class or 'tc -value')
            if infobox_data.header == nil then
                td:attr('colspan', 2)
            end
        end
    end
    infobox = tostring(infobox)

    -- Store data
    properties[tables.static.fields.html.field] = infobox
    if not tpl_args.test then
        m_cargo.store(properties)
    end

    -- Attach tables
    if not tpl_args.test then
        local attach_tables = {
            tables.static.table,
            tables.progression.table,
        }
        if #tpl_args.skill_quality > 0 then
            attach_tables[#attach_tables+1] = tables.skill_quality.table
            attach_tables[#attach_tables+1] = tables.skill_quality_stats.table
        end
        if tpl_args.skill_levels.has_stats then
            attach_tables[#attach_tables+1] = tables.skill_stats_per_level.table
        end
        for _, table_name in ipairs(attach_tables) do
            mw.getCurrentFrame():expandTemplate{
                title = string.format(i18n.templates.cargo_attach, table_name),
                args = {}
            }
        end
    end

     -- Log when testing
    if tpl_args.test then
        mw.logObject(tpl_args)
    end

    return infobox
end

local function _skill(tpl_args)
    local infobox = _process_skill_data(tpl_args)

    -- Container
    local container = mw.html.create('span')
    container
        :addClass('skill-box-page-container')
        :wikitext(infobox)
    if tpl_args.skill_screenshot then
        container
            :wikitext(string.format('[[%s]]', tpl_args.skill_screenshot))
    end

    -- Generic messages on the page:
    local out = {}
    if mw.ustring.find(tpl_args.skill_id, '_') then
        out[#out+1] = mw.getCurrentFrame():expandTemplate{
            title = i18n.templates.incorrect_title,
            args = {title=tpl_args.skill_id}
        } .. '\n\n\n'
    end
    if tpl_args.active_skill_name then
        out[#out+1] = string.format(
            i18n.messages.intro_named_id,
            tpl_args.skill_id,
            tpl_args.active_skill_name
        )
    else
        out[#out+1] = string.format(
            i18n.messages.intro_unnamed_id,
            tpl_args.skill_id
        )
    end

    -- Categories
    local cats = {i18n.categories.skill_data}
    if tpl_args._flags.has_deprecated_skill_parameters then
        cats[#cats+1] = i18n.categories.deprecated_parameters
    end

    return tostring(container) .. m_util.misc.add_category(cats) .. '\n' .. table.concat(out)
end

-- Read the already-indexed legacy projection, not raw or secondary stat sets.
-- IDs use an allowlist because Cargo takes a SQL-like WHERE string.
local function progression_stat_values(page_id, level_count, ids)
    if #ids == 0 then
        return {}
    end
    local query = {
        where = string.format(
            "_pageID=%d AND level > 0 AND level <= %d AND id IN (%s)",
            tonumber(page_id), level_count, table.concat(ids, ',')
        ),
        orderBy = 'level,id,_ID',
        -- One extra row lets us detect duplicates even if Cargo limits the result.
        limit = level_count * #ids + 1,
    }
    local results = m_cargo.query({tables.skill_stats_per_level.table}, {'level', 'id', 'value'}, query)
    local values = {}
    for _, row in ipairs(results) do
        local level = tonumber(row.level)
        local value = tonumber(row.value)
        if level == nil or value == nil then
            error('Invalid stored skill stat row')
        end
        values[level] = values[level] or {}
        if values[level][row.id] ~= nil then
            error(string.format('Duplicate stored skill stat %s at level %d', row.id, level))
        end
        values[level][row.id] = value
    end
    return values
end

local function _progression(tpl_args)
    --[[
        Displays the level progression for the skill gem.

        Examples
        --------
        = p.progression{page='Reave'}
    ]]

    -- Each custom column uses either a stable stat ID or a legacy text pattern.
    local params = i18n.parameters.progression
    local stat_formats, stat_ids, seen_ids = {}, {}, {}
    local function required_arg(key)
        local value = tpl_args[key]
        if value == nil then
            error(string.format(i18n.errors.progression.argument_unspecified, key))
        end
        return value
    end
    for i=1, math.huge do -- repeat until no more columns are found
        local prefix = string.format('%s%d_', params.column, i)
        local header = tpl_args[prefix .. params.header]
        if header == nil then
            break
        end
        local stat_id = tpl_args[prefix .. 'stat_id']
        local pattern = tpl_args[prefix .. params.pattern_extract]
        if stat_id ~= nil then
            if pattern ~= nil then
                error(prefix .. 'stat_id and ' .. prefix .. params.pattern_extract .. ' cannot be combined')
            end
            if not string.match(stat_id, '^[A-Za-z0-9_+%%%-]+$') then
                error('Invalid skill stat ID in ' .. prefix .. 'stat_id')
            end
            if not seen_ids[stat_id] then
                if #stat_ids >= 16 then
                    error('At most 16 distinct stat IDs can be shown in a progression table')
                end
                seen_ids[stat_id] = true
                stat_ids[#stat_ids+1] = "'" .. stat_id .. "'"
            end
        else
            pattern = required_arg(prefix .. params.pattern_extract)
        end
        stat_formats[#stat_formats+1] = {
            header = m_util.html.abbr(required_arg(prefix .. params.abbr), header),
            stat_id = stat_id,
            pattern_extract = pattern,
            pattern_value = required_arg(prefix .. params.pattern_value),
            counter = 0,
        }
    end

    -- Query skill data
    local skill_data = h.query_skill(tpl_args)

    -- Query progression data
    local fields = {}
    for _, fmap in pairs(tables.progression.fields) do
        fields[#fields+1] = fmap.field
    end
    local query = {
        where = string.format(
            '_pageID="%s"',
            skill_data._pageID
        ),
        groupBy = string.format(
            '_pageID, %s',
            tables.progression.fields.level.field
        ),
    }
    local results = m_cargo.query({tables.progression.table}, fields, query)

    -- Level zero stores common properties. A fixed-level gem can have just
    -- one other row, so neither the array length nor ipairs gives its key.
    skill_data.levels = {}
    local level_keys = {}
    for _, v in ipairs(results) do
        local level = tonumber(v.level)
        if not level or level < 0 or level % 1 ~= 0 or skill_data.levels[level] then
            error('Invalid or duplicate stored skill level: ' .. tostring(v.level))
        end
        skill_data.levels[level] = v
        if level > 0 then level_keys[#level_keys + 1] = level end
    end
    table.sort(level_keys)
    if #level_keys == 0 then
        error(i18n.errors.progression.missing_level_data)
    end

    local stat_values = progression_stat_values(skill_data._pageID, level_keys[#level_keys], stat_ids)

    -- Expand costs data
    h.expand_costs_data(tpl_args, skill_data.levels)

    -- Set up html table headers
    local headers = {}
    for _, level in ipairs(level_keys) do
        for k, v in pairs(skill_data.levels[level]) do
            headers[k] = true
        end
    end
    local tbl = mw.html.create('table')
    tbl
        :addClass('wikitable responsive-table skill-progression-table')
    local head = tbl:tag('tr')
    for _, tmap in ipairs(data.skill_progression_table) do
        if headers[tmap.field] then
            local text = type(tmap.header) == 'function' and tmap.header(tpl_args) or tmap.header
            head
                :tag('th')
                    :wikitext(text)
                    :done()
        end
    end
    for _, statfmt in ipairs(stat_formats) do
        head
            :tag('th')
                :wikitext(statfmt.header)
                :done()
    end
    if headers[tables.progression.fields.experience.field] then
        head
            :tag('th')
                :wikitext(i18n.progression.experience)
                :done()
            :tag('th')
                :wikitext(i18n.progression.total_experience)
                :done()
    end

    -- Table rows
    local tblrow
    local lastexp = 0
    local experience
    for _, level in ipairs(level_keys) do
        local row = skill_data.levels[level]
        tblrow = tbl:tag('tr')
        for _, tmap in ipairs(data.skill_progression_table) do
            if headers[tmap.field] then
                h.int_value_or_na(tpl_args, tblrow, row[tmap.field], tmap)
            end
        end

        local lines
        for _, statfmt in ipairs(stat_formats) do
            local match = {}
            if statfmt.stat_id then
                local values = stat_values[level]
                match[1] = values and values[statfmt.stat_id]
            else
                if lines == nil then
                    local text = row[tables.progression.fields.stat_text.field]
                    lines = text and m_util.string.split(text, '<br>') or {}
                end
                for _, line in ipairs(lines) do
                    match = {string.match(line, statfmt.pattern_extract)}
                    if #match > 0 then
                        break
                    end
                end
            end
            if #match == 0 then
                tblrow:node(m_util.html.table_cell('na'))
            else
                statfmt.counter = statfmt.counter + 1
                tblrow:tag('td'):wikitext(string.format(
                    statfmt.pattern_value, match[1], match[2], match[3], match[4], match[5]
                )):done()
            end
        end

        if headers[tables.progression.fields.experience.field] then
            experience = tonumber(row[tables.progression.fields.experience.field])
            if experience ~= nil then
                h.int_value_or_na(tpl_args, tblrow, experience - lastexp, {})
                lastexp = experience
            else
                tblrow:node(m_util.html.table_cell('na'))
            end
            h.int_value_or_na(tpl_args, tblrow, experience, {})
        end
    end

    local cats = {}
    for _, statfmt in ipairs(stat_formats) do
        if statfmt.counter == 0 then
            cats = i18n.categories.broken_progression_table
            break
        end
    end

    return tostring(tbl) .. m_util.misc.add_category(cats)
end

local function _quality(tpl_args)
    --[[
    Displays a table comparing the stats of superior gem quality with
    alternative quality types.
    --]]

    -- Query skill data
    local skill_data = h.query_skill(tpl_args)

    -- Query progression data
    local fields = {}
    for _, fmap in pairs(tables.skill_quality.fields) do
        fields[#fields+1] = fmap.field
    end
    local query = {
        where = string.format(
            '_pageID="%s"',
            skill_data._pageID
        ),
        groupBy = string.format(
            '_pageID, %s',
            tables.skill_quality.fields.set_id.field
        ),
        orderBy = string.format(
            '%s ASC',
            tables.skill_quality.fields.set_id.field
        ),
    }
    skill_data.quality = m_cargo.query({tables.skill_quality.table}, fields, query)
    if #skill_data.quality == 0 then
        error(i18n.errors.quality.missing_quality_data)
    end

    -- Build table
    local tbl = mw.html.create('table')
    tbl
        :addClass('wikitable skill-quality-table')
        :tag('tr')
            :tag('th')
                :wikitext(i18n.quality.type)
                :done()
            :tag('th')
                :wikitext(i18n.quality.stats)
                :done()
            :tag('th')
                :wikitext(i18n.quality.weight)
                :done()
    for k, row in ipairs(skill_data.quality) do
        tbl
            :tag('tr')
                :tag('td')
                    :wikitext(m_game.constants.item.gem_quality_types[k].long_upper)
                    :done()
                :tag('td')
                    :addClass('tc -mod')
                    :wikitext(skill_data.quality[k].stat_text)
                    :done()
                :tag('td')
                    :wikitext(skill_data.quality[k].weight)
                    :done()
    end

    return tostring(tbl)
end

-- ----------------------------------------------------------------------------
-- Exported functions
-- ----------------------------------------------------------------------------
local p = {}

p.table_skills = m_cargo.declare_factory{data=tables.static}
p.table_skill_levels = m_cargo.declare_factory{data=tables.progression}
p.table_skill_stats_per_level = m_cargo.declare_factory{data=tables.skill_stats_per_level}
p.table_skill_quality = m_cargo.declare_factory{data=tables.skill_quality}
p.table_skill_quality_stats = m_cargo.declare_factory{data=tables.skill_quality_stats}

p.expand_compact_gem = expand_compact_gem

-- Only the main Item card calls this, after the tables have been expanded.
-- These attributes let a bot verify the real rendered variant before saving.
function p.decorate_gem(infobox, args)
    infobox:attr('data-gem-format', args.gem_format)
        :attr('data-gem-effect-id', args.gem_effect_id)
        :attr('data-gem-level-count', args.gem_level_count)
        :attr('data-gem-fixed-level', args.gem_fixed_level)
    local cover = args.skill_card_cover
    if not cover or not cover:match('^[^%[%]{}|:#/]+%.png$') then return end
    local file = mw.title.makeTitle(6, cover)
    if file and file.file and file.file.exists then
        infobox:tag('span'):addClass('gem-skill-cover')
            :wikitext(string.format('[[%s|360px|link=|alt=]]', file.prefixedText))
        args._has_gem_cover = true
    end
end

p.process_skill_data = _process_skill_data
p._skill = _process_skill_data

--
-- Template:Skill
--
p.skill = m_util.misc.invoker_factory(_skill, {
    wrappers = cfg.wrappers.skill,
})

--
-- Template:Skill progression
--
p.progression = m_util.misc.invoker_factory(_progression, {
    wrappers = cfg.wrappers.progression,
})

--
-- Template:Skill quality
--
p.quality = m_util.misc.invoker_factory(_quality, {
    wrappers = cfg.wrappers.quality,
})

return p
