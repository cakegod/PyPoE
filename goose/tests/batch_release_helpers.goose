import std;
import os;
import json;
import binary;
import batchcheck from "../batchcheck";
import testing;

const PAGE = "{\"execution_complete\":true,\"coverage_complete\":false,\"jobs\":[{\"counts\":{\"pages\":1}}]}";
const DK = "e061995ce9414d4e4c8bdf885b6ec806835f51eab286a6bad348e602bf7df0b1";

fn frame(out: u8[>..]&, title: u8[:], body: u8[:]) {
    binary::write_u32le(out, title.len as u32); out.append(title);
    binary::write_u32le(out, body.len as u32); out.append(body);
}
