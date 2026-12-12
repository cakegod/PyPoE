-- Run the packaged data reader against real Lua payloads built by Python.
local dir = arg[2] .. '/'
mw = {
    text = { nowiki = function(v) return v end },
    loadData = function(name)
        if name == 'Module:PyPoE/catalog' then return dofile(dir .. 'catalog.lua') end
        local digest = assert(name:match('^Module:PyPoE/data/(%x+)$'))
        return dofile(dir .. digest .. '.lua')
    end,
}
local data = dofile(arg[1])
assert(data.version() == '1')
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
assert(data.get('Lookup',nil,'Name',1) == 'Water')
assert(data.get('Anonymous',nil,'Cost',1) == 7)
assert(data.get('Anonymous',nil,'Cost',-1) == nil)
assert(data.get('Records','Row010','Tags.Name')[2] == 'Water')
assert(data.main({args={'Records','Row001','Visible'}}) == 'false')
assert(data.main({args={'Records','Row002','Value'}}) == '0')
assert(data.main({args={'Records','Row002','Absent',default='?'}}) == '?')
assert(data.main({args={'Records',view='build'}}) == '1.2.3.4')
assert(data.main({args={'Records',view='count'}}) == '120')
assert(data.main({args={},getParent=function() return {args={'Records','Row005','Value'}} end})=='3')
