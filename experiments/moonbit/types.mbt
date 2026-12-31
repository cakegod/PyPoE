// Domain model for the table JSON writer.
// It mirrors the parts of pypoe/game/schemas/fields.py and
// pypoe/game/formats/dat.py that the writer observes: field layouts, virt
// fields, rows and record widths.

///|
/// The scalar names used by the DAT specification.
pub(all) enum Scalar {
  SBool
  SByte
  SUByte
  SShort
  SUShort
  SInt
  SUInt
  SLong
  SULong
  SFloat
  SDouble
}

///|
/// A field layout from the specification, for example `ref|string`.
pub(all) enum FieldType {
  Scalar(Scalar)
  StringRef
  GenericRef
  SelfRef
  OutRef
  List(FieldType)
}

///|
/// Parse the specification spelling of a field type.
///
/// ```mbt check
/// test {
///   let ty = @pypoe_moonbit.FieldType::parse("ref|list|ref|string").unwrap()
///   assert_eq(ty.to_type_string(), "ref|list|ref|string")
///   assert_true(@pypoe_moonbit.FieldType::parse("ref|unknown") is None)
/// }
/// ```
pub fn FieldType::parse(text : String) -> FieldType? {
  match text {
    "bool" => Some(Scalar(SBool))
    "byte" => Some(Scalar(SByte))
    "ubyte" => Some(Scalar(SUByte))
    "short" => Some(Scalar(SShort))
    "ushort" => Some(Scalar(SUShort))
    "int" => Some(Scalar(SInt))
    "uint" => Some(Scalar(SUInt))
    "long" => Some(Scalar(SLong))
    "ulong" => Some(Scalar(SULong))
    "float" => Some(Scalar(SFloat))
    "double" => Some(Scalar(SDouble))
    "ref|string" => Some(StringRef)
    "ref|generic" => Some(GenericRef)
    "ref|self" => Some(SelfRef)
    "ref|out" => Some(OutRef)
    _ =>
      if text.has_prefix("ref|list|") {
        let inner = text[9:].to_owned()
        match FieldType::parse(inner) {
          Some(ty) => Some(List(ty))
          None => None
        }
      } else {
        None
      }
  }
}

///|
/// Render a field type in its specification spelling.
pub fn FieldType::to_type_string(self : FieldType) -> String {
  match self {
    Scalar(SBool) => "bool"
    Scalar(SByte) => "byte"
    Scalar(SUByte) => "ubyte"
    Scalar(SShort) => "short"
    Scalar(SUShort) => "ushort"
    Scalar(SInt) => "int"
    Scalar(SUInt) => "uint"
    Scalar(SLong) => "long"
    Scalar(SULong) => "ulong"
    Scalar(SFloat) => "float"
    Scalar(SDouble) => "double"
    StringRef => "ref|string"
    GenericRef => "ref|generic"
    SelfRef => "ref|self"
    OutRef => "ref|out"
    List(inner) => "ref|list|" + inner.to_type_string()
  }
}

///|
/// One stored column and its optional schema metadata.
pub struct Field {
  name : String
  field_type : FieldType
  key : String?
  key_id : String?
  key_offset : Int64
  enum_name : String?
  unique : Bool
  file_path : Bool
  file_ext : String?
  display : String?
  display_type : String?
  description : String?
}

///|
/// Build a field with optional specification metadata.
pub fn Field::make(
  name : String,
  field_type : FieldType,
  key~ : String? = None,
  key_id~ : String? = None,
  key_offset~ : Int64 = 0L,
  enum_name~ : String? = None,
  unique~ : Bool = false,
  file_path~ : Bool = false,
  file_ext~ : String? = None,
  display~ : String? = None,
  display_type~ : String? = None,
  description~ : String? = None,
) -> Field {
  {
    name,
    field_type,
    key,
    key_id,
    key_offset,
    enum_name,
    unique,
    file_path,
    file_ext,
    display,
    display_type,
    description,
  }
}

///|
/// Build a field with the same defaults as `Field.__post_init__`.
pub fn Field::new(name : String, field_type : FieldType) -> Field {
  Field::make(name, field_type)
}

///|
/// The Python `display_type` default depends on the field type spelling.
fn Field::effective_display_type(self : Field) -> String {
  match self.display_type {
    Some(value) => value
    None =>
      match self.field_type {
        Scalar(SFloat) => "{0:.6f}"
        _ => "{0}"
      }
  }
}

///|
/// How a virt field derives its value.
pub(all) enum VirtualMode {
  Group
  Zip
  Alias
}

///|
/// One derived field. It does not consume bytes in the DAT row.
pub struct VirtualField {
  name : String
  fields : Array[String]
  mode : VirtualMode
}

///|
/// Build a virt field.
pub fn VirtualField::new(
  name : String,
  fields : Array[String],
  mode : VirtualMode,
) -> VirtualField {
  { name, fields, mode, }
}

///|
/// One JSON-compatible cell value.
pub(all) enum Cell {
  CNull
  CBool(Bool)
  CInt(Int64)
  CUInt(UInt64)
  CFloat(Double)
  CText(String)
  CList(Array[Cell])
}

///|
/// One row. Its width must equal the number of physical fields.
pub struct Row {
  cells : Array[Cell]
}

///|
/// Build a row.
pub fn Row::new(cells : Array[Cell]) -> Row {
  { cells, }
}

///|
/// Boundary-check failures for the spec model.
pub(all) suberror SpecError {
  EmptyFieldName
  DuplicateField(String)
  DuplicateVirtualField(String)
  PhysicalVirtualClash(String, String)
  EmptyVirtualField(String)
  UnknownVirtualField(String, String)
  VirtualCycle(String, String)
  RowWidth(String, Int32, Int32, Int32)
  InvalidCell(String, Int32, String)
}

///|
/// Human-readable diagnostics for specification failures.
pub fn SpecError::message(self : SpecError) -> String {
  match self {
    EmptyFieldName => "Every field in a table definition must have a name."
    DuplicateField(name) => "Duplicate field \"" + name + "\""
    DuplicateVirtualField(name) => "Duplicate virtual field \"" + name + "\""
    PhysicalVirtualClash(table, name) =>
      table + "->virtual_fields->" + name + " duplicates a physical field"
    EmptyVirtualField(name) => "Virtual field \"" + name + "\" has no inputs"
    UnknownVirtualField(virt, key) =>
      "Virtual field \"" + virt + "\" references unknown field \"" + key + "\""
    VirtualCycle(table, path) => table + ": virtual field cycle " + path
    RowWidth(table, row, expected, got) =>
      table +
      ": row " +
      row.to_string() +
      " has width " +
      got.to_string() +
      ", expected " +
      expected.to_string()
    InvalidCell(table, row, field) =>
      table +
      ": row " +
      row.to_string() +
      ", column " +
      field +
      " has an invalid cell"
  }
}

///|
/// Check that a cell fits a field's kind and value range.
fn Cell::matches_type(self : Cell, field_type : FieldType) -> Bool {
  match self {
    CNull => true
    CBool(_) =>
      match field_type {
        Scalar(SBool) => true
        _ => false
      }
    CInt(value) =>
      match field_type {
        Scalar(SByte) => value >= -128L && value <= 127L
        Scalar(SShort) => value >= -32768L && value <= 32767L
        Scalar(SInt) => value >= -2147483648L && value <= 2147483647L
        Scalar(SLong) => true
        GenericRef | SelfRef | OutRef => value >= 0L
        _ => false
      }
    CUInt(value) =>
      match field_type {
        Scalar(SUByte) => value <= 255UL
        Scalar(SUShort) => value <= 65535UL
        Scalar(SUInt) => value <= 4294967295UL
        Scalar(SULong) => true
        GenericRef | SelfRef | OutRef => true
        _ => false
      }
    CFloat(_) =>
      match field_type {
        Scalar(SFloat) | Scalar(SDouble) => true
        _ => false
      }
    CText(_) =>
      match field_type {
        StringRef => true
        _ => false
      }
    CList(cells) =>
      match field_type {
        List(inner) => {
          for cell in cells {
            if !cell.matches_type(inner) {
              return false
            }
          }
          true
        }
        _ => false
      }
  }
}

///|
/// A table bound to its spec and rows.
///
/// The arrays are private and copied by `Table::new`, so the validated
/// invariants cannot drift after construction.
pub struct Table {
  name : String
  priv fields : Array[Field]
  priv virtual_fields : Array[VirtualField]
  priv rows : Array[Row]
  record_length : Int32
}

///|
fn clone_cell(cell : Cell) -> Cell {
  match cell {
    CList(values) => {
      let items : Array[Cell] = []
      for value in values {
        items.push(clone_cell(value))
      }
      CList(items)
    }
    _ => cell
  }
}

///|
fn clone_row(row : Row) -> Row {
  let cells : Array[Cell] = []
  for cell in row.cells {
    cells.push(clone_cell(cell))
  }
  Row::new(cells)
}

///|
fn clone_virtual(field : VirtualField) -> VirtualField {
  let names : Array[String] = []
  for name in field.fields {
    names.push(name)
  }
  VirtualField::new(field.name, names, field.mode)
}

///|
/// Reject virtual field cycles (including self references).
fn check_virtual_cycles(
  table_name : String,
  virtual_fields : Array[VirtualField],
) -> Unit raise SpecError {
  let count = virtual_fields.length()
  let deps : Array[Array[Int32]] = []
  for i = 0; i < count; i = i + 1 {
    let row : Array[Int32] = []
    for key in virtual_fields[i].fields {
      for j = 0; j < count; j = j + 1 {
        if virtual_fields[j].name == key {
          let mut seen = false
          for existing in row {
            if existing == j {
              seen = true
            }
          }
          if !seen {
            row.push(j)
          }
        }
      }
    }
    deps.push(row)
  }
  let indegree : Array[Int32] = []
  for row in deps {
    indegree.push(row.length())
  }
  let queue : Array[Int32] = []
  for i = 0; i < count; i = i + 1 {
    if indegree[i] == 0 {
      queue.push(i)
    }
  }
  let mut processed = 0
  let mut head = 0
  while head < queue.length() {
    let done = queue[head]
    head = head + 1
    processed = processed + 1
    for i = 0; i < count; i = i + 1 {
      for dep in deps[i] {
        if dep == done {
          indegree[i] = indegree[i] - 1
          if indegree[i] == 0 {
            queue.push(i)
          }
        }
      }
    }
  }
  if processed < count {
    let mut start = 0
    while start < count && indegree[start] == 0 {
      start = start + 1
    }
    let visited : Array[Int32] = []
    let mut current = start
    while true {
      let mut position = -1
      for index, node in visited {
        if node == current {
          position = index
        }
      }
      if position >= 0 {
        let path = StringBuilder()
        for index = position; index < visited.length(); index = index + 1 {
          if index > position {
            path.write_string(" -> ")
          }
          path.write_string(virtual_fields[visited[index]].name)
        }
        path.write_string(" -> ")
        path.write_string(virtual_fields[current].name)
        raise VirtualCycle(table_name, path.to_string())
      }
      visited.push(current)
      let mut next = current
      let mut found = false
      for dep in deps[current] {
        if !found && indegree[dep] > 0 {
          next = dep
          found = true
        }
      }
      current = next
    }
  }
}

///|
/// Build a table and check the cheap spec invariants: unique names, valid
/// virt references and acyclic virtual fields, row widths and cell ranges.
///
/// ```mbt check
/// test {
///   let table = @pypoe_moonbit.Table::new(
///     "Demo.dat",
///     [
///       @pypoe_moonbit.Field::new(
///         "Id",
///         @pypoe_moonbit.FieldType::parse("ubyte").unwrap(),
///       ),
///     ],
///     [],
///     [@pypoe_moonbit.Row::new([@pypoe_moonbit.Cell::CUInt(255)])],
///     0,
///   )
///   assert_eq(table.name, "Demo.dat")
/// }
/// ```
pub fn Table::new(
  name : String,
  fields : Array[Field],
  virtual_fields : Array[VirtualField],
  rows : Array[Row],
  record_length : Int32,
) -> Table raise SpecError {
  let owned_fields : Array[Field] = []
  for field in fields {
    if field.name.length() == 0 {
      raise EmptyFieldName
    }
    for other in owned_fields {
      if other.name == field.name {
        raise DuplicateField(field.name)
      }
    }
    owned_fields.push(field)
  }
  let owned_virtuals : Array[VirtualField] = []
  for virt in virtual_fields {
    if virt.name.length() == 0 {
      raise EmptyFieldName
    }
    for other in owned_virtuals {
      if other.name == virt.name {
        raise DuplicateVirtualField(virt.name)
      }
    }
    for field in owned_fields {
      if field.name == virt.name {
        raise PhysicalVirtualClash(name, virt.name)
      }
    }
    if virt.fields.length() == 0 {
      raise EmptyVirtualField(virt.name)
    }
    for key in virt.fields {
      let mut known = false
      for field in owned_fields {
        if field.name == key {
          known = true
        }
      }
      for candidate in virtual_fields {
        if candidate.name == key {
          known = true
        }
      }
      if !known {
        raise UnknownVirtualField(virt.name, key)
      }
    }
    owned_virtuals.push(clone_virtual(virt))
  }
  check_virtual_cycles(name, owned_virtuals)
  let owned_rows : Array[Row] = []
  for row_index, row in rows {
    if row.cells.length() != owned_fields.length() {
      raise RowWidth(name, row_index, owned_fields.length(), row.cells.length())
    }
    for column, cell in row.cells {
      let field = owned_fields[column]
      if !cell.matches_type(field.field_type) {
        raise InvalidCell(name, row_index, field.name)
      }
    }
    owned_rows.push(clone_row(row))
  }
  {
    name,
    fields: owned_fields,
    virtual_fields: owned_virtuals,
    rows: owned_rows,
    record_length,
  }
}
