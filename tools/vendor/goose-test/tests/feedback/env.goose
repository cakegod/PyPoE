import testing from "../../testing";
import process from "../../process";
// M6: ProcessOptions.environment overlays the ambient environment by default;
// clear_environment replaces it; legacy command() keeps replace semantics.
fn test_overlay(t: Test&) {
    let out, _ = t.expect(["/bin/sh", "-c", "printf \"%s|%s\" \"$GT_OVERLAY\" \"$GT_BASE\""],
        ProcessOptions { environment: ["GT_OVERLAY=yes"] });
    t.equal(out, "yes|kept");
}
fn test_replace(t: Test&) {
    let out, _ = t.expect(["/bin/sh", "-c", "printf \"%s|%s\" \"$GT_OVERLAY\" \"$GT_BASE\""],
        ProcessOptions { environment: ["GT_OVERLAY=only"], clear_environment: true });
    t.equal(out, "only|");
}
fn test_legacy_command_replace(t: Test&) {
    let code, out, _ = t.command(["/bin/sh", "-c", "printf \"%s|%s\" \"$GT_OVERLAY\" \"$GT_BASE\""],
        "", "", 10000, 65536, ["GT_OVERLAY=old"]);
    t.equal(code, 0);
    t.equal(out, "old|");
}
fn test_empty_replace(t: Test&) {
    let out, _ = t.expect(["/usr/bin/printenv", "GT_BASE"], ProcessOptions { clear_environment: true }, 1);
    t.empty(out);
    let code, value, _ = t.command(["/usr/bin/printenv", "GT_BASE"]);
    t.equal(code, 0);
    t.equal(value, "kept\n");
}
fn test_preview(t: Test&) {
    var data: u8[>..] = [];
    for size in [1024, 1025, 1200, 1535, 1536, 1537] {
        data.resize(size, 'x');
        let preview = stream_preview(data, "stdout");
        if size <= 1536 { t.equal(preview, str("stdout (", size, " bytes): ", data)); }
        else { t.contains(preview, "[1 bytes omitted]"); }
    }
}
