namespace maintainer;
import .wikitext;
import profiling from "../profiling";
import std;
import dictionary;

// Match the explicit identity fields of the release family contracts and
// ItemKey. A name, page suffix or guessed skill variant is never an ID.
enum GameBox { Other, Item, Modifier, Passive, Area, Monster, Ascendancy }
struct GameParam { key: const u8[:], value: const u8[:], line: i64 }

fn game_box(raw: u8[:]) -> GameBox {
    // Match the source parser's comment-insensitive template name. Do not
    // expand a computed name or substitute nested template arguments.
    var clean = str(""); var tail: const u8[:] = raw;
    while tail.len > 0 {
        let before, after, comment = split_once(tail, "<!--"); clean.append(before);
        if !comment { break; }
        let hidden, rest, closed = split_once(after, "-->");
        if !closed { return GameBox.Other; } tail = rest;
    }
    let title = wiki_title(clean);
    let name = if starts_with(title, "Template:") { trim(title[9..]) } else { title[..] };
    if name == "Item" { return GameBox.Item; }
    if name == "Mod" { return GameBox.Modifier; }
    if name == "Passive skill" { return GameBox.Passive; }
    if name == "Area" { return GameBox.Area; }
    if name == "Monster" || name == "MonsterBox" { return GameBox.Monster; }
    if name == "Ascendancy class" { return GameBox.Ascendancy; }
    return GameBox.Other;
}
fn game_page_namespace(title: u8[:]) -> const u8[:] {
    let prefix, rest, colon = split_once(title, ':');
    if !colon { return ""; }
    // Repository Site._COMMON: Modifier 10004, Passive Skill 10002,
    // Monster 10006 and Area 10012 are explicit data namespaces.
    for ns in ["Modifier", "Passive Skill", "Area", "Monster"] { if wiki_equal_ci(prefix, ns) { return ns; } }
    if wiki_namespace(prefix).len > 0 || ends_with(prefix, " talk") || contains(["PoE2Wiki", "Path of Exile 2 Wiki", "Widget", "Guide", "Map", "Skill", "Stat", "Buff"], prefix) { return "other"; }
    // A colon in an ordinary article name is not necessarily a namespace.
    return "";
}
fn game_box_namespace(box: GameBox, ns: u8[:]) -> bool {
    return match box {
        Item => ns == "",
        Modifier => ns == "Modifier",
        Passive => ns == "Passive Skill",
        Area => ns == "Area",
        Monster => ns == "" || ns == "Monster",
        Ascendancy => ns == "",
        Other => false,
    };
}
fn game_id_token(value: u8[:], stat: bool = false) -> bool {
    if value.len == 0 { return false; }
    for c in value {
        if !ascii::is_alnum(c) && c != '_' && c != '-' && !(stat && (c == '+' || c == '%')) { return false; }
    }
    return true;
}
fn game_metadata(value: u8[:]) -> bool {
    if !starts_with(value, "Metadata/") { return false; }
    for part in split(value[9..], '/') { if !game_id_token(part) { return false; } }
    return true;
}
fn game_numbered(key: u8[:], prefix: u8[:], suffix: u8[:]) -> bool {
    if !starts_with(key, prefix) || !ends_with(key, suffix) || key.len <= prefix.len + suffix.len { return false; }
    let digits = key[prefix.len..key.len - suffix.len];
    if digits[0] == '0' { return false; }
    for c in digits { if !ascii::is_digit(c) { return false; } }
    return true;
}
fn game_legacy_metadata(id: u8[:]) -> bool {
    if id == "Metadata/Items/Currency/CurrencyVerisiumMetalReroll" { return true; }
    for prefix in ["Metadata/Items/Pinnacle/PinnacleKey", "Metadata/Items/Pinnacle/PinnacleKeyUber"] {
        if starts_with(id, prefix) && contains(["1", "2", "3"], id[prefix.len..]) { return true; }
    }
    return false;
}
fn game_internal_effect(skill: u8[:], description: u8[:]) -> bool {
    return contains(["DoLiterallyNothingPlayer", "UnusablePlayer", "PlaytestAttack", "PlaytestSlam", "PlaytestSpell"], skill) ||
        starts_with(description, "[DNT") || starts_with(description, "[UNUSED");
}

// Field-level evidence is a literal source observation, not a proof of
// availability, a match against a particular client build, or an edit permit.
fn game_provenance(f: profiling::Facts&, evidence: u8[>..]&, offset: i64, title: u8[:], rev: i64, line: i64, certainty: u8[:]) {
    format(evidence, f.rows[offset..f.rows.len - 1], "\t", title, "\t", rev, "\t", line, "\t", certainty, "\n");
}
fn scan_game_page(f: profiling::Facts&, evidence: u8[>..]&, title: u8[:], revision: i64, text: u8[:], draft: bool = false) -> bool {
    if title.len == 0 || revision <= 0 { return false; }
    for c in title { if c < 32 || c == 127 { return false; } }
    let ns = game_page_namespace(title);
    if ns == "other" { return true; }
    var lead: const u8[:] = if starts_with(text, "\xef\xbb\xbf") { trim_start(text[3..]) } else { trim_start(text) };
    while starts_with(lead, "<!--") {
        let hidden, rest, closed = split_once(lead[4..], "-->");
        if !closed { break; } lead = trim_start(rest);
    }
    if wiki_prefix_ci(lead, "#redirect") { return true; }
    fn unresolved(reason: u8[:], line: i64) {
        let offset = f.rows.len;
        f.note("Page", title, "game identity unresolved", reason);
        game_provenance(f, evidence, offset, title, revision, line, "unresolved");
    }
    var selected = default<WikiSpan>(); var selected_box = GameBox.Other;
    var boxes = 0; var eligible = 0; var first_eligible_line = 0; var redirect = false;
    var page_hold: const u8[:] = ""; var hold_line = 0;
    let balanced = each_construct(text, true, draft) { span =>
        if span.redirect { redirect = true; }
        if span.kind == WikiKind.Template {
            let raw = text[span.head_start..span.head_end];
            let box = game_box(raw);
            if box != GameBox.Other {
                boxes++;
                if game_box_namespace(box, ns) {
                    eligible++;
                    if first_eligible_line == 0 { first_eligible_line = span.line; }
                    // The shared identity lexer excludes HTML/transclusion,
                    // table, heading, list and nested wiki construct contexts.
                    if span.top && !span.ambiguous {
                        selected = span; selected_box = box;
                    }
                }
            } else if !span.ambiguous && !span.dynamic {
                let name = wiki_title(raw);
                let local = if starts_with(name, "Template:") { trim(name[9..]) } else { name[..] };
                if wiki_equal_ci(local, "Historical content") || wiki_equal_ci(local, "Unreleased") {
                    page_hold = "historical or unreleased article"; hold_line = span.line;
                } else if wiki_equal_ci(local, "Nobots") || wiki_equal_ci(local, "Bots") {
                    page_hold = "article has bot restrictions"; hold_line = span.line;
                }
            }
        }
    };
    if redirect { return true; }
    if !balanced {
        // A malformed source cannot establish a unique top-level infobox.
        unresolved("unbalanced wiki source", if first_eligible_line > 0 { first_eligible_line } else { 1 });
        return true;
    }
    if eligible == 0 { if ns.len > 0 { unresolved("missing recognised game template", 1); } return true; }
    if selected_box == GameBox.Other { unresolved("nested or ambiguous game template", first_eligible_line); return true; }
    if eligible != 1 || boxes != 1 { unresolved("multiple game templates", selected.line); return true; }

    var fields: GameParam[>..] = [];
    var keys = dictionary<const u8[:], i64> {};
    var valid = true;
    let parsed = each_argument(text, selected, draft) { argument =>
        let key = trim(text[argument.key_start..argument.key_end]);
        let raw = text[argument.value_start..argument.value_end];
        let value = trim(raw);
        let line = argument.line + wiki_lines(text[argument.start..argument.value_start]) + wiki_lines(raw[..raw.len - trim_start(raw).len]);
        if !argument.named || key.len == 0 { valid = false; }
        for c in key { if !ascii::is_alnum(c) && c != '_' && c != '-' && c != ' ' { valid = false; } }
        if valid {
            let prior = keys.get(key);
            if prior {
                if selected_box != GameBox.Item || key != "inventory_icon" { valid = false; }
                else { fields[prior] = GameParam { key, value, line }; }
            } else { keys.insert(key, fields.len); fields.push(GameParam { key, value, line }); }
        }
    };
    if !parsed || !valid { unresolved("ambiguous game template parameters", selected.line); return true; }
    fn field(key: u8[:]) -> GameParam {
        let index = keys.get(key);
        return if index { fields[index] } else { GameParam { key, "", selected.line } };
    }
    fn param_value(key: u8[:]) -> const u8[:] { return field(key).value; }

    var held = false;
    fn hold(reason: u8[:], line: i64) { unresolved(reason, line); held = true; }
    if page_hold.len > 0 { hold(page_hold, hold_line); }
    if param_value("removal_version").len > 0 { hold("historical removal version", field("removal_version").line); }
    if wiki_equal_ci(param_value("release_version"), "unreleased") { hold("unreleased version", field("release_version").line); }
    let availability = field("is_in_game");
    if keys.contains("is_in_game") && !(wiki_equal_ci(availability.value, "true") || wiki_equal_ci(availability.value, "yes") || availability.value == "1") {
        hold("marked unavailable", availability.line);
    }
    var drop = str(param_value("drop_text")); to_lower(drop);
    if find(drop, "only acquired in early access standard league") >= 0 { hold("legacy trade", field("drop_text").line); }

    fn emit(relation: u8[:], kind: u8[:], id: u8[:], line: i64) {
        let offset = f.rows.len;
        f.fact_link("Page", title, relation, kind, id);
        game_provenance(f, evidence, offset, title, revision, line, if held { "candidate" } else { "direct" });
    }
    // These are explicit ID-bearing fields, not names or rendered descriptions.
    // Refuse the entire mixed or dynamic list rather than guessing its pieces.
    fn depend(parameter: GameParam, kind: u8[:], many: bool = false) {
        let metadata = kind == "Item" || kind == "Monster"; let stat = kind == "Stat";
        let values = split(parameter.value, ',');
        if !many && values.len != 1 { return; }
        for part in values {
            let id = trim(part);
            if !(if metadata { game_metadata(id) } else { game_id_token(id, stat) }) { return; }
        }
        let relation = str("game dependency ", parameter.key);
        for part in values { emit(relation, kind, trim(part), parameter.line); }
    }
    if selected_box == GameBox.Item {
        let base = keys.contains("base_item_id"); let metadata = keys.contains("metadata_id");
        let id = field(if base { "base_item_id" } else { "metadata_id" });
        let cls = param_value("class_id");
        let skill = field("skill_id"); let variant = field("gem_effect_id");
        if base == metadata || !game_metadata(id.value) { unresolved("missing or ambiguous explicit item metadata ID", id.line); return true; }
        let forbidden = byte_set("{}[]<>|\r\n\t");
        if cls.len == 0 || find_any(cls, forbidden) >= 0 { unresolved("missing or dynamic item class", field("class_id").line); return true; }
        let gem = contains(["Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"], cls);
        if game_legacy_metadata(id.value) { hold("legacy metadata alias requires reviewed migration", id.line); }
        if gem && game_internal_effect(skill.value, param_value("gem_description")) { hold("internal or placeholder skill", skill.line); }
        let disabled = find(text, str("Disabled the ", title, " Support Gem."));
        if gem && disabled >= 0 { hold("disable notice", 1 + wiki_lines(text[..disabled])); }
        if (keys.contains("rarity_id") && param_value("rarity_id") != "normal") || (!gem && param_value("base_item").len > 0) {
            unresolved("non-normal or unique article is not an ordinary base item", field("rarity_id").line);
            // base_item_id on a unique proves a base dependency, not that
            // this page is the base item or an exported unique record.
            if base { depend(id, "Item"); }
            return true;
        }
        if gem {
            depend(id, "Item");
            if !game_id_token(skill.value) { unresolved("missing or invalid explicit skill_id", skill.line); return true; }
            depend(skill, "Skill");
            if game_id_token(variant.value) {
                emit("game identity", "Gem", str(id.value, "#", variant.value), variant.line);
            } else { unresolved("missing or invalid explicit gem_effect_id", variant.line); }
            depend(field("additional_skill_ids"), "Skill", true);
        } else {
            if keys.contains("skill_id") || keys.contains("gem_effect_id") {
                unresolved("skill variant fields on non-gem item class", selected.line); return true;
            }
            emit("game identity", "Item", id.value, id.line);
        }
        var progression = dictionary<const u8[:], bool> {};
        for p in fields {
            if game_numbered(p.key, "implicit", "") { depend(p, "Modifier"); }
            if game_numbered(p.key, "static_stat", "_id") || game_numbered(p.key, "quality_type1_stat", "_id") || game_numbered(p.key, "stat", "_id") { depend(p, "Stat"); }
            // Long numbered gem tables often repeat the same ID at 40
            // levels. Retain one dependency and its first field citation.
            let level, stat_key, numbered = split_once(p.key, "_");
            if numbered && game_numbered(level, "level", "") && game_numbered(stat_key, "stat", "_id") && game_id_token(p.value, true) && progression.insert(p.value, true) {
                depend(GameParam { "progression_stat_id", p.value, p.line }, "Stat");
            }
        }
    } else {
        let identity_key = if selected_box == GameBox.Monster { "metadata_id" } else { "id" };
        let id = field(identity_key);
        if !(if selected_box == GameBox.Monster { game_metadata(id.value) } else { game_id_token(id.value) }) {
            unresolved(if selected_box == GameBox.Ascendancy { "ascendancy has no explicit internal id" } else { "missing or invalid explicit record id" }, id.line); return true;
        }
        let kind = match selected_box { Modifier => "Modifier", Passive => "Passive", Area => "Area", Monster => "Monster", Ascendancy => "Ascendancy", _ => "" };
        if selected_box == GameBox.Ascendancy && param_value("name").len == 0 { unresolved("ascendancy has no explicit name", selected.line); return true; }
        emit("game identity", kind, id.value, id.line);
        for p in fields {
            if selected_box == GameBox.Modifier || selected_box == GameBox.Passive {
                if game_numbered(p.key, "stat", "_id") { depend(p, "Stat"); }
                else if p.key == "granted_skill" { depend(p, "Skill", true); }
            } else if selected_box == GameBox.Area {
                if p.key == "parent_area_id" { depend(p, "Area"); }
                else if p.key == "connection_ids" { depend(p, "Area", true); }
                else if p.key == "modifier_ids" { depend(p, "Modifier", true); }
                else if p.key == "boss_monster_ids" { depend(p, "Monster", true); }
            } else if selected_box == GameBox.Monster && p.key == "skill_ids" { depend(p, "Skill", true); }
        }
    }
    return true;
}
