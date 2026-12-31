// Whitebox tests for the JSON encoder primitives.

///|
/// Formatting parity with CPython `json.dumps` for doubles.
test "double formatting matches Python" {
  let cases : Array[(Double, String)] = [
    (0.0, "0.0"),
    (-0.0, "-0.0"),
    (1.0, "1.0"),
    (1.25, "1.25"),
    (1.0e20, "1e+20"),
    (1.0e-5, "1e-05"),
    (-1.5e-7, "-1.5e-07"),
    (0.0001, "0.0001"),
    (1.0e16, "1e+16"),
    (123456789.125, "123456789.125"),
    (100000.0, "100000.0"),
    (1.0e100, "1e+100"),
    (1.0e-100, "1e-100"),
    (1.7976931348623157e308, "1.7976931348623157e+308"),
  ]
  for entry in cases {
    assert_eq(format_double(entry.0), entry.1)
  }
}

///|
/// Escaping parity with CPython `json.dumps` for strings.
test "string escaping matches Python" {
  let cases : Array[(String, String, String)] = [
    ("", "\"\"", "\"\""),
    ("\"", "\"\\\"\"", "\"\\\"\""),
    ("\\", "\"\\\\\"", "\"\\\\\""),
    ("/", "\"/\"", "\"/\""),
    ("\b\f\n\r\t", "\"\\b\\f\\n\\r\\t\"", "\"\\b\\f\\n\\r\\t\""),
    (
      "\u{00}\u{1f}\u{7f}", "\"\\u0000\\u001f\\u007f\"", "\"\\u0000\\u001f\u{7f}\"",
    ),
    ("波", "\"\\u6ce2\"", "\"波\""),
    ("🌊", "\"\\ud83c\\udf0a\"", "\"🌊\""),
    ("é", "\"\\u00e9\"", "\"é\""),
    ("a\u{2028}b", "\"a\\u2028b\"", "\"a\u{2028}b\""),
  ]
  for entry in cases {
    let text = entry.0
    assert_eq(encode_json(JText(text), true, false), entry.1)
    assert_eq(encode_json(JText(text), false, false), entry.2)
  }
}

///|
/// Check that string escaping works inside object keys as well.
test "object key escaping" {
  let value = JObject([
    JsonMember::new("k\"波", JArray([JInt(1), JNull, JBool(true)])),
  ])
  assert_eq(encode_json(value, true, false), "{\"k\\\"\\u6ce2\":[1,null,true]}")
  assert_eq(encode_json(value, false, false), "{\"k\\\"波\":[1,null,true]}")
}
