import std;
import os;
import binary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import gems.source_archive;
import testing;
import .uncut_source_helpers;

fn independent_source(t: Test&) {
    independent(t);
}

fn external_client(t: Test&) {
    var roots: u8[>..] = [];
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 {
        t.omit(Omit.Skip, "set PYPOE_TEST_POE2_CLIENT to newline-separated PoE 2 client directories to run external root checks");
    }
    var count = 0;
    for line in split(roots, '\n') {
        let root = trim(line);
        if root.len == 0 { continue; }
        check_client(t, root, "Metadata/Items/Gems/SkillGemUncut1", 1, 0, 0);
        check_client(t, root, "Metadata/Items/Gems/SkillGemIceNova", 151, 0, 1);
        check_client(t, root, "Metadata/Items/Gems/SkillGemSkeletalFrostMage", 235, 1, 4);
        check_client(t, root, "Metadata/Items/Gem/SupportGemAbidingHex", 11, 0, 0);
        check_client(t, root, "Metadata/Items/Gem/SkillGemHydra", 14, 0, 2);
        count++;
    }
    if count == 0 { t.omit(Omit.Skip, "no root paths in PYPOE_TEST_POE2_CLIENT"); }
}
