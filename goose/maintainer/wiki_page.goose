namespace maintainer;
import .wikitext;
import .lua_cargo;
import .game_page;
import profiling;

// Keep source indexing and verification on the same extraction path.
// The caller validates page/revision metadata; line-zero revision witnesses
// are produced separately from source extraction.
fn extract_wiki_page(f: profiling::Facts&, evidence: u8[>..]&, title: u8[:], ns: i64, revision: i64, model: u8[:], content: u8[:]) -> bool {
    if model == "wikitext" {
        let game = ns == 0 || ns == 10002 || ns == 10004 || ns == 10006 || ns == 10012;
        return scan_wikitext(f, evidence, title, revision, content) &&
               scan_code(f, evidence, title, revision, content, model) &&
               (!game || scan_game_page(f, evidence, title, revision, content));
    }
    return (model == "Scribunto" || model == "javascript" || model == "css") &&
           scan_code(f, evidence, title, revision, content, model);
}
