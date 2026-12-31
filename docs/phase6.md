# Phase 6: cryptography in pure Blood, an experiment

Blood 0.0.28, RFC 8017, FIPS 197, SP 800-38A.

> [!CAUTION]
> `balaur_experimental_crypto` is **experimental and unaudited: don't protect anything real with it.** Use
> `balaur_awslc`. No default, no fallback and no example uses it, only the test programs in `interop/`.

It works: all three policies, against the same vectors and servers as the AWS-LC layer, without C. It is
2 to 3 times slower with the private key, 10 to 19 times with the public key and about 20 times for AES. Working
isn't the same as safe, see "What nobody checked".

## What's in it

| File | What |
|---|---|
| `limbs.blood` | numbers of a fixed size, Montgomery multiplication, powers four bits at a time |
| `rsa.blood` | RSA: CRT, blinding, a check of every result before it leaves |
| `padding.blood` | OAEP, PSS and PKCS#1 v1.5 |
| `aes.blood` | AES-128 and AES-256 in CBC mode, as a circuit over eight blocks; no tables |
| `key.blood` | reads private keys; generates none |
| `crypto.blood` | `Identity` and the layer `Pure(identity)` |

From `tls`: the checks of private keys when they are loaded, and of signatures, where everything is public.
From `std`: SHA-1, SHA-256, random bytes from the operating system.

- **Blinding.** Each private operation multiplies its input by r^e and the result by 1/r, for a new random r. The
  inverse is computed on r * s, for a second random s, because `std.bigint` isn't constant-time.
- **The check of the result** (result^e against the input) stops a computing error from giving away the primes
  (Boneh, DeMillo and Lipton, 1997). It costs one operation with the public key.
- **OAEP** is opened without branching on what is found, and there's one error for everything (Manger, 2001).

## What was checked

- Wycheproof's vectors for OAEP, both signatures and AES-CBC, the FIPS 197 examples, and all 256 values of the
  S-box against its definition.
- The arithmetic against `std.bigint`, with limbs that are often all zeros or all ones.
- Whole secured messages from asyncua, to the last byte.
- **Against AWS-LC**, with new keys of 2048, 3072 and 4096 bits and random data: each layer reads what the other
  writes, and refuses it with one bit changed. In `interop/client/crypto_tests.blood`, because the package
  itself mustn't call C. Part of `just test`.
- **Servers**: `BALAUR_CRYPTO=experimental just interop` passed on 2026-12-31 with asyncua, open62541, Milo and
  `openssl`, like the AWS-LC layer.
- 23 deliberate bugs: the tests notice 21. The other two each remove a check that another one repeats.
  One wasn't noticed at first: a step that only matters if the second prime is the larger one. It has a test now.

### Timing

`just check-timing` runs the compiled code under Valgrind with every secret marked as undefined, so that each
branch and each address that depends on one is reported (Langley's ctgrind; Blood tests its own `std` like this).
It covers AES, OAEP, loading a key, blinding, and both RSA operations, as `--release`, for x86-64-v3 and for
generic x86-64. Nothing is reported, no function of the package divides, and two leaks made on purpose are found.

It found one thing at first. Blood checks each `+` for overflow, which is a branch, and one sum in OAEP
had a secret in it. That branch never went the other way, so it gave nothing away, but it's gone.

### Speed

Best of 7, `--release`, one core of the machine that this was written on. Milliseconds, and MiB/s for AES-256-CBC.
AWS-LC's numbers include reading and checking the key each time, as `balaur_awslc` does.

| | 2048 bits, Blood | AWS-LC | 3072, Blood | AWS-LC | 4096, Blood | AWS-LC |
|---|---|---|---|---|---|---|
| sign | 1.4 | 0.6 | 4.6 | 1.8 | 8.4 | 3.5 |
| decrypt | 1.4 | 0.6 | 4.6 | 1.9 | 10.4 | 3.4 |
| encrypt | 0.31 | 0.02 | 0.82 | 0.04 | 1.4 | 0.08 |
| verify | 0.19 | 0.02 | 0.52 | 0.04 | 0.85 | 0.07 |

AES encrypts about 50 to 60 MiB/s (AWS-LC about 1,100) and decrypts about 300 (AWS-LC about 6,000). CBC can't encrypt
blocks side by side, so seven eighths of the circuit are wasted there.

## What nobody checked

- **No expert has looked at it.** That matters more than everything above.
- The timing check isn't a proof. It sees only those runs, with this compiler, on x86-64 Linux. Unoptimized
  builds, other processors, other compiler versions, power use, and instructions whose own time depends on the values are not covered.
- What `tls` does with a private key when it is loaded isn't covered either; its authors list places there that branch.
- Wiping covers the buffers that this code owns. Copies made by the compiler, such as registers and spilled values, stay.
- Which of several OAEP blocks was wrong can show in the time. Why it was wrong shouldn't.

## Differences from the AWS-LC layer

- Public exponents below 65537 are refused, also the 3 that some old certificates have.
- The two primes must have the same length, and the modulus an even number of bytes. That's what every key
  generator tried here makes.
- It can't generate keys. Make one with `balaur_awslc` or `openssl`.
- `Pure` needs `std.sys.Random`. With a layer that gives predictable numbers, it isn't secure.
