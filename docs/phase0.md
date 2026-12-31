# Phase 0: checking the assumptions

Checked on 2026-12-31, Linux x86-64, Clang 18.1.3, OpenSSL 3.0.13.

## Summary

| # | Question | Answer |
|---|---|---|
| 1 | Toolchain, existing package | Blood 0.0.28; no OPC UA package found |
| 2 | Call C without a shim? | **Yes. The C shim can be dropped** |
| 3 | Link the pinned AWS-LC, reach CBC and OAEP | **Works**, 30 of 30 checks, also together with `crypto.awslc` |
| 4 | Is `tls.rsa_modpow` constant-time? | **No**, variable-time in the base |
| 5 | Schemas and license | Three files, tag `UA-1.05.07-2026-07-30`, OPC Foundation MIT 1.00 |

## Where the brief and reality differ

1. **`crypto.awslc` 0.0.28 has no RSA.** It has HMAC, PBKDF2, Argon2, Ed25519 and AES-GCM. The RSA
   signatures and `crypto_asym_shim.c` exist only on the unreleased `main` branch (seen at
   `ce85055`). In 0.0.28, `tls` offers PKCS#1 v1.5 *verification* and PSS signing and verification
   in pure Blood, but no public PKCS#1 v1.5 *signing*, which `Basic256Sha256` and
   `Aes128_Sha256_RsaOaep` need.
   This doesn't block phase 5: AWS-LC's own `RSA_sign` can be called directly, and the probe did.
2. **The shim isn't needed**, so "four operations in C" becomes a set of direct bindings that also
   covers RSA signing and verification.
3. **The OPC Foundation calls the `.Types.bsd` files obsolete** in its README. They are still
   published and updated in 1.05.07, so they remain usable, but see section 5.

SHA-1, SHA-256, HMAC and constant-time comparison are in `std.crypto`, as expected.

## 1. Toolchain and existing packages

`blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)`, the newest tag, installed with the official
installer (it verifies SHA-256). Pinned in `workspace.blood`.

`blood pkg search` finds nothing for `opc`, `opcua` or `iec`, and the 0.0.28 source tree doesn't
mention OPC UA. A GitHub repository search for `opc-ua blood-lang` returned nothing. Blood has no
package registry, so an unlisted package could still exist.

## 2. Calling C directly

`extern service` binds C symbols by name. What AWS-LC needs maps cleanly:

| C | Blood |
|---|---|
| `const uint8_t *in, size_t in_len` | `src: [u8]` |
| `uint8_t *out` | `@ptr mut out: [u8]` |
| `size_t *out_len`, `int *`, `unsigned *` | `mut n: std.ffi.CSize`, `i32`, `u32` |
| `RSA *`, `EVP_PKEY_CTX *` | `@repr(transparent) struct` with a private `u64`, `Option` when nullable |

No `std.Unsafe` was needed. RSA keys load through `RSA_private_key_from_bytes`, which takes a flat
buffer and so avoids AWS-LC's `CBS` struct.

What we give up is that a C compiler no longer checks our declarations against the headers: a wrong
type in an `extern service` compiles and misbehaves. Proposed for phase 5:

- list exact symbols in `ffi.symbols`, not the wildcard that the probe uses;
- keep every raw binding private, behind functions that check all lengths;
- keep a test-only C file, never linked, that asserts each signature against the pinned headers;
- release every handle with `defer`, as the probe does.

## 3. The AWS-LC probe

Source: [`phase0-probe/`](phase0-probe/), a separate throwaway workspace. Run `bash run.sh` there.
Its package has no C sources and links the same archive as `crypto.awslc`
(`awslc-5.19.0-1`, SHA-256 `eca8d3ab…0597` on linux-x64).

Result: `ok=30 bad=0`. Each item was compared with the system OpenSSL:

- OAEP with SHA-1 and with SHA-256 (hash and MGF1 matching), Blood to OpenSSL and OpenSSL to Blood,
  with 2048, 3072 and 4096-bit keys
- decrypting with the wrong OAEP hash, a zero ciphertext, a malformed key and an oversized plaintext
  all give the same typed error
- AES-128-CBC and AES-256-CBC without padding, both directions; a partial block is refused
- PKCS#1 v1.5 SHA-256 signatures verified by OpenSSL, with all three key sizes
- `crypto.awslc` HMAC-SHA-256 from the same binary

It links with `crypto.awslc` without duplicate symbols: both use one copy of the archive, and all of
its symbols carry a prefix. Peak memory stayed at about 13.3 MB for both 200 and 4,000 rounds of
mixed successes and failures, so the error paths don't leak handles.

**Archive source.** `crypto.awslc` downloads from `anoma.ly`, which this environment blocks. The
GitHub release of `anomalyco/awslc` has the same file with the same SHA-256, so the probe uses that
URL. The cache is keyed by hash, so `crypto.awslc` then finds it too.

**Not tested:** any platform other than linux-x64; PSS through AWS-LC; published test vectors;
sanitizers; use from several threads.

## 4. `tls.rsa_modpow`

Not constant-time in the base. Its documentation says "Variable-time in `base` (public-key
operations only)" and the code agrees. A constant-time version, `rsa_ct_pub_modpow_into`, exists but
is private to `tls`. So OAEP encryption in the optional pure-Blood layer (phase 6) can't use the
public function. The AWS-LC layer is unaffected. This is from reading the source, not measured.

## 5. Schemas

From [OPCFoundation/UA-Nodeset](https://github.com/OPCFoundation/UA-Nodeset), folder `Schema/`, tag
`UA-1.05.07-2026-07-30` (commit `6338cced8e6cc2fa2c3816bc6b3bad5daee3f101`):

| File | Use | SHA-256 |
|---|---|---|
| `Opc.Ua.Types.bsd` | structures and enums (372 structures; we need a small part) | `a75e05f4c3865e32c8414fe08b3078bae6718e090fbc2134d44170335d1537f1` |
| `NodeIds.csv` | numeric ids, including `*_Encoding_DefaultBinary` | `beb46640d1ba5281eee470282fd31bff8f654f20a465948f0d237ecab6880a92` |
| `StatusCode.csv` | status codes | `69912ec2b15955d9264ea5bc5c511c90c524ec59c7fe55d70e952d35777503cc` |

`AttributeIds.csv` is a small optional fourth.

**License:** the `.bsd` header carries the OPC Foundation MIT License 1.00, which allows
redistribution if the notice is kept. The CSV files have no notice of their own, and the repository
root has no license file. Keep the notice in the vendored copies and in the generated code.

**The `.bsd` format** is marked obsolete. The likely successor is `Opc.Ua.NodeSet2.Services.xml`, which
includes the data types used only by the services (our inference; the README names no replacement).
Recommendation: use the `.bsd`, which lists fields in wire order and is far simpler to parse, pinned
to this tag. Compare field order with Part 6 for each structure we generate.

## Open points

- **The specification** at `reference.opcfoundation.org` was blocked during phase 0 and is reachable
  now (Part 6, 5.2.2 opens). Nothing above was checked against it; phase 1 starts there.
- For phase 2, `asyncua` 3.0.1 can be downloaded from PyPI here. Wireshark isn't installed.
  open62541 and Eclipse Milo weren't tried.
