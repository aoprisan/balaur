"""Writes the test data of balaur_awslc, balaur_experimental_crypto and balaur_certs:

- published vectors for RSA and AES, from Project Wycheproof (Apache License 2.0),
- whole secured messages made by another OPC UA stack, asyncua,
- certificates and revocation lists made by pyca/cryptography, good ones and bad ones.

Run from the repository's root with asyncua 3.0.1 installed: python3 interop/crypto_vectors.py
OAEP and PSS are randomized, so another run gives other messages, which are just as good.
"""

import base64
import datetime
import hashlib
import ipaddress
import json
import math
import random
import urllib.request

from asyncua import ua
from asyncua.common.connection import MessageChunk
from asyncua.crypto import security_policies
from asyncua.ua.ua_binary import struct_to_binary, to_binary
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

COMMIT = "cb2308fa39a7451e03405ef4796d62dc9924d82d"
FILES = {
    "aes_cbc_pkcs5": "e45234427e10cf91f27324e52afe8c00906f294dbae061535e2ae13dd300a46a",
    "rsa_oaep_2048_sha1_mgf1sha1": "2c7b3694cd9265eb88ddb586ca29aefcea02938bde772e19a71a4fa601fc71c5",
    "rsa_oaep_2048_sha256_mgf1sha256": "83dce701e3d8640ac56e6d7bf37a5a8f9bd6a336e1e932a1e9bfe4ba9c5ea3a9",
    "rsa_oaep_3072_sha256_mgf1sha256": "c8122302f522bfd539650c71c4aa966bd1f89acb50c6f4c190030fdb9b2684a4",
    "rsa_oaep_4096_sha256_mgf1sha256": "e0eb85bcd6d66a85941ee3d98e44f7d1ffb0cf870ba6550e1ed3bec4174c60a9",
    "rsa_signature_2048_sha256": "94a917b01ff50fb874cfc05bf29b4af44868d944a6558201cf18380da93fb393",
    "rsa_signature_3072_sha256": "0f5f18cabfaad3e2792e82f7e9882f8999049b456714de924b8a5e202f61ca43",
    "rsa_signature_4096_sha256": "957aca128e30bd02c8982f8ca482d6521d16683f4bbc3f193cdfd4c8f04bc667",
    "rsa_pss_2048_sha256_mgf1_32": "7f6efafc160f4816b96cbf1c12188a31051d7e3f001e27505d9edb5f2a0e325c",
    "rsa_pss_3072_sha256_mgf1_32": "cca48433e6d1accb57f65b3396c4f4dd93c776467101c3f0948e74c283fd4749",
    "rsa_pss_4096_sha256_mgf1_32": "e627cbf5139a01e0a446c4fe15911f6268224fdd3ef4a1eb714b3942b5686410",
}


def load(name):
    url = f"https://raw.githubusercontent.com/C2SP/wycheproof/{COMMIT}/testvectors_v1/{name}_test.json"
    data = urllib.request.urlopen(url, timeout=60).read()
    assert hashlib.sha256(data).hexdigest() == FILES[name], name
    return json.loads(data)["testGroups"]


DATA = {name: load(name) for name in FILES}


def chosen(name):
    """All tests for 2048 bits, otherwise one for each kind, to keep the file small."""
    seen = set()
    for group in DATA[name]:
        for t in group["tests"]:
            kind = (t["result"], tuple(t["flags"]), len(t["msg"]) == 0)
            # "acceptable" leaves the answer open. OPC UA has no labels.
            if t["result"] == "acceptable" or t.get("label") or ("2048" not in name and kind in seen):
                continue
            seen.add(kind)
            yield group, t


def flag(value):
    return "true" if value else "false"


def array(name, kind, rows):
    return f"priv const {name}: [{kind}; {len(rows)}] = [\n" + "".join(f"    {r},\n" for r in rows) + "]\n"


def private_key(name):
    der = bytes.fromhex(DATA[name][0]["privateKeyPkcs8"])
    return serialization.load_der_private_key(der, None)


def small_key():
    """1024 bits, too short for every policy. From a fixed seed."""
    rng = random.Random(1)

    def prime():
        while True:
            p = rng.getrandbits(512) | 3 << 510 | 1
            if (p - 1) % 65537 and all(pow(a, p - 1, p) == 1 for a in (2, 3, 5, 7, 11, 13)):
                return p

    p, q = prime(), prime()
    d = pow(65537, -1, math.lcm(p - 1, q - 1))
    numbers = rsa.RSAPrivateNumbers(p, q, d, d % (p - 1), d % (q - 1), pow(q, -1, p), rsa.RSAPublicNumbers(65537, p * q))
    return numbers.private_key()


K2048 = private_key("rsa_oaep_2048_sha1_mgf1sha1")
OTHER = private_key("rsa_oaep_2048_sha256_mgf1sha256")
K3072 = private_key("rsa_oaep_3072_sha256_mgf1sha256")
K4096 = private_key("rsa_oaep_4096_sha256_mgf1sha256")
assert K2048.private_numbers() != OTHER.private_numbers()
KEYS = {2048: K2048, 3072: K3072, 4096: K4096}

USAGE = dict(
    digital_signature=True, content_commitment=True, key_encipherment=True, data_encipherment=True,
    key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False,
)  # fmt: skip
CA_USAGE = {**USAGE, "key_encipherment": False, "data_encipherment": False, "key_cert_sign": True, "crl_sign": True}


def named(text):
    return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Sample"), x509.NameAttribute(NameOID.COMMON_NAME, text)])


def serial(name):
    return int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "big") | 1


def certificate(
    name, key, issuer=None, issuer_key=None, uris=("urn:sample:server",), hosts=("server.example",), ips=("192.0.2.7",),
    first=2020, last=2039, usage=USAGE, purposes=(ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH),
    ca=None, path=None, digest=hashes.SHA256(), extra=(),
):  # fmt: skip
    names = [x509.UniformResourceIdentifier(u) for u in uris]
    names += [x509.DNSName(h) for h in hosts] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]
    b = (
        x509.CertificateBuilder()
        .subject_name(named(name))
        .issuer_name(named(issuer or name))
        .public_key(key.public_key())
        .serial_number(serial(name))
        .not_valid_before(datetime.datetime(first, 1, 1))
        .not_valid_after(datetime.datetime(last, 12, 31))
    )
    if ca is not None:
        b = b.add_extension(x509.BasicConstraints(ca, path), critical=False)
    if usage:
        b = b.add_extension(x509.KeyUsage(**usage), critical=True)
    if purposes:
        b = b.add_extension(x509.ExtendedKeyUsage(purposes), critical=False)
    if names:
        b = b.add_extension(x509.SubjectAlternativeName(names), critical=False)
    for value, critical in extra:
        b = b.add_extension(value, critical)
    # Reading SHA-1 works everywhere, signing with it doesn't; only one sample needs it.
    return b.sign(issuer_key or key, digest)


def der(c):
    return c.public_bytes(serialization.Encoding.DER)


def pkcs1(key):
    return key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())


def public(key):
    return key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.PKCS1)


def revoked(issuer, key, names=(), first=2029, last=2031, digest=hashes.SHA256(), extra=(), entry=None):
    """A revocation list with the serial numbers of the samples in `names`."""
    b = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(named(issuer))
        .last_update(datetime.datetime(first, 1, 1))
        .next_update(datetime.datetime(last, 1, 1))
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
        .add_extension(x509.CRLNumber(first), critical=False)
    )
    for value, critical in extra:
        b = b.add_extension(value, critical)
    for name in names:
        r = x509.RevokedCertificateBuilder().serial_number(serial(name)).revocation_date(datetime.datetime(first, 1, 1))
        r = r.add_extension(entry, critical=True) if entry else r.add_extension(x509.CRLReason(x509.ReasonFlags.key_compromise), critical=False)
        b = b.add_revoked_certificate(r.build())
    return der(b.sign(key, digest))


def plain_list(issuer, key, names, *times):
    """A list of version 1, without extensions, which pyca/cryptography can't write."""

    def tlv(tag, *parts):
        body = b"".join(parts)
        n = len(body)
        size = bytes([n]) if n < 128 else bytes([0x82, n >> 8, n & 255])
        return bytes([tag]) + size + body

    def number(n):
        return tlv(2, n.to_bytes(n.bit_length() // 8 + 1, "big"))

    algorithm = tlv(0x30, tlv(6, bytes.fromhex("2a864886f70d01010b")), tlv(5))
    dates = [tlv(0x17, t.encode()) for t in times]
    entries = tlv(0x30, *[tlv(0x30, number(serial(n)), dates[0]) for n in names])
    tbs = tlv(0x30, algorithm, named(issuer).public_bytes(), *dates, entries)
    return tlv(0x30, tbs, algorithm, tlv(3, b"\0", key.sign(tbs, padding.PKCS1v15(), hashes.SHA256())))


def write_certificates():
    root = dict(uris=(), hosts=(), ips=(), usage=CA_USAGE, purposes=(), ca=True)
    leaf = dict(issuer="middle", issuer_key=K3072)
    unknown = x509.UnrecognizedExtension(x509.ObjectIdentifier("1.2.3.4"), b"\x05\x00")
    limits = x509.NameConstraints([x509.DNSName("example")], None)
    samples = {
        "SELF": certificate("server", K2048),
        "SELF_3072": certificate("server3072", K3072, digest=hashes.SHA384()),
        "SELF_4096": certificate("server4096", K4096, digest=hashes.SHA512()),
        "SELF_1024": certificate("server1024", small_key()),
        "PLAIN": certificate("plain", K2048, usage=None, purposes=()),
        "SELF_AS_CA": certificate("self as ca", K2048, ca=True, usage={**USAGE, "key_cert_sign": True}),
        "EXPIRED": certificate("expired", K2048, last=2024),
        "FUTURE": certificate("future", K2048, first=2038),
        "NO_URI": certificate("no uri", K2048, uris=()),
        "TWO_URIS": certificate("two uris", K2048, uris=("urn:sample:server", "urn:other")),
        "ONLY_SIGNS": certificate("only signs", K2048, usage={**USAGE, "key_encipherment": False, "data_encipherment": False}),
        "NEVER_SIGNS": certificate("never signs", K2048, usage={**USAGE, "digital_signature": False}),
        "CLIENT_ONLY": certificate("client only", K2048, purposes=(ExtendedKeyUsageOID.CLIENT_AUTH,)),
        "ANY_PURPOSE": certificate("any purpose", K2048, purposes=(ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE,)),
        "UNKNOWN_CRITICAL": certificate("unknown critical", K2048, extra=[(unknown, True)]),
        "UNKNOWN_EXTRA": certificate("unknown extra", K2048, extra=[(unknown, False)]),
        "FORGED": certificate("forged", K2048, issuer_key=OTHER),
        "ROOT": certificate("root", K4096, **root),
        "OTHER_ROOT": certificate("root", OTHER, **root),
        "MIDDLE": certificate("middle", K3072, issuer="root", issuer_key=K4096, **root),
        "MIDDLE_EXPIRED": certificate("middle", K3072, issuer="root", issuer_key=K4096, last=2024, **root),
        "MIDDLE_NO_CA": certificate("middle", K3072, issuer="root", issuer_key=K4096, **{**root, "ca": False}),
        "MIDDLE_LIMITED": certificate("middle", K3072, issuer="root", issuer_key=K4096, extra=[(limits, True)], **root),
        "MIDDLE_NO_LISTS": certificate("middle", K3072, issuer="root", issuer_key=K4096, **{**root, "usage": {**CA_USAGE, "crl_sign": False}}),
        "ROOT_SHORT": certificate("root", K4096, path=0, **root),
        "LEAF": certificate("leaf", K2048, **leaf),
        "LEAF_EXPIRED": certificate("leaf", K2048, last=2024, **leaf),
        "SHA1": x509.load_der_x509_certificate(sha1_signed(certificate("sha1", K2048), K2048)),
    }
    lists = {
        "ROOT": revoked("root", K4096),
        "ROOT_NAMES_MIDDLE": revoked("root", K4096, ["middle"], digest=hashes.SHA512()),
        "MIDDLE": revoked("middle", K3072, ["somebody", "else"], digest=hashes.SHA384()),
        "MIDDLE_NAMES_LEAF": revoked("middle", K3072, ["somebody", "leaf", "else"]),
        "MIDDLE_NEWER": revoked("middle", K3072, first=2030),
        "MIDDLE_OUTDATED": revoked("middle", K3072, ["leaf"], first=2023, last=2024),
        "MIDDLE_FUTURE": revoked("middle", K3072, ["leaf"], first=2035, last=2036),
        "MIDDLE_FORGED": revoked("middle", OTHER, ["leaf"], first=2030),
        "SAME_KEY": revoked("another name", K3072, ["leaf"], first=2030),
        "MIDDLE_EXTRA": revoked("middle", K3072, extra=[(unknown, False)]),
        "MIDDLE_V1": plain_list("middle", K3072, ["leaf"], "290101000000Z", "310101000000Z"),
        # None of these can be read.
        "BAD_CRITICAL": revoked("middle", K3072, extra=[(unknown, True)]),
        "BAD_DELTA": revoked("middle", K3072, extra=[(x509.DeltaCRLIndicator(1), True)]),
        "BAD_DELTA_QUIET": revoked("middle", K3072, extra=[(x509.DeltaCRLIndicator(1), False)]),
        "BAD_PART": revoked("middle", K3072, extra=[(x509.IssuingDistributionPoint(None, None, True, False, None, False, False), True)]),
        "BAD_ENTRY": revoked("middle", K3072, ["leaf"], entry=x509.CertificateIssuer([x509.DirectoryName(named("root"))])),
        "BAD_NO_NEXT": plain_list("middle", K3072, ["leaf"], "290101000000Z"),
    }
    out = "/// GENERATED by interop/crypto_vectors.py. Do not edit.\n///\n/// Certificates and revocation lists, as DER in hex.\nnamespace balaur_certs\n\n"
    for name, c in samples.items():
        out += f'priv const C_{name}: str = "{der(c).hex()}"\n'
    for name, data in lists.items():
        out += f'priv const L_{name}: str = "{data.hex()}"\n'
    out += f'priv const C_SELF_KEY: str = "{public(K2048).hex()}"\n'
    out += f'priv const C_PRIVATE_PKCS1: str = "{pkcs1(K2048).hex()}"\n'
    pkcs8 = K2048.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    out += f'priv const C_PRIVATE_PKCS8: str = "{pkcs8.hex()}"\n'
    open("balaur_certs/samples_tests.blood", "w").write(out)


def sha1_signed(c, key):
    """Signs again with SHA-1: replaces the last arc of both algorithm names, then the signature."""
    old, new = bytes.fromhex("2a864886f70d01010b"), bytes.fromhex("2a864886f70d010105")
    tbs = c.tbs_certificate_bytes.replace(old, new)
    n = key.private_numbers()
    digest = bytes.fromhex("3021300906052b0e03021a05000414") + hashlib.sha1(tbs).digest()
    size = key.key_size // 8
    block = b"\x00\x01" + b"\xff" * (size - 3 - len(digest)) + b"\x00" + digest
    signature = pow(int.from_bytes(block, "big"), n.d, n.public_numbers.n).to_bytes(size, "big")
    return der(c).replace(c.tbs_certificate_bytes, tbs).replace(old, new).replace(c.signature, signature)


def messages():
    """What a server sends and what a client has to send, for each policy and mode, with mixed key sizes."""
    policies = [
        ("Basic256Sha256", security_policies.SecurityPolicyBasic256Sha256),
        ("Aes128Sha256RsaOaep", security_policies.SecurityPolicyAes128Sha256RsaOaep),
        ("Aes256Sha256RsaPss", security_policies.SecurityPolicyAes256Sha256RsaPss),
    ]
    sizes = [(2048, 2048), (2048, 4096), (3072, 2048), (4096, 3072), (3072, 4096), (4096, 4096)]
    certs = {
        (who, size): certificate(who, KEYS[size], uris=(f"urn:sample:{who}",)) for who in ("client", "server") for size in KEYS
    }
    client_nonce, server_nonce = bytes(range(32)), bytes(range(100, 132))
    rows = []
    for i, (client, server) in enumerate(sizes):
        name, policy = policies[i % 3]
        mode = ua.MessageSecurityMode.Sign if i < 3 else ua.MessageSecurityMode.SignAndEncrypt
        ours, theirs = certs["client", client], certs["server", server]
        s = policy(theirs and ours, theirs, KEYS[server], mode)
        c = policy(theirs, ours, KEYS[client], mode)
        for p, own, other in ((s, server_nonce, client_nonce), (c, client_nonce, server_nonce)):
            p.make_local_symmetric_key(other, own)
            p.make_remote_symmetric_key(own, other, 3600000)

        token = ua.ChannelSecurityToken(ChannelId=7, TokenId=13, RevisedLifetime=3600000)
        response = ua.OpenSecureChannelResponse(
            ResponseHeader=ua.ResponseHeader(RequestHandle=1),
            Parameters=ua.OpenSecureChannelResult(SecurityToken=token, ServerNonce=server_nonce),
        )
        opened = MessageChunk.message_to_chunks(s, struct_to_binary(response), 65536, ua.MessageType.SecureOpen, 7, 1)[0]
        opened.SequenceHeader.SequenceNumber = 51
        text = b"answer to a request that is longer than one block"
        answer = MessageChunk.message_to_chunks(s, text, 65536, ua.MessageType.SecureMessage, 7, 2, 13)[0]
        answer.SequenceHeader.SequenceNumber = 52
        ask = MessageChunk.message_to_chunks(c, text[:23], 65536, ua.MessageType.SecureMessage, 7, 2, 13)[0]
        ask.SequenceHeader.SequenceNumber = 2
        fields = [der(ours), pkcs1(KEYS[client]), der(theirs), opened.to_binary(), ask.to_binary(), answer.to_binary()]
        mode_name = "Sign" if i < 3 else "SignAndEncrypt"
        rows.append(f"(balaur.SecurityPolicy.{name}, balaur.SecurityMode.{mode_name}, " + ", ".join(f'"{f.hex()}"' for f in fields) + ")")
    return array("W_MESSAGES", "(balaur.SecurityPolicy, balaur.SecurityMode, str, str, str, str, str, str)", rows)


def write_vectors():
    out = "/// GENERATED by interop/crypto_vectors.py from Project Wycheproof (Apache License 2.0, commit\n"
    out += f"/// {COMMIT}) and with asyncua 3.0.1. Do not edit.\nnamespace balaur_awslc\n\n"
    rows = []
    for name in FILES:
        if name.startswith("rsa_oaep"):
            hash_name = "sha1" if "sha1" in name else "sha256"
            key = pkcs1(private_key(name)).hex()
            tests = ", ".join(f'("{t["msg"]}", "{t["ct"]}", {flag(t["result"] == "valid")})' for _, t in chosen(name))
            count = len(list(chosen(name)))
            label = f"W_OAEP_{name.split('_')[2]}_{hash_name.upper()}"
            out += f'priv const {label}_KEY: str = "{key}"\n'
            out += f"priv const {label}: [(str, str, bool); {count}] = [{tests}]\n".replace("), (", "),\n    (")
    for scheme in ("signature", "pss"):
        rows, keys = [], []
        for name in FILES:
            if not name.startswith(f"rsa_{scheme}"):
                continue
            for group, t in chosen(name):
                key = group["publicKeyAsn"]
                if key not in keys:
                    keys.append(key)
                rows.append(f'({keys.index(key)}, "{t["msg"]}", "{t["sig"]}", {flag(t["result"] == "valid")})')
        out += array(f"W_{scheme.upper()}_KEYS", "str", [f'"{k}"' for k in keys])
        out += array(f"W_{scheme.upper()}", "(u64, str, str, bool)", rows)
    rows = []
    for group in DATA["aes_cbc_pkcs5"]:
        for t in group["tests"]:
            if group["keySize"] != 192 and t["result"] == "valid":
                n = 16 - len(t["msg"]) // 2 % 16
                rows.append(f'("{t["key"]}", "{t["iv"]}", "{t["msg"]}{bytes([n]).hex() * n}", "{t["ct"]}")')
    out += array("W_CBC", "(str, str, str, str)", rows)
    out += messages()
    for package in "balaur_awslc", "balaur_experimental_crypto":
        text = out.replace("namespace balaur_awslc\n", f"namespace {package}\n")
        open(f"{package}/vectors_tests.blood", "w").write(text)


write_certificates()
write_vectors()
