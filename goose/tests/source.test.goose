import source from "../source";
import storage from "../storage";
import game from "../game";
import std;
import os;
import binary;
import testing;
import .source_helpers;

fn wiki_data_context_uses_the_manifest_even_in_a_renamed_folder(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    let folder = str(root, "/1.0.0.1");
    t.check(make_dir(folder));
    var ctx = source::DataContext {};
    t.equal(source::init_context(ctx, folder, "English", "", 2), "");
    t.equal(source::resolve_specification(ctx), "");
    t.equal(ctx.spec_build, "1.0.0.1");
    t.equal(source::schema_fields(2, ctx.spec_build[..], "GrantedEffects", "Unknown7"), true);
    write_text(t, folder, "manifest.json", "{\"patch\":\"0.5.5.10\",\"files\":{},\"tables\":{}}");
    var legacy = source::DataContext {};
    t.equal(source::init_context(legacy, folder, "English", "", 2), "");
    t.equal(source::resolve_specification(legacy), "");
    t.equal(legacy.spec_build, "0.5.5.10");
    t.equal(source::schema_fields(2, legacy.spec_build[..], "GrantedEffects", "Unknown7"), false);
}

fn source_manifest(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    manifest_test(t, root);
}
fn source_pinned_export(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    pinned_test(t, root);
}
fn source_context(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    context_test(t, root);
}
fn source_archive_precedence(t: Test&) {
    let base = t.temp_dir("", Scratch.Fresh);
    archive_test(t, base);
}
