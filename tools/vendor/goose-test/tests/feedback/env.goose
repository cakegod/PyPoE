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
