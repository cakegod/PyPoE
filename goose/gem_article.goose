import gem_consistency;
import std;
import os;
import dictionary;
import storage from "./storage";
import game from "./game";

// Saved articles often contain links, example templates, comments and
// literal pipes. Only separators in the outer Item delimit its parameters.
enum WikiDelimiter { Template, Argument, Link, External }
struct WikiFrame {
    kind:      WikiDelimiter,
    start:     i64,
    parameter: i64  = -1,
    equal:     i64  = -1,
    item:      bool = false,
}

fn literal_end(source: u8[:]) -> i64 {
    if starts_with(source, "<!--") {
        let end = find(source[4..], "-->");
        return if end < 0 { source.len } else { end + 7 };
    }
    var end = 1;
    while end < source.len && ((source[end] >= 'a' && source[end] <= 'z') || (source[end] >= 'A' && source[end] <= 'Z')) { end++; }
    if end == 1 || end >= source.len { return 0; }
    let tag = folded(source[1..end]);
    if !command_word("nowiki pre source syntaxhighlight math code ref gallery timeline", tag) { return 0; }
    while end < source.len && source[end] != '>' { end++; }
    if end == source.len { return 0; }
    if source[end - 1] == '/' { return end + 1; }
    let close = str("</", tag, ">");
    var pos = end + 1;
    while pos <= source.len - close.len {
        if source[pos] == '<' && folded(source[pos..pos + close.len]) == close { return pos + close.len; }
        pos++;
    }
    return 0;
}

fn read_item_article(source: u8[:], fields: GemField[>..]&) {
    let message = project_item_article(source, fields);
    if message.len != 0 { fail(message); }
}

fn item_template_name(name: u8[:]) -> bool {
    if find(name, "<!--") >= 0 {
        var clean: u8[>..] = [];
        var pos = 0;
        while pos < name.len {
            if starts_with(name[pos..], "<!--") { pos += literal_end(name[pos..]); }
            else { clean.push(name[pos]); pos++; }
        }
        let plain = trim(clean);
        return plain == "Item" || plain == "item" || plain == "Template:Item" || plain == "template:Item";
    }
    return name == "Item" || name == "item" || name == "Template:Item" || name == "template:Item";
}

fn project_item_article(source: u8[:], fields: GemField[>..]&, generated: bool = false, after: i64? = null) -> u8[>..] {
    let invalid = "Expected exactly one top-level Item template";
    var outside = false;
    var frames: WikiFrame[>..<] = [];
    var keys = dictionary<const u8[:], i64> {};
    var found = false;
    var at = 0;
    while at < source.len {
        let rest = source[at..];
        if rest[0] == '<' {
            let n = literal_end(rest);
            if n > 0 { at += n; continue; }
        }
        if starts_with(rest, "{{{") && !starts_with(rest, "{{{{") { at += 3; frames.push(WikiFrame { WikiDelimiter.Argument, at }); continue; }
        if starts_with(rest, "{{") { at += 2; frames.push(WikiFrame { WikiDelimiter.Template, at }); continue; }
        if starts_with(rest, "[[") { at += 2; frames.push(WikiFrame { WikiDelimiter.Link, at }); continue; }
        if starts_with(rest, "[http:") || starts_with(rest, "[https:") || starts_with(rest, "[//") {
            at++; frames.push(WikiFrame { WikiDelimiter.External, at }); continue;
        }
        if frames.len == 0 { at++; continue; }
        var top = frames[frames.len - 1];
        if top.kind != WikiDelimiter.Template {
            let end = match top.kind { Argument => "}}}", Link => "]]", _ => "]" };
            if starts_with(rest, end) { frames.pop(); at += end.len; }
            else { at++; }
            continue;
        }
        let closing = starts_with(rest, "}}");
        if !closing && rest[0] != '|' {
            if rest[0] == '=' && top.parameter >= 0 && top.equal < 0 { frames[frames.len - 1].equal = at; }
            at++;
            continue;
        }
        if top.parameter < 0 {
            let name = trim(source[top.start..at]);
            top.item = item_template_name(name);
            if top.item && (found || frames.len != 1) { return str(invalid); }
        } else if top.item {
            if top.equal < 0 { return str("Ambiguous Item parameter '1'"); }
            let key = trim(source[top.parameter..top.equal]);
            let value = trim(source[top.equal + 1..at]);
            let previous = keys.get(key);
            if key.len == 0 || (previous && key != "inventory_icon") { return str("Ambiguous Item parameter ", gem_repr(key)); }
            if previous { fields[previous].value = value; }
            else { keys.insert(key, fields.len); fields.push(GemField { key, value }); }
        }
        if closing {
            if top.item {
                found = true;
                if after { after = at + 2; }
                outside = generated && (trim(source[..top.start - 2]).len != 0 || trim(source[at + 2..]).len != 0);
            }
            frames.pop(); at += 2;
        } else {
            at++; top.parameter = at; top.equal = -1; frames[frames.len - 1] = top;
        }
    }
    if !found { return str(invalid); }
    if outside { return str("Generated page is not a single infobox"); }
    return str("");
}

fn check_article_identity(fields: GemField[:], item: u8[:]) {
    let base = any(fields) { it.key == "base_item_id" };
    let other = any(fields) { it.key == "metadata_id" };
    let id = gem_value(fields, if base { "base_item_id" } else { "metadata_id" });
    if base == other || !valid_metadata(id) { fail("Item identity requires exactly one explicit game metadata ID"); }
    for f in fields {
        if (f.key == "skill_id" || f.key == "gem_effect_id") && !baseline_id(f.value) { fail(str("Invalid Item identity field ", f.key)); }
    }
    let kind = gem_value(fields, "class_id");
    if id != item || (!skill_gem_class(kind) && !uncut_gem_class(kind)) { fail("Item identity or class does not match the requested source record"); }
    if skill_gem_class(kind) && gem_value(fields, "skill_id").len == 0 { fail("Gem Item must have an explicit skill_id"); }
}

fn article_progression(fields: GemField[:], rows: GemProgression&) {
    if !(any(fields) { it.key == "gem_format" }) && (any(fields) { gem_table_field(it.key) }) { fail("Missing gem_format for gem tables"); }
    let error = decode_gem(fields, rows);
    if error.len > 0 { fail(str("Invalid gem table: ", error)); }
}

fn matching_rows(left: GemProgression&, right: GemProgression&, key: u8[:]) -> bool {
    var i = 0;
    var j = 0;
    while true {
        while i < left.rows.len && left.rows[i].table != key { i++; }
        while j < right.rows.len && right.rows[j].table != key { j++; }
        if i == left.rows.len || j == right.rows.len { return i == left.rows.len && j == right.rows.len; }
        let a = left.rows[i];
        let b = right.rows[j];
        if a.group != b.group || a.slot != b.slot || a.key != b.key || a.value != b.value { return false; }
        i++; j++;
    }
    return false;
}

fn compare_item(j: ReportJson&, article: u8[:], revision: u8[:], page: SkillPage&, item: u8[:]) {
    var before: GemField[>..] = [];
    read_item_article(article, before);
    check_article_identity(before, item);
    check_article_identity(page.fields, item);
    for key in ["class_id", "skill_id"] {
        if gem_value(before, key) != gem_value(page.fields, key) { fail("Existing and generated Item identify different skill variants"); }
    }
    var old = GemProgression {};
    var fresh = GemProgression {};
    article_progression(before, old);
    article_progression(page.fields, fresh);
    let generated = wiki_gem(page);
    var current_fields: GemField[>..] = [];
    if gem_value(before, "gem_format").len == 0 { read_item_article(generated, current_fields); }
    else { current_fields.append(page.fields); }
    sort(before) { a, b => compare(a.key, b.key) < 0 };
    sort(current_fields) { a, b => compare(a.key, b.key) < 0 };
    j.object() {
        if revision.len == 0 { j.slot("base_revision"); j.out.append("null"); }
        else { let n, valid = parse_int(revision); j.prop("base_revision", n); }
        j.array("field_differences") {
            var a = 0;
            var b = 0;
            while a < before.len || b < current_fields.len {
                let order = if a == before.len { 1 } else if b == current_fields.len { -1 } else { compare(before[a].key, current_fields[b].key) };
                let key = if order <= 0 { before[a].key } else { current_fields[b].key };
                let previous = if order <= 0 { before[a].value } else { "" };
                let current = if order >= 0 { trim(current_fields[b].value) } else { "" };
                if order <= 0 { a++; }
                if order >= 0 { b++; }
                if order == 0 && (previous == current || (gem_table_field(key) && matching_rows(old, fresh, key))) { continue; }
                j.object() {
                    if order <= 0 { j.prop("article", previous); }
                    else { j.slot("article"); j.out.append("null"); }
                    j.prop("field", key);
                    if order >= 0 { j.prop("generated", current); }
                    else { j.slot("generated"); j.out.append("null"); }
                };
            }
        };
        j.prop("generated_sha256", content_digest(generated));
        j.prop("source_sha256", content_digest(article));
    };
}

// Only collapse a permutation of complete, unique stat/value pairs.
fn equivalent_static(left: GemField[:], right: GemField[:]) -> bool {
    fn complete(fields: GemField[:]) -> i64 {
        var n = 0;
        for f in fields {
            if !starts_with(f.key, "static_stat") { continue; }
            if f.value.len == 0 { return -1; }
            if ends_with(f.key, "_id") {
                n++; var count = 0;
                for g in fields { if starts_with(g.key, "static_stat") && ends_with(g.key, "_id") && f.value == g.value { count++; } }
                if count != 1 || gem_value(fields, str(f.key[..f.key.len - 3], "_value")).len == 0 { return -1; }
            } else if !ends_with(f.key, "_value") || gem_value(fields, str(f.key[..f.key.len - 6], "_id")).len == 0 { return -1; }
        }
        return n;
    }
    let n = complete(left); if n <= 0 || complete(right) != n { return false; }
    for f in left {
        if !starts_with(f.key, "static_stat") || !ends_with(f.key, "_id") { continue; }
        var found = false;
        for g in right {
            if starts_with(g.key, "static_stat") && ends_with(g.key, "_id") && g.value == f.value {
                if gem_value(left, str(f.key[..f.key.len - 3], "_value")) != gem_value(right, str(g.key[..g.key.len - 3], "_value")) { return false; }
                found = true; break;
            }
        }
        if !found { return false; }
    }
    return true;
}

fn review_kind(key: u8[:], before: u8[:], after: u8[:]) -> const u8[:] {
    if key == "advanced_thaumaturgy_stat_text" { return "Gemling"; }
    if key == "quality_type1_stat_text" { return "Quality"; }
    if after.len == 0 { return "Preserve"; }
    if before.len == 0 { return "Client only"; }
    fn numeric(value: u8[:]) -> bool {
        var digits = false;
        for c in value { if c >= '0' && c <= '9' { digits = true; } else if c != '-' && c != '.' && c != '+' { return false; } }
        return digits;
    }
    if numeric(before) && numeric(after) { return "Number"; }
    if ends_with(key, "_text") || ends_with(key, "_description") { return "Description"; }
    return "Other";
}

// A value difference at a reused slot is not evidence of a balance change.
fn numbered_stat(fields: GemField[:], key: u8[:]) -> const u8[:] {
    if !ends_with(key, "_value") || find(key, "_stat") < 0 { return ""; }
    return gem_value(fields, str(key[..key.len - 6], "_id"));
}

// A non-droppable gem can still be granted by a passive. An old disable
// notice warrants editorial review, not a claim about current availability.
fn article_hold(fields: GemField[:], raw: u8[:], title: u8[:]) -> const u8[:] {
    if gem_value(fields, "removal_version").len > 0 || folded(gem_value(fields, "is_in_game")) == "false" { return "Historical"; }
    if find(folded(gem_value(fields, "drop_text")), "only acquired in early access standard league") >= 0 { return "Legacy trade"; }
    if find(raw, str("Disabled the ", title, " Support Gem.")) >= 0 { return "Disable notice"; }
    return "";
}

// Compare visible text. Only mask unsigned magnitudes: signs, units and
// section names must still match. Lower-bound changes must preserve every max.
fn text_delta(before: u8[:], after: u8[:]) -> const u8[:] {
    if before == after { return "Presentation"; }
    if before.len == 0 { return "Client only"; }
    if after.len == 0 { return "Wiki only"; }
    fn shape(text: u8[:], ranges: bool) -> u8[>..] {
        var out = str(""); var i = 0;
        while i < text.len {
            if !digit(text[i]) { out.push(text[i]); i++; continue; }
            let start = i;
            while i < text.len && digit(text[i]) { i++; }
            if i + 1 < text.len && text[i] == '.' && digit(text[i + 1]) {
                i++; while i < text.len && digit(text[i]) { i++; }
            }
            if !ranges { out.push(0); }
            else if start > 0 && text[start - 1] == '(' && i + 1 < text.len && text[i] == '-' && digit(text[i + 1]) { out.push('0'); }
            else { out.append(text[start..i]); }
        }
        return out;
    }
    if shape(before, true) == after { return "Zero lower bound"; }
    if shape(before, false) == shape(after, false) { return "Numbers"; }
    var lines = 0;
    for line in split(before, "<br>") { lines--; }
    for line in split(after, "<br>") { lines++; }
    if lines != 0 { return if lines > 0 { "More client lines" } else { "More wiki lines" }; }
    return "Wording or effect";
}

// Only explicit grant sentences, not item mentions in prose or history.
fn item_grants<F>(text: u8[:]) {
    if !starts_with(text, "Granted as ") { return; }
    let prefix, list, found = split_once(text, " from "); if !found { return; }
    for part, i in split(list, "{{il|") {
        if i == 0 { continue; }
        let title, rest, closed = split_once(part, "}}");
        let name = trim(title);
        if !closed || name.len == 0 || find(name, "|") >= 0 || find(name, "=") >= 0 || find(name, "{") >= 0 { continue; }
        F(name);
    }
}

// Visible text hides link targets and other wiki syntax. Never replace a
// description unless its raw markup and all non-numeric text survive intact.
fn queue_edit(field: u8[:], before: u8[:], after: u8[:]) -> bool {
    if before == after { return false; }
    if !ends_with(field, "stat_text") { return gem_number(before, true) && gem_number(after, true); }
    fn protected(text: u8[:]) -> u8[>..] {
        var out = str(""); var pos = 0; var depth = 0;
        while pos < text.len {
            let rest = text[pos..];
            if depth == 0 && digit(rest[0]) {
                out.push('#');
                while pos < text.len && digit(text[pos]) { pos++; }
                continue;
            }
            var size = 1;
            if rest[0] == '<' { size = literal_end(rest); }
            if rest[0] == '[' || rest[0] == '{' { depth++; }
            if rest[0] == ']' || rest[0] == '}' { depth--; }
            if rest[0] == '&' || size == 0 {
                let close = if rest[0] == '&' { ';' } else { '>' };
                size = 1;
                while size < rest.len && rest[size - 1] != close { size++; }
            }
            out.append(rest[..size]); pos += size;
        }
        return out;
    }
    return text_delta(before, after) == "Numbers" && protected(before) == protected(after);
}
