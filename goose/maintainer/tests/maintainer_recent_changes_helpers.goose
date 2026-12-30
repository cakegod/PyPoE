import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import testing;

let window = maintainer::ChangeWindow { maintainer::corpus_site, "2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z", maintainer::ChangeCursor { "2026-01-01T00:00:00Z", 0 } };
let event = "{\"query\":{\"recentchanges\":[{\"rcid\":1,\"pageid\":1,\"type\":\"new\",\"ns\":0,\"title\":\"Alpha\",\"timestamp\":\"2026-01-01T00:01:00Z\",\"revid\":10,\"old_revid\":0}]}}";
