import formats from "../formats";
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn test_table_paths(t: Test&) {
    t.equal(formats::table_key("Data\\Balance\\Foo.datc64"), "Foo.dat");
    t.equal(formats::table_key("Data/Foo.dat64"), "Foo.dat");
    var arena:      u8[>..]          = [];
    var candidates: const u8[:][>..] = [];
    formats::table_candidates("Data\\Foo.dat64", 2, "", -1, arena, candidates);
    t.equal(candidates.len, 1);
    t.equal(candidates[0], "Data/Foo.dat64");
    candidates.clear();
    formats::table_candidates("Data\\Balance\\Foo.datc64", 2, "", -1, arena, candidates);
    t.equal(candidates.len, 1);
    t.equal(candidates[0], "Data/Balance/Foo.datc64");
    var tried: const u8[:][>..] = [];
    let found = formats::find_table("Data\\Foo.dat64", 2, "", -1, arena, tried) { path => path.len > 0 };
    t.equal(found, "Data/Foo.dat64");
    t.equal(tried.len, 1);
    t.equal(tried[0], "Data/Foo.dat64");

    let alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    var state: u64 = 1;
    t.cases(500) { sample =>
        var client:  u8[>..] = [];
        var windows: u8[>..] = [];
        state = state * 6364136223846793005 + 1442695040888963407;
        let parts = 2 + ((state >> 33) % 5);
        for part in parts {
            if part > 0 {
                client.push('/');
                windows.push('\\');
            }
            state = state * 6364136223846793005 + 1442695040888963407;
            let length = 1 + ((state >> 33) % 32);
            for j in length {
                state = state * 6364136223846793005 + 1442695040888963407;
                let c = alphabet[((state >> 33) % 62) as i64];
                client.push(c);
                windows.push(c);
            }
        }
        client.append(".datc64");
        windows.append(".datc64");
        t.equal(formats::table_key(client), formats::table_key(windows));
        var one: const u8[:][>..] = [];
        var two: const u8[:][>..] = [];
        formats::table_candidates(windows, 1, "", -1, arena, one);
        formats::table_candidates(client, 1, "", -1, arena, two);
        t.equal(one.len, 1);
        t.equal(two.len, 1);
        t.equal(one[0], client);
        t.equal(two[0], client);
    };
}
