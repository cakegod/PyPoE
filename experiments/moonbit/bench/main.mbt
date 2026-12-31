// Benchmark and parity driver for the MoonBit JSON writer.
// Usage:
//   bench count <rows>
//   bench hash <rows>
//   bench print <rows> <variant 0..7>

///|
fn parse_int(text : String) -> Int32 {
  let mut value = 0
  for c in text {
    value = value * 10 + (c.to_int() - '0'.to_int())
  }
  value
}

///|
fn make_table(rows_count : Int32) -> @pypoe_moonbit.Table {
  let fields = [
    @pypoe_moonbit.Field::new(
      "Id",
      @pypoe_moonbit.FieldType::parse("int").unwrap(),
    ),
    @pypoe_moonbit.Field::new(
      "Name",
      @pypoe_moonbit.FieldType::parse("ref|string").unwrap(),
    ),
    @pypoe_moonbit.Field::new(
      "Weight",
      @pypoe_moonbit.FieldType::parse("double").unwrap(),
    ),
    @pypoe_moonbit.Field::new(
      "Flag",
      @pypoe_moonbit.FieldType::parse("bool").unwrap(),
    ),
    @pypoe_moonbit.Field::new(
      "Tags",
      @pypoe_moonbit.FieldType::parse("ref|list|ref|string").unwrap(),
    ),
    @pypoe_moonbit.Field::new(
      "Big",
      @pypoe_moonbit.FieldType::parse("uint").unwrap(),
    ),
  ]
  let virtual_fields = [
    @pypoe_moonbit.VirtualField::new(
      "Label",
      ["Name"],
      @pypoe_moonbit.VirtualMode::Alias,
    ),
    @pypoe_moonbit.VirtualField::new(
      "Pair",
      ["Id", "Weight"],
      @pypoe_moonbit.VirtualMode::Zip,
    ),
  ]
  let rows : Array[@pypoe_moonbit.Row] = []
  for i = 0; i < rows_count; i = i + 1 {
    rows.push(
      @pypoe_moonbit.Row::new([
        @pypoe_moonbit.Cell::CInt(i.to_int64()),
        @pypoe_moonbit.Cell::CText("row-" + i.to_string() + "-波🌊"),
        @pypoe_moonbit.Cell::CFloat(i.to_double() * 0.25),
        @pypoe_moonbit.Cell::CBool(i % 2 == 0),
        @pypoe_moonbit.Cell::CList([
          @pypoe_moonbit.Cell::CText("tagA"),
          @pypoe_moonbit.Cell::CText("tag-" + (i % 7).to_string()),
          @pypoe_moonbit.Cell::CText("波"),
        ]),
        @pypoe_moonbit.Cell::CUInt(4294967290UL + (i % 5).to_uint64()),
      ]),
    )
  }
  try
    @pypoe_moonbit.Table::new(
      "Rows" + rows_count.to_string() + ".dat",
      fields,
      virtual_fields,
      rows,
      42,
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
fn fnv1a_update(hash : UInt64, text : String) -> UInt64 {
  let mut value = hash
  for byte in @utf8.encode(text) {
    value = (value ^ byte.to_uint64()) * 1099511628211UL
  }
  value
}

///|
fn hex64(value : UInt64) -> String {
  let hex : Array[Char] = [
    '0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'a', 'b', 'c', 'd', 'e', 'f',
  ]
  let buf = StringBuilder()
  for shift = 0; shift < 16; shift = shift + 1 {
    let nibble = ((value >> (60 - 4 * shift)) & 15UL).to_int()
    buf.write_char(hex[nibble])
  }
  buf.to_string()
}

///|
fn variant_options(variant : Int32) -> @pypoe_moonbit.JsonOptions {
  @pypoe_moonbit.JsonOptions::new(
    compact=variant < 4,
    objects=variant % 4 >= 2,
    ascii=variant % 2 == 1,
    virtual_fields=true,
    record_length=true,
  )
}

///|
fn main {
  let args = @env.args()
  if args.length() < 3 {
    println(
      "usage: bench count <rows> | bench hash <rows> | bench print <rows> <variant>",
    )
    return
  }
  let mode = args[1]
  let rows_count = parse_int(args[2])
  let table = make_table(rows_count)
  if mode == "print" {
    if args.length() < 4 {
      println("usage: bench print <rows> <variant>")
      return
    }
    let options = variant_options(parse_int(args[3]))
    let out = StringBuilder()
    try
      ignore(
        @pypoe_moonbit.write_tables(s => out.write_string(s), [table], options),
      )
    catch {
      e => {
        eprintln(e.message())
        @env.exit(1)
      }
    } noraise {
      _ => ()
    }
    println(out.to_string())
    return
  }
  let options = @pypoe_moonbit.JsonOptions::new(
    objects=true,
    virtual_fields=true,
    record_length=true,
  )
  let bytes = [0]
  let hash = [14695981039346656037UL]
  let use_hash = mode == "hash"
  let start = @env.now()
  try
    ignore(
      @pypoe_moonbit.write_tables(
        s => {
          bytes[0] = bytes[0] + @utf8.encode(s).length()
          if use_hash {
            hash[0] = fnv1a_update(hash[0], s)
          }
        },
        [table],
        options,
      ),
    )
  catch {
    e => {
      eprintln(e.message())
      @env.exit(1)
    }
  } noraise {
    _ => ()
  }
  let elapsed = @env.now() - start
  let line = "rows=" +
    rows_count.to_string() +
    " bytes=" +
    bytes[0].to_string() +
    " writer_ms=" +
    elapsed.to_string()
  if use_hash {
    println(line + " fnv1a64=" + hex64(hash[0]))
  } else {
    println(line)
  }
}
