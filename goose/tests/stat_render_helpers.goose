import knowledge from "../knowledge";
import profiling from "../profiling";
import fixtures_dat from "./fixtures_dat";
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import std;
import testing;

fn verify<T>(t: T&, first: bool, rules: u8[:], defaults: u8[:], stats: game::Stat[:], expected: u8[:], problem: u8[:] = "", standalone: bool = false) {
    var book = game::Descriptions {};
    let indexed = book.index_text("mods.csd", rules, "English") && book.index_text("stat_descriptions.csd", defaults, "English");
    if !indexed { t.check(false, book.error); }
    var links = game::Links {};
    var columns: game::Column[>..] = [];
    let strings = game::Table { "", columns[..], 8, 0, 0, 0 };
    var clients = game::RowIndex {};
    var index = storage::Index {};
    let q = Quantifiers { "", "", "English", if first { 1 } else { 2 }, index };
    let ctx = StatContext { first, book, links, strings, clients, q };
    var issues: u8[>..] = [];
    let private: const u8[:][] = [];
    let text = ctx.stats_text(0, stats, standalone, issues, private, if defaults.len > 0 { 1 } else { -1 });
    t.equal(text, expected);
    t.equal(issues, problem);
}

fn check_lookup<T>(t: T&, q: Quantifiers&, template: u8[:], modifiers: u8[:], values: i64[:], expected: u8[:], upper: i64[:] = []) {
    var labels:  game::StatLabel[>..] = [];
    var bytes:   u8[>..]              = [];
    var numeric: u8[>..]              = [];
    let high = if upper.len > 0 { upper } else { values };
    t.equal(q.lookup_slots(modifiers, values, high, labels, bytes, numeric), "");
    let text, ok = game::render_stat(template, numeric, values, upper, false, 0, false, labels);
    t.check(ok);
    t.equal(text, expected);
}

fn check_lookup_error<T>(t: T&, q: Quantifiers&, modifiers: u8[:], value: i64, reason: u8[:]) {
    var labels:  game::StatLabel[>..] = [];
    var bytes:   u8[>..]              = [];
    var numeric: u8[>..]              = [];
    let error = q.lookup_slots(modifiers, [value], [value], labels, bytes, numeric);
    t.check(find(error, reason) >= 0);
    t.equal(labels.len, 0);
}
