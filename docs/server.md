# Plan: a server in Blood

**A proposal. Nothing of it is built yet.** The same rules as in [PLAN.md](PLAN.md): one phase at a time, each ends
with `just all` passing, a commit and a report, and then we stop.

Goal: a program in Blood offers its own values over `opc.tcp`, and ordinary OPC UA clients can browse, read, write and
subscribe to them, first unsecured, then with the same RSA policies as the client.

## Where the code goes

| Part | Where | Why |
|---|---|---|
| `ServerChannel`, the server side of the secure channel | `balaur/server_channel.blood` | It needs framing, keys, sealing and wiping, and these are `priv` in `balaur`. Opening them to other packages would make the insides of the security code public |
| Sessions, address space, services, subscriptions, the loop | new package `balaur_server` | Who only needs a client shouldn't get a server. No FFI |
| Example: `serve` | `examples/serve/` | |

`ServerChannel` is pure, like `Channel`: event and time in, actions out. `balaur_server` only uses public names of `balaur`.

The toy server stays what it is: test code that misbehaves on request. It trusts its client too much to grow into this one,
but its message handling shows what is needed, and it stays useful to check the client alone.

## What can be used again

| Exists | For the server |
|---|---|
| Codec, built-in types, limits, status codes | as it is |
| Generated requests and responses of all services that the client uses | as they are: every type has both `encode` and `decode` |
| Frames, sequence numbers, `derive_keys`, `seal_symmetric`, `open_symmetric`, `seal_open` | as they are |
| `open_open` | needs a second way in: it compares with one certificate known before, and a server learns the client's from the message |
| `UaCrypto`, `balaur_awslc.AwsLc` | as they are, including `asymmetric_decrypt` for passwords |
| `Trust`, `balaur_certs.Folder` | `CertificateQuestion` and the check are about servers: host name, server usage. Clients need their own question |
| `Link` | no: it connects, one wire at a time. The server needs listening and many connections |
| `Channel`, `Session`, `Sequencer`, `Feed` | no: they are the client's half |

## Decisions to take

1. **One loop for all connections**, on one thread, with one `std.sys.Poll` for all sockets. Then the whole server is a pure
   state machine that can be tested in virtual time, and needs no locks. The price: a slow answer from the program holds
   everybody up, and there is one core for the cryptography.
2. **The program's values come through a service, `Nodes`**: read, write, call. Closures that capture can't be stored in Blood,
   so there are no callbacks per node. For simple programs there is a ready layer that keeps the values in memory.
3. **Namespace 0 from the official `Opc.Ua.NodeSet2.xml`**, through codegen, but only the part that clients need: the folders, `Server`
   with status and capabilities, and the types. The whole file has about 5,500 nodes and 4 MB. It comes from the same
   pinned commit as the other schemas.
4. **Secure by default.** No unsecured endpoint and no anonymous login unless the program asks for them by name.

## Phases

### S0: check the assumptions

- [ ] One `Poller` with many sockets in 0.0.30, also under `std.sim`; `accept`, and what happens when file descriptors run out
- [ ] Which services, limits and nodes the smallest server profiles demand (Part 7), and which one to aim at
- [ ] How much of the node set is needed, and what it costs to compile
- [ ] What `balaur_certs` has to check in a client's certificate (Part 4, 6.1.3; Part 6, 6.2)
- [ ] `balaur_server` as a workspace member, `CLAUDE.md` adapted: the server is in scope

### S1: channel without security

- [ ] `ServerChannel`: `HEL`, `ACK`, `ERR`, `OPN`, `MSG`, `CLO`; negotiated limits; chunks; tokens given and renewed, with overlap
- [ ] The loop: listening, many connections, time limits for each step, limits for connections in total and per address
- [ ] GetEndpoints and FindServers
- [ ] The client's `Channel` against `ServerChannel` in virtual time, both pure, and a model in `verify.spec`
- [ ] asyncua and open62541 as clients open a channel

### S2: sessions and a server that can be browsed

- [ ] CreateSession, ActivateSession, CloseSession; time-outs; a limit for sessions; anonymous login only if asked for
- [ ] Address space, `Nodes`, namespace 0
- [ ] Browse, BrowseNext, TranslateBrowsePathsToNodeIds, RegisterNodes; continuation points with a limit per session
- [ ] Read and Write with all attributes, index ranges, access levels, status per item
- [ ] Example: `serve`; balaur's own `browse`, `write` and `check` against it
- [ ] Interop with three foreign clients: asyncua, open62541, Milo

### S3: security

- [ ] The three RSA policies, Sign and SignAndEncrypt
- [ ] The client's certificate: a question of its own for `Trust`, the trust list, rejected certificates, revocation
- [ ] The server's proof in CreateSession, the client's in ActivateSession; activating a session on another channel
- [ ] Logins with password and certificate, through a service that the program provides; wrong logins are slowed down
- [ ] The decryption of passwords gives no hint why it failed
- [ ] Interop with all three clients, and with balaur's own

### S4: subscriptions

- [ ] The state machine of Part 4, 5.14.1, pure, checked against a model; keep-alives, lifetimes, priorities
- [ ] Monitored items: sampling, queues with overflow, deadbands, triggering left out at first
- [ ] Publish, Republish, TransferSubscriptions; limits for everything that a client can create
- [ ] balaur's `Feed` against it in virtual time, with broken connections

### S5: hardening, then a release

- [ ] Hostile input like in `hostile_tests.blood`, for every request
- [ ] Load: many clients, slow ones, and ones that never read their answers
- [ ] The UA Compliance Test Tool, if somebody has access to it; it isn't free
- [ ] `docs/audit.md` for the server

Later, if wanted: methods, events and alarms, structures of the program's own, loading a node set from a file.

## What is harder than in the client

- **Everybody can connect.** The client talks to one server that its user chose. The server has to survive whoever reaches its port,
  before any login: half-open connections, channels that are never used, and RSA work that costs the sender nothing.
- **Work for strangers has to be cheap.** A client certificate that isn't trusted is refused before its signature is checked,
  and what is stored about it has a limit.
- **Decrypting with the server's private key at a stranger's request** invites padding oracles and timing attacks.
  AWS-LC does the decryption; errors and their timing in our code have to look the same in every case.

It stays true that Blood is pre-alpha and that nobody has audited this. A server adds more surface than the client did,
so it should stay off networks that aren't trusted.

## Out of scope

PubSub, historical access, HTTPS and WebSocket transport, JSON and XML encoding, ECC policies, Basic128Rsa15, Basic256, redundancy,
a discovery server.
