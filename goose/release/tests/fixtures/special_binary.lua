local root = arg[2] .. '/'
local cache = {}
mw = {
    loadData = function(name)
        if name == 'Module:PyPoE/catalog' then return dofile(root .. 'catalog.lua') end
        local hash = assert(name:match('^Module:PyPoE/data/(%x+)$'))
        if not cache[hash] then cache[hash] = dofile(root .. 'data/' .. hash .. '.lua') end
        return cache[hash]
    end,
}
local reader = dofile(arg[1])
local inverted = dofile(arg[3])
local catalog = mw.loadData('Module:PyPoE/catalog')
for _, name in ipairs({'languages', 'mat_table'}) do
    inverted(name, reader, assert(catalog.tables[name])[2], arg[2])
end
