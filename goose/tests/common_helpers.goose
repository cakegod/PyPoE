import std;
import os;
import testing;
import storage from "../storage";

fn safe_entry() -> storage::ExtractEntry {
    return storage::ExtractEntry { "file.txt", "payload", true };
}
