namespace release;
import catalog;
import builder;
import client;
import std;
import json;

// Validate the parsed row in place: unknown fields remain available to the
// journal writer and invalid types never get coerced to default CLI values.
fn string_field(row: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(row, key));
    return value;
}
fn optional_string(row: json::Node&, key: u8[:]) -> bool {
    let field = json::member(row, key);
    guard field else { return true; }
    match field.val { Null => { return true; }, Str => { return true; }, _ => { return false; }, }
}
fn strings(values: json::Node?, nonblank: bool) -> bool {
    guard values else { return true; }
    match values.val { Arr => {}, _ => { return false; }, }
    var valid = true;
    json::each(values) { field =>
        let text, ok = json::as_string(field);
        if !ok || (nonblank && trim(text).len == 0) { valid = false; }
    };
    return valid;
}
fn counts_valid(counts: json::Node?) -> bool {
    guard counts else { return false; }
    match counts.val { Obj => {}, _ => { return false; }, }
    var valid = true;
    json::each(counts) { topic =>
        match topic.val { Obj => {}, _ => { valid = false; }, }
        json::each(topic) { entry =>
            let count, ok = json::as_i64(entry);
            if !ok || count < 0 { valid = false; }
        };
    };
    return valid;
}
fn validate(row: json::Node&, run: u8[:], mode: u8[:]) -> u8[>..] {
    if string_field(row, "run_id") != run { return str("The report belongs to a different run."); }
    if string_field(row, "mode") != mode || (mode != "preview" && mode != "publish" && mode != "verify") { return str("Expected a release ", mode, " report."); }
    if !counts_valid(json::member(row, "counts")) { return str("Invalid comparison counts."); }
    for key in ["topics", "fields", "modules"] {
        if !strings(json::member(row, key), true) { return str("Invalid comparison ", key, "."); }
    }
    let series, has = json::as_string(json::member(row, "series_id"));
    if !optional_string(row, "series_id") || (has && trim(series).len == 0) { return str("Invalid map series ID."); }
    return str("");
}
fn settings_error(row: json::Node&) -> u8[>..] {
    let error = "Approval report has invalid comparison settings.";
    let game, ok = json::as_i64(json::member(row, "game"));
    if !ok { return str(error); }
    for key in ["create", "allow_download"] {
        let field = json::member(row, key);
        if !field && key == "allow_download" { continue; }
        let flag, valid = json::as_bool(field);
        if !valid { return str(error); }
    }
    for key in ["build", "data_dir", "cache_file"] {
        let text, valid = json::as_string(json::member(row, key));
        if !valid { return str(error); }
    }
    for key in ["fields", "modules"] { if !strings(json::member(row, key), false) { return str(error); } }
    if !optional_string(row, "series_id") || !optional_string(row, "scope") { return str(error); }
    return str("");
}
fn context_error(row: json::Node&, run: u8[:], build: u8[:]) -> u8[>..] {
    let game, ok = json::as_i64(json::member(row, "game"));
    let site = string_field(row, "site");
    if !ok || (game != 1 && game != 2) || site != (if game == 1 { "https://www.poewiki.net/api.php" } else { "https://www.poe2wiki.net/api.php" }) { return str("This comparison does not identify a supported wiki. Compare again."); }
    let error = "Approval requires a completed live comparison of a pinned English build.";
    let digest = string_field(row, "bundle_index_sha256");
    if digest.len != 64 || !(all(digest) { contains("0123456789abcdef", it) }) { return str(error); }
    let completed, done = json::as_bool(json::member(row, "completed"));
    let create, specified = json::as_bool(json::member(row, "create"));
    if !done || !completed || !specified || json::member(row, "snapshot") || string_field(row, "mode") != "preview" || string_field(row, "language") != "English" || string_field(row, "data_dir").len == 0 || string_field(row, "run_id") != run { return str(error); }
    let scope, scoped = json::as_string(json::member(row, "scope"));
    if !optional_string(row, "scope") || (scoped && (game != 2 || scope != "implicit")) { return str(error); }
    let topics = json::member(row, "topics");
    if !strings(topics, true) { return str(error); }
    if topics {
        let available = words(if game == 1 { "gems items mods passives areas skills monsters masteries incursion maps map-series atlas-nodes modules artwork" } else { "gems items mods passives areas ascendancies uniques modules artwork data todos" });
        var valid = true;
        json::each(topics) { field =>
            let name, text = json::as_string(field);
            if !text || !(any(available) { it == name }) { valid = false; }
        };
        if !valid { return str(error); }
    }
    let version, present = json::as_string(json::member(row, "build"));
    if !present { return str(error); }
    if version != build { return str("The comparison folder does not match the reviewed build."); }
    return str("");
}
fn journal_error(row: json::Node&, key: u8[:]) -> u8[>..] {
    let field = json::member(row, key);
    if key == "page_id" || key == "revision" {
        let number, ok = json::as_i64(field);
        if ok { return str(""); }
    } else {
        let value, ok = json::as_string(field);
        if ok { return str(""); }
    }
    return str("Invalid journal entry '", key, "'");
}
