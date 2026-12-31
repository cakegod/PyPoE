// Minimal JSON tree and encoder with Python `json.dumps` byte parity.
// Python options mirrored here:
//   ensure_ascii        -> ascii_only
//   indent=4 / None     -> pretty
//   separators=(",", ": ") / (",", ":")

///|
/// One JSON value.
pub(all) enum Json {
  JNull
  JBool(Bool)
  JInt(Int64)
  JUInt(UInt64)
  JFloat(Double)
  JText(String)
  JArray(Array[Json])
  JObject(Array[JsonMember])
}

///|
/// One object member, in insertion order.
pub struct JsonMember {
  key : String
  value : Json
}

///|
/// Build an object member.
fn JsonMember::new(key : String, value : Json) -> JsonMember {
  { key, value, }
}

///|
/// Encode a JSON tree with Python-compatible formatting.
fn encode_json(value : Json, ascii_only : Bool, pretty : Bool) -> String {
  let buf = StringBuilder()
  write_json(buf, value, ascii_only, pretty, 0)
  buf.to_string()
}

///|
/// Write four spaces per nesting level.
fn write_indent(buf : StringBuilder, depth : Int32) -> Unit {
  for i = 0; i < depth; i = i + 1 {
    buf.write_string("    ")
  }
}

///|
/// Encode one value at a nesting level.
fn write_json(
  buf : StringBuilder,
  value : Json,
  ascii_only : Bool,
  pretty : Bool,
  depth : Int32,
) -> Unit {
  match value {
    JNull => buf.write_string("null")
    JBool(true) => buf.write_string("true")
    JBool(false) => buf.write_string("false")
    JInt(number) => buf.write_string(number.to_string())
    JUInt(number) => buf.write_string(number.to_string())
    JFloat(number) => buf.write_string(format_double(number))
    JText(text) => write_escaped(buf, text, ascii_only)
    JArray(items) =>
      if items.length() == 0 {
        buf.write_string("[]")
      } else if pretty {
        buf.write_char('[')
        for i, item in items {
          if i > 0 {
            buf.write_char(',')
          }
          buf.write_char('\n')
          write_indent(buf, depth + 1)
          write_json(buf, item, ascii_only, pretty, depth + 1)
        }
        buf.write_char('\n')
        write_indent(buf, depth)
        buf.write_char(']')
      } else {
        buf.write_char('[')
        for i, item in items {
          if i > 0 {
            buf.write_char(',')
          }
          write_json(buf, item, ascii_only, pretty, depth)
        }
        buf.write_char(']')
      }
    JObject(members) =>
      if members.length() == 0 {
        buf.write_string("{}")
      } else if pretty {
        buf.write_char('{')
        for i, entry in members {
          if i > 0 {
            buf.write_char(',')
          }
          buf.write_char('\n')
          write_indent(buf, depth + 1)
          write_escaped(buf, entry.key, ascii_only)
          buf.write_string(": ")
          write_json(buf, entry.value, ascii_only, pretty, depth + 1)
        }
        buf.write_char('\n')
        write_indent(buf, depth)
        buf.write_char('}')
      } else {
        buf.write_char('{')
        for i, entry in members {
          if i > 0 {
            buf.write_char(',')
          }
          write_escaped(buf, entry.key, ascii_only)
          buf.write_char(':')
          write_json(buf, entry.value, ascii_only, pretty, depth)
        }
        buf.write_char('}')
      }
  }
}

///|
/// Write `\uXXXX` (or a surrogate pair) for one Unicode scalar value.
fn write_unicode_escape(buf : StringBuilder, code : Int32) -> Unit {
  let hex : Array[Char] = [
    '0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'a', 'b', 'c', 'd', 'e', 'f',
  ]
  let units = if code < 0x10000 {
    [code]
  } else {
    let value = code - 0x10000
    [0xd800 + (value >> 10), 0xdc00 + (value & 0x3ff)]
  }
  for unit in units {
    buf.write_string("\\u")
    buf.write_char(hex[(unit >> 12) & 15])
    buf.write_char(hex[(unit >> 8) & 15])
    buf.write_char(hex[(unit >> 4) & 15])
    buf.write_char(hex[unit & 15])
  }
}

///|
/// Escape one JSON string like Python's `json.dumps`.
fn write_escaped(buf : StringBuilder, text : String, ascii_only : Bool) -> Unit {
  buf.write_char('"')
  for c in text {
    let code = c.to_int()
    if c == '"' {
      buf.write_string("\\\"")
    } else if c == '\\' {
      buf.write_string("\\\\")
    } else if code == 0x08 {
      buf.write_string("\\b")
    } else if code == 0x0c {
      buf.write_string("\\f")
    } else if code == 0x0a {
      buf.write_string("\\n")
    } else if code == 0x0d {
      buf.write_string("\\r")
    } else if code == 0x09 {
      buf.write_string("\\t")
    } else if code < 0x20 || (ascii_only && code > 0x7e) {
      write_unicode_escape(buf, code)
    } else {
      buf.write_char(c)
    }
  }
  buf.write_char('"')
}

///|
/// Format a finite double like Python's `repr(float)`.
///
/// MoonBit's `Double::to_string()` uses the same shortest round-trip digits,
/// but different notation thresholds and drops the sign of -0.0. This adapter
/// converts its output to CPython's fixed/scientific rules.
fn format_double(number : Double) -> String {
  let negative = number < 0.0 || (number == 0.0 && 1.0 / number < 0.0)
  let magnitude = if negative { -number } else { number }
  if magnitude == 0.0 {
    return if negative { "-0.0" } else { "0.0" }
  }
  let raw = magnitude.to_string()
  let digits_buf = StringBuilder()
  let mut point_position = 0
  let mut seen_point = false
  let mut in_exponent = false
  let mut exponent_negative = false
  let mut explicit_exponent = 0
  for c in raw {
    if c == '.' {
      seen_point = true
    } else if c == 'e' || c == 'E' {
      in_exponent = true
    } else if c == '-' {
      if in_exponent {
        exponent_negative = true
      }
    } else if c == '+' {
      // A plus sign only appears in the exponent and changes nothing.
    } else {
      let digit = c.to_int() - '0'.to_int()
      if in_exponent {
        explicit_exponent = explicit_exponent * 10 + digit
      } else {
        digits_buf.write_char(c)
        if !seen_point {
          point_position = point_position + 1
        }
      }
    }
  }
  let mut digits = digits_buf.to_string()
  let mut point = if exponent_negative {
    point_position - explicit_exponent
  } else {
    point_position + explicit_exponent
  }
  let mut start = 0
  while start < digits.length() && digits[start] == '0' {
    start = start + 1
  }
  digits = digits[start:].to_owned()
  point = point - start
  let mut end = digits.length()
  while end > 0 && digits[end - 1] == '0' {
    end = end - 1
  }
  digits = digits[:end].to_owned()
  let buf = StringBuilder()
  if negative {
    buf.write_char('-')
  }
  if digits.length() == 0 {
    buf.write_string("0.0")
    return buf.to_string()
  }
  let exponent = point - 1
  if exponent < -4 || exponent >= 16 {
    buf.write_char(digits.get_char(0).unwrap())
    if digits.length() > 1 {
      buf.write_char('.')
      buf.write_string(digits[1:].to_owned())
    }
    buf.write_char('e')
    if exponent < 0 {
      buf.write_char('-')
    } else {
      buf.write_char('+')
    }
    let absolute = if exponent < 0 { -exponent } else { exponent }
    if absolute < 10 {
      buf.write_char('0')
    }
    buf.write_string(absolute.to_string())
  } else if point <= 0 {
    buf.write_string("0.")
    for i = 0; i < -point; i = i + 1 {
      buf.write_char('0')
    }
    buf.write_string(digits)
  } else if point >= digits.length() {
    buf.write_string(digits)
    for i = digits.length(); i < point; i = i + 1 {
      buf.write_char('0')
    }
    buf.write_string(".0")
  } else {
    buf.write_string(digits[:point].to_owned())
    buf.write_char('.')
    buf.write_string(digits[point:].to_owned())
  }
  buf.to_string()
}
