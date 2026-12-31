// Streaming JSON table writer. This is the MoonBit port of
// `write_tables`, `_header`, `_write_rows`, `_check_numbers` and
// `can_stream_directly` from pypoe/table_export/json.py.

///|
/// Number of rows encoded per batch, matching the Python writer.
pub const BATCH_ROWS : Int32 = 512

///|
/// Output options, matching `JsonOptions` in the Python writer.
pub struct JsonOptions {
  compact : Bool
  ascii : Bool
  objects : Bool
  virtual_fields : Bool
  record_length : Bool
}

///|
/// Build options with the Python defaults.
pub fn JsonOptions::new(
  compact~ : Bool = false,
  ascii~ : Bool = false,
  objects~ : Bool = false,
  virtual_fields~ : Bool = false,
  record_length~ : Bool = false,
) -> JsonOptions {
  { compact, ascii, objects, virtual_fields, record_length, }
}

///|
/// Write failures that survive spec validation.
pub suberror WriteError {
  NonFinite(String, Int32, String)
}

///|
/// Python-compatible error message for a non-finite number.
pub fn WriteError::message(self : WriteError) -> String {
  match self {
    NonFinite(table, row, column) =>
      table +
      ": row " +
      row.to_string() +
      ", column " +
      column +
      " contains a non-finite number. JSON cannot represent NaN or infinity. Use --format parquet -o DIR to preserve these values."
  }
}

///|
/// True when a table is a single fixed-width table without floats.
///
/// ```mbt check
/// test {
///   let table = @pypoe_moonbit.Table::new(
///     "Dense.dat",
///     [
///       @pypoe_moonbit.Field::new(
///         "Id",
///         @pypoe_moonbit.FieldType::parse("int").unwrap(),
///       ),
///     ],
///     [],
///     [],
///     0,
///   )
///   assert_true(@pypoe_moonbit.can_stream_directly(table))
/// }
/// ```
pub fn can_stream_directly(table : Table) -> Bool {
  for field in table.fields {
    match field.field_type {
      Scalar(SFloat) | Scalar(SDouble) => return false
      Scalar(_) => ()
      StringRef | GenericRef | SelfRef | OutRef | List(_) => return false
    }
  }
  true
}

///|
/// Build the header value for physical or virt fields.
fn header_json(table : Table, by_name : Bool, virt : Bool) -> Json {
  let members : Array[JsonMember] = []
  let items : Array[Json] = []
  let count = if virt {
    table.virtual_fields.length()
  } else {
    table.fields.length()
  }
  for index = 0; index < count; index = index + 1 {
    let name = if virt {
      table.virtual_fields[index].name
    } else {
      table.fields[index].name
    }
    let entry = if virt {
      virt_header_entry(table.virtual_fields[index], index)
    } else {
      field_header_entry(table.fields[index], index)
    }
    if by_name {
      members.push(JsonMember::new(name, entry))
    } else {
      items.push(entry)
    }
  }
  if by_name {
    JObject(members)
  } else {
    JArray(items)
  }
}

///|
/// JSON shape of one physical field in the header.
fn field_header_entry(field : Field, rowid : Int32) -> Json {
  let nullable = fn(value : String?) -> Json {
    match value {
      Some(text) => JText(text)
      None => JNull
    }
  }
  JObject([
    JsonMember::new("name", JText(field.name)),
    JsonMember::new("rowid", JInt(rowid.to_int64())),
    JsonMember::new("type", JText(field.field_type.to_type_string())),
    JsonMember::new("key", nullable(field.key)),
    JsonMember::new("key_id", nullable(field.key_id)),
    JsonMember::new("key_offset", JInt(field.key_offset)),
    JsonMember::new("enum", nullable(field.enum_name)),
    JsonMember::new("unique", JBool(field.unique)),
    JsonMember::new("file_path", JBool(field.file_path)),
    JsonMember::new("file_ext", nullable(field.file_ext)),
    JsonMember::new("display", nullable(field.display)),
    JsonMember::new("display_type", JText(field.effective_display_type())),
    JsonMember::new("description", nullable(field.description)),
  ])
}

///|
/// JSON shape of one virt field in the header.
fn virt_header_entry(field : VirtualField, rowid : Int32) -> Json {
  let inputs : Array[Json] = []
  for key in field.fields {
    inputs.push(JText(key))
  }
  JObject([
    JsonMember::new("name", JText(field.name)),
    JsonMember::new("rowid", JInt(rowid.to_int64())),
    JsonMember::new("fields", JArray(inputs)),
    JsonMember::new(
      "zip",
      JBool(
        match field.mode {
          Zip => true
          _ => false
        },
      ),
    ),
    JsonMember::new(
      "alias",
      JBool(
        match field.mode {
          Alias => true
          _ => false
        },
      ),
    ),
  ])
}

///|
/// Convert one cell to its JSON tree.
fn cell_json(cell : Cell) -> Json {
  match cell {
    CNull => JNull
    CBool(value) => JBool(value)
    CInt(value) => JInt(value)
    CUInt(value) => JUInt(value)
    CFloat(value) => JFloat(value)
    CText(value) => JText(value)
    CList(values) => {
      let items : Array[Json] = []
      for value in values {
        items.push(cell_json(value))
      }
      JArray(items)
    }
  }
}

///|
/// Convert one row to its array or object JSON shape.
fn row_json(table : Table, row : Row, by_name : Bool) -> Json {
  if by_name {
    let members : Array[JsonMember] = []
    for index, cell in row.cells {
      members.push(JsonMember::new(table.fields[index].name, cell_json(cell)))
    }
    JObject(members)
  } else {
    let items : Array[Json] = []
    for cell in row.cells {
      items.push(cell_json(cell))
    }
    JArray(items)
  }
}

///|
/// True when a cell contains NaN or infinity, including inside lists.
fn has_non_finite(cell : Cell) -> Bool {
  match cell {
    CFloat(value) => !value.is_finite()
    CList(values) => {
      for value in values {
        if has_non_finite(value) {
          return true
        }
      }
      false
    }
    _ => false
  }
}

///|
/// Write one JSON field: name, separator and encoded value.
fn write_field(
  write : (String) -> Unit,
  name : String,
  value : Json,
  prefix : String,
  indent : String,
  colon : String,
  options : JsonOptions,
) -> Unit {
  write(prefix)
  write(indent)
  write("\"")
  write(name)
  write("\"")
  write(colon)
  let encoded = encode_json(value, options.ascii, !options.compact)
  if options.compact {
    write(encoded)
  } else {
    write(encoded.replace_all(old="\n", new=indent))
  }
}

///|
/// Write the `data` array in batches of BATCH_ROWS rows.
fn write_rows(
  write : (String) -> Unit,
  table : Table,
  options : JsonOptions,
) -> Unit raise WriteError {
  write("[")
  let mut wrote = false
  let total = table.rows.length()
  let mut start = 0
  while start < total {
    let end = if start + BATCH_ROWS < total {
      start + BATCH_ROWS
    } else {
      total
    }
    if wrote {
      write(",")
    }
    wrote = true
    for row_index = start; row_index < end; row_index = row_index + 1 {
      let row = table.rows[row_index]
      for column, cell in row.cells {
        if has_non_finite(cell) {
          raise NonFinite(table.name, row_index, table.fields[column].name)
        }
      }
    }
    let batch : Array[Json] = []
    for row_index = start; row_index < end; row_index = row_index + 1 {
      batch.push(row_json(table, table.rows[row_index], options.objects))
    }
    let encoded = encode_json(JArray(batch), options.ascii, !options.compact)
    let mut body = encoded[1:encoded.length() - 1].to_owned()
    if !options.compact {
      if body.has_suffix("\n") {
        body = body[:body.length() - 1].to_owned()
      }
      body = body.replace_all(old="\n", new="\n        ")
    }
    write(body)
    start = end
  }
  if wrote && !options.compact {
    write("\n        ]")
  } else {
    write("]")
  }
}

///|
/// Write a JSON array of tables, streaming through `write`.
///
/// The output matches Python's `pypoe.table_export.json.write_tables` byte
/// for byte for the same options and finite rows; a non-finite failure leaves
/// the same partial output and error message as Python.
///
/// ```mbt check
/// test {
///   let table = @pypoe_moonbit.Table::new(
///     "Demo.dat",
///     [
///       @pypoe_moonbit.Field::new(
///         "Name",
///         @pypoe_moonbit.FieldType::parse("ref|string").unwrap(),
///       ),
///     ],
///     [],
///     [@pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CText("A")])],
///     0,
///   )
///   let out = StringBuilder()
///   ignore(
///     @pypoe_moonbit.write_tables(
///       s => out.write_string(s),
///       [table],
///       @pypoe_moonbit.JsonOptions::new(compact=true),
///     ),
///   )
///   assert_eq(
///     out.to_string(),
///     "[{\"filename\":\"Demo.dat\",\"header\":[{\"name\":\"Name\",\"rowid\":0,\"type\":\"ref|string\",\"key\":null,\"key_id\":null,\"key_offset\":0,\"enum\":null,\"unique\":false,\"file_path\":false,\"file_ext\":null,\"display\":null,\"display_type\":\"{0}\",\"description\":null}],\"data\":[[\"A\"]]}]",
///   )
/// }
/// ```
pub fn write_tables(
  write : (String) -> Unit,
  tables : Array[Table],
  options : JsonOptions,
) -> Int32 raise WriteError {
  let line = if options.compact { "" } else { "\n    " }
  let indent = if options.compact { "" } else { "\n        " }
  let colon = if options.compact { ":" } else { ": " }
  let mut count = 0
  for table in tables {
    if count == 0 {
      write("[")
    } else {
      write(",")
    }
    write_field(
      write,
      "filename",
      JText(table.name),
      line + "{",
      indent,
      colon,
      options,
    )
    write_field(
      write,
      "header",
      header_json(table, options.objects, false),
      ",",
      indent,
      colon,
      options,
    )
    write("," + indent + "\"data\"" + colon)
    write_rows(write, table, options)
    if options.virtual_fields {
      write_field(
        write,
        "virtual_header",
        header_json(table, options.objects, true),
        ",",
        indent,
        colon,
        options,
      )
    }
    if options.record_length {
      write_field(
        write,
        "record_length",
        JInt(table.record_length.to_int64()),
        ",",
        indent,
        colon,
        options,
      )
    }
    write(line + "}")
    count = count + 1
  }
  if count == 0 {
    write("[]")
  } else if options.compact {
    write("]")
  } else {
    write("\n]")
  }
  count
}
