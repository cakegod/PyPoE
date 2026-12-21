import formats from "../formats";
import std;

fn main() {
    if formats::table_key("Data\\Balance\\Foo.datc64") != "Foo.dat" { abort("windows table key"); }
    if formats::table_key("Data/Foo.dat64") != "Foo.dat" { abort("posix table key"); }
    var arena:      u8[>..]          = [];
    var candidates: const u8[:][>..] = [];
    formats::table_candidates("Data\\Foo.dat64", 2, "", -1, arena, candidates);
    if candidates.len != 1 || candidates[0] != "Data/Foo.dat64" { abort("windows exact path"); }
    candidates.clear();
    formats::table_candidates("Data\\Balance\\Foo.datc64", 2, "", -1, arena, candidates);
    if candidates.len != 1 || candidates[0] != "Data/Balance/Foo.datc64" { abort("windows balance path"); }
    var tried: const u8[:][>..] = [];
    let found = formats::find_table("Data\\Foo.dat64", 2, "", -1, arena, tried) { path => path.len > 0 };
    if found != "Data/Foo.dat64" || tried.len != 1 || tried[0] != "Data/Foo.dat64" { abort("find_table path"); }

    let alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    var state: u64 = 1;
    for sample in 500 {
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
        let a = formats::table_key(client);
        let b = formats::table_key(windows);
        if a != b { abort("generated table key"); }
        var one: const u8[:][>..] = [];
        var two: const u8[:][>..] = [];
        formats::table_candidates(windows, 1, "", -1, arena, one);
        formats::table_candidates(client, 1, "", -1, arena, two);
        if one.len != 1 || two.len != 1 || one[0] != client || two[0] != client { abort("generated exact path"); }
    }
}
