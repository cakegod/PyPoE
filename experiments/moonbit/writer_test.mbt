// Blackbox tests for the public MoonBit JSON writer API.
// Expected strings were produced by CPython 3.15 json.dumps and by
// pypoe/table_export/json.py on the same synthetic tables.

///|
fn render(
  tables : Array[@pypoe_moonbit.Table],
  options : @pypoe_moonbit.JsonOptions,
) -> String {
  let out = StringBuilder()
  try
    ignore(
      @pypoe_moonbit.write_tables(s => out.write_string(s), tables, options),
    )
  catch {
    e => {
      println(e.message())
      panic()
    }
  } noraise {
    _ => ()
  }
  out.to_string()
}

///|
fn name_table(size : Int32) -> @pypoe_moonbit.Table {
  let field = @pypoe_moonbit.Field::new(
    "Name",
    @pypoe_moonbit.FieldType::parse("ref|string").unwrap(),
  )
  let title = @pypoe_moonbit.VirtualField::new(
    "Title",
    ["Name"],
    @pypoe_moonbit.VirtualMode::Alias,
  )
  let rows : Array[@pypoe_moonbit.Row] = []
  for i = 0; i < size; i = i + 1 {
    let text = "\"波\" \\ " + i.to_string() + "\nÅ"
    rows.push(@pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CText(text)]))
  }
  try
    @pypoe_moonbit.Table::new(
      "Rows" + size.to_string() + ".dat",
      [field],
      [title],
      rows,
      0,
    )
  catch {
    e => {
      println(e.message())
      panic()
    }
  } noraise {
    table => table
  }
}

///|
fn rich_table() -> @pypoe_moonbit.Table {
  let id = @pypoe_moonbit.Field::make(
    "Id",
    @pypoe_moonbit.FieldType::parse("int").unwrap(),
    key=Some("Items.dat"),
    key_id=Some("Name"),
    key_offset=2L,
    enum_name=Some("TestEnum"),
    unique=true,
    file_path=true,
    file_ext=Some(".dds"),
    display=Some("Id"),
    description=Some("row id"),
  )
  let byte = @pypoe_moonbit.Field::new(
    "Byte",
    @pypoe_moonbit.FieldType::parse("ubyte").unwrap(),
  )
  let weight = @pypoe_moonbit.Field::new(
    "Weight",
    @pypoe_moonbit.FieldType::parse("double").unwrap(),
  )
  let flag = @pypoe_moonbit.Field::new(
    "Flag",
    @pypoe_moonbit.FieldType::parse("bool").unwrap(),
  )
  let tags = @pypoe_moonbit.Field::new(
    "Tags",
    @pypoe_moonbit.FieldType::parse("ref|list|ref|string").unwrap(),
  )
  let big = @pypoe_moonbit.Field::new(
    "Big",
    @pypoe_moonbit.FieldType::parse("uint").unwrap(),
  )
  let virt = [
    @pypoe_moonbit.VirtualField::new(
      "Name",
      ["Tags"],
      @pypoe_moonbit.VirtualMode::Alias,
    ),
    @pypoe_moonbit.VirtualField::new(
      "Pair",
      ["Id", "Byte"],
      @pypoe_moonbit.VirtualMode::Zip,
    ),
    @pypoe_moonbit.VirtualField::new(
      "Group",
      ["Id", "Byte"],
      @pypoe_moonbit.VirtualMode::Group,
    ),
  ]
  let rows = [
    @pypoe_moonbit.Row::new([
      @pypoe_moonbit.Cell::CInt(7),
      @pypoe_moonbit.Cell::CUInt(255),
      @pypoe_moonbit.Cell::CFloat(1.25),
      @pypoe_moonbit.Cell::CBool(true),
      @pypoe_moonbit.Cell::CList([
        @pypoe_moonbit.Cell::CText("a"),
        @pypoe_moonbit.Cell::CText("波"),
      ]),
      @pypoe_moonbit.Cell::CUInt(4294967295),
    ]),
    @pypoe_moonbit.Row::new([
      @pypoe_moonbit.Cell::CNull,
      @pypoe_moonbit.Cell::CNull,
      @pypoe_moonbit.Cell::CFloat(-0.0),
      @pypoe_moonbit.Cell::CBool(false),
      @pypoe_moonbit.Cell::CList([]),
      @pypoe_moonbit.Cell::CNull,
    ]),
  ]
  try
    @pypoe_moonbit.Table::new(
      "Rich.dat",
      [id, byte, weight, flag, tags, big],
      virt,
      rows,
      12,
    )
  catch {
    e => {
      println(e.message())
      panic()
    }
  } noraise {
    table => table
  }
}

///|
fn spec_error(body : () -> Unit raise @pypoe_moonbit.SpecError) -> String {
  try {
    body()
    "no error"
  } catch {
    e => e.message()
  } noraise {
    _ => "no error"
  }
}

///|
fn write_error(body : () -> Unit raise @pypoe_moonbit.WriteError) -> String {
  try {
    body()
    "no error"
  } catch {
    e => e.message()
  } noraise {
    _ => "no error"
  }
}

///|
/// One row, arrays, pretty, ASCII escaping, virtual header and record length.
test "one row pretty matches Python" {
  let options = @pypoe_moonbit.JsonOptions::new(
    ascii=true,
    virtual_fields=true,
    record_length=true,
  )
  let expected =
    #|[
    #|    {
    #|        "filename": "Rows1.dat",
    #|        "header": [
    #|            {
    #|                "name": "Name",
    #|                "rowid": 0,
    #|                "type": "ref|string",
    #|                "key": null,
    #|                "key_id": null,
    #|                "key_offset": 0,
    #|                "enum": null,
    #|                "unique": false,
    #|                "file_path": false,
    #|                "file_ext": null,
    #|                "display": null,
    #|                "display_type": "{0}",
    #|                "description": null
    #|            }
    #|        ],
    #|        "data": [
    #|            [
    #|                "\"\u6ce2\" \\ 0\n\u00c5"
    #|            ]
    #|        ],
    #|        "virtual_header": [
    #|            {
    #|                "name": "Title",
    #|                "rowid": 0,
    #|                "fields": [
    #|                    "Name"
    #|                ],
    #|                "zip": false,
    #|                "alias": true
    #|            }
    #|        ],
    #|        "record_length": 0
    #|    }
    #|]
  assert_eq(render([name_table(1)], options), expected)
}

///|
/// Object mode, compact layout, raw Unicode and virtual header.
test "objects compact keeps raw Unicode" {
  let options = @pypoe_moonbit.JsonOptions::new(
    compact=true,
    objects=true,
    virtual_fields=true,
    record_length=true,
  )
  let expected =
    #|[{"filename":"Rows1.dat","header":{"Name":{"name":"Name","rowid":0,"type":"ref|string","key":null,"key_id":null,"key_offset":0,"enum":null,"unique":false,"file_path":false,"file_ext":null,"display":null,"display_type":"{0}","description":null}},"data":[{"Name":"\"波\" \\ 0\nÅ"}],"virtual_header":{"Title":{"name":"Title","rowid":0,"fields":["Name"],"zip":false,"alias":true}},"record_length":0}]
  assert_eq(render([name_table(1)], options), expected)
}

///|
/// All cell kinds, field metadata, virtual modes and nulls in one table.
test "rich compact matches Python" {
  let options = @pypoe_moonbit.JsonOptions::new(
    compact=true,
    objects=true,
    virtual_fields=true,
    record_length=true,
  )
  let expected =
    #|[{"filename":"Rich.dat","header":{"Id":{"name":"Id","rowid":0,"type":"int","key":"Items.dat","key_id":"Name","key_offset":2,"enum":"TestEnum","unique":true,"file_path":true,"file_ext":".dds","display":"Id","display_type":"{0}","description":"row id"},"Byte":{"name":"Byte","rowid":1,"type":"ubyte","key":null,"key_id":null,"key_offset":0,"enum":null,"unique":false,"file_path":false,"file_ext":null,"display":null,"display_type":"{0}","description":null},"Weight":{"name":"Weight","rowid":2,"type":"double","key":null,"key_id":null,"key_offset":0,"enum":null,"unique":false,"file_path":false,"file_ext":null,"display":null,"display_type":"{0}","description":null},"Flag":{"name":"Flag","rowid":3,"type":"bool","key":null,"key_id":null,"key_offset":0,"enum":null,"unique":false,"file_path":false,"file_ext":null,"display":null,"display_type":"{0}","description":null},"Tags":{"name":"Tags","rowid":4,"type":"ref|list|ref|string","key":null,"key_id":null,"key_offset":0,"enum":null,"unique":false,"file_path":false,"file_ext":null,"display":null,"display_type":"{0}","description":null},"Big":{"name":"Big","rowid":5,"type":"uint","key":null,"key_id":null,"key_offset":0,"enum":null,"unique":false,"file_path":false,"file_ext":null,"display":null,"display_type":"{0}","description":null}},"data":[{"Id":7,"Byte":255,"Weight":1.25,"Flag":true,"Tags":["a","波"],"Big":4294967295},{"Id":null,"Byte":null,"Weight":-0.0,"Flag":false,"Tags":[],"Big":null}],"virtual_header":{"Name":{"name":"Name","rowid":0,"fields":["Tags"],"zip":false,"alias":true},"Pair":{"name":"Pair","rowid":1,"fields":["Id","Byte"],"zip":true,"alias":false},"Group":{"name":"Group","rowid":2,"fields":["Id","Byte"],"zip":false,"alias":false}},"record_length":12}]
  assert_eq(render([rich_table()], options), expected)
}

///|
/// Empty rows, empty table list and multiple tables.
test "empty and multiple tables" {
  let compact = @pypoe_moonbit.JsonOptions::new(compact=true)
  assert_eq(render([], compact), "[]")
  let empty_a = @pypoe_moonbit.Table::new("A.dat", [], [], [], 0)
  let empty_b = @pypoe_moonbit.Table::new("B.dat", [], [], [], 0)
  assert_eq(
    render([empty_a, empty_b], compact),
    "[{\"filename\":\"A.dat\",\"header\":[],\"data\":[]},{\"filename\":\"B.dat\",\"header\":[],\"data\":[]}]",
  )
  let pretty = @pypoe_moonbit.JsonOptions::new()
  let expected =
    #|[
    #|    {
    #|        "filename": "A.dat",
    #|        "header": [],
    #|        "data": []
    #|    },
    #|    {
    #|        "filename": "B.dat",
    #|        "header": [],
    #|        "data": []
    #|    }
    #|]
  assert_eq(render([empty_a, empty_b], pretty), expected)
}

///|
/// Batching at 512 rows leaves one array with exact separators.
test "batch boundary compact" {
  let field = @pypoe_moonbit.Field::new(
    "Id",
    @pypoe_moonbit.FieldType::parse("int").unwrap(),
  )
  let rows : Array[@pypoe_moonbit.Row] = []
  for i = 0; i < 513; i = i + 1 {
    rows.push(
      @pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CInt(i.to_int64())]),
    )
  }
  let table = @pypoe_moonbit.Table::new("Rows513.dat", [field], [], rows, 0)
  let expected_buf = StringBuilder()
  expected_buf.write_string(
    "[{\"filename\":\"Rows513.dat\",\"header\":{\"Id\":{\"name\":\"Id\",\"rowid\":0,\"type\":\"int\",\"key\":null,\"key_id\":null,\"key_offset\":0,\"enum\":null,\"unique\":false,\"file_path\":false,\"file_ext\":null,\"display\":null,\"display_type\":\"{0}\",\"description\":null}},\"data\":[",
  )
  for i = 0; i < 513; i = i + 1 {
    if i > 0 {
      expected_buf.write_string(",")
    }
    expected_buf.write_string("{\"Id\":")
    expected_buf.write_string(i.to_string())
    expected_buf.write_string("}")
  }
  expected_buf.write_string("]}]")
  assert_eq(
    render([table], @pypoe_moonbit.JsonOptions::new(compact=true, objects=true)),
    expected_buf.to_string(),
  )
}

///|
/// Pretty batching keeps indentation across the 512-row seam.
test "batch boundary pretty seam" {
  let field = @pypoe_moonbit.Field::new(
    "Id",
    @pypoe_moonbit.FieldType::parse("int").unwrap(),
  )
  let rows : Array[@pypoe_moonbit.Row] = []
  for i = 0; i < 513; i = i + 1 {
    rows.push(
      @pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CInt(i.to_int64())]),
    )
  }
  let table = @pypoe_moonbit.Table::new("Rows513.dat", [field], [], rows, 0)
  let out = render([table], @pypoe_moonbit.JsonOptions::new(objects=true))
  assert_true(
    out.contains(
      "\"Id\": 511\n            },\n            {\n                \"Id\": 512",
    ),
  )
  assert_true(out.has_suffix("\n]"))
}

///|
/// Non-finite floats fail with the Python message and row/column.
test "non-finite numbers" {
  let field = @pypoe_moonbit.Field::new(
    "Weight",
    @pypoe_moonbit.FieldType::parse("float").unwrap(),
  )
  let rows = [
    @pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CFloat(1.0)]),
    @pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CFloat(0.0 / 0.0)]),
  ]
  let table = @pypoe_moonbit.Table::new("Float.dat", [field], [], rows, 0)
  let out = StringBuilder()
  let message = write_error(() => {
    ignore(
      @pypoe_moonbit.write_tables(
        s => out.write_string(s),
        [table],
        @pypoe_moonbit.JsonOptions::new(compact=true),
      ),
    )
  })
  assert_eq(
    message, "Float.dat: row 1, column Weight contains a non-finite number. JSON cannot represent NaN or infinity. Use --format parquet -o DIR to preserve these values.",
  )
  // The header and data prefix are written; the failed batch body is not.
  assert_true(out.to_string().has_suffix("\"data\":["))

  let list_field = @pypoe_moonbit.Field::new(
    "Values",
    @pypoe_moonbit.FieldType::parse("ref|list|float").unwrap(),
  )
  let bad_rows : Array[@pypoe_moonbit.Row] = []
  for i = 0; i < 514; i = i + 1 {
    let value = if i == 513 { 1.0 / 0.0 } else { i.to_double() }
    bad_rows.push(
      @pypoe_moonbit.Row::new([
        @pypoe_moonbit.Cell::CList([@pypoe_moonbit.Cell::CFloat(value)]),
      ]),
    )
  }
  let list_table = @pypoe_moonbit.Table::new(
    "List.dat",
    [list_field],
    [],
    bad_rows,
    0,
  )
  let list_out = StringBuilder()
  let list_message = write_error(() => {
    ignore(
      @pypoe_moonbit.write_tables(
        s => list_out.write_string(s),
        [list_table],
        @pypoe_moonbit.JsonOptions::new(compact=true),
      ),
    )
  })
  assert_eq(
    list_message, "List.dat: row 513, column Values contains a non-finite number. JSON cannot represent NaN or infinity. Use --format parquet -o DIR to preserve these values.",
  )
  // Python writes the batch comma before encoding fails, so the partial
  // output from a second-batch failure ends with the comma.
  assert_true(list_out.to_string().has_suffix("[[511.0]],"))

  // A failure in a later table keeps the earlier table and the next header.
  let first_table = @pypoe_moonbit.Table::new(
    "One.dat",
    [field],
    [],
    [@pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CFloat(1.0)])],
    0,
  )
  let second_table = @pypoe_moonbit.Table::new(
    "Two.dat",
    [field],
    [],
    [@pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CFloat(0.0 / 0.0)])],
    0,
  )
  let multi_out = StringBuilder()
  let multi_message = write_error(() => {
    ignore(
      @pypoe_moonbit.write_tables(
        s => multi_out.write_string(s),
        [first_table, second_table],
        @pypoe_moonbit.JsonOptions::new(compact=true),
      ),
    )
  })
  assert_eq(
    multi_message, "Two.dat: row 0, column Weight contains a non-finite number. JSON cannot represent NaN or infinity. Use --format parquet -o DIR to preserve these values.",
  )
  assert_true(multi_out.to_string().has_suffix("\"data\":["))
}

///|
/// Specification checks reject duplicate names, bad references and bad rows.
test "spec validation" {
  let int_type = @pypoe_moonbit.FieldType::parse("int").unwrap()
  let byte_type = @pypoe_moonbit.FieldType::parse("ubyte").unwrap()
  let field = @pypoe_moonbit.Field::new("Id", int_type)
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Dup.dat",
          [field, @pypoe_moonbit.Field::new("Id", int_type)],
          [],
          [],
          0,
        ),
      )
    }),
    "Duplicate field \"Id\"",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Name.dat",
          [@pypoe_moonbit.Field::new("", int_type)],
          [],
          [],
          0,
        ),
      )
    }),
    "Every field in a table definition must have a name.",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Name.dat",
          [field],
          [
            @pypoe_moonbit.VirtualField::new(
              "",
              ["Id"],
              @pypoe_moonbit.VirtualMode::Alias,
            ),
          ],
          [],
          0,
        ),
      )
    }),
    "Every field in a table definition must have a name.",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Clash.dat",
          [field],
          [
            @pypoe_moonbit.VirtualField::new(
              "Id",
              ["Id"],
              @pypoe_moonbit.VirtualMode::Alias,
            ),
          ],
          [],
          0,
        ),
      )
    }),
    "Clash.dat->virtual_fields->Id duplicates a physical field",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Cycle.dat",
          [field],
          [
            @pypoe_moonbit.VirtualField::new(
              "Self",
              ["Self"],
              @pypoe_moonbit.VirtualMode::Alias,
            ),
          ],
          [],
          0,
        ),
      )
    }),
    "Cycle.dat: virtual field cycle Self -> Self",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Cycle.dat",
          [field],
          [
            @pypoe_moonbit.VirtualField::new(
              "A",
              ["B"],
              @pypoe_moonbit.VirtualMode::Alias,
            ),
            @pypoe_moonbit.VirtualField::new(
              "B",
              ["A"],
              @pypoe_moonbit.VirtualMode::Alias,
            ),
          ],
          [],
          0,
        ),
      )
    }),
    "Cycle.dat: virtual field cycle A -> B -> A",
  )
  let empty_virt = @pypoe_moonbit.VirtualField::new(
    "Bad",
    [],
    @pypoe_moonbit.VirtualMode::Group,
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new("Virt.dat", [field], [empty_virt], [], 0),
      )
    }),
    "Virtual field \"Bad\" has no inputs",
  )
  let bad_ref = @pypoe_moonbit.VirtualField::new(
    "Bad",
    ["Missing"],
    @pypoe_moonbit.VirtualMode::Group,
  )
  assert_eq(
    spec_error(() => {
      ignore(@pypoe_moonbit.Table::new("Virt.dat", [field], [bad_ref], [], 0))
    }),
    "Virtual field \"Bad\" references unknown field \"Missing\"",
  )
  let dup_virt_a = @pypoe_moonbit.VirtualField::new(
    "Same",
    ["Id"],
    @pypoe_moonbit.VirtualMode::Group,
  )
  let dup_virt_b = @pypoe_moonbit.VirtualField::new(
    "Same",
    ["Id"],
    @pypoe_moonbit.VirtualMode::Zip,
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Virt.dat",
          [field],
          [dup_virt_a, dup_virt_b],
          [],
          0,
        ),
      )
    }),
    "Duplicate virtual field \"Same\"",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Width.dat",
          [field],
          [],
          [
            @pypoe_moonbit.Row::new([
              @pypoe_moonbit.Cell::CInt(1),
              @pypoe_moonbit.Cell::CInt(2),
            ]),
          ],
          0,
        ),
      )
    }),
    "Width.dat: row 0 has width 2, expected 1",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Kind.dat",
          [field],
          [],
          [@pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CText("x")])],
          0,
        ),
      )
    }),
    "Kind.dat: row 0, column Id has an invalid cell",
  )
  assert_eq(
    spec_error(() => {
      ignore(
        @pypoe_moonbit.Table::new(
          "Range.dat",
          [@pypoe_moonbit.Field::new("Byte", byte_type)],
          [],
          [@pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CUInt(256)])],
          0,
        ),
      )
    }),
    "Range.dat: row 0, column Byte has an invalid cell",
  )
  // Virtual references are declaration-order independent; only cycles fail.
  let valid = @pypoe_moonbit.Table::new(
    "Valid.dat",
    [field],
    [
      @pypoe_moonbit.VirtualField::new(
        "Alias",
        ["Id"],
        @pypoe_moonbit.VirtualMode::Alias,
      ),
      @pypoe_moonbit.VirtualField::new(
        "Group",
        ["Alias", "Id"],
        @pypoe_moonbit.VirtualMode::Group,
      ),
      @pypoe_moonbit.VirtualField::new(
        "First",
        ["Second"],
        @pypoe_moonbit.VirtualMode::Alias,
      ),
      @pypoe_moonbit.VirtualField::new(
        "Second",
        ["Id"],
        @pypoe_moonbit.VirtualMode::Alias,
      ),
    ],
    [],
    0,
  )
  assert_eq(valid.name, "Valid.dat")
}

///|
/// Table construction copies caller-owned rows and nested list cells.
test "table copies mutable inputs" {
  let field = @pypoe_moonbit.Field::new(
    "Values",
    @pypoe_moonbit.FieldType::parse("ref|list|ref|string").unwrap(),
  )
  let list = [@pypoe_moonbit.Cell::CText("before")]
  let row = @pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CList(list)])
  let rows = [row]
  let table = @pypoe_moonbit.Table::new("Copy.dat", [field], [], rows, 0)
  list[0] = @pypoe_moonbit.Cell::CText("after")
  rows[0] = @pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CNull])
  let out = render(
    [table],
    @pypoe_moonbit.JsonOptions::new(compact=true, objects=true),
  )
  assert_true(out.contains("\"Values\":[\"before\"]"))
}

///|
/// Field type parsing and the dense streaming predicate.
test "field types and can_stream_directly" {
  assert_true(@pypoe_moonbit.FieldType::parse("ref|nope") is None)
  assert_true(@pypoe_moonbit.FieldType::parse("ref|list|") is None)
  assert_eq(
    @pypoe_moonbit.FieldType::parse("ref|list|ref|out")
    .unwrap()
    .to_type_string(),
    "ref|list|ref|out",
  )
  let dense = @pypoe_moonbit.Table::new(
    "Dense.dat",
    [
      @pypoe_moonbit.Field::new(
        "Id",
        @pypoe_moonbit.FieldType::parse("int").unwrap(),
      ),
      @pypoe_moonbit.Field::new(
        "Flag",
        @pypoe_moonbit.FieldType::parse("bool").unwrap(),
      ),
    ],
    [],
    [],
    0,
  )
  assert_true(@pypoe_moonbit.can_stream_directly(dense))
  let floating = @pypoe_moonbit.Table::new(
    "Float.dat",
    [
      @pypoe_moonbit.Field::new(
        "Weight",
        @pypoe_moonbit.FieldType::parse("double").unwrap(),
      ),
    ],
    [],
    [],
    0,
  )
  assert_false(@pypoe_moonbit.can_stream_directly(floating))
  let referenced = @pypoe_moonbit.Table::new(
    "Ref.dat",
    [
      @pypoe_moonbit.Field::new(
        "Name",
        @pypoe_moonbit.FieldType::parse("ref|string").unwrap(),
      ),
    ],
    [],
    [],
    0,
  )
  assert_false(@pypoe_moonbit.can_stream_directly(referenced))
}
