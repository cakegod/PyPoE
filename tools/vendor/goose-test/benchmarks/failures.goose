import testing from "../testing";
import std;

fn main() {
    let mode = args()[1];
    var t = Test { name: mode };
    if mode == "json" {
        let count = 100000;
        var actual: u8[>..] = ['['];
        for i in count {
            if i > 0 { actual.push(','); }
            actual.append(str(i));
        }
        actual.push(']');
        var expected = copy(actual);
        let at = expected.len - 2;
        expected[at] = if expected[at] == '0' { '1' } else { expected[at] - 1 };
        let start = clock_ns();
        let message = execute(t) { t.json_equal(actual, expected); };
        print("json elapsed_ns=", clock_ns() - start, " message_bytes=", message.len, " input_bytes=", actual.len);
    } else if mode == "bytes" {
        let size = 4 * 1024 * 1024;
        var actual: u8[>..] = [];
        actual.resize(size, 65);
        var expected = copy(actual);
        expected[size - 1] = 66;
        let start = clock_ns();
        let message = execute(t) { t.bytes_equal(actual, expected); };
        print("bytes elapsed_ns=", clock_ns() - start, " message_bytes=", message.len, " input_bytes=", size);
    } else {
        abort("use json or bytes");
    }
}
