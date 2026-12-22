namespace lint;
import std;
import .rules;

let directive = "// goose-lint: expect ";
struct Token { start: i64, end: i64 }

fn letter(c: u8) -> bool { c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') }
fn word_char(c: u8) -> bool { letter(c) || (c >= '0' && c <= '9') }

fn tokenize(s: u8[:], tokens: Token[>..]&, notes: Token[>..]&) {
    var i = 0;
    while i < s.len {
        let c = s[i];
        let start = i;
        i++;
        if is_space(c) { continue; }
        if c == '/' && i < s.len && s[i] == '/' {
            while i < s.len && s[i] != '\n' { i++; }
            if starts_with(s[start..i], directive) { notes.push(Token { start, i }); }
            continue;
        }
        if c == '/' && i < s.len && s[i] == '*' {
            i++;
            var depth = 1;
            while depth > 0 && i < s.len {
                if starts_with(s[i..], "/*") { depth++; i += 2; }
                else if starts_with(s[i..], "*/") { depth--; i += 2; }
                else { i++; }
            }
            continue;
        }
        if word_char(c) { while i < s.len && word_char(s[i]) { i++; } }
        else if starts_with(s[start..], "\"\"\"") {
            i += 2;
            while i < s.len && !starts_with(s[i..], "\"\"\"") { i++; }
            i = min(i + 3, s.len);
        } else if c == '"' || c == '\'' {
            while i < s.len {
                let ch = s[i];
                i++;
                if ch == c { break; }
                if ch == '\\' && i < s.len { i++; }
            }
        } else if (c == '.' || c == ':') && i < s.len && s[i] == c { i++; }
        tokens.push(Token { start, i });
    }
}

fn match_tokens(raw: u8[:], hits: Hit[>..]&, notes: Token[>..]&) {
    let source = if starts_with(raw, "\xef\xbb\xbf") { raw[3..] } else { raw };
    var tokens: Token[>..] = [];
    tokenize(source, tokens, notes);
    fn text(j: i64) -> const u8[:] {
        if j < 0 || j >= tokens.len { return ""; }
        return source[tokens[j].start..tokens[j].end];
    }
    fn name(j: i64) -> bool { let t = text(j); return t.len > 0 && letter(t[0]); }
    fn pattern(j: i64, parts: const u8[:][:]) -> bool {
        for part, k in parts { if text(j + k) != part { return false; } }
        return true;
    }
    // In a type position, T[T.len] can be a valid fixed array declaration.
    // Match only simple operands with an unambiguous expression introducer.
    fn value_position(j: i64) -> bool {
        let prev = text(j - 1);
        if j == 0 { return true; }
        if prev == "=" { return text(j - 3) == "let" || text(j - 3) == "var"; }
        if prev == "(" { return name(j - 2) && text(j - 3) != "fn"; }
        return prev == "return" || prev == "if" || prev == "while" || prev == "{" || prev == ";";
    }
    var line = 1;
    var line_start = 0;
    var pos = 0;
    for t, i in tokens {
        let word = text(i);
        var rule = Id.CountedLoop;
        if word == "for" && name(i + 1) && pattern(i + 2, ["in", "0", ".."])
            && name(i + 5) && pattern(i + 6, [".", "len", "{"]) { rule = Id.CountedLoop; }
        else if word == "as" && text(i + 1) == "!" { rule = Id.UncheckedCast; }
        else if word == "[" && name(i - 1) && value_position(i - 1)
            && pattern(i + 1, [text(i - 1), ".", "len", "]"]) { rule = Id.IndexLen; }
        else { continue; }
        while pos < t.start {
            if source[pos] == '\n' { line++; line_start = pos + 1; }
            pos++;
        }
        let idx = find_index(rules) { it.code == rule };
        hits.push(Hit { idx, line, t.start - line_start + 1, t.start + raw.len - source.len, t.end - t.start });
    }
}

// Only a real line comment can suppress a diagnostic. Consume one finding,
// never a whole file, and report stale or misspelled expectations in place.
fn scan(raw: u8[:], hits: Hit[>..]&) {
    var notes: Token[>..] = [];
    var found: Hit[>..]   = [];
    match_tokens(raw, found, notes);
    let bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    var next = 0;
    var line = 1;
    var start = bom;
    var pos = bom;
    for note in notes {
        let at = note.start + bom;
        while pos < at {
            if raw[pos] == '\n' { line++; start = pos + 1; }
            pos++;
        }
        let id, reason, has_reason = split_once(trim(raw[at + directive.len..note.end + bom]), ' ');
        var matched = false;
        while next < found.len && found[next].offset < at {
            let hit = found[next];
            if !matched && hit.line == line && rules[hit.rule].id == id { matched = true; }
            else { hits.push(hit); }
            next++;
        }
        if !matched {
            let idx = find_index(rules) { it.code == Id.UnmetExpectation };
            hits.push(Hit { idx, line, at - start + 1, at, 2 });
        }
    }
    hits.append(found[next..]);
}
