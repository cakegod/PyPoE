-- Run the packaged data reader against real Lua payloads built by Python.
local dir = arg[2] .. '/'
mw = {
    text = { nowiki = function(v) return v end },
    loadData = function(name)
        if name == 'Module:PyPoE/catalog' then return dofile(dir .. 'catalog.lua') end
        local digest = assert(name:match('^Module:PyPoE/data/(%x+)$'))
        local page = dofile(dir .. digest .. '.lua')
        -- Scribunto directories are indexable proxies, not ordinary arrays.
        for _, name in ipairs({'parts', 'keyParts'}) do
            local parts = page[name]
            if parts then page[name] = setmetatable({}, {__index = parts}) end
        end
        return page
    end,
}
local data = dofile(arg[1])
assert(data.version() == '1')
for i = 0, 119 do
    local id = string.format('Row%03d', i)
    assert(data.get('Records', nil, 'Id', i) == id)
    assert(data.rowsForKey('Records', id)[1] == i)
end
assert(data.get('Records', 'Row120') == nil)
assert(data.get('Records', 'Row000x') == nil)
assert(data.get('Records', 'A') == nil)
assert(data.get('Records', nil, nil, 120) == nil)
assert(data.get('Records', nil, nil, 0.5) == nil)
assert(data.get('Records','Row001','Visible') == false)
assert(data.get('Records','Row002','Value') == 0)
assert(data.get('Records','Row003','Target.Name') == 'Flame')
assert(data.get('Records',nil,'Id',0) == 'Row000')
assert(data.get('Records',nil,'Id',119) == 'Row119')
assert(data.get('Records','Row119','Value') == 117)
assert(data.get('Records','Row119','Nullable') == nil)
assert(data.get('Records','Row111','Text') == "a\nb\t\"x\"\\y ç 😀")
assert(data.get('Records','Row112','Text') == '"; error("x"); --')
assert(data.get('Lookup','duplicate','Name') == nil)
assert(table.concat(data.rowsForKey('Lookup', 'duplicate'), ',') == '0,1')
assert(data.rowsForKey('Lookup','')[1] == 2)
assert(data.rowsForKey('Records','Row000')[1] == 0)
assert(#data.rowsForKey('Lookup','absent') == 0)
assert(data.main({args={'Lookup','duplicate',view='rows'}}) == '0, 1')
assert(data.get('Lookup',nil,'Name',1) == 'Water')
assert(data.get('Anonymous',nil,'Cost',1) == 7)
assert(data.get('Anonymous',nil,'Cost',-1) == nil)
assert(data.get('Records','Row010','Tags.Name')[2] == 'Water')
-- Keep sparse raw slots, but resolve every present link in its original order.
local raw = data.get('Records','Row011','Tags')
assert(raw[1] == nil and raw[2] == 1 and raw[3] == nil and raw[4] == 0 and raw[5] == 1)
assert(table.concat(data.get('Records','Row011','Tags.Name'), ',') == 'Water,Flame,Water')
assert(data.main({args={'Records','Row011','Tags'}}) == '1, 0, 1')
assert(data.main({args={'Records','Row011','Tags.Name'}}) == 'Water, Flame, Water')
assert(data.main({args={'Records','Row012','Tags.Name'}}) == '')
assert(data.main({args={'Records','Row013','Tags.Name'}}) == '')
assert(data.main({args={'Records','Row014','Tags.Name'}}) == 'Flame, Water')
assert(data.get('Lookup','','Name') == nil)
assert(data.get('Lookup',nil,'Name',2) == 'Earth')
assert(data.main({args={'Records','Row001','Visible'}}) == 'false')
assert(data.main({args={'Records','Row002','Value'}}) == '0')
assert(data.main({args={'Records','Row002','Absent',default='?'}}) == '?')
assert(data.main({args={'Records',view='build'}}) == '1.2.3.4')
assert(data.main({args={'Records',view='count'}}) == '120')
assert(data.main({args={},getParent=function() return {args={'Records','Row005','Value'}} end})=='3')
