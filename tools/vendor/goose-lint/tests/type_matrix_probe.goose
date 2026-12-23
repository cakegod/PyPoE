import std;
import os;
import lint from "../lint";
import support from "./support";

fn prim_name(k: i64) -> const u8[:] {
    if k == lint::TK_BOOL { return "bool"; }
    if k == lint::TK_I8 { return "i8"; }
    if k == lint::TK_I16 { return "i16"; }
    if k == lint::TK_I32 { return "i32"; }
    if k == lint::TK_I64 { return "i64"; }
    if k == lint::TK_U8 { return "u8"; }
    if k == lint::TK_U16 { return "u16"; }
    if k == lint::TK_U32 { return "u32"; }
    if k == lint::TK_U64 { return "u64"; }
    if k == lint::TK_F32 { return "f32"; }
    if k == lint::TK_F64 { return "f64"; }
    return "";
}

fn type_name(p: lint::Program&, tid: i64) -> const u8[:] {
    if tid < 0 || tid >= p.t_kind.len { return "unknown"; }
    let k = p.t_kind[tid];
    let n = prim_name(k);
    if n != "" { return n; }
    if k == lint::TK_SLICE {
        let e = p.t_elem[tid];
        if e >= 0 && e < p.t_kind.len && p.t_kind[e] == lint::TK_I64 { return "i64[:]"; }
    }
    return "unknown";
}

// Report the element type fact of the generated program's `xs` array literal.
// "unknown" means the linter does not decide the element type.
fn main() {
    let argv = args();
    if argv.len < 2 { abort("usage: type_matrix_probe FILE"); }
    var raw: u8[>..] = [];
    if !read_file(argv[1], raw) { abort("cannot read source"); }
    var p = lint::Program {};
    support::init_program(p, raw[..]);
    lint::parse_source(p);
    lint::prepare_facts(p);
    var bi: i64 = -1;
    for b, i in p.bindings {
        if b.kind != lint::BK_LET { continue; }
        if p.source[b.name_start..b.name_end] == "xs" { bi = i; break; }
    }
    if bi < 0 { print("unknown"); return; }
    let tid = lint::binding_type(p, bi, 0);
    if tid < 0 || tid >= p.t_kind.len || p.t_kind[tid] != lint::TK_ARRAY {
        print("unknown");
        return;
    }
    print(type_name(p, p.t_elem[tid]));
}
