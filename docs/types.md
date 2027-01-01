# Structures that the server defines

A server can have structures, unions, enumerations and option sets of its own. A client can't know them when it's
compiled, but the server describes them in the DataTypeDefinition attribute (Part 3, 5.8.3). `balaur/records.blood`
reads that:

```blood
let book = balaur.TypeBook.new()
let read = session.read_value(node)?
session.learn_values(mut book, [read.value])?
if read.value is .ExtensionObject(x) {
    let pump = book.decode(x, balaur.Limits {})?
    pump.set("Speed", .Plain(.Double(2.5)))
    let _ = session.write_value(node, .ExtensionObject(book.encode(pump, balaur.Limits {})?))?
}
```

- `learn_values` starts at values, `learn_variables` at variables and the type they name, `learn_types` at data types.
  All three also learn the types of the fields. Keep the book: what it knows isn't asked for again.
- A `Record` has the fields by name. A field is a built-in value or array, another `Record`, or an array of them.
  Optional fields that aren't there are left out, and a union has one field or none.
- Enumerations arrive as `.Int32`. `book.field_type(record.data_type, "Mode")` and `book.name_of(type, 1)` find the name.
- What the server doesn't describe is `RecordError.UnknownType` with its id, never a guess. The value is still there as
  the raw `ExtensionObject`.
- Writing is strict: each field has to be there, once, with exactly the type of the definition.

`book.parse(type, text)` turns text into a value of a type, with the names of enumerations, also for variables that
aren't structures. `examples/write.blood` uses it.

## Checked

Against asyncua 3.0.1, open62541 1.5.11 and Milo 1.1.8 (`interop/client/types.blood`): every structure that they show
below Objects gives the same bytes again when it's written from its fields. Between them that covers nested
structures, arrays, optional fields, unions and enumerations. Then one field was changed on the server.

Only with balaur's own test server, and bytes worked out by hand from Part 6: option sets, matrices, fields that allow
subtypes, and fields that are arrays of structures. The order of a matrix, dimensions first and then the values without another
length, is Part 6, 5.2.5.

## Limits

A definition is as hostile as any other input. A structure without fields takes no bytes, and one that holds itself
never ends, so a few bytes could otherwise fill the memory:

- Every structure and every field counts as an element of `Limits.max_elements`, long names more than once, and nesting
  counts against `max_depth`.
- One book learns at most 2000 types, with 16 MiB of definitions together. The rest stays unknown.
- A structure has at most 4096 fields, and two with the same name make the definition unusable.
- More than 32 optional fields, more than 32 dimensions, or a value rank that leaves the shape open make the
  definition unusable.

## Not there

- The type dictionaries of OPC UA 1.03 and before (`.bsd` in a variable). Structures that are only described there
  stay unknown. Names of enumerations and option sets are also read from the older properties EnumStrings,
  EnumValues and OptionSetValues.
- Fields with DiagnosticInfo, which no Variant can hold.
- A book doesn't notice when the server changes its types, such as after an update. Make a new one after a restart.
