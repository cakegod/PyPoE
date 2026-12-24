import knowledge from "../../knowledge";
import profiling from "../../profiling";
import std;
import main from "../..";
import formats from "../../formats";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import release from "../../release";
import source from "../../source";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_incursion_titles(t: Test&) {
    t.equal(incursion_title("English", "QueensChambersII", "Royal Room"), "Royal Room (tier 2)");
    t.equal(incursion_title("French", "QueensChambersII", "Salle"), "Salle");
    t.equal(incursion_title("English", "UnknownIII", "Other"), "Other");
}
