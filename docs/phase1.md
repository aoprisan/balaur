# Phase 1: binary codec

Blood 0.0.28, Part 6 v1.05, schemas from UA-Nodeset `UA-1.05.07-2026-07-30`.

## How it's laid out

| Path | What |
|---|---|
| `balaur/codec.blood` | limits, errors, encoder, decoder, numbers, String, ByteString |
| `balaur/builtin.blood` | the other built-in types |
| `balaur/variant.blood` | Variant and DataValue |
| `balaur/ua/` | generated: 76 structures, 9 enumerations, ids, status codes |
| `codegen/` | the generator; `just gen` writes, `just gen-check` compares |

`encode_message` and `decode_message` handle a whole message body, with its encoding id.
`ExtensionObject.from` and `.decode_as` do the same for a typed ExtensionObject.

## Where the sources disagree

- **ExtensionObject in the binary schema.** The `.bsd` gives it bit flags and an ExpandedNodeId.
  Part 6, Table 25 gives it a NodeId and an encoding byte. The spec wins, so all built-in types are
  written by hand and only service structures are generated.
- **Three figures in Part 6 have misprinted bytes.** Figure 7 shows `H` as `72` (it is `48`), figure
  8 shows id 72 as `72` (decimal; it is `48`), and figure 9 shows id 1025 as `01 40` (it is `01 04`).
  The tests follow the text and tables.
- **asyncua 3.0.1** writes both picosecond fields of a DataValue after the timestamps. Table 27 puts
  each right after its own timestamp. balaur follows the table, so a value with picoseconds that
  comes from an asyncua server will be misread. It also writes QualifiedName's namespace index as a
  signed number. Keep both in mind if an asyncua server is used for interop.

## Decisions

- Null and empty stay distinct everywhere, although the spec treats them as equal: `Option<str>`,
  `Option<Vec<u8>>`, and `Option<Vec<T>>` for arrays.
- An unknown enumeration value becomes `.Other(n)` instead of failing the message.
- A nested ExtensionObject stays raw bytes until asked for, so it takes no stack.
- `Limits.max_elements` caps the array elements of a whole message. A one-byte element can take up to
  128 bytes once decoded, so the message size alone doesn't bound memory.
- `DEPTH_CAP` (200) overrides a larger `max_depth`: running out of stack can't be caught in Blood.
- A DataValue inside a DataValue, a Variant straight inside a Variant, a DiagnosticInfo in a Variant,
  and reserved mask bits are refused. Variant type ids 26 to 31 read as ByteString, as the spec asks.
- `Show` hides passwords, authentication tokens and nonces, and prints an ExtensionObject's length
  but not its body.
- EventNotificationList isn't generated, since events are out of scope. It arrives as an undecoded
  ExtensionObject.

## What was checked

- Byte vectors from Part 6's figures. The spec has none for Variant, DataValue, DiagnosticInfo and
  ExtensionObject; those vectors were worked out by hand from the tables.
- One message or structure of each of the 76 types, encoded by asyncua (`just vectors`), decodes and
  encodes to the same bytes.
- Field order of all 76 against the parameter tables of Part 4, and of Part 6 for OpenSecureChannel.
  This was a one-off comparison, not a test.
- Round trips of drawn values, random bytes, changed bytes, and truncation at every offset.

Not checked: a real server (phase 2), and speed.
