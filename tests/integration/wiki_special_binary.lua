-- Invert the published Lua rows back to the exact client layouts.  Lua 5.1
-- numbers cannot represent all uint64 values, so wide numbers use decimal
-- strings and are split into two exact 32-bit limbs.
local function unsigned(value, width)
    local base = 4294967296
    local low, high = 0, 0
    if type(value) == 'number' then
        assert(value >= 0 and value < 9007199254740992 and value == math.floor(value))
        high = math.floor(value / base)
        low = value - high * base
    else
        assert(type(value) == 'string' and value:match('^[0-9]+$'))
        for i = 1, #value do
            local sum = low * 10 + value:byte(i) - 48
            local carry = math.floor(sum / base)
            low = sum - carry * base
            high = high * 10 + carry
            assert(high < base)
        end
    end
    local bytes = {}
    for i = 1, width do
        if i <= 4 then
            bytes[i] = string.char(low % 256)
            low = math.floor(low / 256)
        else
            bytes[i] = string.char(high % 256)
            high = math.floor(high / 256)
        end
    end
    assert(low == 0 and high == 0)
    return table.concat(bytes)
end

local function utf16(text)
    assert(type(text) == 'string')
    local parts, pos = {}, 1
    while pos <= #text do
        local first = text:byte(pos)
        pos = pos + 1
        local code, extra
        if first < 128 then code, extra = first, 0
        elseif first < 224 then code, extra = first - 192, 1
        elseif first < 240 then code, extra = first - 224, 2
        else code, extra = first - 240, 3 end
        for i = 1, extra do
            local byte = assert(text:byte(pos))
            assert(byte >= 128 and byte < 192)
            code = code * 64 + byte - 128
            pos = pos + 1
        end
        assert(code > 0 and code <= 0x10ffff and not (code >= 0xd800 and code <= 0xdfff))
        if code > 65535 then
            local n = code - 65536
            parts[#parts+1] = unsigned(0xd800 + math.floor(n / 1024), 2)
            parts[#parts+1] = unsigned(0xdc00 + n % 1024, 2)
        else
            parts[#parts+1] = unsigned(code, 2)
        end
    end
    parts[#parts+1] = '\0\0'
    return table.concat(parts)
end

return function(name, reader, count, target)
    if name == 'languages' then
        local out = assert(io.open(target .. '/languages.bin', 'wb'))
        assert(out:write(unsigned(count, 4)))
        for i = 0, count - 1 do
            local row = assert(reader.get(name, nil, nil, i))
            assert(row.Id == i)
            assert(out:write(unsigned(row.Id, 4), utf16(row.Name), utf16(row.NativeName),
                utf16(row.Locale), utf16(row.ShortCode), unsigned(row.Unknown0, 4),
                unsigned(row.Unknown1, 4), unsigned(row.Unknown2, 4)))
        end
        assert(out:close())
        return
    end
    assert(name == 'mat_table')
    local pairs = assert(io.open(target .. '/mat_pairs.bin', 'wb'))
    local spans = assert(io.open(target .. '/mat_spans.bin', 'wb'))
    local words = assert(io.open(target .. '/mat_words.bin', 'wb'))
    local span_count, word_count = 0, 0
    for i = 0, count - 1 do
        local row = assert(reader.get(name, nil, nil, i))
        if row.Section == 1 then
            assert(span_count == 0 and row.Offset == nil and row.Words == nil)
            assert(pairs:write(unsigned(row.Key, 8), unsigned(row.Unknown0, 8)))
        else
            assert(row.Section == 2 and row.Unknown0 == nil and row.Offset == word_count)
            local values = assert(row.Words)
            assert(spans:write(unsigned(row.Key, 8), unsigned(row.Offset, 4), unsigned(#values, 2)))
            for _, value in ipairs(values) do assert(words:write(unsigned(value, 2))) end
            span_count = span_count + 1
            word_count = word_count + #values
        end
    end
    assert(pairs:close())
    assert(spans:close())
    assert(words:close())
end
