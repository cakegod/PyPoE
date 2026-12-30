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

fn pinned_quality<T>(t: T&) {
    var root = str(""); let patch = "3.30.0.9.2";
    if !env("PYPOE_TEST_POE1_CLIENT", root) || table_build(root, "") != patch { t.omit(Omit.Skip, "set a complete pinned PoE 1 client"); return; }
    var stream = str(""); var owners = 0; var total = 0; var translated = 0;
    with_skill1(root, patch, "English") { c =>
        for effect in c.t[0].count {
            var present = false; c.qualities.rows(effect) { _ => present = true; };
            if !present { continue; }
            var err = str(""); let file = skill1_csd(c, effect, err); if err.len > 0 || file < 0 { t.check(false, str("effect ", effect, ": ", err)); }
            var fields = str(""); var count = 0;
            let ok = skill1_quality(c.book, file, c.links, c.t[5], c.qualities, c.stat_names, effect, err) { k, v =>
                binary::write_u32le(fields, k.len as u32); fields.append(k); binary::write_u32le(fields, v.len as u32); fields.append(v);
                if k == "quality_type1_stat_text" { translated++; }
                count++;
            };
            if !ok { t.check(false, str("effect ", effect, ": ", err)); }
            binary::write_u32le(stream, effect as u32); binary::write_u32le(stream, count as u32); stream.append(fields);
            owners++; total += count;
        }
    };
    t.equal(owners, 1015); t.equal(translated, 1001); t.equal(total, 3670);
    var output = str(""); if env("PYPOE_QUALITY_TEST_OUTPUT", output) { t.check(write_file(output, stream)); }
    t.equal(source::sha256_hex(stream)[..], "7174e50a30f34459a715ca5eb3fcc346980dfdebaab5fab0e20e51a985c7b6ac");
}
