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
import testing;
import .skill1_quality_helpers;

fn quality_uses_the_most_numeric_translation_in_the_client_language(t: Test&) {
    var book = game::Descriptions {};
    let csd = "has_identifiers\nhanded_description damage\n2\nmain_hand_minimum main_hand_maximum\noff_hand_minimum off_hand_maximum\n1\n# # \"Damage {0} to {1}\"\ndescription pierce\n1 pierce\n2\n4 \"Cannot pierce\"\n# \"Pierce {0}%\"\nlang \"French\"\n2\n4 \"Impossible\"\n# \"Transperce {0}%\"\ndescription\n1 hit\n2\n4 \"Quarante {0}\"\n# \"Base {0}\"\n";
    t.check(book.index_text("x", csd, "French")); var err = str(""); var lines = str("");
    let pierce = [game::Stat { "pierce", 0, 100 }]; t.check(skill1_quality_row(book, 0, pierce[..], lines, err));
    t.equal(lines[..], "Transperce (0.1-2)%");
    lines.clear(); let hit = [game::Stat { "hit", 0, 100 }];
    t.check(skill1_quality_row(book, 0, hit[..], lines, err)); t.equal(lines[..], "Quarante (0.1-2)"); t.equal(err.len, 0);
}

fn quality_preserves_fractional_duration_endpoints(t: Test&) {
    var book = game::Descriptions {};
    t.check(book.index_text("duration", "description\n1 duration\n1\n# \"Duration {0} seconds\" milliseconds_to_seconds_2dp 1\n", "English"));
    let stats = [game::Stat { "duration", 0, 25000 }]; var err = str(""); var lines = str("");
    t.check(skill1_quality_row(book, 0, stats[..], lines, err));
    t.equal(lines[..], "Duration (0.025-0.5) seconds"); t.equal(err.len, 0);
}

fn pinned_quality_of_every_poe1_effect(t: Test&) { pinned_quality(t); }
