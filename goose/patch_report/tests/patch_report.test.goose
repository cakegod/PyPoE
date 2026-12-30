import patch_report from "..";
import json;
import std;
import testing;

fn editor_report(t: Test&) {
    var text = str("prefix:");
    patch_report::escape(text, "&<>café/火 ' \" > &amp;");
    patch_report::escape(text, "");
    t.check(text[..] == "prefix:&amp;&lt;&gt;café/火 ' \" &gt; &amp;amp;");
    let rows = "field_input\t\"A\"\tstat_text\tstat1_min\tMods.dat\tStat1Min\t5\t6\t10\t20\nfield\t\"A\"\tstat_text\tnull\t\"<script>&\\nnext\"\tunresolved\ndraft\tedited\tmissed\t\"A\"\t\"old\"\t\"new\"\nunchanged\t\"B\"\n";
    let summary = "render_summary\told\t2\tnew\t2\tadded\t0\tedited\t1\tremoved\t0\tmissed\t1\tpredicted_unchanged\t1\tnot_rendered\t0\n";
    var html: u8[>..] = [];
    t.check(patch_report::section(html, "Modifiers", str(rows, summary)));
    t.check(find(html, "&lt;script&gt;&amp;\nnext") >= 0);
    t.check(find(html, "Mods.dat.Stat1Min") >= 0);
    t.check(find(html, "Supporting") >= 0);
    t.check(find(html, "Absent") >= 0);
    t.check(!(patch_report::section(html, "Modifiers", rows)));
    t.check(!(patch_report::section(html, "Modifiers", summary)));
    t.check(!(patch_report::section(html, "Modifiers", str("field\tbroken\n", rows, summary))));
}

fn membership(t: Test&) {
    let rows = "draft\tadded\tpredicted\t\"A\"\tnull\t\"{{Item\\n|name = A & B\\n}}\"\ndraft\tremoved\t-\t\"C\"\t\"Old\"\tnull\n";
    let summary = "render_summary\told\t1\tnew\t1\tadded\t1\tedited\t0\tremoved\t1\tmissed\t0\tpredicted_unchanged\t0\tnot_rendered\t0\n";
    var html: u8[>..] = [];
    t.check(patch_report::section(html, "Items", str(rows, summary)));
    t.check(find(html, "A &amp; B") >= 0);
    t.check(!(patch_report::section(html, "Items", str(rows, summary, rows))));
    t.check(!(patch_report::section(html, "Items", str("field\t\"A\"\tname\tnull\t\"New\"\tunresolved\n", rows, summary))));
}

fn explorer(t: Test&) {
    var html: u8[>..] = [];
    let link = "review_link\tA.dat\t0\t<ref>\t1\tB.dat\t2\n";
    t.check(patch_report::explorer(html, str(link, "diff_summary\tadded\t1\n")));
    t.check(find(html, "&lt;ref&gt;") >= 0);
    t.check(!(patch_report::explorer(html, link)));
    t.check(!(patch_report::explorer(html, "review_link\tbroken\ndiff_summary\tadded\t1\n")));
}

fn correctness(t: Test&) {
    var html: u8[>..] = [];
    let rows = "audit_build\t1.2\npartial_rule\t<chest>\t2\trarity\t3\t3\tchest.csd\tunmatched_conditions\tcount=0:1..3\tGuarded by <Dario>\ngem_stat_gap\tgem\t-1\tdamage\t5\tmissing\n";
    let end = "audit_summary\tgem\tdrafts\t1\tcovered\t1\tmatched\t6\tdisagreed\t0\tno_source\t0\n";
    t.check(patch_report::correctness(html, "1.2", str(rows, end)));
    t.check(find(html, "&lt;chest&gt;") >= 0);
    t.check(find(html, "count=0:1..3") >= 0);
    t.check(find(html, "Guarded by &lt;Dario&gt;") >= 0);
    t.check(find(html, "Quality") >= 0);
    t.check(!(patch_report::correctness(html, "1.3", str(rows, end))));
    t.check(!(patch_report::correctness(html, "1.2", rows)));
    t.check(!(patch_report::correctness(html, "1.2", str(rows, "partial_rule\tbad\n", end))));
}

fn gem_semantics(t: Test&) {
    var html: u8[>..] = [];
    let rows = "semantic_build\t1.2\ngem_alt_line\tA\tExtra <line>\ngem_alt_line\tA\tOther\ngem_line_gap\tB\tlevel18\t1\t2\tdamage\tinteger\t45.1\n";
    let end = "semantic_summary\tdrafts\t2\tprimary\t0\tsecondary\t0\tquality\t0\tinteger\t1\tmissing\t1\talt_drafts\t1\tskipped\t0\tlevels\t1\n";
    t.check(patch_report::semantics(html, "1.2", str(rows, end)));
    t.check(find(html, "Extra &lt;line&gt;") >= 0);
    t.check(find(html, "45.1") >= 0);
    t.check(!(patch_report::semantics(html, "1.2", rows)));
    t.check(!(patch_report::semantics(html, "1.3", str(rows, end))));
    t.check(!(patch_report::semantics(html, "1.2", str(rows, "gem_alt_line\tC\tMore\n", end))));
}
