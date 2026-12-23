import std;

fn value() -> const u8[:] {
    return trim(embed_file("fixture.txt"));
}
