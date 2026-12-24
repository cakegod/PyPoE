import labels from "..";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_harbinger_labels_keep_the_localized_name_and_fallback_tier(t: Test&) {
    let labels = ["Low Tier", "Mid Tier", "High Tier", "Max Tier"];
    for suffix, i in ["Low", "Mid", "High", "Uber"] {
        let id = str("Metadata/Items/Maps/MapWorldsHarbinger", suffix);
        t.equal(map_label(id, "Carte Harbinger")[..], str("Carte Harbinger (", labels[i], ")")[..]);
    }
    t.equal(map_label("Metadata/Items/Maps/MapWorldsBeach", "Plage")[..], "Plage");
}
