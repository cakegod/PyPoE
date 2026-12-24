-- Run the packaged data reader against real Lua payloads built by the native exporter.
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

-- Project only the requested cells, including on each hop of a relation.
local reads = {}
local function row(label, cells)
    return setmetatable({}, {__index = function(_, i)
        reads[#reads+1] = label .. ':' .. i
        return cells[i]
    end})
end
local cols = {'Id', 'Repeat', 'Repeat', 'Ref', 'Removed', 'Removed', 'ById', 'Old', 'WrongKey'}
local source = {fields=cols, rows={row('source', {'one', 'old', false, 0, 'old', nil, 'two', 0, 'two'})},
                ids={one=1}, count=1, links={Ref={'Other',0,''}, ById={'Other',0,'Id'},
                                            Old={'Prior',0,''}, WrongKey={'Other',0,'Name'}}}
local other = {fields={'Id','Value'}, rows={row('other', {'two', 0})},
               ids={two=1}, count=1, links={}}
local manifest = {format=1, tables={Source={'src',1,'Id','A'}, Other={'dst',1,'Id','A'}, Prior={'dst',1,'Id','B'}}}
mw.loadData = function(name)
    if name == 'Module:PyPoE/catalog' then return manifest end
    return ({['Module:PyPoE/data/src']=source, ['Module:PyPoE/data/dst']=other})[name]
end
local reader = dofile(arg[1])
assert(reader.get('Source', 'one', 'Repeat') == false)
assert(table.concat(reads, ',') == 'source:3')
reads = {}
assert(reader.main({args={'Source','one','Ref.Value'}}) == '0')
assert(table.concat(reads, ',') == 'source:4,other:2')
assert(reader.get('Source', 'one', 'ById.Value') == 0)
assert(reader.get('Source', 'one', 'Old.Value') == nil)
assert(reader.get('Source', 'one', 'WrongKey.Value') == nil)
reads = {}
assert(reader.get('Source', 'one', nil, 'not a row') == nil)
assert(reader.get('Source', 'one', 'Absent') == nil)
assert(#reads == 0)
local whole = reader.get('Source', 'one')
assert(whole.Id == 'one' and whole.Repeat == false and whole.Removed == nil)
whole.Id = 'changed'
assert(reader.get('Source', 'one', 'Id') == 'one')
