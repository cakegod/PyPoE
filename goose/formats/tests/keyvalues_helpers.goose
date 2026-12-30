import formats from "..";
import std;
import os;
import testing;
import process;

let KEYVALUES_RULES = formats::KvRules { ".kv", "Hash\tkey", "Append\tkey" };

fn check_int<T>(t: T&, file: formats::KvFile&, section: u8[:], key: u8[:], expected: i64) {
    let value = formats::kv_scalar(file, section, key);
    {
        t.check(value.kind == formats::KvScalarKind.KvInt);
        t.equal(value.int_value, expected);
    }
}

fn check_text_item<T>(t: T&, file: formats::KvFile&, section: u8[:], key: u8[:], index: i64, expected: u8[:]) {
    let value = formats::kv_item(file, section, key, index);
    {
        t.check(value.kind == formats::KvScalarKind.KvText);
        t.equal(value.text, expected);
    }
}

fn check_int_items<T>(t: T&, file: formats::KvFile&, section: u8[:], key: u8[:], expected: i64[:]) {
    t.equal(formats::kv_count(file, section, key), expected.len);
    for value, i in expected {
        let item = formats::kv_item(file, section, key, i);
        {
            t.check(item.kind == formats::KvScalarKind.KvInt);
            t.equal(item.int_value, value);
        }
    }
}

fn same_kv<T>(t: T&, left: formats::KvFile&, right: formats::KvFile&, message: u8[:]) {
    { t.check(formats::kv_equal(left, right)); }
}
