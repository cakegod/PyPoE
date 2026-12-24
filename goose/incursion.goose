import std;
import batch;
import wiki;
import passives.masteries;
import modules;

fn incursion_title(lang: u8[:], id: u8[:], name: u8[:]) -> u8[>..] {
    if lang == "English" {
        for suffix, i in ["I", "II", "III"] {
            if id == str("QueensChambers", suffix) { return str(name, " (tier ", i + 1, ")"); }
        }
    }
    return str(name);
}

fn incursion_batch(root: u8[:], build: u8[:], lang: u8[:], job: BatchPages&) {
    var bytes: u8[>..] = []; var fields: game::Column[>..] = []; var tables: game::Table[>..] = [];
    let names = ["IncursionRooms", "Mods", "IncursionArchitect", "MonsterVarieties"];
    wiki_tables(root, build, lang, 1, names, names.len, bytes, fields, tables);
    let rooms = tables[0]; let mods = tables[1]; let architects = tables[2]; let monsters = tables[3];
    let icon_prefix = "Art/2DArt/UIImages/InGame/Incursion/Rooms/";
    for i in rooms.count {
        let id = text_at(rooms, i, "Id"); let name = text_at(rooms, i, "Name");
        if find(id, "TEMPLATE") >= 0 || name.len == 0 { continue; }
        var body = str("{{Incursion room\n");
        fn put(key: u8[:], value: u8[:]) { mastery_put(body, false, key, value); }
        put("id", id); put("name", name);
        fn lines(field: u8[:], key: u8[:]) {
            let raw, ok = rooms.text(i, rooms.column(field));
            if ok { var value = str(""); format_replaced(value, raw, "\n", "<br />"); put(key, value); }
        }
        lines("Description", "description"); lines("FlavourText", "flavour_text");
        put("tier", str(integer_at(rooms, i, "Tier")));
        let upgrade = reference(rooms, i, "RoomUpgrade_IncursionRoomsKey");
        if upgrade >= 0 { if upgrade >= rooms.count { fail("Invalid incursion room upgrade."); } put("upgrade_room_id", text_at(rooms, upgrade, "Id")); }
        let icon, ok = rooms.text(i, rooms.column("UIIcon"));
        if ok { put("icon", if starts_with(icon, icon_prefix) { icon[icon_prefix.len..] } else { icon[..] }); }
        let level = integer_at(rooms, i, "MinLevel"); if level != 0 { put("min_level", str(level)); }
        let refs, valid = rooms.list(i, rooms.column("Mods"));
        if !valid { fail("Invalid incursion room modifier list."); }
        var ids = str(""); for k in refs.count {
            let m = refs.integer(k); if refs.missing(k) || m < 0 || m >= mods.count { fail("Invalid incursion room modifier."); }
            if k > 0 { ids.append(", "); } ids.append(text_at(mods, m, "Id"));
        }
        put("modifier_ids", ids);
        let architect = reference(rooms, i, "IncursionArchitectKey"); if architect >= 0 {
            if architect >= architects.count { fail("Invalid incursion architect."); }
            let monster = reference(architects, architect, "MonsterVarietiesKey"); if monster >= 0 {
                if monster >= monsters.count { fail("Invalid incursion architect variety."); }
                put("architect_metadata_id", text_at(monsters, monster, "Id")); put("architect_name", text_at(monsters, monster, "Name"));
            }
        }
        body.append("}}");
        job.add_batch_entry(incursion_title(lang, id, name), body, "", false);
        job.add_batch_entry(str(name, " (incursion room)"), body, "", false);
    }
}
