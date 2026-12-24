import patch_report from "../patch_report";
import json;
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn test_editor_report(t: Test&) {
    var text = str("prefix:");
    patch_report::escape(text, "&<>café/火 ' \" > &amp;");
    patch_report::escape(text, "");
    t.truth(text[..] == "prefix:&amp;&lt;&gt;café/火 ' \" &gt; &amp;amp;");
    let rows = "field_input\t\"A\"\tstat_text\tstat1_min\tMods.dat\tStat1Min\t5\t6\t10\t20\nfield\t\"A\"\tstat_text\tnull\t\"<script>&\\nnext\"\tunresolved\ndraft\tedited\tmissed\t\"A\"\t\"old\"\t\"new\"\nunchanged\t\"B\"\n";
    let summary = "render_summary\told\t2\tnew\t2\tadded\t0\tedited\t1\tremoved\t0\tmissed\t1\tpredicted_unchanged\t1\tnot_rendered\t0\n";
    var html: u8[>..] = [];
    t.truth(patch_report::section(html, "Modifiers", str(rows, summary)));
    t.truth(find(html, "&lt;script&gt;&amp;\nnext") >= 0);
    t.truth(find(html, "Mods.dat.Stat1Min") >= 0);
    t.truth(find(html, "Supporting") >= 0);
    t.truth(find(html, "Absent") >= 0);
    t.is_false(patch_report::section(html, "Modifiers", rows));
    t.is_false(patch_report::section(html, "Modifiers", summary));
    t.is_false(patch_report::section(html, "Modifiers", str("field\tbroken\n", rows, summary)));
}

fn test_membership(t: Test&) {
    let rows = "draft\tadded\tpredicted\t\"A\"\tnull\t\"{{Item\\n|name = A & B\\n}}\"\ndraft\tremoved\t-\t\"C\"\t\"Old\"\tnull\n";
    let summary = "render_summary\told\t1\tnew\t1\tadded\t1\tedited\t0\tremoved\t1\tmissed\t0\tpredicted_unchanged\t0\tnot_rendered\t0\n";
    var html: u8[>..] = [];
    t.truth(patch_report::section(html, "Items", str(rows, summary)));
    t.truth(find(html, "A &amp; B") >= 0);
    t.is_false(patch_report::section(html, "Items", str(rows, summary, rows)));
    t.is_false(patch_report::section(html, "Items", str("field\t\"A\"\tname\tnull\t\"New\"\tunresolved\n", rows, summary)));
}

fn test_explorer(t: Test&) {
    var html: u8[>..] = [];
    let link = "review_link\tA.dat\t0\t<ref>\t1\tB.dat\t2\n";
    t.truth(patch_report::explorer(html, str(link, "diff_summary\tadded\t1\n")));
    t.truth(find(html, "&lt;ref&gt;") >= 0);
    t.is_false(patch_report::explorer(html, link));
    t.is_false(patch_report::explorer(html, "review_link\tbroken\ndiff_summary\tadded\t1\n"));
}

fn test_correctness(t: Test&) {
    var html: u8[>..] = [];
    let rows = "audit_build\t1.2\npartial_rule\t<chest>\t2\trarity\t3\t3\tchest.csd\tunmatched_conditions\tcount=0:1..3\tGuarded by <Dario>\ngem_stat_gap\tgem\t-1\tdamage\t5\tmissing\n";
    let end = "audit_summary\tgem\tdrafts\t1\tcovered\t1\tmatched\t6\tdisagreed\t0\tno_source\t0\n";
    t.truth(patch_report::correctness(html, "1.2", str(rows, end)));
    t.truth(find(html, "&lt;chest&gt;") >= 0);
    t.truth(find(html, "count=0:1..3") >= 0);
    t.truth(find(html, "Guarded by &lt;Dario&gt;") >= 0);
    t.truth(find(html, "Quality") >= 0);
    t.is_false(patch_report::correctness(html, "1.3", str(rows, end)));
    t.is_false(patch_report::correctness(html, "1.2", rows));
    t.is_false(patch_report::correctness(html, "1.2", str(rows, "partial_rule\tbad\n", end)));
}

fn test_gem_semantics(t: Test&) {
    var html: u8[>..] = [];
    let rows = "semantic_build\t1.2\ngem_alt_line\tA\tExtra <line>\ngem_alt_line\tA\tOther\ngem_line_gap\tB\tlevel18\t1\t2\tdamage\tinteger\t45.1\n";
    let end = "semantic_summary\tdrafts\t2\tprimary\t0\tsecondary\t0\tquality\t0\tinteger\t1\tmissing\t1\talt_drafts\t1\tskipped\t0\tlevels\t1\n";
    t.truth(patch_report::semantics(html, "1.2", str(rows, end)));
    t.truth(find(html, "Extra &lt;line&gt;") >= 0);
    t.truth(find(html, "45.1") >= 0);
    t.is_false(patch_report::semantics(html, "1.2", rows));
    t.is_false(patch_report::semantics(html, "1.3", str(rows, end)));
    t.is_false(patch_report::semantics(html, "1.2", str(rows, "gem_alt_line\tC\tMore\n", end)));
}
