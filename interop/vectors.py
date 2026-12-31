"""Writes balaur/vectors_tests.blood: messages encoded by another OPC UA stack, asyncua.

They check the generated structures and the framing against an implementation that shares no code with balaur.
Run from the repository's root with asyncua 3.0.1 installed: python3 interop/vectors.py
"""

import dataclasses
import datetime
import enum
import random
import re
import types
import typing
import uuid

from asyncua import ua
from asyncua.common.connection import SecureConnection, TransportLimits
from asyncua.crypto.security_policies import SecurityPolicyNone
from asyncua.ua import ua_binary

# A fixed seed: the same vectors on every run.
rng = random.Random(1)


def text():
    return "".join(rng.choice("aZ09 é水") for _ in range(rng.randint(1, 6)))


def node():
    return rng.choice(
        [
            ua.NodeId(rng.randint(1, 255), 0),
            ua.NodeId(rng.randint(256, 65535), rng.randint(1, 255)),
            ua.NodeId(rng.randint(65536, 2**32 - 1), rng.randint(256, 65535)),
            ua.NodeId(text(), rng.randint(1, 65535)),
            ua.NodeId(uuid.UUID(int=rng.getrandbits(128)), 2),
            ua.NodeId(rng.randbytes(5), 3),
        ]
    )


def variant():
    return rng.choice(
        [
            ua.Variant(rng.randint(-1000, 1000), ua.VariantType.Int32),
            ua.Variant(rng.random(), ua.VariantType.Double),
            ua.Variant(text(), ua.VariantType.String),
            ua.Variant([True, False], ua.VariantType.Boolean),
            ua.Variant([[1, 2, 3], [4, 5, 6]], ua.VariantType.UInt16),
        ]
    )


def moment():
    return datetime.datetime(2024, 2, 29, tzinfo=datetime.timezone.utc) + datetime.timedelta(
        microseconds=rng.randrange(10**15)
    )


def value(name, hint):
    """A random value for a field of type `hint`."""
    origin = typing.get_origin(hint)
    args = typing.get_args(hint)
    if origin in (typing.Union, types.UnionType):
        return value(name, next(a for a in args if a is not type(None)))
    if origin in (list, typing.List):
        return [value(name, args[0]) for _ in range(2)]
    if name in ("NotificationData",):
        return ua.StatusChangeNotification(Status=ua.StatusCode(0x80020000))
    if hint in (ua.ExtensionObject, typing.Any) or "ExtensionObject" in str(hint) or name in ("UserIdentityToken", "Filter", "FilterResult", "AdditionalHeader"):
        return ua.DataChangeFilter(DeadbandType=rng.randint(0, 9), DeadbandValue=rng.random())
    if hint is ua.Variant:
        return variant()
    if hint is ua.DataValue:
        # No picoseconds: asyncua writes both after the timestamps, but Part 6, Table 27 puts each
        # after its own.
        return ua.DataValue(variant(), ua.StatusCode(0x40000000), moment(), moment())
    if hint is ua.DiagnosticInfo:
        return ua.DiagnosticInfo(SymbolicId=1, NamespaceURI=2, Locale=3, LocalizedText=4, AdditionalInfo=text())
    if hint is ua.StatusCode:
        return ua.StatusCode(rng.choice([0, 0x80010000, 0x40000000]))
    if hint is ua.NodeId:
        return node()
    if hint is ua.ExpandedNodeId or "ExpandedNodeId" in str(hint):
        plain = node()
        return ua.ExpandedNodeId(plain.Identifier, 0, NamespaceUri=text(), ServerIndex=rng.randint(1, 9))
    if hint is ua.QualifiedName:
        # asyncua writes this index as a signed number, so stay below 32768.
        return ua.QualifiedName(text(), rng.randint(0, 32767))
    if hint is ua.LocalizedText:
        return ua.LocalizedText(text(), "en")
    if isinstance(hint, type) and issubclass(hint, enum.Enum):
        return rng.choice(list(hint))
    if isinstance(hint, type) and issubclass(hint, datetime.datetime):
        return moment()
    if isinstance(hint, type) and issubclass(hint, bool) or hint in (ua.Boolean,):
        return bool(rng.getrandbits(1))
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        return fill(hint)
    if isinstance(hint, type) and issubclass(hint, bytes):
        return rng.randbytes(rng.randint(1, 8))
    if isinstance(hint, type) and issubclass(hint, str):
        return text()
    if isinstance(hint, type) and issubclass(hint, float):
        return rng.choice([0.5, -6.5, 1000.0])
    if isinstance(hint, type) and issubclass(hint, int):
        return rng.randint(0, 100)
    raise TypeError(f"no value for {name}: {hint!r}")


def fill(cls):
    hints = typing.get_type_hints(cls, {**vars(ua), "ua": ua})
    out = cls()
    for f in dataclasses.fields(cls):
        if f.name == "TypeId" or not f.init and f.name == "TypeId":
            continue
        setattr(out, f.name, value(f.name, hints[f.name]))
    return out


def frames():
    """Connection messages and chunks, as the client side of asyncua sends them."""
    url = "opc.tcp://localhost:4840"
    hello = ua.Hello(1, 65536, 8192, 1000, 5, url)
    ack = ua.Acknowledge(0, 8192, 65536, 0, 9)
    error = ua.ErrorMessage(ua.StatusCode(0x80800000), "too large")
    connection = SecureConnection(SecurityPolicyNone(), TransportLimits(max_send_buffer=8192))
    opening = connection.message_to_binary(b"body", ua.MessageType.SecureOpen, 3)
    connection.security_token.ChannelId = 7
    connection.security_token.TokenId = 100
    chunks = connection.message_to_binary(bytes(9000), ua.MessageType.SecureMessage, 4)
    # A MSG header is 24 bytes; the zeros of the body are left out below.
    size = int.from_bytes(chunks[4:8], "little")
    first, second = chunks[:24], chunks[size : size + 24]
    return [
        "",
        'test "frames match asyncua" {',
        f'    let hello = std.enc.hex_decode_vec("{ua_binary.uatcp_to_binary(ua.MessageType.Hello, hello).hex()}")?',
        f"    let sizes = {sizes(hello)}",
        f'    assert hello_frame(sizes, "{url}") == hello',
        f'    let raw = std.enc.hex_decode_vec("{ua_binary.uatcp_to_binary(ua.MessageType.Acknowledge, ack).hex()}")?',
        f"    assert read_acknowledge(raw[8..raw.len()])? == {sizes(ack)}",
        f'    let raw = std.enc.hex_decode_vec("{ua_binary.uatcp_to_binary(ua.MessageType.Error, error).hex()}")?',
        "    let status = balaur.status.BAD_TCP_MESSAGE_TOO_LARGE",
        '    assert read_peer_error(raw[8..raw.len()])? == PeerError { status, reason: .Some("too large") }',
        f'    let raw = std.enc.hex_decode_vec("{opening.hex()}")?',
        '    let sequence = Sequence { number: 1, request_id: 3 }',
        '    assert open_frame(0, SecurityPolicy.None.uri(), sequence, b"body") == raw',
        "    let chunk = read_open(raw[8..raw.len()])?",
        '    assert chunk.sequence == sequence && chunk.channel_id == 0 && chunk.body == b"body".to_vec()',
        "    let out = std.bytes.Bytes.new()",
        "    let head = SymmetricHeader { channel_id: 7, token_id: 100, sequence: Sequence { number: 2, request_id: 4 } }",
        f"    let body: Vec<u8> = Vec.filled({size - 24}, 0)",
        "    put_symmetric(mut out, .Message, INTERMEDIATE, head, body)",
        "    head.sequence.number = 3",
        f"    put_symmetric(mut out, .Message, FINAL, head, body[0..{9000 - size + 24}])",
        "    let raw = out.into_vec()",
        f'    assert raw[0..24] == std.enc.hex_decode_vec("{first.hex()}")?',
        f'    assert raw[{size}..{size + 24}] == std.enc.hex_decode_vec("{second.hex()}")?',
        "}",
    ]


def sizes(m):
    return (
        f"BufferSizes {{ protocol_version: {m.ProtocolVersion}, receive_buffer: {m.ReceiveBufferSize}, "
        f"send_buffer: {m.SendBufferSize}, max_message: {m.MaxMessageSize}, max_chunks: {m.MaxChunkCount} }}"
    )


def main():
    source = open("balaur/ua/types.blood", encoding="utf-8").read()
    names = re.findall(r"^pub struct (\w+)", source, re.M)
    out = [
        "/// GENERATED by interop/vectors.py with asyncua 3.0.1. Do not edit.",
        "namespace balaur",
        "",
        "priv fn same<T: Codec + Structure>(is_message: bool, hex: str) -> bool fails { DecodeError, EncodeError, std.Malformed } {",
        "    let raw = std.enc.hex_decode_vec(hex)?",
        "    if is_message { return encode_message(decode_message<T>(raw.clone(), Limits {})?, Limits {})? == raw }",
        "    let d = Decoder.new(raw.clone(), Limits {})?",
        "    let x: T = Codec.decode(mut d)?",
        "    d.finish()?",
        "    let e = Encoder.new(Limits {})",
        "    Codec.encode(x, mut e)?",
        "    e.finish()? == raw",
        "}",
        "",
        'test "structures match asyncua" {',
    ]
    for name in names:
        cls = getattr(ua, name)
        item = fill(cls)
        is_message = any(f.name == "TypeId" for f in dataclasses.fields(cls))
        raw = ua_binary.struct_to_binary(item)
        out.append(f'    assert same<balaur.ua.{name}>({str(is_message).lower()}, "{raw.hex()}")?')
    out.append("}")
    out += frames()
    with open("balaur/vectors_tests.blood", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f"wrote {len(names)} vectors")


main()
