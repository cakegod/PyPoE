import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import os;
import game from "../game";
import storage from "../storage";
import formats from "../formats";
import release from "../release";
import source from "../source";
import gems from "../gems";
import main from "..";
import testing;

fn component_replaces_inherited_value(t: Test&) {
    var fields: GemField[>..] = [];
    var store:  u8[>..]       = [];
    set_item_field(fields, store, "help_text", "old");
    set_item_field(fields, store, "name", "Test");
    set_item_field(fields, store, "help_text", "[[Target|new]]");
    t.equal(fields.len, 2);
    t.equal(fields[0].key, "help_text");
    t.equal(gem_format_fields(fields)[..], "{{Item\n|name = Test\n|help_text = [[Target|new]]\n}}");
}

fn pinned_secondary_item_components(t: Test&) {
    var root = str("");
    let patch = "1.0.1.2.2";
    if !env("PYPOE_TEST_POE2_CLIENT", root) || table_build(root, "") != patch {
        t.omit(Omit.Skip, "set a matching full PoE 2 client cache for DAT projection parity"); return;
    }
    let ids = ["Metadata/Items/Currency/CurrencyWeaponQuality", "Metadata/Items/Belts/FourBelt1",
        "Metadata/Items/Armours/Shields/FourShieldDex1", "Metadata/Items/Weapons/OneHandWeapons/Wands/FourWand1",
        "Metadata/Items/Weapons/OneHandWeapons/Sceptres/FourSceptre1"];
    let empty: const u8[:][] = [];
    let request = WikiRequest { "item", 2, empty, ids, empty, empty, "", false };
    var filter = item_filter("", "test"); var art = Drafts { [], [] }; var seen = 0;
    equipment_rows(root, patch, "English", request, false, [], false, art, filter, filter) { name, kind, id, body, hold, mapping =>
        t.equal(hold, ""); t.equal(mapping, false);
        if kind == "StackableCurrency" {
            t.check(find(body, "|stack_size = 20\n|stack_size_currency_tab = 5000\n") >= 0);
            t.check(find(body, "|help_text = Right click this item then left click a martial weapon to apply it.") >= 0);
        } else if kind == "Belt" {
            t.check(find(body, "|implicit1 = BeltImplicitCharmSlots2\n|implicit2 = BeltImplicitFlaskLifeRecovery1\n") >= 0);
        } else if kind == "Buckler" {
            t.check(find(body, "|inherent_skill1_id = ParryPlayer\n|inherent_skill1_max_level = 0\n|inherent_skill1_min_level = 0") >= 0);
        } else if kind == "Wand" {
            t.check(find(body, "|inherent_skill1_id = WeaponGrantedChaosboltPlayer\n|inherent_skill1_max_level = 20") >= 0);
        } else if kind == "Sceptre" {
            t.check(find(body, "|spirit = 100") >= 0);
        }
        seen++;
    };
    t.equal(seen, ids.len);
}

fn local_name_does_not_become_a_wiki_target(t: Test&) {
    var titles = ItemTitles {}; titles.article_rules();
    var display = str(""); var page = str(""); var icon = str("");
    t.equal(titles.article_identity("Metadata/Items/Rings/FourRing13a", "Two-Stone Ring", true, display, page, icon), false);
    t.equal(page[..], "Two-Stone Ring"); t.equal(icon[..], "");
    // Its elemental label is for local drafts only. This other item has a
    // real wiki qualifier but separately shares the artwork of Cloaked Mail.
    display.clear(); page.clear(); icon.clear();
    t.equal(titles.article_identity("Metadata/Items/Armours/BodyArmours/FourBodyStrDex4aEndgame", "Shrouded Mail", true, display, page, icon), true);
    t.equal(page[..], "Shrouded Mail (Fire)"); t.equal(icon[..], "Cloaked Mail");
    display.clear(); page.clear(); icon.clear();
    t.equal(titles.article_identity("Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookGeneric1", "Crystalline Core of Knowledge I", true, display, page, icon), false);
    t.equal(display[..], "Crystalline Core of Knowledge I"); t.equal(page[..], "Crystalline Core of Knowledge");
}

// Compare both publication identity and wiki text in their original order.
// Counts separately protect held items, ambiguous local filenames and skips.
fn pinned_item_batch(t: Test&) {
    var root = str("");
    let patch = "1.0.1.2.2";
    if !env("PYPOE_TEST_POE2_CLIENT", root) || table_build(root, "") != patch {
        t.omit(Omit.Skip, "set a matching full PoE 2 client cache for ordered item parity"); return;
    }
    var batch = BatchPages { directory: "", offset: 0 };
    item_batch(root, patch, "English", batch);
    t.equal(batch.pages, 1756); t.equal(batch.held, 1); t.equal(batch.local, 12); t.equal(batch.skipped, 16);
    t.equal(batch.stream.len, 975060);
    t.equal(source::sha256_hex(batch.stream)[..], "bcd58978c45fd0e7d6ff2c8a57b76d6398a07e3b582d02cb9c058c42e1bef13f");
}
