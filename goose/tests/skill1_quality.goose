import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import os;
import binary;
import main from "..";
import formats from "../formats";
import game from "../game";
import gems from "../gems";
import storage from "../storage";
import release from "../release";
import source from "../source";
import testing from "../../tools/vendor/goose-test/testing";

fn test_quality_uses_the_most_numeric_translation_in_the_client_language(t: Test&) {
    var book = game::Descriptions {};
    let csd = "has_identifiers\nhanded_description damage\n2\nmain_hand_minimum main_hand_maximum\noff_hand_minimum off_hand_maximum\n1\n# # \"Damage {0} to {1}\"\ndescription pierce\n1 pierce\n2\n4 \"Cannot pierce\"\n# \"Pierce {0}%\"\nlang \"French\"\n2\n4 \"Impossible\"\n# \"Transperce {0}%\"\ndescription\n1 hit\n2\n4 \"Quarante {0}\"\n# \"Base {0}\"\n";
    t.truth(book.index_text("x", csd, "French")); var err = str(""); var lines = str("");
    let pierce = [game::Stat { "pierce", 0, 100 }]; t.truth(skill1_quality_row(book, 0, pierce[..], lines, err));
    t.equal(lines[..], "Transperce (0.1-2)%");
    lines.clear(); let hit = [game::Stat { "hit", 0, 100 }];
    t.truth(skill1_quality_row(book, 0, hit[..], lines, err)); t.equal(lines[..], "Quarante (0.1-2)"); t.equal(err.len, 0);
}

fn test_quality_preserves_fractional_duration_endpoints(t: Test&) {
    var book = game::Descriptions {};
    t.truth(book.index_text("duration", "description\n1 duration\n1\n# \"Duration {0} seconds\" milliseconds_to_seconds_2dp 1\n", "English"));
    let stats = [game::Stat { "duration", 0, 25000 }]; var err = str(""); var lines = str("");
    t.truth(skill1_quality_row(book, 0, stats[..], lines, err));
    t.equal(lines[..], "Duration (0.025-0.5) seconds"); t.equal(err.len, 0);
}

fn test_pinned_quality_of_every_poe1_effect(t: Test&) { pinned_quality(t); }
fn pinned_quality<T>(t: T&) {
    var root = str(""); let patch = "3.30.0.9.2";
    if !env("PYPOE_TEST_POE1_CLIENT", root) || table_build(root, "") != patch { t.skip("set a complete pinned PoE 1 client"); return; }
    var stream = str(""); var owners = 0; var total = 0; var translated = 0;
    with_skill1(root, patch, "English") { c =>
        for effect in c.t[0].count {
            var present = false; c.qualities.rows(effect) { _ => present = true; };
            if !present { continue; }
            var err = str(""); let file = skill1_csd(c, effect, err); if err.len > 0 || file < 0 { t.fail(str("effect ", effect, ": ", err)); }
            var fields = str(""); var count = 0;
            let ok = skill1_quality(c.book, file, c.links, c.t[5], c.qualities, c.stat_names, effect, err) { k, v =>
                binary::write_u32le(fields, k.len as u32); fields.append(k); binary::write_u32le(fields, v.len as u32); fields.append(v);
                if k == "quality_type1_stat_text" { translated++; }
                count++;
            };
            if !ok { t.fail(str("effect ", effect, ": ", err)); }
            binary::write_u32le(stream, effect as u32); binary::write_u32le(stream, count as u32); stream.append(fields);
            owners++; total += count;
        }
    };
    t.equal(owners, 1015); t.equal(translated, 1001); t.equal(total, 3670);
    var output = str(""); if env("PYPOE_QUALITY_TEST_OUTPUT", output) { t.truth(write_file(output, stream)); }
    t.equal(source::sha256_hex(stream)[..], "7174e50a30f34459a715ca5eb3fcc346980dfdebaab5fab0e20e51a985c7b6ac");
}
