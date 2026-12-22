namespace formats;
import std;
import dictionary;

struct Filter { path: const u8[:], stats: const u8[:][:] }
root struct StatFilters {
    text:   u8[>..]                         = [],
    stats:  const u8[:][>..]                = [],
    groups: dictionary<const u8[:], Filter> = dictionary<const u8[:], Filter> {},
    skills: dictionary<const u8[:], Filter> = dictionary<const u8[:], Filter> {},
}

struct Block {
    name:  const u8[:], path: const u8[:], source: const u8[:], group: bool,
    start: i64, end: i64, next: i64 = -1, result: i64 = -1, count: i64 = 0,
}

fn filter_name(name: u8[:], extra: u8[:] = "") -> bool {
    if name.len == 0 { return false; }
    for c in name {
        if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '_' || contains(extra, c)) { return false; }
    }
    return true;
}

fn read_filters(raw: u8[:], file: StatFilters&) -> u8[>..] {
    let base = file.text.len;
    if !decode_utf16(raw, file.text) { return str("Invalid stat filter UTF-16"); }
    var groups = dictionary<const u8[:], i64> {};
    var skills = dictionary<const u8[:], i64> {};
    var blocks: Block[>..]       = [];
    var tokens: const u8[:][>..] = [];
    var open = false;
    var brace = false;
    for raw_line, line_no in split(file.text[base..], '\n') {
        let at = find(raw_line, "//");
        let line = trim(if at < 0 { raw_line } else { raw_line[..at] });
        if line.len == 0 { continue; }
        if brace {
            if line != "{" { return str("Expected stat filter block at line ", line_no + 1); }
            brace = false;
            open = true;
        } else if open {
            if line == "}" { blocks[blocks.len - 1].end = tokens.len; open = false; continue; }
            for token in words(line) {
                let valid = if token[0] == '$' { filter_name(token[1..]) } else { filter_name(if token[0] == '#' || token[0] == '@' { token[1..] } else { token }, "+%.-") };
                if !valid { return str("Malformed stat filter token '", token, "' at line ", line_no + 1); }
                tokens.push(token);
            }
        } else {
            let parts = words(line);
            let group = parts.len == 2 && parts[0] == "group" && filter_name(parts[1]);
            let alias = parts.len == 3 && parts[0] == "copy" && filter_name(parts[1]) && filter_name(parts[2]);
            let skill = parts.len == 2 && filter_name(parts[0]) && parts[1].len > 2 && starts_with(parts[1], "\"") && ends_with(parts[1], "\"") && filter_name(parts[1][1..parts[1].len - 1], "/.-");
            if !group && !alias && !skill { return str("Malformed stat filter section at line ", line_no + 1); }
            let name = if skill { parts[0] } else { parts[1] };
            let path = if skill { parts[1][1..parts[1].len - 1] } else { "" };
            let source = if alias { parts[2] } else { "" };
            if group {
                if !groups.insert(name, blocks.len) { return str("Duplicate stat filter group '", name, "'"); }
            } else {
                let prior = skills.get(name);
                if prior {
                    if alias && blocks[prior].source == source { continue; }
                    if alias || blocks[prior].source.len != 0 { return str("Conflicting stat filter copy '", name, "'"); }
                    return str("Duplicate stat filter skill '", name, "'");
                }
                skills.insert(name, blocks.len);
            }
            blocks.push(Block { name: name, path: path, source: source, group: group, start: tokens.len, end: tokens.len });
            brace = !alias;
        }
    }
    if brace || open { return str("Unclosed stat filter block"); }

    // Resolve dependencies iteratively. A started but unfinished child is a back edge.
    var pending: i64[>..<] = [];
    for id in blocks.len {
        pending.push(id);
        while pending.len > 0 {
            let i = pending[pending.len - 1];
            if blocks[i].result >= 0 { pending.pop(); continue; }
            if blocks[i].next < 0 { blocks[i].next = blocks[i].start; }
            let node = blocks[i];
            let alias = node.source.len > 0;
            if alias || node.next < node.end {
                let token = if alias { node.source } else { tokens[node.next] };
                if !alias && token[0] != '$' { blocks[i].next++; continue; }
                let name = if alias { token } else { token[1..] };
                let child = if alias { skills.get(name) } else { groups.get(name) };
                guard child else { return str("Unknown stat filter ", if alias { "skill" } else { "group" }, " '", name, "'"); }
                if blocks[child].result < 0 {
                    if blocks[child].next >= 0 { return str("Cyclic stat filter ", if alias { "copy" } else { "group" }); }
                    pending.push(child);
                    continue;
                }
                if !alias { blocks[i].next++; continue; }
                blocks[i].path = blocks[child].path;
            }
            let start = file.stats.len;
            let single = [node.source];
            let items = if alias { single[..] } else { tokens[node.start..node.end] };
            for token in items {
                if !alias && token[0] != '$' { file.stats.push(token); continue; }
                let index = if alias { skills.get(token) } else { groups.get(token[1..]) };
                guard index else { abort("unresolved stat filter"); }
                let child_block = blocks[index];
                // Bound expansion of repeated group references in untrusted game files.
                if child_block.count > 4000000 - file.stats.len { return str("Stat filter expansion limit exceeded"); }
                file.stats.append(file.stats[child_block.result..child_block.result + child_block.count]);
            }
            blocks[i].result = start;
            blocks[i].count = file.stats.len - start;
            pending.pop();
        }
    }
    file.groups.clear(); file.skills.clear();
    for node in blocks {
        let entry = Filter { node.path, file.stats[node.result..node.result + node.count] };
        if node.group { file.groups.insert(node.name, entry); }
        else { file.skills.insert(node.name, entry); }
    }
    return str("");
}
