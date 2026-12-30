import knowledge from "../knowledge";
import profiling from "../profiling";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import std;
import json;
import testing;

fn retired_pages<T>(t: T&) {
    let source = "{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Bow}}";
    let historical = "{{Historical content}}\n";
    let history = "\n==Version history==\n{{Version history table row|0.3.0|\n* Drop disabled.\n}}";
    let build = "1.0.0.5.2";
    let release = "drop_enabled=false|release_version=0.1.0";
    let dated = str(release, "|removal_version=0.3.0");
    let disabled = "is_in_game=false";
    let item = "{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Bow|";
    for value in ["drop_enabled=false", release, dated] {
        let weak = str(historical, item, value, "}}\n==Version history==\n{{Version history table row|0.3.0|\n* Buff changed.\n}}");
        if retired_item(source, weak, build) { t.check(false, weak); }
    }
    for value in [release, dated] {
        let page = str(historical, item, value, "}}", history);
        if !retired_item(source, page, build) || retired_item(source, page, "0.2.9") || retired_item(source, str("{{Unreleased}}", page), build) || retired_item(source, str(historical, item, "is_in_game=true|", value, "}}", history), build) { t.check(false, page); }
        for extra, i in ["Reintroduced.", "<!-- Reintroduced. -->", "<span class=\"hidden\">Reintroduced.</span>"] {
            let full = str(page, "\n{{Version history table row|upcoming|\n* ", extra, "\n}}");
            if retired_item(source, full, build) != (i != 0) { t.check(false, full); }
        }
    }
    let marked = str(item, disabled, "}}");
    if !retired_item(source, marked, build) || retired_item(source, str(item, "is_in_game=false|removal_version=0.1.0}}"), build) || !retired_item(source, str("<!--{{Historical content}}-->", item, disabled, "|release_version=0.1.0}}"), build) { t.check(false, marked); }
    for wrong in ["{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Other}}", "{{Item|metadata_id=Metadata/Other|class_id=Bow|name=Bow}}", "{{Item|metadata_id=Metadata/Bow|class_id=Ring|name=Bow}}"] {
        if retired_item(wrong, marked, build) { t.check(false, wrong); }
    }
}
