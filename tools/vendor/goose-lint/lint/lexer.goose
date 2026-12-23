namespace lint;
import std;

// Token kinds. Operators and keywords keep their exact spelling in the source
// slice; the parser compares text at token boundaries, so comments, strings,
// raw strings and character literals can never be mistaken for syntax.
let TK_EOF = 0;
let TK_IDENT = 1;
let TK_INT = 2;
let TK_FLOAT = 3;
let TK_STRING = 4;
let TK_CHAR = 5;
let TK_PUNCT = 6;

struct Token { kind: i64, start: i64, end: i64 }
struct Comment { start: i64, end: i64, is_line: bool }

fn letter(c: u8) -> bool { c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') }
fn word_char(c: u8) -> bool { letter(c) || (c >= '0' && c <= '9') }
fn digit(c: u8) -> bool { c >= '0' && c <= '9' }
fn hex_digit(c: u8) -> bool { digit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F') }
fn space(c: u8) -> bool { c == ' ' || c == '\t' || c == '\r' || c == '\n' }

// Line starts are raw byte offsets, including the BOM allowance in the first
// entry. A byte column is therefore relative to the first byte after a BOM.
fn build_lines(source: u8[:], bom: i64, lines: i64[>..]&) {
    lines.push(bom);
    var i = bom;
    while i < source.len {
        if source[i] == '\n' { lines.push(i + 1); }
        i++;
    }
}

fn tokenize(source: u8[:], bom: i64, tokens: Token[>..]&, comments: Comment[>..]&) {
    var i = bom;
    while i < source.len {
        let c = source[i];
        if space(c) { i++; continue; }
        let start = i;
        if c == '/' && i + 1 < source.len && source[i + 1] == '/' {
            i += 2;
            while i < source.len && source[i] != '\n' { i++; }
            comments.push(Comment { start: start, end: i, is_line: true });
            continue;
        }
        if c == '/' && i + 1 < source.len && source[i + 1] == '*' {
            i += 2;
            var depth = 1;
            while depth > 0 && i < source.len {
                if i + 1 < source.len && source[i] == '/' && source[i + 1] == '*' { depth++; i += 2; }
                else if i + 1 < source.len && source[i] == '*' && source[i + 1] == '/' { depth--; i += 2; }
                else { i++; }
            }
            comments.push(Comment { start: start, end: i, is_line: false });
            continue;
        }
        if c == '"' && i + 2 < source.len && source[i + 1] == '"' && source[i + 2] == '"' {
            i += 3;
            while i + 2 < source.len && !(source[i] == '"' && source[i + 1] == '"' && source[i + 2] == '"') { i++; }
            if i + 2 < source.len { i += 3; } else { i = source.len; }
            tokens.push(Token { TK_STRING, start, i });
            continue;
        }
        if c == '"' || c == '\'' {
            let quote = c;
            i++;
            while i < source.len {
                let ch = source[i];
                i++;
                if ch == quote { break; }
                if ch == '\\' && i < source.len { i++; }
            }
            tokens.push(Token { if c == '"' { TK_STRING } else { TK_CHAR }, start, i });
            continue;
        }
        if letter(c) {
            i++;
            while i < source.len && word_char(source[i]) { i++; }
            tokens.push(Token { TK_IDENT, start, i });
            continue;
        }
        if digit(c) {
            var is_float = false;
            if c == '0' && i + 1 < source.len && (source[i + 1] == 'x' || source[i + 1] == 'X') {
                i += 2;
                while i < source.len && (hex_digit(source[i]) || source[i] == '_') { i++; }
                if i + 1 < source.len && source[i] == '.' && hex_digit(source[i + 1]) {
                    is_float = true;
                    i += 2;
                    while i < source.len && (hex_digit(source[i]) || source[i] == '_') { i++; }
                }
                if i < source.len && (source[i] == 'p' || source[i] == 'P') {
                    is_float = true;
                    i++;
                    if i < source.len && (source[i] == '+' || source[i] == '-') { i++; }
                    while i < source.len && (digit(source[i]) || source[i] == '_') { i++; }
                }
            } else {
                while i < source.len && (digit(source[i]) || source[i] == '_') { i++; }
                if i + 1 < source.len && source[i] == '.' && digit(source[i + 1]) {
                    is_float = true;
                    i += 2;
                    while i < source.len && (digit(source[i]) || source[i] == '_') { i++; }
                }
                if i < source.len && (source[i] == 'e' || source[i] == 'E') {
                    is_float = true;
                    i++;
                    if i < source.len && (source[i] == '+' || source[i] == '-') { i++; }
                    while i < source.len && (digit(source[i]) || source[i] == '_') { i++; }
                }
            }
            tokens.push(Token { if is_float { TK_FLOAT } else { TK_INT }, start, i });
            continue;
        }
        // Longest operators first. A range `..` never swallows a digit that
        // starts a fraction because the number rule only takes a dot followed
        // by a digit.
        var kind = TK_PUNCT;
        if i + 2 < source.len {
            let three = source[start..start + 3];
            if three == ".==" || three == ".!=" || three == "<<=" || three == ">>=" { i += 3; tokens.push(Token { kind, start, i }); continue; }
        }
        if i + 1 < source.len {
            let two = source[start..start + 2];
            if two == "==" || two == "!=" || two == "<=" || two == ">=" || two == "&&" || two == "||"
                || two == "<<" || two == ">>" || two == "::" || two == ".." || two == "=>" || two == "->"
                || two == "+=" || two == "-=" || two == "*=" || two == "/=" || two == "%="
                || two == "&=" || two == "|=" || two == "^=" || two == "++" || two == "--" || two == ".=" {
                i += 2;
                tokens.push(Token { kind, start, i });
                continue;
            }
        }
        i++;
        tokens.push(Token { kind, start, i });
    }
}
