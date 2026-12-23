import testing from "../../testing";
import process from "../../process";
// B1: suite basename matches the imported package name; the wrapper must keep
// both the suite and the package importable.
fn test_package_basename_collision(t: Test&) {
    let _, _ = t.expect(["/bin/true"], ProcessOptions {});
}
