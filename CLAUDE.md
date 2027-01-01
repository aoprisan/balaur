# balaur

OPC UA client library in Blood (blood-lang.org), and a server on top of it (`docs/server.md`). `solomonar` is a
separate SOAP library; don't mix them up. Goal: connect to real servers over `opc.tcp`, browse, read, write and subscribe; first
unsecured, then with the RSA security policies. Plan and progress: `docs/PLAN.md`. Findings that
override the original brief: `docs/phase0.md` to `docs/phase6.md`, `docs/revocation.md`. For security: `docs/audit.md`.

## Ground rules

1. **The installed compiler is the authority on Blood**, not memory. Load the blood-lang skill, read
   the SKILL.md shipped with the toolchain, look up signatures with `blood map --sig` and
   `blood show`. The version is pinned in `workspace.blood`; never upgrade it without asking.
2. **The OPC UA specification is the authority on the protocol** (reference.opcfoundation.org:
   Part 4 Services, Part 6 Mappings, Part 7 Profiles). If the plan and the spec disagree, follow the
   spec and say so.
3. One phase at a time. Each ends with `just all` passing, a commit and a short report with the real
   test summary line. Then stop and wait.
4. Never describe something as working without having run it. Say what couldn't be tested.
5. Bytes from the network are hostile: malformed input fails with a typed error, never traps, and
   never allocates from an unchecked length.
6. No secrets in logs, errors, `Show` output or test snapshots. Wipe key material after use.

## Layout

| Path | What |
|---|---|
| `balaur/` | the library: codec, transport, channel, session, client. No FFI, no C |
| `balaur_certs/` | certificates: parse, check, write; `Folder`, the trust list. No FFI |
| `balaur_awslc/` | `UaCrypto` layer over AWS-LC (needs `allow_ffi`) |
| `balaur_experimental_crypto/` | `UaCrypto` in pure Blood. An unaudited experiment: never a default, a fallback or in an example. No FFI |
| `balaur_server/` | the server on top of `balaur`: sessions, address space, services. No FFI. Its secure channel is `balaur/server_channel.blood` |
| `codegen/` | generates `balaur/ua/` from the official schemas in `codegen/schemas/` |
| `examples/` | browse, subscribe, write, call, alarms, secure, serve, guarded; `check` reports about a device and only reads |
| `interop/` | `simulator.py` runs asyncua against the test server; `run.sh` builds and starts reference servers, `client/` is the program that runs against them; `timing/` looks for timing leaks |
| `docs/phase0-probe/` | throwaway AWS-LC probe, its own workspace; not part of the build |

Pure functions in the middle, I/O behind services, no host access chosen by the library.

- `Link`: a byte stream. A live TCP layer, plus a scripted fake for tests.
- `UaCrypto`: `.Unsupported` fails closed, `balaur_awslc.AwsLc` is the real one, `ToyCrypto` is for tests.
- `Trust`: decides about certificates: of servers, and with another `role` of clients and users. `.Nobody` is the default, `balaur_certs.Folder` the real one.
- `sys.blood` keeps one C declaration per line, because `just check-bindings` reads it.
- `Channel` (`channel.blood`) is pure: event and time in, actions out. `Connection` runs it over a
  `Link`. A change to the channel's life also has to go into `channel_model_tests.blood`.
- `ServerChannel` (`server_channel.blood`) is its counterpart, pure as well, with its model in `server_channel_tests.blood`. In `balaur_server`, `Server` is
  the whole server as a pure state machine, and `Host` runs it over sockets in one thread. `AddressSpace` holds the nodes, `Nodes` is the service that gives their values, `ns0.blood` is generated. `Methods` runs the program's methods, after `methods.blood` has checked the call; what has run must always reach the client. `Users` is the service for logins; a refusal waits in `Server.late`. `filter.blood` compiles event filters, `events.blood` has the queues and ConditionRefresh, `conditions.blood` the alarms; the program's loop reports, never a method. `Publisher` decides when a subscription speaks, with its model in `publisher_tests.blood`; answers to Publish requests leave through `Server.ready`. `ServerLink` in its tests lets balaur's client talk to it without sockets.

- `Session` owns a `Connection`. Services use `exchange`, which adds the request header and turns
  faults into errors. Test them against `ToyLink` in `toy_server_tests.blood` and `toy_subscriptions_tests.blood`.
  `toy_socket_tests.blood` puts that server behind a socket. It stays test code: a real server would be a package of its own.
- `TypeBook` in `records.blood` decodes structures that the server defines. Decoding is pure; `Session.learn_*` asks.
  Definitions are hostile input, too: every structure and field counts against `Limits.max_elements` (`docs/types.md`).
- `message()` (`messages.blood`) is for people, one line without control characters; `Show` is for developers and can hold text from the server.
- `events.blood` makes the filters and reads the events, `alarms.blood` is Part 9 on top: `AlarmBook` is pure, and says itself when it's incomplete.
- `Feed` in `subscription.blood` holds a session's subscriptions, and `Sequencer` (pure) the order of their
  messages. Every sequence number leaves it as a message or as lost.

## Rules that are easy to break

- Continuation points never reach the caller, and every path out of a browse releases them, late
  answers included.
- Null (length -1) and empty are different values; keep them distinct.
- In a `StructureField`, `is_optional` means "may be a subtype" if the structure type is one of the two with subtyped values.
- Numeric ids come from `NodeIds.csv` through codegen, never from memory. Generated files are
  committed, marked as generated, and never edited by hand.
- `priv fn Type.method` is visible only in its own file. Helpers that several files share are free
  functions, such as `advance(mut d, n)`.
- Enforce depth, length, chunk-count and message-size limits while decoding, not afterwards.
- A service fault and a per-item bad StatusCode are different things in the API.
- Never send a password unencrypted. Never lose subscription data silently: each way to lose it has a notice (`docs/phase4.md`).
- A namespace index can mean something else after a restart. Whatever keeps node ids over a new session keeps the URI, too, as `ItemState.homes` does.
- Security failures on receive all give the same error and close the channel; verify the signature
  before looking at the padding.
- In `balaur_experimental_crypto` nothing may branch on a secret or use one as an index. Blood's overflow check on
  `+`, `-` and `*` is a branch too. Run `just check-timing` after a change, and compare with AWS-LC in `interop/client`.
- Unknown certificates are rejected by default. A certificate on its CA's newest revocation list is always refused, and a
  list that can't be used is an error, never ignored (`docs/revocation.md`).
- A package's `caps` have to list everything it `needs`, and dependents pass that on. The workspace doesn't notice when one is missing; `just outside` does.
- Work and memory for what a server sends have a limit and grow no faster than its size: take from a `VecDeque`, not with `remove(0)` from a long list.
- The server answers one request at a time: `ServerChannel` rests after each, and goes on with `.Continue` only while there's room for answers. What a client can make the server keep has to be counted
  somewhere (`limits_tests.blood`), and what it can make it do needs a budget.
- `Poll` refuses an empty interest with EINVAL: deregister instead.
- Closures that capture can't be stored: notifications are pull-based, not callbacks.

## Out of scope

PubSub, historical access, HTTPS/WebSocket transport,
JSON/XML encoding, ECC policies, Basic128Rsa15, Basic256. Leave room, but don't build them.

## Commands

`just check`, `just test`, `just lint`, `just gen`, `just gen-check`, `just vectors`, `just crypto-vectors`, `just check-bindings`, `just check-timing`, `just interop`, `just interop-server`, `just outside`; `just all` is the finish gate.
