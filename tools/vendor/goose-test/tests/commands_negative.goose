import testing from "../testing";
import process from "../process";
fn test_path(t: Test&) { t.write_fixture(t.temp_dir(), "../escape", "not allowed"); }
fn test_limit(t: Test&) { let _, _ = t.expect(["yes"], Command { limit: 1024 }); }
fn test_timeout(t: Test&) { let _, _ = t.expect(["sleep", "1"], Command { timeout_ms: 30 }); }
