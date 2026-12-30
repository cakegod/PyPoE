import maintainer from "..";
import source from "../../source";
import game from "../../game";
import profiling from "../../profiling";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import std;
import testing;

const revision = "1a72b08b75823aae3110523a81f164a99511e7e7";
fn tree(fields: u8[:] = "", overrides: u8[:] = "{}", classes: u8[:] = "[{\"ascendancies\":[]}]") -> u8[>..] {
    return str("{\"tree\":\"Default\",\"classes\":", classes, ",\"nodes\":{\"root\":{\"out\":[\"1\"],\"in\":[]},\"1\":{\"skill\":1,\"in\":[],\"out\":[\"2\",\"2\"]", fields, "}},\"skillOverrides\":", overrides, "}");
}
