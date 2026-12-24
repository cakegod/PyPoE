import std;

fn map_label(id: u8[:], name: u8[:]) -> u8[>..] {
    let labels = ["Low Tier", "Mid Tier", "High Tier", "Max Tier"];
    for suffix, i in ["HarbingerLow", "HarbingerMid", "HarbingerHigh", "HarbingerUber"] { if ends_with(id, suffix) { return str(name, " (", labels[i], ")"); } }
    return str(name);
}
fn precomposed(id: u8[:]) -> bool {
    return ends_with(id, "MapWorldsSynthesisedWorld") || ends_with(id, "MapWorldsTrialmaster") || ends_with(id, "MapKeyVaalTemple") || find(id, "MapWorldsHarbinger") >= 0 || find(id, "MapAtlasHarbinger") >= 0;
}
fn map_icon(id: u8[:], name: u8[:], series: u8[:]) -> u8[>..] {
    if precomposed(id) { return map_label(id, name); }
    return str(name, " (", series, ")");
}
