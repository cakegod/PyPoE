import std;

fn add_csd(book: game::Descriptions&, path: u8[:], lang: u8[:], raw: u8[:]) {
    let text, ok = game::stat_text(raw, true);
    if !ok || !book.index_text(path, text, lang) {
        fail(str(path, ": invalid UTF-16 stat description", if book.error.len > 0 { " near " } else { "" }, book.error));
    }
}

fn custom_descriptions(book: game::Descriptions&, first: bool, lang: u8[:]) {
    book.custom = book.files.len;
    let raw = if first { embed_file("../pypoe/resources/poe1/custom_descriptions.txt") } else { embed_file("../pypoe/resources/poe2/custom_descriptions.txt") };
    add_csd(book, "custom", lang, raw);
}

recursive fn load_csd(book: game::Descriptions&, root: u8[:], path: u8[:], lang: u8[:], idx: storage::Index&, depth: i64 = 0) -> i64 {
    let existing = book.source(path);
    if existing >= 0 {
        if book.files[existing].loading { fail(str("Cyclic translation include: ", path)); }
        return existing;
    }
    if depth > 64 || !storage::safe(path) || !ends_with(path, ".csd") { fail(str("Invalid stat description path: ", path)); }
    let file = book.files.len;
    {
        var raw: u8[>..] = [];
        var present = false;
        if !storage::load_checked(root, path, idx, raw, present) && (present || depth == 0 || !storage::extract(root, path, raw)) { fail(str("Cannot read ", path)); }
        add_csd(book, path, lang, raw);
    }
    book.files[file].loading = true;
    for parent in book.files[file].includes { load_csd(book, root, parent, lang, idx, depth + 1); }
    book.files[file].loading = false;
    return file;
}
