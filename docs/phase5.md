# Phase 5: security

Blood 0.0.28, Part 6 v1.05: 6.1, 6.2, 6.7; Part 4 v1.05: 5.7, 6.1.3, 7.38 to 7.41.

> [!WARNING]
> AWS-LC is a reviewed library. Blood, its own hashes, HMAC and RSA verification, and everything in this
> repository are **unaudited**.

## How it's laid out

| Path | What |
|---|---|
| `balaur/secure.blood` | layout, padding, signatures and keys of secured chunks; pure |
| `balaur/crypto.blood` | the services `UaCrypto` and `Trust` |
| `balaur/session.blood` | endpoints, proof of the keys, encrypted passwords |
| `balaur_certs/` | reads, checks and writes certificates; `Folder`, the trust list. No FFI |
| `balaur_awslc/` | `UaCrypto` over AWS-LC, private keys. Needs `allow_ffi` |
| `examples/secure.blood` | all of it in one program |

Policies: `Basic256Sha256`, `Aes128Sha256RsaOaep`, `Aes256Sha256RsaPss`, each with `Sign` and
`SignAndEncrypt`, and RSA keys from 2048 to 4096 bits on either side.

## Things to know when using it

- **`Session.open` needs a `Trust` layer.** `Trust.Nobody` accepts nothing and is enough without security.
  `balaur_certs.Folder(dir, strict)` keeps a list. `Trust.DangerouslyAcceptEverybody` does what it says.
- **An unknown server is refused**, and its certificate goes to `rejected/<SHA-1>.der`. Compare it with
  the one on the server, then move the file to `trusted`. Nothing has to be restarted. Whoever can write
  to the folder decides who is trusted.
- **The server has to trust the client, too.** Most servers have such a folder themselves. Until then
  they close the channel, usually with `Bad_SecurityChecksFailed`, and say no more.
- **`SessionConfig.application_uri` has to be the URI in the own certificate**, or servers answer
  `Bad_CertificateUriInvalid`. `balaur_certs.application_uri` reads it.
- **A server certificate issued by a CA needs a revocation list** of that CA, see [revocation.md](revocation.md).
- `Strictness { host: false }` accepts a certificate with another host name; the specification leaves
  that to the client. Then set `SessionConfig.server_uri`, or any server on the trust list can answer in its place.
- **`reconnect` only accepts the same server again**, by its application URI. Another one is `ClientError.NotTheServer`.
- The private key stays in memory as long as the layer exists. `Identity.wipe` only helps before that.

## An own certificate

With the library: `PrivateKey.generate`, then `Identity.self_signed`, as in `examples/secure.blood`. Or
with OpenSSL 3:

```sh
openssl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 -keyout own.key -out own.pem \
    -subj "/O=Example/CN=my client" \
    -addext "subjectAltName=URI:urn:myhost:myclient,DNS:myhost" \
    -addext "basicConstraints=critical,CA:FALSE" \
    -addext "keyUsage=critical,digitalSignature,nonRepudiation,keyEncipherment,dataEncipherment,keyCertSign" \
    -addext "extendedKeyUsage=clientAuth"
```

Many servers want DER: `openssl x509 -in own.pem -outform DER -out own.der`. Keys can be PKCS#1 or
PKCS#8, without a passphrase.

## Decisions

- **One error for every failure on receive**: `SecurityFailed`, and the channel closes. The order is
  decrypt, compare the signature in constant time, and only then look at the padding.
- **A secured session asks for the endpoints first**, without security. The answer proves nothing, so
  the certificate goes through `Trust`, and the list is compared with the one in the CreateSession
  response, which is signed. A difference ends it with `EndpointsChanged`. The same happens on
  `reconnect`, as Part 4, 6.7 wants. A missing endpoint is an error, never a weaker connection.
- **Passwords** go out encrypted with the server's nonce, or in clear only inside `SignAndEncrypt`. Over 64 bytes
  they are refused. On a channel without security they are encrypted too if the server asks for it, but
  only for a trusted certificate.
- **The certificate checks have the order of Part 4, table 100.** Known issuers are tried before those that
  the server sends.
- **RSA keys are checked by size before use**, so a hostile certificate can't cost much time.
- **The errors of AWS-LC are dropped** and its queue is emptied. Nothing in an error says what went wrong
  inside.

## Where this differs from the specification or the brief

- **Key usage:** Part 6, 6.2.2 wants four bits in an application's certificate. The check here wants
  digitalSignature and one of the two for encryption, which is what the protocol uses.
- Name constraints and unknown critical extensions aren't understood, so such certificates are refused as
  `Malformed`.
- **open62541 leaves the certificate out of CreateSession** on a channel without security, although a password has to be
  encrypted with it. Then the one of the endpoint is taken, which goes through `Trust` just the same.

## What was checked

- **The policies against the official profiles** on `profiles.opcfoundation.org`, where Part 7 now keeps them:
  algorithms and their URIs, RSA keys from 2048 to 4096 bits, nonces of 32 bytes, a PSS salt of 32 bytes, and
  certificates signed with SHA-256, 384 or 512. All as implemented.
- **Published vectors:** RFC-style P_SHA256; AES-CBC from NIST; OAEP, PKCS#1 v1.5, PSS and CBC from Project
  Wycheproof.
- **Whole messages** made by asyncua, both ways and to the byte, for each policy and mode, with keys of 2048, 3072
  and 4096 bits mixed.
- **Against `openssl`**, for all three key sizes: it accepts keys, self-signed certificates (`verify
  -x509_strict`), signatures and ciphertexts made here, and the other way round (`just interop`).
- **`just check-bindings`** has Clang read the headers of the linked AWS-LC and compares every type.
- **25 deliberate faults**, such as no signature check, no padding check, swapped nonces or a wrong hash. At first four of
  them went unnoticed. Two tests were missing: a forged OPN message, and AWS-LC's error queue. They exist now. The other
  two, ignoring the sender's certificate or the thumbprint in an OPN header, change nothing, because the signature covers both.
- **Real servers:** [interop.md](interop.md).

Not checked: timing on real hardware, memory for leftovers of keys, and any device.

## Left out

- Logging in with an issued token. Logging in with a user certificate came later, see below.
- Choosing the best endpoint: the caller names policy and mode. `get_endpoints` shows what there is.
- Linux x64 only: the package pins the AWS-LC archive for that target.

## Open points

- `Identity.self_signed` makes a second copy of the private key for a moment, and it isn't wiped.

## Added later: a user with a certificate

`Identity.Certificate` logs in with the certificate that the `UaCrypto` layer has for the user:
`AwsLc(own.with_user(user))`, where both are `balaur_awslc.Identity`. The key stays in the layer, like the client's.

- The signature covers the server's certificate and its last nonce (Part 4, table 102), made with the policy of
  the login, or the channel's if the login names none.
- The spec lets a server take a certificate without a signature, with policy None. balaur doesn't log in that
  way, because it proves nothing: `LoginNotOffered`.
- On a channel without security the user signs only if `Trust` accepts the server's certificate. The spec asks
  for that only before encrypting something for the server. But the signed bytes start with what the server sent, so without
  the check anybody could choose what a user signs.
