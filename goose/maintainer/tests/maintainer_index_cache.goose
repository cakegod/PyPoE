import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import storage from "../../storage";
import source from "../../source";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_cache_exact_parity_and_corruption(t: Test&) {
    var empty = maintainer::IndexCache {}; var base = maintainer::IndexBuild {};
    const key = "build-a";
    t.equal(maintainer::index_page(base, empty, key, "A", 0, 1, 11, "wikitext", "[[Alpha]]"), maintainer::IndexResult.Extracted);
    t.equal(maintainer::index_page(base, empty, key, "B", 0, 2, 12, "wikitext", "{{Foo}}\né"), maintainer::IndexResult.Extracted);
    var manifest = str(""); t.truth(maintainer::index_cache_manifest(base, key, manifest));
    let root = t.sandbox(); let path = str(root, "/prior.evidence.tsv"); t.truth(write_file(path, base.evidence));
    var prior = maintainer::IndexCache {}; t.truth(maintainer::index_cache_load_file(prior, manifest, path, key));
    var hot = maintainer::IndexBuild {};
    t.equal(maintainer::index_page(hot, prior, key, "A", 0, 1, 11, "wikitext", "[[Alpha]]"), maintainer::IndexResult.Hit);
    t.equal(maintainer::index_page(hot, prior, key, "B", 0, 2, 12, "wikitext", "{{Foo}}\né"), maintainer::IndexResult.Hit);
    t.equal(hot.facts.rows[..], base.facts.rows[..]); t.equal(hot.evidence[..], base.evidence[..]);
    var hot_manifest = str(""); t.truth(maintainer::index_cache_manifest(hot, key, hot_manifest)); t.equal(hot_manifest[..], manifest[..]);
    // Mixed new/change/removal/renamed identities preserve exact cold output.
    var mixed = maintainer::IndexBuild {}; var full = maintainer::IndexBuild {};
    t.equal(maintainer::index_page(mixed, prior, key, "A", 0, 1, 11, "wikitext", "[[Alpha]]"), maintainer::IndexResult.Hit);
    t.equal(maintainer::index_page(mixed, prior, key, "C", 0, 3, 13, "wikitext", "[[Gamma]]"), maintainer::IndexResult.Extracted);
    t.equal(maintainer::index_page(mixed, prior, key, "Renamed", 0, 2, 14, "wikitext", "{{Foo}}\né"), maintainer::IndexResult.Extracted);
    t.equal(maintainer::index_page(full, empty, key, "A", 0, 1, 11, "wikitext", "[[Alpha]]"), maintainer::IndexResult.Extracted);
    t.equal(maintainer::index_page(full, empty, key, "C", 0, 3, 13, "wikitext", "[[Gamma]]"), maintainer::IndexResult.Extracted);
    t.equal(maintainer::index_page(full, empty, key, "Renamed", 0, 2, 14, "wikitext", "{{Foo}}\né"), maintainer::IndexResult.Extracted);
    t.equal(mixed.facts.rows[..], full.facts.rows[..]); t.equal(mixed.evidence[..], full.evidence[..]);
    let before = mixed.evidence.len; t.equal(maintainer::index_page(mixed, prior, key, "C", 0, 4, 15, "wikitext", "x"), maintainer::IndexResult.Invalid); t.equal(mixed.evidence.len, before);
    var wrong = maintainer::IndexCache {}; t.is_false(maintainer::index_cache_load_file(wrong, manifest, path, "other"));
    var bad = str(base.evidence); let pos = find(bad, "Page:Alpha"); t.truth(pos >= 0); bad[pos + 5] = 'X'; t.truth(write_file(path, bad));
    var corrupt = maintainer::IndexCache {}; t.truth(maintainer::index_cache_load_file(corrupt, manifest, path, key));
    var recovered = maintainer::IndexBuild {};
    t.equal(maintainer::index_page(recovered, corrupt, key, "A", 0, 1, 11, "wikitext", "[[Alpha]]"), maintainer::IndexResult.Extracted);
    t.equal(maintainer::index_page(recovered, corrupt, key, "B", 0, 2, 12, "wikitext", "{{Foo}}\né"), maintainer::IndexResult.Hit);
    t.equal(recovered.evidence[..], base.evidence[..]); t.equal(recovered.facts.rows[..], base.facts.rows[..]);
}
