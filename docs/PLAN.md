# Plan

One phase at a time. Each ends with `just all` passing, a commit, and a report with the real test
summary line; then we stop until the next one is approved.

## Phase 0: check the assumptions

- [x] Toolchain version; whether an OPC UA package exists
- [x] Whether Blood can call C without a shim
- [x] Probe: AES-CBC and RSA-OAEP from our own package, linked together with `crypto.awslc`
- [x] Whether `tls.rsa_modpow` is constant-time
- [x] Schema files and license
- [x] Report: [phase0.md](phase0.md)

## Phase 1: binary codec

- [x] Built-in types: integers, floats, String, ByteString, DateTime, Guid, NodeId, ExpandedNodeId,
      QualifiedName, LocalizedText, StatusCode, Variant, DataValue, DiagnosticInfo, ExtensionObject
- [x] Null and empty kept distinct
- [x] Depth limit for Variant, DiagnosticInfo and ExtensionObject
- [x] Configurable limits for string, byte string, array and message size
- [x] Unknown ExtensionObject round-trips as type id plus raw bytes
- [x] Vendor the pinned schemas with their notice; `just gen`; commit marked generated output
- [x] Check generated field order against Part 4 and Part 6
- [x] Tests: byte-exact spec vectors, property round-trips, random and truncated input never traps

Findings: `docs/phase1.md`.

## Phase 2: transport and secure channel, policy None

- [x] `Link` service: live TCP layer and scripted fake
- [x] `UaCrypto` service, with only a fail-closed `.Unsupported` layer
- [x] `HEL`/`ACK`/`ERR` and negotiated limits; `OPN`/`MSG`/`CLO`
- [x] Chunking and reassembly, abort chunks, limits enforced while reassembling
- [x] Sequence numbers with the wrap rule; request ids; out-of-order responses
- [x] Token renewal with overlap
- [x] Channel as a pure state machine, modelled with `verify.spec`; renewal and timeouts in virtual time
- [x] `just interop` with `asyncua` and a second independent server; `docs/interop.md`

Findings: `docs/phase2.md`.

## Phase 3: sessions and basic services

- [x] GetEndpoints, CreateSession, ActivateSession, CloseSession
- [x] Browse and BrowseNext, always releasing continuation points; TranslateBrowsePathsToNodeIds
- [x] Read and Write, with per-item status and both timestamps
- [x] Anonymous login; username/password refused until phase 5
- [x] Split requests by the server's OperationLimits
- [x] Example: `browse opc.tcp://localhost:4840`
- [x] Interop with two servers

Findings: `docs/phase3.md`.

## Phase 4: subscriptions

- [x] Create, modify and delete subscriptions and monitored items; SetPublishingMode
- [x] Several outstanding Publish requests, acknowledgements, keep-alives
- [x] Sequence gaps and Republish; queue overflow and unrecoverable gaps reported to the caller
- [x] Reconnect: reactivate, then transfer or recreate; backoff with jitter; report which happened
- [x] Pull-based notification stream
- [x] Hard cases in virtual time: lost responses, late publishes, server restart, renewal mid-publish
- [x] Interop with two servers
- [x] Example: `subscribe`

Findings: `docs/phase4.md`. A transfer accepted by a real server needs signing, so it's still to be shown in
phase 5.

## Phase 5: security (`balaur_awslc`)

- [x] Direct AWS-LC bindings, no C shim: OAEP, CBC, PKCS#1 v1.5 and PSS (see phase0.md)
- [x] Test-only check of the bindings against the pinned headers
- [x] P_SHA256 key derivation, with vectors
- [x] `Basic256Sha256`, then `Aes128_Sha256_RsaOaep`, then `Aes256_Sha256_RsaPss`; Sign and SignAndEncrypt
- [x] Receive path: decrypt, verify in constant time, then padding; one error for every failure
- [x] 2048, 3072 and 4096-bit keys, including the extra padding-size byte
- [x] Encrypted passwords with the server nonce
- [x] Trust list, rejected folder, validity, key size, application URI; endpoint downgrade check
- [x] Own certificate: documented `openssl` commands, then pure Blood
- [x] NIST and Wycheproof vectors, plus checks both ways against OpenSSL
- [x] Interop with two servers, including an accepted TransferSubscriptions

Findings: `docs/phase5.md`. Milo accepted the transfer; asyncua and open62541 did not.

## Phase 6 (optional): pure-Blood crypto, an experiment

- [x] Separate experimental package, `balaur_experimental_crypto`; never a default or a fallback
- [x] Blinding and constant-time arithmetic; differential tests against the AWS-LC layer

AWS-LC stays the one to use. Results and limits: `docs/phase6.md`. Nothing was proposed upstream.

## After the phases

- [x] 0.1.1: usable as a dependency; `just outside`
- [x] 0.2.0: revocation lists (`docs/revocation.md`)
- [x] The test server over TCP, also checked by asyncua (`docs/interop.md`). A real server was out of scope; there is a proposal now: [server.md](server.md).
- [x] Node ids and paths from text; deadband filters
- [x] Login with a user certificate (`docs/phase5.md`)
- [x] Structures, enumerations and option sets that the server defines (`docs/types.md`)
- [x] Names of enumerations from EnumStrings and EnumValues, as older servers have them
- [x] Pausing single items of a subscription
- [x] Values from text, in the type of the variable; example: `write`
- [x] `find_servers`, registered nodes, parts of arrays
- [x] Namespaces by URI; `reconnect` follows them when their indices change
- [x] 0.3.0: all of these together
- [x] Errors as sentences
- [x] Methods (`docs/methods.md`), events, alarms and conditions (`docs/events.md`); examples: `call`, `alarms`, `check`
- [x] A security review of our own, and what an outside auditor needs (`docs/audit.md`)
- [ ] An audit by somebody else
- [ ] A real device
- [x] 0.4.0: all of these together
