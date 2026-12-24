import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_editor_statements(t: Test&) {
    let body = "\n'''Old Rounds''' is a [[skill]] which requires a [[crossbow]].\nThis skill cannot be supported by {{il|Speed}}.\nRounds deals 145% of Attack Damage at gem level 20.\nRounds has a 1.25 second cooldown.\n==Recommended support gems==\n{{Recommended support gems\n|t1_1 = {{il|Damage I|Damage}}\n}}\n==Version history==\n{{Version history table row|1.0.1|\nRounds has a 99 second cooldown.\n}}";
    var rows = str("");
    profiling::editor_statements(body, 3, "Rounds", 22, "Metadata/X#Y", "", "Rounds", "1.0.1.1", rows);
    for key in ["\t5\tLead\tOld Rounds\tRounds\t", "\tWeapon\tCrossbow\t", "\tCannot support\tSpeed\t", "\tDamage\t145\t20\t", "\tCooldown\t1250\t", "\tRecommended\tDamage I\tt1_1\t", "\tRevision\tRounds\t1.0.1\t"] { t.truth(find(rows, key) >= 0); }
    t.truth(find(rows, "99 second") < 0);
}
fn test_skip_examples(t: Test&) {
    let body = "<!--\n'''Other''' is a skill.\n-->\n<nowiki>\nX can be supported by A.\n</nowiki>\n{{Other\n|t1_1 = {{il|A}}\n}}\nIf X can be supported by A.\nA minion has a 4 second cooldown.\nX can be supported by [[B]] if triggered.\nX has a 0.0001 second cooldown.\n==Version history==\n{{Version history table row|1.0.10|";
    var rows = str("");
    profiling::editor_statements(body, 0, "X", 2, "Metadata/X#X", "Historical", "X", "1.0.1.1", rows);
    t.equal(rows[..], "X\t2\tMetadata/X#X\tHistorical\t0\tRevision\tX\t\t\n");
}
