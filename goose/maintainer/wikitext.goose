namespace maintainer;
import std;
import json;
import dictionary;
import profiling from "../profiling";

// Lexical source spans, not a MediaWiki expansion or runtime dependency proof.
// Indices are byte offsets, start inclusive and end exclusive.
enum WikiKind { Template, Parameter, Link, External, TemplateData }
struct WikiSpan {
    kind: WikiKind, start: i64, end: i64, head_start: i64, head_end: i64,
    line: i64, dynamic: bool, top: bool, redirect: bool, ambiguous: bool,
}
struct WikiFrame {
    kind: WikiKind, start: i64, head_start: i64, head_end: i64 = -1,
    line: i64, dynamic: bool                                   = false, ambiguous: bool = false, top: bool = false,
}
struct WikiScope { name: const u8[:], line: i64 }
struct WikiArgument {
    start: i64, end: i64, key_start: i64, key_end: i64, value_start: i64, value_end: i64,
    line:  i64, named: bool,
}

fn wiki_fold(c: u8) -> u8 { return if c >= 'A' && c <= 'Z' { c + 32 } else { c }; }
fn wiki_prefix_ci(s: u8[:], prefix: u8[:]) -> bool {
    if prefix.len > s.len { return false; }
    for c, i in prefix { if wiki_fold(s[i]) != wiki_fold(c) { return false; } }
    return true;
}
fn wiki_equal_ci(a: u8[:], b: u8[:]) -> bool { return a.len == b.len && wiki_prefix_ci(a, b); }

fn wiki_namespace(name: u8[:]) -> const u8[:] {
    for ns in ["Talk", "User", "User talk", "File", "File talk", "MediaWiki", "MediaWiki talk",
               "Template", "Template talk", "Help", "Help talk", "Category", "Category talk",
               "Module", "Module talk", "Special", "Media", "Path of Exile 2 Wiki", "Path of Exile 2 Wiki talk", "Widget", "Buff", "Passive Skill", "Modifier", "Monster", "Stat", "Skill", "Area", "Guide", "Map"] {
        if wiki_equal_ci(name, ns) { return ns; }
    }
    if wiki_equal_ci(name, "Image") { return "File"; }
    if wiki_equal_ci(name, "Image talk") { return "File talk"; }
    return "";
}
fn wiki_spaces(raw: u8[:]) -> u8[>..] {
    var out = str("");
    var space = false;
    for c in raw {
        if c == '_' || is_space(c) { space = out.len > 0; continue; }
        if space { out.push(' '); space = false; }
        out.push(c);
    }
    return out;
}
fn wiki_capital(c: u8) -> u8 { return if c >= 'a' && c <= 'z' { c - 32 } else { c }; }

// The API's observed origin title is authoritative beyond known English
// namespaces. Do not silently map project/custom namespace aliases.
fn wiki_title(raw: u8[:]) -> u8[>..] {
    let plain = wiki_spaces(raw);
    let prefix, local, colon = split_once(plain, ':');
    let ns = if colon { wiki_namespace(trim(prefix)) } else { "" };
    var out = str("");
    if ns.len > 0 {
        format(out, ns, ":", trim(local));
        if out.len > ns.len + 1 { out[ns.len + 1] = wiki_capital(out[ns.len + 1]); }
    } else {
        out.append(plain);
        if out.len > 0 { out[0] = wiki_capital(out[0]); }
    }
    return out;
}

// Quoted attributes do not terminate a strip tag early. Return -1 for no
// opaque region; a nonnegative offset is the end, or len+1 if unterminated.
fn wiki_opaque(text: u8[:], start: i64, identity_only: bool = false) -> i64 {
    let tail = text[start..];
    if starts_with(tail, "<!--") {
        let close = find(tail[4..], "-->");
        return if close >= 0 { start + 4 + close + 3 } else { text.len + 1 };
    }
    var n = 1;
    while n < tail.len && ascii::is_alpha(tail[n]) { n++; }
    if n == 1 || n == tail.len || !(is_space(tail[n]) || tail[n] == '>' || tail[n] == '/') { return -1; }
    let name = tail[1..n];
    var opaque = false;
    for tag in ["nowiki", "pre", "source", "syntaxhighlight", "math", "chem", "score", "timeline", "templatedata"] {
        if wiki_equal_ci(name, tag) { opaque = true; break; }
    }
    if identity_only && (wiki_equal_ci(name, "ref") || wiki_equal_ci(name, "code") || wiki_equal_ci(name, "gallery")) { opaque = true; }
    if !opaque { return -1; }
    var quote: u8 = 0;
    var at = start + n;
    while at < text.len {
        let c = text[at];
        if quote != 0 { if c == quote { quote = 0; } }
        else if c == '"' || c == '\'' { quote = c; }
        else if c == '>' { break; }
        at++;
    }
    if at == text.len { return text.len + 1; }
    if ends_with(trim_end(text[start..at]), "/") { return at + 1; }
    at++;
    // A strip tag's body is literal. The first matching closing tag wins;
    // a nested spelling inside nowiki remains text, not another opener.
    while at < text.len {
        if text[at] == '<' && starts_with(text[at..], "</") && wiki_prefix_ci(text[at + 2..], name) {
            var end = at + 2 + name.len;
            while end < text.len && is_space(text[end]) { end++; }
            if end < text.len && text[end] == '>' { return end + 1; }
        }
        at++;
    }
    return text.len + 1;
}

fn wiki_lines(text: u8[:]) -> i64 {
    var n = 0;
    for c in text { if c == '\n' { n++; } }
    return n;
}
fn wiki_redirect(text: u8[:]) -> i64 {
    var at = if starts_with(text, "\xef\xbb\xbf") { 3 } else { 0 };
    while at < text.len {
        if is_space(text[at]) { at++; continue; }
        if starts_with(text[at..], "<!--") {
            at = wiki_opaque(text, at); continue;
        }
        break;
    }
    if at >= text.len || !wiki_prefix_ci(text[at..], "#redirect") { return -1; }
    at += 9;
    if at < text.len && text[at] == ':' { at++; }
    while at < text.len {
        if is_space(text[at]) { at++; continue; }
        if starts_with(text[at..], "<!--") { at = wiki_opaque(text, at); continue; }
        break;
    }
    return if at < text.len && starts_with(text[at..], "[[") { at } else { -1 };
}
fn wiki_width(k: WikiKind) -> i64 { return match k { Parameter => 3, External => 1, _ => 2 }; }
fn wiki_close(k: WikiKind) -> const u8[:] { return match k { Template => "}}", Parameter => "}}}", Link => "]]", External => "]", TemplateData => "" }; }

// In identity mode an apparent infobox inside ordinary HTML markup is not
// a top-level article template. This is intentionally conservative about
// omitted HTML closing tags; the generic reference scanner still scans them.
fn wiki_html(text: u8[:], start: i64) -> i64, i64, const u8[:] {
    var at = start + 1;
    let closing = at < text.len && text[at] == '/';
    if closing { at++; }
    let from = at;
    if at == text.len || !ascii::is_alpha(text[at]) { return -1, 0, ""; }
    while at < text.len && (ascii::is_alnum(text[at]) || text[at] == '-' || text[at] == ':') { at++; }
    if at == text.len || !(is_space(text[at]) || text[at] == '>' || text[at] == '/') { return -1, 0, ""; }
    let tag = text[from..at];
    var empty = false;
    for name in ["area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"] {
        if wiki_equal_ci(tag, name) { empty = true; break; }
    }
    // Unknown but syntactically valid tags are wrappers in identity mode:
    // treating them as text could manufacture a direct top-level identity.
    var quote: u8 = 0;
    while at < text.len {
        let c = text[at];
        if quote != 0 { if c == quote { quote = 0; } }
        else if c == '"' || c == '\'' { quote = c; }
        else if c == '>' { return at + 1, if empty || ends_with(trim_end(text[start..at]), "/") { 0 } else if closing { -1 } else { 1 }, tag; }
        at++;
    }
    return text.len + 1, 0, tag;
}

// One iterative lexical walk. Separators belong only to the current frame;
// outer argument splitting uses the same opaque/nesting rules.
fn wiki_walk<F, S>(text: u8[:], locate_redirect: bool, identity_only: bool, malformed_line: i64&, draft: bool) -> bool {
    var frames: WikiFrame[>..<] = [];
    let redirect = if locate_redirect { wiki_redirect(text) } else { -1 };
    var at = 0;
    var line = 1;
    var html: const u8[:][>..<] = [];
    var table_depth = 0;
    var scopes: WikiScope[>..<] = [];
    var leading = true;
    var wrapped_line = false;
    fn skip_region(end: i64, comment: bool) {
        let lines = wiki_lines(text[at..end]);
        if lines > 0 { line += lines; leading = comment; wrapped_line = false; }
        else if !comment { leading = false; }
        at = end;
    }
    fn push(kind: WikiKind, ambiguous: bool = false) {
        if frames.len > 0 {
            let outer = &frames[frames.len - 1];
            if outer.head_end < 0 { outer.dynamic = true; }
        }
        let width = wiki_width(kind);
        frames.push(WikiFrame { kind: kind, start: at, head_start: at + width, line: line, ambiguous: ambiguous || scopes.len > 0, top: frames.len == 0 && html.len == 0 && table_depth == 0 && !wrapped_line });
        at += width;
    }
    while at < text.len {
        let c = text[at]; let rest = text[at..];
        if c == '<' {
            // Exported flavour text has literal <<Whispers>> markers. Only
            // draft parsing opts in; never reinterpret wiki HTML identity.
            if draft && starts_with(rest, "<<") {
                var end = at + 2;
                while end < text.len && (ascii::is_alnum(text[end]) || text[end] == ' ' || text[end] == '-' || text[end] == '_') { end++; }
                if end == at + 2 || end + 2 > text.len || text[end..end + 2] != ">>" || (end + 2 < text.len && text[end + 2] == '>') {
                    malformed_line = line; return false;
                }
                if frames.len > 0 && frames[frames.len - 1].head_end < 0 { frames[frames.len - 1].dynamic = true; }
                skip_region(end + 2, false); continue;
            }
            let end = wiki_opaque(text, at, identity_only);
            if end > text.len { malformed_line = if frames.len > 0 { frames[0].line } else { line }; return false; }
            if end >= 0 {
                if !identity_only && wiki_prefix_ci(rest, "<templatedata") && rest.len > 13
                    && (is_space(rest[13]) || rest[13] == '>' || rest[13] == '/') {
                    let close = rfind(text[at..end], "</");
                    if close > 13 {
                        var body = at + 13;
                        var quote: u8 = 0;
                        while body < at + close {
                            let b = text[body]; body++;
                            if quote != 0 { if b == quote { quote = 0; } }
                            else if b == '"' || b == '\'' { quote = b; }
                            else if b == '>' { break; }
                        }
                        F(WikiSpan { WikiKind.TemplateData, at, end, body, at + close, line, false,
                            frames.len == 0, false, false });
                    }
                }
                if frames.len > 0 && frames[frames.len - 1].head_end < 0 && (identity_only || !starts_with(rest, "<!--")) { frames[frames.len - 1].dynamic = true; }
                skip_region(end, starts_with(rest, "<!--")); continue;
            }
            if identity_only || wiki_prefix_ci(rest, "<noinclude") || wiki_prefix_ci(rest, "</noinclude") || wiki_prefix_ci(rest, "<includeonly") || wiki_prefix_ci(rest, "</includeonly") || wiki_prefix_ci(rest, "<onlyinclude") || wiki_prefix_ci(rest, "</onlyinclude") {
                let tag_end, change, tag = wiki_html(text, at);
                if tag_end > text.len { malformed_line = if frames.len > 0 { frames[0].line } else { line }; return false; }
                let inclusion = wiki_equal_ci(tag, "noinclude") || wiki_equal_ci(tag, "includeonly") || wiki_equal_ci(tag, "onlyinclude");
                if tag_end >= 0 && (identity_only || inclusion) {
                    if frames.len > 0 && frames[frames.len - 1].head_end < 0 { frames[frames.len - 1].dynamic = true; }
                    if inclusion {
                        if change > 0 { scopes.push(WikiScope { tag, line }); }
                        if change < 0 {
                            if scopes.len == 0 || !wiki_equal_ci(scopes[scopes.len - 1].name, tag) { malformed_line = line; return false; }
                            scopes.pop();
                        }
                    }
                    if identity_only {
                        if change > 0 { html.push(tag); }
                        if change < 0 {
                            if html.len == 0 || !wiki_equal_ci(html[html.len - 1], tag) { malformed_line = line; return false; }
                            html.pop();
                        }
                    }
                    skip_region(tag_end, false); continue;
                }
            }
        }
        if identity_only && leading && !is_space(c) {
            leading = false;
            if frames.len == 0 {
                if starts_with(rest, "{|") { table_depth++; at += 2; continue; }
                if starts_with(rest, "|}") {
                    if table_depth == 0 { malformed_line = line; return false; }
                    table_depth--; at += 2; continue;
                }
                wrapped_line = c == '*' || c == '#' || c == ';' || c == ':' || c == '=';
            }
        }
        if c == '{' && starts_with(rest, "{{") {
            var braces = 2;
            while braces < rest.len && rest[braces] == '{' { braces++; }
            // Runs of four or more may encode a computed template name.
            // Retain balanced nested spans, but don't certify their names.
            let ambiguous = braces > 3;
            while braces > 3 { push(WikiKind.Template, true); braces -= 2; }
            push(if braces == 3 { WikiKind.Parameter } else { WikiKind.Template }, ambiguous);
            continue;
        }
        if c == '[' {
            if starts_with(rest, "[[") { push(WikiKind.Link); continue; }
            if wiki_prefix_ci(rest, "[http:") || wiki_prefix_ci(rest, "[https:") || starts_with(rest, "[//") {
                push(WikiKind.External); continue;
            }
        }
        if frames.len > 0 {
            let top = frames[frames.len - 1];
            let close = wiki_close(top.kind);
            if starts_with(rest, close) {
                frames.pop();
                let end = at + close.len;
                F(WikiSpan { top.kind, top.start, end, top.head_start,
                    if top.head_end < 0 { at } else { top.head_end }, top.line, top.dynamic,
                    top.top, top.start == redirect, top.ambiguous });
                at = end; continue;
            }
            if c == '|' && top.head_end < 0 { frames[frames.len - 1].head_end = at; }
        } else if (c == '|' || c == '=') && (!identity_only || (html.len == 0 && table_depth == 0 && !wrapped_line)) { S(at, line, c); }
        if c == '\n' { line++; leading = true; wrapped_line = false; }
        at++;
    }
    if frames.len > 0 { malformed_line = frames[0].line; return false; }
    if scopes.len > 0 { malformed_line = scopes[0].line; return false; }
    if identity_only && (html.len > 0 || table_depth > 0) { malformed_line = line; return false; }
    return true;
}
fn each_construct<F>(text: u8[:], identity_only: bool = false, draft: bool = false) -> bool {
    fn ignore(at: i64, line: i64, c: u8) {}
    var malformed_line = 1;
    return wiki_walk(text, true, identity_only, malformed_line, draft, F, ignore);
}
fn each_argument<F>(text: u8[:], span: WikiSpan, draft: bool = false) -> bool {
    if span.kind != WikiKind.Template || span.start < 0 || span.end > text.len
        || span.head_start != span.start + 2 || span.head_end < span.head_start || span.head_end > span.end - 2 { return false; }
    let limit = span.end - 2;
    if span.head_end == limit { return true; }
    if text[span.head_end] != '|' { return false; }
    let offset = span.head_end + 1;
    let body = text[offset..limit];
    var start = 0;
    var equal = -1;
    let first_line = span.line + wiki_lines(text[span.start..offset]);
    var line = first_line;
    fn emit(end: i64) {
        let named = equal >= 0;
        F(WikiArgument { offset + start, offset + end, offset + start,
            if named { offset + equal } else { offset + start },
            if named { offset + equal + 1 } else { offset + start }, offset + end, line, named });
    }
    fn skip(s: WikiSpan) {}
    var malformed_line = 1;
    let complete = wiki_walk(body, false, true, malformed_line, draft, skip) { at, local_line, token =>
        if token == '|' {
            emit(at); start = at + 1; equal = -1; line = first_line + local_line - 1;
        } else if equal < 0 { equal = at; }
    };
    if complete { emit(body.len); }
    return complete;
}

// Named magic words/parser functions are not templates. Unknown colon
// prefixes are kept unresolved because local namespaces/interwiki aliases
// require observed wiki configuration, not assumptions.
fn wiki_magic(name: u8[:]) -> bool {
    let head, tail, colon = split_once(name, ':');
    if starts_with(head, "#") { return true; }
    if head == "!" || head == "=" { return true; }
    if !colon && head.len < 5 { return false; }
    for word in [
        "!", "=", "CURRENTYEAR", "CURRENTMONTH", "CURRENTMONTHNAME", "CURRENTMONTHNAMEGEN",
        "CURRENTMONTHABBREV", "CURRENTDAY", "CURRENTDAY2", "CURRENTDOW", "CURRENTDAYNAME",
        "CURRENTTIME", "CURRENTHOUR", "CURRENTWEEK", "CURRENTTIMESTAMP",
        "LOCALYEAR", "LOCALMONTH", "LOCALMONTHNAME", "LOCALMONTHNAMEGEN", "LOCALMONTHABBREV",
        "LOCALDAY", "LOCALDAY2", "LOCALDOW", "LOCALDAYNAME", "LOCALTIME", "LOCALHOUR",
        "LOCALWEEK", "LOCALTIMESTAMP", "SITENAME", "SERVER", "SERVERNAME", "SCRIPTPATH",
        "STYLEPATH", "CURRENTVERSION", "CONTENTLANGUAGE", "CONTENTLANG", "DIRMARK",
        "DIRECTIONMARK", "PAGEID", "PAGELANGUAGE", "PAGENAME", "PAGENAMEE",
        "FULLPAGENAME", "FULLPAGENAMEE", "BASEPAGENAME", "BASEPAGENAMEE", "ROOTPAGENAME",
        "ROOTPAGENAMEE", "SUBPAGENAME", "SUBPAGENAMEE", "NAMESPACE", "NAMESPACEE",
        "NAMESPACENUMBER", "SUBJECTSPACE", "SUBJECTSPACEE", "ARTICLESPACE", "ARTICLESPACEE",
        "TALKSPACE", "TALKSPACEE", "SUBJECTPAGENAME", "SUBJECTPAGENAMEE", "ARTICLEPAGENAME",
        "ARTICLEPAGENAMEE", "TALKPAGENAME", "TALKPAGENAMEE", "REVISIONID", "REVISIONDAY",
        "REVISIONDAY2", "REVISIONMONTH", "REVISIONMONTH1", "REVISIONYEAR",
        "REVISIONTIMESTAMP", "REVISIONUSER", "REVISIONSIZE", "NUMBEROFPAGES",
        "NUMBEROFARTICLES", "NUMBEROFFILES", "NUMBEROFEDITS", "NUMBEROFVIEWS",
        "NUMBEROFUSERS", "NUMBEROFADMINS", "NUMBEROFACTIVEUSERS", "PAGESINCATEGORY",
        "PAGESINCAT", "PAGESINNAMESPACE", "PAGESINNS", "PROTECTIONLEVEL", "PROTECTIONEXPIRY",
        "PAGESIZE",
    ] { if wiki_equal_ci(trim(head), word) { return true; } }
    if !colon { return false; }
    for word in ["DISPLAYTITLE", "DEFAULTSORT", "DEFAULTSORTKEY", "DEFAULTCATEGORYSORT",
        "formatnum", "lc", "lcfirst", "uc", "ucfirst", "plural", "grammar", "gender",
        "ns", "nse", "int", "urlencode", "anchorencode", "localurl", "fullurl",
        "canonicalurl", "filepath", "bidi", "padleft", "padright",
    ] { if wiki_equal_ci(trim(head), word) { return true; } }
    return false;
}
fn wiki_title_chars(raw: u8[:]) -> bool {
    if raw.len == 0 { return false; }
    for c in raw { if c < 32 && !is_space(c) || c == 127 || contains("<>[]{}|#", c) { return false; } }
    return true;
}
fn wiki_static_title(raw: u8[:]) -> bool {
    if !wiki_title_chars(raw) { return false; }
    for c, i in raw {
        // Entity/URL decoding is deliberately not guessed.
        if c == '%' && i + 2 < raw.len && ascii::hex_value(raw[i + 1]) >= 0 && ascii::hex_value(raw[i + 2]) >= 0 { return false; }
        if c == '&' {
            let tail = raw[i + 1..];
            let end = find(tail[..min(tail.len, 17)], ";");
            if end > 0 && end <= 16 {
                var entity = true;
                for ch in tail[..end] { if !ascii::is_alnum(ch) && ch != '#' { entity = false; break; } }
                if entity { return false; }
            }
        }
    }
    return true;
}
fn wiki_remove_comments(raw: u8[:]) -> u8[>..] {
    var out = str("");
    var at = 0;
    while at < raw.len {
        let start = find(raw[at..], "<!--");
        if start < 0 { out.append(raw[at..]); break; }
        out.append(raw[at..at + start]);
        let end = wiki_opaque(raw, at + start);
        if end > raw.len { break; }
        at = end;
    }
    return out;
}
fn wiki_destination(raw: u8[:], implicit_template: bool) -> u8[>..] {
    var name: const u8[:] = trim(raw);
    let explicit = starts_with(name, ":");
    if explicit { name = trim(name[1..]); }
    let plain = wiki_spaces(name);
    if !wiki_static_title(plain) || plain == "." || plain == ".." || starts_with(plain, "/") || starts_with(plain, "../") || starts_with(plain, "./") { return str(""); }
    let prefix, local, colon = split_once(plain, ':');
    if colon {
        if wiki_namespace(trim(prefix)).len == 0 || trim(local).len == 0 { return str(""); }
        return wiki_title(plain);
    }
    if implicit_template && !explicit { return wiki_title(str("Template:", plain)); }
    return wiki_title(plain);
}
fn wiki_unresolved(kind: u8[:], raw: u8[:]) -> u8[>..] {
    // Limit a dynamic name, preserving UTF-8 code point boundaries and TSV
    // shape even for an enormous computed expression.
    var n = min(raw.len, 240);
    while n < raw.len && n > 0 && (raw[n] & 192) == 128 { n--; }
    var out = str(kind, ": ");
    for c in raw[..n] { out.push(if c < 32 || c == 127 { ' ' } else { c }); }
    if n < raw.len { out.append("..."); }
    return out;
}

fn wiki_contract_key(key: u8[:]) -> bool {
    if key.len == 0 || key.len > 1024 { return false; }
    for c in key { if c < 32 || c == 127 { return false; } }
    return true;
}
fn wiki_static_key(key: u8[:]) -> bool {
    if !wiki_contract_key(key) { return false; }
    for c in key { if contains("<>[]{}|=&", c) { return false; } }
    return true;
}

// Names and aliases are explicit JSON keys, not guessed from prose. A
// conflicting alias does not erase otherwise valid parameter declarations.
fn wiki_template_parameters<F, A>(raw: u8[:]) -> bool, bool {
    if raw.len > 1048576 { return false, false; }
    var quoted = false; var escaped = false; var depth = 0;
    for c in raw {
        if quoted {
            if escaped { escaped = false; }
            else if c == '\\' { escaped = true; }
            else if c == '"' { quoted = false; }
        } else if c == '"' { quoted = true; }
        else if c == '{' || c == '[' { depth++; if depth > 64 { return false, false; } }
        else if c == '}' || c == ']' { depth--; if depth < 0 { return false, false; } }
    }
    var nodes: json::Node[>..] = [];
    var decoded = str("");
    let root, error = json::parse(raw, nodes, decoded);
    guard root else { return false, false; }
    if !(match root.val { Obj => true, _ => false }) { return false, false; }
    var keys = dictionary<const u8[:], bool> {};
    var valid = true;
    json::each(root) { child =>
        if keys.contains(child.key) { valid = false; }
        else { keys.insert(child.key, true); }
    };
    if !valid { return false, false; }
    let params = json::member(root, "params");
    guard params else { return true, true; }
    if !(match params.val { Obj => true, _ => false }) { return false, false; }
    keys.clear();
    json::each(params) { child =>
        if !wiki_contract_key(child.key) || !(match child.val { Obj => true, _ => false }) || keys.contains(child.key) { valid = false; }
        if valid { keys.insert(child.key, true); }
    };
    if !valid { return false, false; }
    var aliases = dictionary<const u8[:], bool> {};
    var alias_valid = true;
    json::each(params) { child =>
        var fields = 0;
        json::each(child) { field => if field.key == "aliases" { fields++; } };
        if fields > 1 { alias_valid = false; }
        let list = json::member(child, "aliases");
        if list {
            if !(match list.val { Arr => true, _ => false }) { alias_valid = false; }
            else {
                json::each(list) { a =>
                    let alias, ok = json::as_string(a);
                    if !ok || !wiki_contract_key(alias) || keys.contains(alias) || aliases.contains(alias) { alias_valid = false; }
                    else { aliases.insert(alias, true); }
                };
            }
        }
    };
    json::each(params) { child =>
        F(child.key);
        if alias_valid {
            let list = json::member(child, "aliases");
            if list { json::each(list) { a => let alias, ok = json::as_string(a); A(child.key, alias); }; }
        }
    };
    return true, alias_valid;
}

// A borrowed key and source line are all the call contract needs; argument
// values and positional spans never enter the index.
struct CallKey { name: const u8[:], line: i64, valid: bool }
fn scan_wikitext(f: profiling::Facts&, evidence: u8[>..]&, title: u8[:], revision: i64, text: u8[:]) -> bool {
    if revision <= 0 || title.len == 0 || contains(title, '\t') || contains(title, '\r') || contains(title, '\n') { return false; }
    let origin = wiki_title(title);
    if !wiki_title_chars(origin) { return false; }
    fn proof(start: i64, line: i64, certainty: u8[:]) {
        // Borrow the exact fact bytes so normalization and literal escaping
        // cannot diverge between graph records and provenance.
        format(evidence, f.rows[start..f.rows.len - 1], "\t", origin, "\t", revision, "\t", line, "\t", certainty, "\n");
    }
    fn edge(from_kind: u8[:], from: u8[:], rel: u8[:], to_kind: u8[:], to: u8[:], line: i64, certainty: u8[:]) {
        let start = f.rows.len;
        f.fact_link(from_kind, from, rel, to_kind, to); proof(start, line, certainty);
    }
    fn link(rel: u8[:], target: u8[:], span: WikiSpan) {
        edge("Page", origin, rel, "Page", target, span.line, if span.ambiguous { "candidate" } else { "direct" });
    }
    fn literal(rel: u8[:], value: u8[:], line: i64, certainty: u8[:]) {
        if value.len == 0 { return; }
        let start = f.rows.len;
        f.note("Page", origin, rel, value); proof(start, line, certainty);
    }
    fn unresolved(kind: u8[:], raw: u8[:], line: i64) {
        literal("unresolved", wiki_unresolved(kind, raw), line, "unresolved");
    }
    // A deeply nested page can otherwise make repeated argument scans
    // quadratic. Bound total rescanned bytes, reporting incomplete coverage.
    var budget = text.len * 8 + 4096;
    var budget_reported = false;
    fn call_line(arg: WikiArgument, start: i64, end: i64) -> i64 {
        var at = start;
        while at < end && is_space(text[at]) { at++; }
        return arg.line + wiki_lines(text[arg.start..at]);
    }
    fn calls(span: WikiSpan, target: u8[:], invoke: bool) {
        if span.head_end >= span.end - 2 {
            if invoke { unresolved("invoke function", "missing function", span.line); }
            return;
        }
        let cost = span.end - span.start;
        if cost > budget {
            if !budget_reported { unresolved("call arguments", "scan budget exceeded", span.line); budget_reported = true; }
            return;
        }
        budget -= cost;
        if !invoke && !contains(text[span.head_end + 1..span.end - 2], '=') { return; }
        var keys:          CallKey[>..] = [];
        var function_name: const u8[:]  = text[..0];
        var function_line = span.line;
        var got_function = false;
        var dynamic = false;
        var positional = 0;
        let complete = each_argument(text, span) { arg =>
            if invoke && !got_function {
                got_function = true;
                function_name = trim(text[arg.start..arg.end]);
                function_line = call_line(arg, arg.start, arg.end);
            } else if arg.named {
                let key = trim(text[arg.key_start..arg.key_end]);
                let valid = wiki_static_key(key);
                keys.push(CallKey { key, call_line(arg, arg.key_start, arg.key_end), valid });
                if !valid { dynamic = true; }
            } else { positional++; }
        };
        if !complete {
            unresolved("call arguments", "incomplete or ambiguous syntax", span.line); return;
        }
        let conditional = span.ambiguous || !span.top;
        var function_id = str("");
        if invoke {
            if !got_function { unresolved("invoke function", "missing function", span.line); return; }
            if !wiki_static_key(function_name) { unresolved("invoke function", function_name, function_line); return; }
            format(function_id, target, "#", function_name);
            edge("Page", origin, "calls function", "LuaFunction", function_id, function_line, if conditional { "candidate" } else { "direct" });
        }
        var counts = dictionary<const u8[:], i64> {};
        let shared_candidate = conditional || dynamic;
        if !shared_candidate && keys.len > 1 {
            for key in keys { let n: i64& = counts.get_or_insert(key.name, 0); n++; }
        }
        for key in keys {
            if !key.valid { unresolved("call argument key", key.name, key.line); continue; }
            var candidate = shared_candidate;
            if !candidate && keys.len > 1 {
                let count = counts.get(key.name); guard count else { abort("missing call argument"); }
                candidate = count > 1;
            }
            if !candidate && positional > 0 && ascii::is_digit(key.name[0]) {
                let number, numeric = parse_int(key.name);
                candidate = numeric && number > 0 && number <= positional;
            }
            let cert = if candidate { "candidate" } else { "direct" };
            if invoke {
                edge("Page", origin, str("passes function argument:", key.name), "LuaFunction", function_id, key.line, cert);
            } else {
                edge("Page", origin, "passes parameter", "TemplateParam", str(target, "#", key.name), key.line, cert);
            }
        }
    }

    fn extract_raw(span: WikiSpan, raw: u8[:]) {
        if span.kind == WikiKind.External { return; }
        if span.kind == WikiKind.TemplateData {
            if !starts_with(origin, "Template:") { return; }
            fn declare(name: u8[:]) {
                literal("parameter declaration", name, span.line, "direct");
                edge("TemplateParam", str(origin, "#", name), "declared_by", "Page", origin, span.line, "direct");
            }
            let valid, aliases = wiki_template_parameters(raw, declare) { name, alias =>
                edge("TemplateParam", str(origin, "#", alias), "aliases", "TemplateParam", str(origin, "#", name), span.line, "direct");
            };
            if !valid { unresolved("templatedata", "invalid or oversized parameter declarations", span.line); }
            else if !aliases { unresolved("templatedata aliases", "invalid or conflicting aliases", span.line); }
            return;
        }
        if span.kind == WikiKind.Parameter {
            // A literal triple-brace name in a template is evidence of a
            // parameter reference, not a formal TemplateData declaration.
            if !starts_with(origin, "Template:") || ends_with(origin, "/doc") || ends_with(origin, "/testcases") { return; }
            if span.dynamic || !wiki_static_key(raw) {
                unresolved("parameter", raw, span.line);
            } else {
                literal("parameter", raw, span.line, "candidate");
                edge("Page", origin, "uses parameter", "TemplateParam", str(origin, "#", raw), span.line, "candidate");
            }
            return;
        }
        if span.kind == WikiKind.Link {
            let rel = if span.redirect { "redirects" } else { "links" };
            let page, anchor, fragment = split_once(raw, '#');
            if !span.dynamic && starts_with(raw, "#") && !span.redirect { return; }
            let target = wiki_destination(page, false);
            if target.len == 0 { unresolved(rel, raw, span.line); }
            else { link(rel, target, span); }
            return;
        }
        let prefix, rest, colon = split_once(raw, ':');
        if colon && wiki_equal_ci(trim(prefix), "#invoke") {
            let module = wiki_spaces(rest);
            // #invoke supplies Module implicitly. A namespace-looking
            // argument requires server-specific resolution and isn't guessed.
            if span.dynamic || !wiki_static_title(module) || contains(module, ':') {
                unresolved("invokes", raw, span.line);
            } else {
                let target = wiki_title(str("Module:", module));
                link("invokes", target, span); calls(span, target, true);
            }
            return;
        }
        if wiki_magic(raw) { return; }
        if colon && (wiki_equal_ci(trim(prefix), "subst") || wiki_equal_ci(trim(prefix), "safesubst")) {
            unresolved("substitution", raw, span.line); return;
        }
        let target = wiki_destination(raw, true);
        if span.dynamic || target.len == 0 { unresolved("transcludes", raw, span.line); }
        else {
            link("transcludes", target, span);
            if starts_with(target, "Template:") { calls(span, target, false); }
        }
    }
    fn extract(span: WikiSpan) {
        let head = text[span.head_start..span.head_end];
        if span.kind != WikiKind.TemplateData && find(head, "<!--") >= 0 {
            let cleaned = wiki_remove_comments(head);
            extract_raw(span, trim(cleaned));
        } else { extract_raw(span, trim(head)); }
    }
    fn ignore(at: i64, line: i64, token: u8) {}
    var malformed_line = 1;
    let complete = wiki_walk(text, true, false, malformed_line, false, extract, ignore);
    if !complete { literal("unresolved", "incomplete lexical construct", malformed_line, "unresolved"); }
    return true;
}
