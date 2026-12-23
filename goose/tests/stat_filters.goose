import formats from "../formats";
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn parse(text: u8[:], file: formats::StatFilters&) -> u8[>..] {
    var data: u8[>..] = [];
    formats::encode_utf16le(text, data, true);
    return formats::read_filters(data, file);
}

fn invalid<T>(t: T&, text: u8[:], expected: u8[:]) {
    var file = formats::StatFilters {};
    let error = parse(text, file);
    t.context("input", text) {
        t.starts_with(error, expected);
        t.equal(file.skills.count, 0);
        t.equal(file.groups.count, 0);
    };
}

fn test_stat_filters(t: Test&) {
    t.cases(2) { index =>
        let nested = index == 1;
        let groups = if nested { "group base\r\n{\r\nfire\r\n}\r\ngroup damage\r\n{\r\nbase_input\r\n$base\r\n}\r\n" } else { "group damage\r\n{\r\nbase_damage\r\nmore_damage\r\n}\r\n" };
        let text = str(groups, "skill_id \"stats.txt\"\r\n{\r\n$damage\r\nfinal_damage\r\n}\r\n");
        var file = formats::StatFilters {};
        let error = parse(text, file);
        t.context("error", error) { t.equal(error.len, 0); };
        let group = file.groups.get("damage");
        let skill = file.skills.get("skill_id");
        guard group else { t.fail("missing group"); }
        guard skill else { t.fail("missing skill"); }
        t.equal(skill.path, "stats.txt");
        t.equal(skill.stats.len, 3);
        t.equal(group.stats.len, 2);
        t.equal(skill.stats[2], "final_damage");
        let expected = if nested { ["base_input", "fire"] } else { ["base_damage", "more_damage"] };
        for name, i in expected {
            t.equal(group.stats[i], name);
            t.equal(skill.stats[i], name);
        }
    };
    var file = formats::StatFilters {};
    let error = parse("copy third second\ncopy second first\ncopy second first // repeated\nfirst   \"metadata/skill-stats.txt\"\n{\n$damage\nbonus_+% #supports_all\n}\ngroup damage\n{\npower\n}", file);
    t.context("error", error) { t.equal(error.len, 0); };
    for name in ["first", "second", "third"] {
        let entry = file.skills.get(name);
        guard entry else { t.fail(name); }
        t.equal(entry.path, "metadata/skill-stats.txt");
        t.equal(entry.stats.len, 3);
        t.equal(entry.stats[0], "power");
        t.equal(entry.stats[1], "bonus_+%");
        t.equal(entry.stats[2], "#supports_all");
    }
    let first = file.skills.get("first");
    let third = file.skills.get("third");
    guard first else { t.fail("first"); }
    guard third else { t.fail("third"); }
    third.stats[0] = "changed";
    t.equal(first.stats[0], "power");
    invalid(t, "skill_id \"stats.txt\"\r\n{\r\n$missing\r\n}\r\n", "Unknown stat filter group 'missing'");
    invalid(t, "group first\n{\n$second\n}\ngroup second\n{\n$first\n}", "Cyclic stat filter group");
    invalid(t, "garbage\ngroup damage\n{\nfire\n}", "Malformed stat filter section");
    invalid(t, "group damage\n{\nfire\n}\ngarbage", "Malformed stat filter section");
    invalid(t, "copy a b", "Unknown stat filter skill 'b'");
    invalid(t, "copy a b\ncopy b a", "Cyclic stat filter copy");
    invalid(t, "copy a b\ncopy a c", "Conflicting stat filter copy 'a'");
    invalid(t, "copy a b\na \"x\"\n{\n}", "Conflicting stat filter copy 'a'");
    invalid(t, "a \"x\"\n{\n}\na \"y\"\n{\n}", "Duplicate stat filter skill 'a'");
    invalid(t, "group g\n{\n}\ngroup g\n{\n}", "Duplicate stat filter group 'g'");
    invalid(t, "group g\n{\nstat", "Unclosed stat filter block");
    invalid(t, "group g\n{\n$\n}", "Malformed stat filter token");
}
