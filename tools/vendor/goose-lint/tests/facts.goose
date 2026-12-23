import std;
import lint from "../lint";
import support from "./support";

fn append_text(dest: u8[>..]&, text: const u8[:]) {
    for b in text { dest.push(b); }
}
fn eq(label: const u8[:], got: i64, want: i64) {
    if got != want { abort(str(label, ": got ", got, ", want ", want)); }
}
fn eqs(label: const u8[:], got: const u8[:], want: const u8[:]) {
    if got != want { abort(str(label, ": got ", got, ", want ", want)); }
}
fn need(cond: bool, msg: const u8[:]) {
    if !cond { abort(msg); }
}

// Test-only helpers: materialise every node's facts and name a struct/enum
// result without keeping inspection code in the production lint package.
fn resolve_facts(p: lint::Program&) {
    lint::prepare_facts(p);
    for i in 0..p.nodes.len { lint::eval_node(p, i, 0); }
}

fn fact_type_name(p: lint::Program&, node: i64) -> const u8[:] {
    if node < 0 || node >= p.f_type.len { return ""; }
    let t = p.f_type[node];
    if t < 0 || t >= p.t_kind.len { return ""; }
    if p.t_kind[t] != lint::TK_STRUCT && p.t_kind[t] != lint::TK_ENUM { return ""; }
    let bi = p.t_decl[t];
    if bi < 0 || bi >= p.bindings.len { return ""; }
    let b = p.bindings[bi];
    return p.source[b.name_start..b.name_end];
}

fn prepare_only_fixture(raw: u8[:]) {
    var p = lint::Program {};
    support::init_program(p, raw);
    lint::parse_source(p);
    lint::prepare_facts(p);
    for i in 0..p.nodes.len { eq("prepare evaluates no expression node", p.f_done[i], 0); }
    let rr = binding_index(p, "rr", 0);
    need(rr >= 0, "rebind binding exists");
    eq("rebind marked before any evaluation", p.b_mut[rr], 1);
    eq("mutation marking caches no binding root", p.b_root[rr], -2);
    let ar = binding_index(p, "alias", 0);
    need(ar >= 0, "alias binding exists");
    eq("untyped alias does not evaluate initializer", p.f_done[init_node(p, "alias", 0)], 0);
    lint::prepare_facts(p);
    resolve_facts(p);
    eq("rebound reference root unknown", lint::binding_root(p, rr, p.bindings[rr].scope, 0), -1);
}

fn enum_width_fixture(raw: u8[:]) {
    var p = lint::Program {};
    support::init_program(p, raw);
    lint::parse_source(p);
    resolve_facts(p);
    eq("256-variant enum tag width", type_size(p, btype(p, "e256", 0)), 1);
    eq("257-variant enum tag width", type_size(p, btype(p, "e257", 0)), 2);
}
fn find_binding(p: lint::Program&, name: const u8[:], occ: i64) -> i64 {
    var seen = 0;
    for b, bi in p.bindings {
        if b.kind == lint::BK_IMPLICIT { continue; }
        if p.source[b.name_start..b.name_end] != name { continue; }
        if seen == occ { return bi; }
        seen++;
    }
    return -1;
}
fn binding_index(p: lint::Program&, name: const u8[:], occ: i64) -> i64 {
    let bi = find_binding(p, name, occ);
    if bi < 0 { abort(str("missing binding ", name, "#", occ)); }
    return bi;
}
fn init_node(p: lint::Program&, name: const u8[:], occ: i64) -> i64 {
    let bi = binding_index(p, name, occ);
    let d = p.bindings[bi].decl;
    if d < 0 || d >= p.nodes.len { abort(str("missing decl for ", name)); }
    let v = p.nodes[d].c;
    if v < 0 { abort(str("missing init for ", name)); }
    return v;
}
fn find_node(p: lint::Program&, kind: i64, text: const u8[:], occ: i64) -> i64 {
    var seen = 0;
    for n, ni in p.nodes {
        if n.kind != kind { continue; }
        if p.source[n.start..n.end] != text { continue; }
        if seen == occ { return ni; }
        seen++;
    }
    return -1;
}
fn find_name(p: lint::Program&, text: const u8[:], occ: i64) -> i64 {
    let n = find_node(p, lint::NK_NAME, text, occ);
    if n < 0 { abort(str("missing name ", text, "#", occ)); }
    return n;
}
fn find_member(p: lint::Program&, text: const u8[:], occ: i64) -> i64 {
    let n = find_node(p, lint::NK_MEMBER, text, occ);
    if n < 0 { abort(str("missing member ", text, "#", occ)); }
    return n;
}
fn btype(p: lint::Program&, name: const u8[:], occ: i64) -> i64 {
    return lint::binding_type(p, binding_index(p, name, occ), 0);
}
fn broot(p: lint::Program&, name: const u8[:], occ: i64) -> i64 {
    let bi = binding_index(p, name, occ);
    return lint::binding_root(p, bi, p.bindings[bi].scope, 0);
}
fn bwrite(p: lint::Program&, name: const u8[:], occ: i64) -> i64 {
    let bi = binding_index(p, name, occ);
    return lint::binding_writable(p, bi, p.bindings[bi].scope, 0);
}
fn type_kind(p: lint::Program&, tid: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return lint::TK_UNKNOWN; }
    return p.t_kind[tid];
}
fn type_size(p: lint::Program&, tid: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return lint::CAP_UNKNOWN; }
    return lint::type_size(p, tid, 0);
}
fn init_type(p: lint::Program&, name: const u8[:], occ: i64) -> i64 {
    return p.f_type[init_node(p, name, occ)];
}

fn type_fixture(raw: u8[:]) {
    var p = lint::Program {};
    support::init_program(p, raw);

    lint::parse_source(p);
    resolve_facts(p);

    // Fixed, variable, limited, grow-only, grow-shrink and slice kinds.
    let tfixed = btype(p, "fixed", 0);
    eq("fixed kind", type_kind(p, tfixed), lint::TK_ARRAY);
    eq("fixed akind", p.t_akind[tfixed], lint::AK_FIXED);
    eq("fixed cap", p.t_cap[tfixed], 3);
    eq("fixed mask", p.f_mask[find_name(p, "fixed", 0)], lint::BR_FIXED);
    eq("fixed elem kind", type_kind(p, p.t_elem[tfixed]), lint::TK_I64);
    eq("fixed size", type_size(p, tfixed), 24);
    eq("fixed elem size", type_size(p, p.t_elem[tfixed]), 8);
    eq("fixed linear", lint::type_has_linear(p, p.t_elem[tfixed], 0), lint::FV_NO);
    eq("fixed rel", lint::type_has_relref(p, p.t_elem[tfixed], 0), lint::FV_NO);

    let tvar = btype(p, "vardef", 0);
    eq("var kind", p.t_akind[tvar], lint::AK_VAR);
    eq("var len default", p.t_lenstore[tvar], 4);
    eq("var cap unknown", p.t_cap[tvar], lint::CAP_UNKNOWN);
    eq("var mask", p.f_mask[find_name(p, "vardef", 0)], lint::BR_VAR);
    eq("var size unknown", type_size(p, tvar), lint::CAP_UNKNOWN);
    let tvar16 = btype(p, "var16", 0);
    eq("var16 kind", p.t_akind[tvar16], lint::AK_VAR);
    eq("var16 len", p.t_lenstore[tvar16], 2);

    let tlim = btype(p, "lim", 0);
    eq("lim kind", p.t_akind[tlim], lint::AK_LIMITED);
    eq("lim cap", p.t_cap[tlim], 8);
    eq("lim mask", p.f_mask[find_name(p, "lim", 0)], lint::BR_LIMITED);
    eq("lim size", type_size(p, tlim), 65);
    let tlimdyn = btype(p, "limdyn", 0);
    eq("limdyn kind", p.t_akind[tlimdyn], lint::AK_LIMITED);
    eq("limdyn cap dynamic", p.t_cap[tlimdyn], lint::CAP_DYNAMIC);
    eq("limdyn mask", p.f_mask[find_name(p, "limdyn", 0)], lint::BR_LIMITED);
    eq("limdyn size unknown", type_size(p, tlimdyn), lint::CAP_UNKNOWN);

    let tgrow = btype(p, "grow", 0);
    eq("grow kind", p.t_akind[tgrow], lint::AK_GROW);
    eq("grow cap unknown", p.t_cap[tgrow], lint::CAP_UNKNOWN);
    eq("grow mask", p.f_mask[find_name(p, "grow", 0)], lint::BR_GROW);
    eq("grow growable", p.f_mask[find_name(p, "grow", 0)] & lint::BR_GROWABLE, lint::BR_GROW);
    eq("grow size unknown", type_size(p, tgrow), lint::CAP_UNKNOWN);
    eq("grow writable", bwrite(p, "grow", 0), lint::FV_YES);
    let tshrink = btype(p, "shrink", 0);
    eq("shrink kind", p.t_akind[tshrink], lint::AK_GROWSHRINK);
    eq("shrink mask", p.f_mask[find_name(p, "shrink", 0)], lint::BR_GROWSHRINK);
    eq("shrink growable", p.f_mask[find_name(p, "shrink", 0)] & lint::BR_GROWABLE, lint::BR_GROWSHRINK);

    let tslice = btype(p, "slice", 0);
    eq("slice kind", type_kind(p, tslice), lint::TK_SLICE);
    eq("slice size", type_size(p, tslice), 16);
    eq("slice akind", p.f_akind[find_name(p, "slice", 0)], lint::AK_SLICE);
    eq("slice mask", p.f_mask[find_name(p, "slice", 0)], lint::BR_SLICE);
    eq("slice cap", p.f_cap[find_name(p, "slice", 0)], lint::CAP_UNKNOWN);

    // References: plain, relative, optional, in-pool and const.
    let tpref = btype(p, "pref", 0);
    eq("plain ref kind", type_kind(p, tpref), lint::TK_REF);
    eq("plain ref width", p.t_lenstore[tpref], 0);
    eq("plain ref size resizable", type_size(p, tpref), 16);
    let pref_init = init_node(p, "pref", 0);
    eq("plain ref akind", p.f_akind[pref_init], lint::AK_GROW);
    eq("plain ref mask", p.f_mask[pref_init], lint::BR_GROW);
    eq("plain ref writable", p.f_writable[pref_init], lint::FV_YES);
    eq("plain ref elem", p.f_elem[pref_init], p.t_elem[tgrow]);
    let trel = btype(p, "relref", 0);
    eq("relative ref kind", type_kind(p, trel), lint::TK_REF);
    eq("relative ref width", p.t_lenstore[trel], 4);
    eq("relative ref size", type_size(p, trel), 4);
    eq("relative ref rel fact", lint::type_has_relref(p, trel, 0), lint::FV_YES);
    eq("relative ref a kind", p.f_akind[find_name(p, "relref", 0)], lint::AK_FIXED);
    eq("relative ref load mask", p.f_mask[find_name(p, "relref", 0)], lint::BR_FIXED);
    eq("relative ref loaded plain width", p.t_lenstore[init_type(p, "use_relref", 0)], 0);
    eq("relative ref loaded mask", p.f_mask[init_node(p, "use_relref", 0)], lint::BR_FIXED);
    let topt = btype(p, "optref", 0);
    eq("optional ref kind", type_kind(p, topt), lint::TK_REF);
    need((p.t_flags[topt] & lint::TF_OPTIONAL) != 0, "optional ref flag");
    eq("optional ref size", type_size(p, topt), 8);
    eq("optional ref self-rel", lint::type_has_relref(p, topt, 0), lint::FV_NO);
    let tpool = btype(p, "poolv", 0);
    eq("pool struct size", type_size(p, tpool), 4);
    eq("pool struct relref", lint::type_has_relref(p, tpool, 0), lint::FV_NO);
    let tparr = btype(p, "pool_arr", 0);
    eq("pool array relref", lint::type_has_relref(p, p.t_elem[tparr], 0), lint::FV_NO);
    let tco = btype(p, "co", 0);
    need((p.t_flags[tco] & lint::TF_CONST) != 0, "const ref qualifier");
    eq("const ref writable", p.f_writable[find_name(p, "co", 0)], lint::FV_NO);
    eq("const ref size", type_size(p, tco), 16);

    // Struct layout, pads, names, linear/self-relative/byte-string elements.
    let tpacked = btype(p, "packed_val", 0);
    eq("packed struct kind", type_kind(p, tpacked), lint::TK_STRUCT);
    eq("packed size", type_size(p, tpacked), 21);
    eqs("packed name", fact_type_name(p, find_name(p, "packed_val", 0)), "Packed");
    let tempty = btype(p, "empty_val", 0);
    eq("empty struct size", type_size(p, tempty), 1);
    let tpadslice = btype(p, "pad_slice_val", 0);
    eq("pad before slice size", type_size(p, tpadslice), 25);
    let tpadrel = btype(p, "pad_rel_val", 0);
    eq("pad before relative ref size", type_size(p, tpadrel), 5);
    let troot = p.t_elem[btype(p, "rootp", 0)];
    eq("root struct kind", type_kind(p, troot), lint::TK_STRUCT);
    eq("root struct no packed size", type_size(p, troot), lint::CAP_UNKNOWN);
    eq("root struct fixed class no", lint::type_is_fixed_class(p, troot), lint::FV_NO);
    eq("root ref size", type_size(p, btype(p, "rootp", 0)), 8);
    eq("root ref linear", lint::type_has_linear(p, troot, 0), lint::FV_NO);
    let tplain = btype(p, "pe", 0);
    eq("plain enum kind", type_kind(p, tplain), lint::TK_ENUM);
    eq("plain enum size", type_size(p, tplain), 10);
    eq("plain enum fixed class", lint::type_is_fixed_class(p, tplain), lint::FV_YES);
    eq("plain enum linear", lint::type_has_linear(p, tplain, 0), lint::FV_NO);
    eq("plain enum rel", lint::type_has_relref(p, tplain, 0), lint::FV_NO);
    let tpad_enum = btype(p, "pad_enum_val", 0);
    eq("enum payload bare and explicit pad size", type_size(p, tpad_enum), 22);
    let tvar_enum = p.t_elem[btype(p, "ev", 0)];
    need((p.t_flags[tvar_enum] & lint::TF_ENUM_VAR) != 0, "variable enum flag");
    eq("variable enum no size", type_size(p, tvar_enum), lint::CAP_UNKNOWN);
    eq("variable enum fixed class no", lint::type_is_fixed_class(p, tvar_enum), lint::FV_NO);
    eq("variable enum linear", lint::type_has_linear(p, tvar_enum, 0), lint::FV_NO);
    eq("resizable variable enum ref size", type_size(p, btype(p, "ev", 0)), 16);
    let trelenum = btype(p, "re", 0);
    eq("in-pool rel enum size", type_size(p, trelenum), 5);
    eq("in-pool rel enum rel", lint::type_has_relref(p, trelenum, 0), lint::FV_NO);
    eq("in-pool rel enum linear", lint::type_has_linear(p, trelenum, 0), lint::FV_NO);
    let trelvar = p.t_elem[btype(p, "rv", 0)];
    eq("variable rel enum rel", lint::type_has_relref(p, trelvar, 0), lint::FV_YES);
    eq("variable rel enum linear", lint::type_has_linear(p, trelvar, 0), lint::FV_NO);
    // A fixed-mode enum with a plain-reference payload to a generic type:
    // fixed class and properties are known, but the payload layout cannot be
    // instantiated, so its size stays unknown.
    let tgenenum = btype(p, "gen_enum_val", 0);
    eq("generic enum fixed class", lint::type_is_fixed_class(p, tgenenum), lint::FV_YES);
    eq("generic enum linear", lint::type_has_linear(p, tgenenum, 0), lint::FV_NO);
    eq("generic enum rel", lint::type_has_relref(p, tgenenum, 0), lint::FV_NO);
    eq("generic enum size unknown", type_size(p, tgenenum), lint::CAP_UNKNOWN);
    let tlc = btype(p, "lc_val", 0);
    eq("linear struct size", type_size(p, tlc), 8);
    eq("linear struct holds linear", lint::type_has_linear(p, tlc, 0), lint::FV_YES);
    let tlin = btype(p, "lin", 0);
    eq("linear alias kind", type_kind(p, tlin), lint::TK_I64);
    need((p.t_flags[tlin] & lint::TF_LINEAR) != 0, "linear alias flag");
    eq("linear alias prop", lint::type_has_linear(p, tlin, 0), lint::FV_YES);
    eq("linear alias size", type_size(p, tlin), 8);
    let tlinarr = btype(p, "linear_arr", 0);
    eq("linear element", lint::type_has_linear(p, p.t_elem[tlinarr], 0), lint::FV_YES);
    let trelcell = btype(p, "rel", 0);
    eq("rel cell size", type_size(p, trelcell), 4);
    eq("rel cell relref", lint::type_has_relref(p, trelcell, 0), lint::FV_YES);
    let trelarr = btype(p, "rel_arr", 0);
    eq("rel array element relref", lint::type_has_relref(p, p.t_elem[trelarr], 0), lint::FV_YES);
    let tbytesarr = btype(p, "bytes_arr", 0);
    eq("bytes array element linear", lint::type_has_linear(p, p.t_elem[tbytesarr], 0), lint::FV_NO);
    eq("bytes array element relref", lint::type_has_relref(p, p.t_elem[tbytesarr], 0), lint::FV_NO);
    let tbytes = btype(p, "bytesv", 0);
    eq("byte string holder size", type_size(p, tbytes), 16);

    let tinner = btype(p, "outer_inner", 0);
    eq("inner struct size", type_size(p, tinner), 9);
    eqs("inner struct name", fact_type_name(p, init_node(p, "outer_inner", 0)), "Inner");
    let tarr = btype(p, "outer_arr", 0);
    eq("outer arr size", type_size(p, tarr), 32);
    eq("outer arr cap", p.t_cap[tarr], 4);
    let tsl = btype(p, "outer_sl", 0);
    eq("outer slice size", type_size(p, tsl), 16);
    let tgrowm = btype(p, "outer_grow", 0);
    eq("outer grow size unknown", type_size(p, tgrowm), lint::CAP_UNKNOWN);
    let tfour = btype(p, "four_alias", 0);
    eq("alias resolves array", type_kind(p, tfour), lint::TK_ARRAY);
    eq("alias cap", p.t_cap[tfour], 4);
    eq("alias size", type_size(p, tfour), 32);
    let tfour_plain = btype(p, "fixed", 0);
    need(type_kind(p, tfour_plain) == lint::TK_ARRAY, "plain fixed kind");
    eq("alias equality", lint::type_equal(p, tfour, tfour_plain, 0), lint::FV_NO);
    let tfour3 = btype(p, "four3", 0);
    eq("alias equal same shape", lint::type_equal(p, tfour, tfour3, 0), lint::FV_YES);

    let tgen = btype(p, "gen", 0);
    eq("generic struct kind", type_kind(p, tgen), lint::TK_STRUCT);
    eq("generic struct size unknown", type_size(p, tgen), lint::CAP_UNKNOWN);
    eq("generic struct linear unknown", lint::type_has_linear(p, tgen, 0), lint::FV_UNKNOWN);
    eq("generic struct rel unknown", lint::type_has_relref(p, tgen, 0), lint::FV_UNKNOWN);
    eq("generic args count", p.t_args_len[tgen], 1);
    eq("generic arg kind", type_kind(p, p.t_args[p.t_args_start[tgen]]), lint::TK_I64);

    // Literals, indexing, slicing, casts and unknown states.
    let tstr = init_type(p, "lit", 0);
    eq("string literal kind", type_kind(p, tstr), lint::TK_SLICE);
    eq("string literal const", p.t_flags[tstr] & lint::TF_CONST, lint::TF_CONST);
    eq("string literal mask", p.f_mask[init_node(p, "lit", 0)], lint::BR_SLICE);
    eq("string literal writable", p.f_writable[init_node(p, "lit", 0)], lint::FV_NO);
    eq("string literal size", type_size(p, tstr), 16);
    let tarrlit = init_type(p, "arrlit", 0);
    eq("array literal kind", p.t_akind[tarrlit], lint::AK_FIXED);
    eq("array literal cap", p.t_cap[tarrlit], 3);
    eq("array literal elem", type_kind(p, p.t_elem[tarrlit]), lint::TK_I64);
    eq("array literal size", type_size(p, tarrlit), 24);
    eq("array literal mask", p.f_mask[init_node(p, "arrlit", 0)], lint::BR_FIXED);
    eq("array literal root temp", p.r_kind[p.f_root[init_node(p, "arrlit", 0)]], lint::RK_TEMP);
    let tint = init_type(p, "zero", 0);
    eq("int natural kind", type_kind(p, tint), lint::TK_I64);
    eq("int size", type_size(p, tint), 8);
    let tidx = init_type(p, "fixed_index", 0);
    eq("index load kind", type_kind(p, tidx), lint::TK_I64);
    eq("index writable", p.f_writable[init_node(p, "fixed_index", 0)], lint::FV_YES);
    let tslc = init_type(p, "fixed_slice", 0);
    eq("slice expr kind", type_kind(p, tslc), lint::TK_SLICE);
    eq("slice expr writable", p.f_writable[init_node(p, "fixed_slice", 0)], lint::FV_YES);

    // Const storage produces a const slice: no writable push/append.
    eq("const binding writable", bwrite(p, "const_arr", 0), lint::FV_NO);
    let tcs = init_type(p, "const_slice", 0);
    need((p.t_flags[tcs] & lint::TF_CONST) != 0, "const slice qualifier");
    eq("const slice writable", p.f_writable[init_node(p, "const_slice", 0)], lint::FV_NO);
    let tconst_scalar = btype(p, "const_scalar", 0);
    need((p.t_flags[tconst_scalar] & lint::TF_CONST) != 0, "const scalar qualifier");
    let tconst_loaded = lint::load_type(p, tconst_scalar);
    eq("const scalar load kind", type_kind(p, tconst_loaded), lint::TK_I64);
    eq("const scalar load clears const", p.t_flags[tconst_loaded] & lint::TF_CONST, 0);
    let tconst_lin = btype(p, "cl", 0);
    eq("const linear qualifiers", p.t_flags[tconst_lin] & (lint::TF_CONST | lint::TF_LINEAR), lint::TF_CONST | lint::TF_LINEAR);
    let tclload = lint::load_type(p, tconst_lin);
    eq("const linear load kind", type_kind(p, tclload), lint::TK_I64);
    eq("const linear load clears qualifiers", p.t_flags[tclload] & (lint::TF_CONST | lint::TF_LINEAR), 0);
    eq("const linear load linear prop", lint::type_has_linear(p, tclload, 0), lint::FV_NO);
    let tfixed_slice = btype(p, "const_slice", 0);
    need((p.t_flags[tfixed_slice] & lint::TF_CONST) != 0, "loaded slice keeps const");
    let tindexload = init_type(p, "const_index", 0);
    eq("index load kind", type_kind(p, tindexload), lint::TK_I64);
    eq("index load clears const", p.t_flags[tindexload] & lint::TF_CONST, 0);

    // Negative unknown facts: cross-file type, call result, untyped value.
    let tunk = btype(p, "unk_type", 0);
    eq("cross-file type unknown", type_kind(p, tunk), lint::TK_UNKNOWN);
    eq("cross-file size unknown", type_size(p, tunk), lint::CAP_UNKNOWN);
    eq("cross-file linear unknown", lint::type_has_linear(p, tunk, 0), lint::FV_UNKNOWN);
    eq("cross-file rel unknown", lint::type_has_relref(p, tunk, 0), lint::FV_UNKNOWN);
    eq("cross-file writable unknown", bwrite(p, "unk_type", 0), lint::FV_UNKNOWN);
    let call = init_node(p, "callres", 0);
    eq("call type unknown", p.f_type[call], -1);
    eq("call akind unknown", p.f_akind[call], lint::AK_UNKNOWN);
    eq("call elem unknown", p.f_elem[call], -1);
    eq("call writable unknown", p.f_writable[call], lint::FV_UNKNOWN);
    eq("call root kind", p.r_kind[p.f_root[call]], lint::RK_CALL);
    eq("call binding type unknown", type_kind(p, btype(p, "callres", 0)), lint::TK_UNKNOWN);
    eq("call binding writable unknown", bwrite(p, "callres", 0), lint::FV_UNKNOWN);
    let tunknown = btype(p, "unknown_name", 0);
    eq("untyped binding type unknown", type_kind(p, tunknown), lint::TK_UNKNOWN);
    eq("untyped binding root unknown", broot(p, "unknown_name", 0), -1);
    eq("untyped binding writable unknown", bwrite(p, "unknown_name", 0), lint::FV_UNKNOWN);
    eq("untyped param writable unknown", bwrite(p, "untyped", 0), lint::FV_UNKNOWN);

    // checkfree facts remain explicitly unknown, never guessed.
    var all_bce_unknown = true;
    var bi = 0;
    while bi < p.nodes.len {
        if p.f_bce[bi] != lint::BCE_UNKNOWN { all_bce_unknown = false; }
        bi++;
    }
    need(all_bce_unknown, "bce must stay unknown");
}

fn init_of_name(p: lint::Program&, name: const u8[:]) -> i64 {
    return init_node(p, name, 0);
}

fn alias_fixture(raw: u8[:]) {
    var p = lint::Program {};
    support::init_program(p, raw);

    lint::parse_source(p);
    resolve_facts(p);

    let rout = broot(p, "out", 0);
    let rxs = broot(p, "xs", 0);
    let rys = broot(p, "ys", 0);
    let rg = broot(p, "g", 0);
    eq("out root local", p.r_kind[rout], lint::RK_LOCAL);
    eq("xs root param", p.r_kind[rxs], lint::RK_PARAM);
    eq("g root global", p.r_kind[rg], lint::RK_GLOBAL);
    eq("param/param maybe", lint::roots_alias(p, rxs, rys), lint::ALIAS_MAYBE);
    eq("param/local distinct", lint::roots_alias(p, rxs, rout), lint::ALIAS_NO);
    eq("param/global maybe", lint::roots_alias(p, rxs, rg), lint::ALIAS_MAYBE);
    eq("global/local distinct", lint::roots_alias(p, rg, rout), lint::ALIAS_NO);
    eq("same binding maybe", lint::roots_alias(p, rout, broot(p, "out", 0)), lint::ALIAS_MAYBE);

    // Same array through copies/slices stays aliased.
    let rview = p.f_root[init_node(p, "view", 0)];
    eq("slice keeps root", lint::roots_alias(p, rout, rview), lint::ALIAS_MAYBE);
    let rsame = p.f_root[init_node(p, "same", 0)];
    eq("non-fixed alias keeps root", lint::roots_alias(p, rout, rsame), lint::ALIAS_MAYBE);
    let rfixedcopy = broot(p, "fixed_copy", 0);
    let rothercopy = broot(p, "other_copy", 0);
    eq("fixed copy is fresh local", p.r_kind[rfixedcopy], lint::RK_LOCAL);
    eq("fixed copies distinct", lint::roots_alias(p, rfixedcopy, rothercopy), lint::ALIAS_NO);

    // Inline fields under one root diverge by field identity.
    let rpa = find_member(p, "p.arr", 0);
    let rpb = find_member(p, "p.arr", 1);
    let rpg = find_member(p, "p.grow", 0);
    let rpia = find_member(p, "p.inner.a", 0);
    let rpib = find_member(p, "p.inner.b", 0);
    let rpia2 = find_member(p, "p.inner.a", 1);
    eq("same member maybe", lint::roots_alias(p, p.f_root[rpa], p.f_root[rpb]), lint::ALIAS_MAYBE);
    eq("distinct inline fields", lint::roots_alias(p, p.f_root[rpg], p.f_root[rpia]), lint::ALIAS_NO);
    eq("nested inline fields", lint::roots_alias(p, p.f_root[rpia], p.f_root[rpib]), lint::ALIAS_NO);
    eq("same nested field maybe", lint::roots_alias(p, p.f_root[rpia], p.f_root[rpia2]), lint::ALIAS_MAYBE);

    // Slice fields and values behind a slice have unknown roots.
    let rsl1 = find_member(p, "p.sl1", 0);
    let rsl2 = find_member(p, "p.sl2", 0);
    eq("slice field root unknown", p.f_root[rsl1], -1);
    eq("two slice fields unknown", lint::roots_alias(p, p.f_root[rsl1], p.f_root[rsl2]), lint::ALIAS_UNKNOWN);
    let rvia = find_member(p, "p.many[0].a", 0);
    let rvib = find_member(p, "p.many[0].b", 0);
    eq("via slice field root unknown", p.f_root[rvia], -1);
    eq("distinct fields via slice unknown", lint::roots_alias(p, p.f_root[rvia], p.f_root[rvib]), lint::ALIAS_UNKNOWN);
    eq("inline vs via slice unknown", lint::roots_alias(p, p.f_root[rpia], p.f_root[rvia]), lint::ALIAS_UNKNOWN);

    // Captured values are a separate root kind but share identity per binding.
    let cap1 = find_name(p, "captured", 0);
    let cap2 = find_name(p, "captured", 1);
    let rcap1 = p.f_root[cap1];
    let rcap2 = p.f_root[cap2];
    eq("captured root kind", p.r_kind[rcap1], lint::RK_CAPTURED);
    eq("captured same binding maybe", lint::roots_alias(p, rcap1, rcap2), lint::ALIAS_MAYBE);
    // Capturing keeps the aliasing of the initializer root.
    eq("captured alias of out", lint::roots_alias(p, rcap1, rout), lint::ALIAS_MAYBE);
    let rout_inner = p.f_root[find_name(p, "out", 3)];
    eq("captured vs out inside nested maybe", lint::roots_alias(p, rcap1, rout_inner), lint::ALIAS_MAYBE);
    let rcapfresh = p.f_root[find_name(p, "cap_fresh", 0)];
    eq("fresh captured root kind", p.r_kind[rcapfresh], lint::RK_CAPTURED);
    eq("captured fresh vs out distinct", lint::roots_alias(p, rcapfresh, rout), lint::ALIAS_NO);
    let rcapxs = p.f_root[find_name(p, "cap_param", 0)];
    eq("param vs captured param maybe", lint::roots_alias(p, rcapxs, rxs), lint::ALIAS_MAYBE);
    eq("captured param vs local distinct", lint::roots_alias(p, rcapxs, rout), lint::ALIAS_NO);

    // Call results are opaque roots; different calls are not assumed distinct.
    let rcall = p.f_root[init_node(p, "callout", 0)];
    let rcall2 = p.f_root[init_node(p, "callout2", 0)];
    eq("call root kind", p.r_kind[rcall], lint::RK_CALL);
    eq("call vs local unknown", lint::roots_alias(p, rcall, rout), lint::ALIAS_UNKNOWN);
    eq("two calls unknown", lint::roots_alias(p, rcall, rcall2), lint::ALIAS_UNKNOWN);

    // Fields declared let/const are read-only; plain fields inherit receiver.
    eq("let field readonly", p.f_writable[find_member(p, "acc.a", 0)], lint::FV_NO);
    eq("const field readonly", p.f_writable[find_member(p, "acc.b", 0)], lint::FV_NO);
    eq("plain field writable", p.f_writable[find_member(p, "acc.c", 0)], lint::FV_YES);
    eq("const binding readonly", bwrite(p, "carr", 0), lint::FV_NO);
    eq("slice of const readonly", p.f_writable[init_node(p, "cslice", 0)], lint::FV_NO);
    need((p.t_flags[init_type(p, "cslice", 0)] & lint::TF_CONST) != 0, "slice of const type");
}

fn soundness_fixture(raw: u8[:]) {
    var p = lint::Program {};
    support::init_program(p, raw);
    lint::parse_source(p);
    resolve_facts(p);

    // Reference/slice elements and dynamic indexes have unknown roots.
    eq("array-of-ref index root unknown", p.f_root[init_node(p, "ridx", 0)], -1);
    eq("array-of-slice index root unknown", p.f_root[init_node(p, "sidx", 0)], -1);
    eq("dynamic index member root unknown", p.f_root[find_member(p, "pairs[i].a", 0)], -1);
    // Constant inline indexes are distinct storage paths.
    let p0 = find_member(p, "pairs[0].a", 0);
    let p1 = find_member(p, "pairs[1].a", 0);
    let p0b = find_member(p, "pairs[0].a", 1);
    eq("constant indexes distinct", lint::roots_alias(p, p.f_root[p0], p.f_root[p1]), lint::ALIAS_NO);
    eq("same constant index maybe", lint::roots_alias(p, p.f_root[p0], p.f_root[p0b]), lint::ALIAS_MAYBE);
    eq("constant vs dynamic index unknown", lint::roots_alias(p, p.f_root[p0], p.f_root[find_member(p, "pairs[i].a", 0)]), lint::ALIAS_UNKNOWN);
    // Relative reference field loads as a plain reference value, with an
    // unknown root because the reference points outside the field storage.
    let rb = find_member(p, "rel.b", 0);
    eq("relative ref field root unknown", p.f_root[rb], -1);
    eq("relative ref field load mask", p.f_mask[rb], lint::BR_GROW);
    eq("relative ref field load kind", type_kind(p, p.f_type[rb]), lint::TK_REF);
    eq("relative ref field load plain width", p.t_lenstore[p.f_type[rb]], 0);
    // Reassigned and call-mutated slice slots have unknown roots.
    eq("direct slice reassignment root unknown", broot(p, "sdirect", 0), -1);
    eq("call arg slice root unknown", broot(p, "sc", 0), -1);
    eq("rebound reference root unknown", broot(p, "rr", 0), -1);
    eq("ref-to-slice slot root unknown", broot(p, "slot_s", 0), -1);
    eq("ref-to-slice alias root unknown", broot(p, "slot_r", 0), -1);
    eq("ref-to-slice parameter root unknown", broot(p, "slice_ref", 0), -1);
    eq("escaped slice root unknown", broot(p, "esc_s", 0), -1);
    need(broot(p, "esc_y", 0) >= 0, "backing array keeps root after slice slot escapes");
    need(broot(p, "keep_s", 0) >= 0, "slice read through .len keeps root");
    // Mixed array literal type stays unknown.
    eq("mixed array literal type unknown", p.f_type[init_node(p, "mixed", 0)], -1);

    // A nested function parameter can alias an enclosing local.
    let rin = p.f_root[find_name(p, "inner_out", 0)];
    let rout = p.f_root[find_name(p, "outer_local", 0)];
    let rloc = p.f_root[find_name(p, "inner_local", 0)];
    eq("nested param vs outer local maybe", lint::roots_alias(p, rin, rout), lint::ALIAS_MAYBE);
    eq("nested param vs own local distinct", lint::roots_alias(p, rin, rloc), lint::ALIAS_NO);
}

fn int_literal_fixture() {
    var p = lint::Program {};
    support::init_program(p, "fn f() { let a: u64 = 9223372036854775808; let b: u64 = 0x8000000000000000; let c: i64 = 9223372036854775807; let d: i64 = 0x7fffffffffffffff; let e: u64 = 18446744073709551615; let xs = [9223372036854775808, 1]; let ys = [1, 9223372036854775808]; }\n");
    lint::parse_source(p);
    resolve_facts(p);
    let a = find_node(p, lint::NK_INT, "9223372036854775808", 0);
    let b = find_node(p, lint::NK_INT, "0x8000000000000000", 0);
    let c = find_node(p, lint::NK_INT, "9223372036854775807", 0);
    let d = find_node(p, lint::NK_INT, "0x7fffffffffffffff", 0);
    let e = find_node(p, lint::NK_INT, "18446744073709551615", 0);
    eq("decimal above i64.max is u64", type_kind(p, p.f_type[a]), lint::TK_U64);
    eq("hex above i64.max is u64", type_kind(p, p.f_type[b]), lint::TK_U64);
    eq("decimal i64.max is i64", type_kind(p, p.f_type[c]), lint::TK_I64);
    eq("hex i64.max is i64", type_kind(p, p.f_type[d]), lint::TK_I64);
    eq("decimal u64.max is u64", type_kind(p, p.f_type[e]), lint::TK_U64);
    let xs_t = p.f_type[init_node(p, "xs", 0)];
    eq("later small literal adapts to first u64 element", if xs_t >= 0 && xs_t < p.t_kind.len { type_kind(p, p.t_elem[xs_t]) } else { -1 }, lint::TK_U64);
    eq("later large literal does not adapt to first i64 element", p.f_type[init_node(p, "ys", 0)], -1);
}

fn limited_copy_fixture() {
    var p = lint::Program {};
    support::init_program(p, "fn f() { var base: i64[..4] = [1, 2]; let xs: i64[..4] = base; var grow: i64[>..] = [1, 2]; let ys: i64[..4] = grow; }\n");
    lint::parse_source(p);
    resolve_facts(p);
    let rbase = broot(p, "base", 0);
    let rxs = broot(p, "xs", 0);
    let rgrow = broot(p, "grow", 0);
    let rys = broot(p, "ys", 0);
    need(rbase >= 0 && rxs >= 0 && rgrow >= 0 && rys >= 0, "limited copy roots must be known");
    eq("limited copy from limited is fresh storage", lint::roots_alias(p, rbase, rxs), lint::ALIAS_NO);
    eq("limited copy from grow is fresh storage", lint::roots_alias(p, rgrow, rys), lint::ALIAS_NO);
}

fn shift_assign_fixture() {
    var p = lint::Program {};
    support::init_program(p, "fn f() { var x: i64 = 1; x <<= 2; x >>= 1; }\n");
    lint::parse_source(p);
    resolve_facts(p);
    let shl = find_node(p, lint::NK_BINARY, "x <<= 2", 0);
    let shr = find_node(p, lint::NK_BINARY, "x >>= 1", 0);
    eq("left shift assignment type unknown", p.f_type[shl], -1);
    eq("right shift assignment type unknown", p.f_type[shr], -1);
}

fn enum_linear_fixture() {
    var p = lint::Program {};
    support::init_program(p, "enum NoLinEnum { A { x: i64, s: i64[:] }, B }\nfn sample(v: NoLinEnum, w: NoLinEnum..&) {}\n");
    lint::parse_source(p);
    resolve_facts(p);
    eq("enum payloads hold no linear values", lint::type_has_linear(p, btype(p, "v", 0), 0), lint::FV_NO);
    eq("variable-mode enum payloads hold no linear values", lint::type_has_linear(p, p.t_elem[btype(p, "w", 0)], 0), lint::FV_NO);
}

fn shift_fixture() {
    var p = lint::Program {};
    support::init_program(p, "fn f(x: u64, n: u8, i: i64) { let a = x << n; let b = i << n; let c = 9223372036854775808 << 1; let d = (~0xffffffffffffffff) << 1; let e = (1 as u64) << 1; let q = i >> n; }\n");
    lint::parse_source(p);
    resolve_facts(p);
    eq("shift left of u64 parameter is u64", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "x << n", 0)]), lint::TK_U64);
    eq("shift left of i64 parameter is i64", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "i << n", 0)]), lint::TK_I64);
    eq("shift left of 2^63 literal is u64", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "9223372036854775808 << 1", 0)]), lint::TK_U64);
    eq("shift left of constant bitnot is i64", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "(~0xffffffffffffffff) << 1", 0)]), lint::TK_I64);
    eq("shift left of u64 cast is u64", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "(1 as u64) << 1", 0)]), lint::TK_U64);
    eq("shift right of i64 parameter is i64", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "i >> n", 0)]), lint::TK_I64);
}

fn rejected_unary_fixture() {
    var p = lint::Program {};
    support::init_program(p, "fn f(x: u8, y: u16, z: u32, w: f32, b: bool) { let a = -x; let c = -y; let d = -z; let e = ~w; let g = !b; let h = -w; }\n");
    lint::parse_source(p);
    resolve_facts(p);
    eq("unsigned u8 negation is unknown", p.f_type[find_node(p, lint::NK_UNARY, "-x", 0)], -1);
    eq("unsigned u16 negation is unknown", p.f_type[find_node(p, lint::NK_UNARY, "-y", 0)], -1);
    eq("unsigned u32 negation is unknown", p.f_type[find_node(p, lint::NK_UNARY, "-z", 0)], -1);
    eq("float bitnot is unknown", p.f_type[find_node(p, lint::NK_UNARY, "~w", 0)], -1);
    eq("bool not is bool", type_kind(p, p.f_type[find_node(p, lint::NK_UNARY, "!b", 0)]), lint::TK_BOOL);
    eq("float negation keeps f32", type_kind(p, p.f_type[find_node(p, lint::NK_UNARY, "-w", 0)]), lint::TK_F32);
}

fn binary_fixture() {
    var p = lint::Program {};
    support::init_program(p, "fn f(x: i64, y: i64, b: bool) { let d = x / y; let m = x % y; let a = x + y; let c = x < y; let e = x == y; let l = b && b; let u = x + 1.0; }\n");
    lint::parse_source(p);
    resolve_facts(p);
    eq("division type unknown", p.f_type[find_node(p, lint::NK_BINARY, "x / y", 0)], -1);
    eq("modulo type unknown", p.f_type[find_node(p, lint::NK_BINARY, "x % y", 0)], -1);
    eq("same-type addition is i64", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "x + y", 0)]), lint::TK_I64);
    eq("same-type ordering is bool", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "x < y", 0)]), lint::TK_BOOL);
    eq("same-type equality is bool", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "x == y", 0)]), lint::TK_BOOL);
    eq("bool logical is bool", type_kind(p, p.f_type[find_node(p, lint::NK_BINARY, "b && b", 0)]), lint::TK_BOOL);
    eq("mixed numeric addition is unknown", init_type(p, "u", 0), -1);
}

fn unary_literal_fixture() {
    var p = lint::Program {};
    support::init_program(p, "fn f() { let a = -9223372036854775808; let b = -0x8000000000000000; let c = -9223372036854775807; let d = -18446744073709551615; let e = ~9223372036854775808; let f = 9223372036854775808; let g = [-9223372036854775808, 1]; }\n");
    lint::parse_source(p);
    resolve_facts(p);
    let a = find_node(p, lint::NK_UNARY, "-9223372036854775808", 0);
    let b = find_node(p, lint::NK_UNARY, "-0x8000000000000000", 0);
    let c = find_node(p, lint::NK_UNARY, "-9223372036854775807", 0);
    let d = find_node(p, lint::NK_UNARY, "-18446744073709551615", 0);
    let e = find_node(p, lint::NK_UNARY, "~9223372036854775808", 0);
    let f = find_node(p, lint::NK_INT, "9223372036854775808", 0);
    eq("decimal i64.min unary is i64", type_kind(p, p.f_type[a]), lint::TK_I64);
    eq("hex i64.min unary is i64", type_kind(p, p.f_type[b]), lint::TK_I64);
    eq("signed unary stays i64", type_kind(p, p.f_type[c]), lint::TK_I64);
    eq("oversized u64 negation is unknown", p.f_type[d], -1);
    eq("bitnot u64 stays u64", type_kind(p, p.f_type[e]), lint::TK_U64);
    eq("plain boundary literal stays u64", type_kind(p, p.f_type[f]), lint::TK_U64);
    let g_t = p.f_type[init_node(p, "g", 0)];
    eq("unary i64.min array element is i64", if g_t >= 0 && g_t < p.t_kind.len { type_kind(p, p.t_elem[g_t]) } else { -1 }, lint::TK_I64);
}

fn independence_fixture() {
    var p1 = lint::Program {};
    support::init_program(p1, "fn one() { let x = 1; }\n");
    var p2 = lint::Program {};
    support::init_program(p2, "fn two() { let y = 2; let z = 3; }\n");
    lint::parse_source(p1);
    lint::parse_source(p2);
    need(p1.source == "fn one() { let x = 1; }\n", "first program source preserved");
    eq("first program bindings preserved", p1.bindings.len, 2);
    eq("second program bindings parsed", p2.bindings.len, 3);
    let p1_nodes = p1.nodes.len;
    var p1b = lint::Program {};
    support::init_program(p1b, "fn one() { let x = 1; }\n");
    lint::parse_source(p1b);
    eq("first program nodes stay independent", p1.nodes.len, p1_nodes);
    eq("second program bindings stay independent", p2.bindings.len, 3);
    eq("fresh program parses its own bindings", p1b.bindings.len, 2);
}

fn main() {
    let sound_src = """
struct Two { a: i64[2], b: i64[2] }
root struct RelOwner { a: i64[>..], b: i64[>..]&<u32> }
fn touch(s: i64[:]&) { }
fn set_slice(s: i64[:]&, from: i64[>..]&) { s = from[..]; }
fn soundness(out: i64[>..]&, xs: i64[>..]&, rel: RelOwner&, i: i64, slice_ref: i64[:]&) {
    let rarr: (i64[>..]&)[1] = [xs];
    let ridx = rarr[0];
    let sarr: i64[:][1] = [out[..]];
    let sidx = sarr[0];
    let pairs: Two[2] = [Two { a: [1, 2], b: [3, 4] }, Two { a: [5, 6], b: [7, 8] }];
    let p0a = pairs[0].a;
    let p1a = pairs[1].a;
    let p0a2 = pairs[0].a;
    let pia = pairs[i].a;
    let rb = rel.b;
    var a1: i64[>..] = [];
    var a2: i64[>..] = [];
    var sdirect: i64[:] = a1[..];
    sdirect = a2[..];
    var sc: i64[:] = a1[..];
    touch(sc);
    var rr: i64[>..]& = a1;
    rr .= a2;
    var slot_y: i64[>..] = [];
    var slot_s: i64[:] = slot_y[..];
    var slot_r: i64[:]& = slot_s;
    touch(slot_r);
    var esc_y: i64[>..] = [];
    var esc_s: i64[:] = esc_y[..];
    let esc_refs: (i64[:]&)[1] = [esc_s];
    var keep_y: i64[>..] = [];
    var keep_s: i64[:] = keep_y[..];
    let keep_len = keep_s.len;
    let mixed = [1, true];
}
fn nested_sound() {
    var outer_local: i64[>..] = [];
    fn inner(inner_out: i64[>..]&) {
        var inner_local: i64[>..] = [];
        let use_outer = outer_local;
        let use_inner = inner_out;
        let use_inner_local = inner_local;
    }
    inner(outer_local);
}
""";
    soundness_fixture(sound_src);
    let type_src = """
struct Inner { n: i64, flag: bool }
struct Outer {
    fi: Inner,
    fa: i64[4],
    fs: i64[:],
    fg: i64[>..],
}
struct Packed { a: u8, pad, b: i64, pad 4, c: u8 }
struct Empty {}
struct PadSlice { a: u8, pad, s: u8[:], b: u8 }
struct PadRel { a: u8, pad, r: u8&<u16>, b: u8 }
root struct RootOwner { a: i64[>..], b: i64[>..] }
enum PlainEnum { A, B { x: i64, y: u8 } }
enum PadEnum { A { a: u8, pad, b: i64, pad 4, c: u8 }, B { a: u8, b: u8 } }
enum VarEnum { A { x: i64[>..] }, B }
enum RelEnum { A { r: i64&<u32 in g_pool> }, B }
enum RelVarEnum { A { r: i64&<u32> }, B }
struct LinearCell { h: linear i64? }
struct RelCell { r: i64&<u32> }
struct PoolCell { r: i64&<u32 in g_pool> }
struct BytesCell { s: const u8[:] }
enum GenEnum<T> { A { r: T& }, B }
struct Gen<T> { value: T }
type Four = i64[4];
type LinAlias = linear i64;
type ConstLin = const linear i64;
var g_pool: i64[4] = [0; 4];
fn sample(untyped, co: const i64[>..]&, gen: Gen<i64>, outer: Outer&, lin: LinAlias, cl: ConstLin, rel: RelCell, poolv: PoolCell, bytesv: BytesCell, rootp: RootOwner&, pe: PlainEnum, pad_enum_val: PadEnum, ev: VarEnum..&, re: RelEnum, rv: RelVarEnum..&) {
    let fixed: i64[3] = [1, 2, 3];
    let four3: Four = [1, 2, 3];
    let vardef: i64[] = [1, 2];
    let var16: i64[u16] = [1, 2];
    let lim: i64[..8] = [1, 2];
    let limdyn: i64[..] = [..4];
    let grow: i64[>..] = [];
    let shrink: i64[>..<] = [];
    let slice: i64[:] = fixed[..];
    let pref: i64[>..]& = &grow;
    let relref: i64[3]&<u32> = &fixed;
    let use_relref = relref;
    let co_use = co;
    let optref: i64&? = null;
    let linear_arr: (linear i64)[2];
    let rel_arr: RelCell[2];
    let bytes_arr: (const u8[:])[2];
    let pool_arr: PoolCell[2];
    let packed_val: Packed;
    let packed_use = packed_val;
    let empty_val: Empty;
    let pad_slice_val: PadSlice;
    let pad_rel_val: PadRel;
    let lc_val: LinearCell;
    let outer_inner = outer.fi;
    let outer_arr = outer.fa;
    let outer_sl = outer.fs;
    let outer_grow = outer.fg;
    let four_alias: Four = [1, 2, 3, 4];
    let gen_enum_val: GenEnum<i64>;
    let lit = "hi";
    let arrlit = [1, 2, 3];
    let zero = 0;
    let fixed_index = fixed[0];
    let fixed_slice = fixed[..];
    let use_vardef = vardef;
    let use_var16 = var16;
    let use_lim = lim;
    let use_limdyn = limdyn;
    let use_grow = grow;
    let use_shrink = shrink;
    let use_slice = slice;
    const const_arr: i64[4] = [1, 2, 3, 4];
    let const_slice = const_arr[..];
    let const_scalar: const i64 = 1;
    let const_elements: (const i64)[2];
    let const_index = const_elements[0];
    let unk_type: foreign::Thing = foreign::value();
    let callres = make();
    let unknown_name = untyped;
}
fn make() -> i64[>..] { var x: i64[>..] = []; return x; }
""";
    let alias_src = """
struct Inner { a: i64[2], b: i64[2] }
struct Pair { a: i64[2], b: i64[2] }
struct Holder {
    inner: Inner,
    sl1: i64[:],
    sl2: i64[:],
    arr: i64[4],
    many: Pair[:],
    grow: i64[>..],
}
struct Access { let a: i64[:], const b: i64[:], c: i64[:] }
var g: i64[>..] = [];
fn make() -> i64[>..] { var r: i64[>..] = []; return r; }
fn aliases(p: Holder&, q: Holder&, xs: i64[>..]&, ys: i64[>..]&, acc: Access&, untyped_x) {
    var out: i64[>..] = [];
    let same = out;
    let view = out[..];
    let fixed_copy = p.arr;
    let other_copy = p.arr;
    let pa = p.arr;
    let pb = p.arr;
    let pg = p.grow;
    let pia = p.inner.a;
    let pib = p.inner.b;
    let pia2 = p.inner.a;
    let ps1 = p.sl1;
    let ps2 = p.sl2;
    let via1 = p.many[0].a;
    let via2 = p.many[0].b;
    let callout = make();
    let callout2 = make();
    let unknown = untyped_x;
    var fresh_out: i64[>..] = [];
    let cap_fresh = fresh_out;
    let cap_param = xs;
    let captured = out;
    fn nested() { let c1 = captured; let c2 = captured; let cf = cap_fresh; let cp = cap_param; let co = out; }
    let ma = acc.a;
    let mb = acc.b;
    let mc = acc.c;
    const carr: i64[4] = [1, 2, 3, 4];
    let cslice = carr[..];
}
""";
    type_fixture(type_src);
    alias_fixture(alias_src);
    prepare_only_fixture("fn f() { var a1: i64[>..] = []; var a2: i64[>..] = [1, 2]; var rr: i64[>..]& = a1; let alias = rr; print(alias); rr .= a2; for x in a2 { rr.push(x); } }\n");
    var widths: u8[>..] = [];
    append_text(widths, "enum Enum256 { ");
    for i in 0..256 { if i > 0 { append_text(widths, ", "); } append_text(widths, str("V", i)); }
    append_text(widths, " }\nenum Enum257 { ");
    for i in 0..257 { if i > 0 { append_text(widths, ", "); } append_text(widths, str("V", i)); }
    append_text(widths, " }\nfn sample(e256: Enum256, e257: Enum257) {}\n");
    enum_width_fixture(widths[..]);
    int_literal_fixture();
    limited_copy_fixture();
    shift_assign_fixture();
    enum_linear_fixture();
    shift_fixture();
    rejected_unary_fixture();
    binary_fixture();
    unary_literal_fixture();
    independence_fixture();
}
