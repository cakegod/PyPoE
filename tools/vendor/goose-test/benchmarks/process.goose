import testing from "../testing";
import process from "../process";
import std;

fn main() {
    let mode = args()[1];
    let limit = if mode == "small" { 256 } else { 65536 };
    var t = Test { name: mode };
    let start = clock_ns();
    let message = execute(t) {
        for i in 100 {
            let status, out, err = t.command(["/bin/true"], "", "", 1000, limit);
            if status != 0 || out.len != 0 || err.len != 0 { t.fail("unexpected output"); }
        }
    };
    print(mode, " elapsed_ns=", clock_ns() - start, " limit=", limit, " message_bytes=", message.len);
}
