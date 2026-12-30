import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import json;
import testing;
import .maintainer_invalidation_helpers;
fn invalidation(t: Test&) { t.check(invalidation_case()); }
