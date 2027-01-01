# Plan: a server in Blood

**Work in progress; the boxes below say how far it is.** One phase at a time, and each ends with `just all` passing and a
commit. The owner asked on 2027-01-01 for all of them one after another, without stopping in between.

Goal: a program in Blood offers its own values over `opc.tcp`, and ordinary OPC UA clients can browse, read, write and
subscribe to them, first unsecured, then with the same RSA policies as the client.

## Where the code goes

| Part | Where | Why |
|---|---|---|
| `ServerChannel`, the server side of the secure channel | `balaur/server_channel.blood` | It needs framing, keys, sealing and wiping, and these are `priv` in `balaur`. Opening them to other packages would make the insides of the security code public |
| Sessions, address space, services, subscriptions, the loop | new package `balaur_server` | Who only needs a client shouldn't get a server. No FFI |
| Example: `serve` | `examples/serve.blood` | |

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

- [x] One `Poller` with many sockets in 0.0.30, also under `std.sim`; `accept`, and what happens when file descriptors run out
- [x] Which services, limits and nodes the smallest server profiles demand (Part 7), and which one to aim at
- [x] How much of the node set is needed
- [x] What `balaur_certs` has to check in a client's certificate (Part 4, 6.1.3; Part 6, 6.2)
- [x] `CLAUDE.md` adapted: the server is in scope

Found, in a throwaway package with Blood 0.0.30:

- One poller serves 30 sockets, with `Poll.Live` and in `std.sim.NetEnv`. Sockets are linear, so they live in a `Vec.new_linear`.
- Without file descriptors `accept` fails with `Other { code: 24 }`, and the listener stays readable. The loop has to stop
  looking at it for a while, or it spins.
- `std.sys.Net` doesn't tell who connected; only the FFI layer `std.os.Libc` does. So there is no limit per address, only one in total.
- **Profiles** (from the database behind profiles.opcfoundation.org, UACore 1.05). The aim is "Core 2022 Server Facet" with "User Token - User Name Password" and
  "Embedded DataChange Subscription 2022": Browse and BrowseNext, TranslateBrowsePathsToNodeIds, RegisterNodes, Read with index ranges, GetEndpoints, FindServers
  for the server itself, sessions, and the Server object with its capabilities. Write, diagnostics and types are optional there.
  Every complete *profile* from "Nano Embedded Device 2022" up needs an ECC policy, which is out of scope here. So this server can't claim one.
- **Node set:** 5,477 nodes in `Opc.Ua.NodeSet2.xml`. Needed are the folders, the mandatory part of `Server`, and the types that these use with their supertypes: some hundred.
- **Certificates** (table 100): for a client the host name is skipped, and the usage has to be that of a client. The client only ever
  gets `Bad_SecurityChecksFailed` for everything up to the trust list. The URI is only known in CreateSession, so that check comes later.
- Near its limits a server has to close the oldest channel without a session, and the oldest session that was never activated, to
  make room (Part 4, 5.6.2 and 5.7.2). It doesn't refuse new ones.

### S1: channel without security

- [x] `balaur_server` as a workspace member
- [x] `ServerChannel`: `HEL`, `ACK`, `ERR`, `OPN`, `MSG`, `CLO`; negotiated limits; chunks; tokens given and renewed, with overlap
- [x] The loop: listening, many connections, time limits for each step, a limit for connections, and the oldest unused one goes first
- [x] GetEndpoints and FindServers
- [x] The client's `Channel` against `ServerChannel` in virtual time, both pure, and a model in `verify.spec`
- [x] asyncua and open62541 as clients open a channel

Done: `interop/serve.sh` (`just interop-server`) runs the server against balaur's client, asyncua 3.0.1 and open62541 1.5.11. All three open
channels, renew one-second tokens for some seconds, and get endpoints and servers.

- `Server` is pure and numbers its lines itself; `Host` is the loop, and the program owns it: `while !done { host.turn(..)? }`. Between two turns
  the program can do what it likes with the server.
- A client that doesn't take its answers isn't served any more when 1 MiB waits for it, and is given up after 10 s without progress.
- Before closing, the host waits up to one second for the client to close first. Otherwise TCP can destroy the Error message that the client is to read.
- The server goes on *sending* with the old token until the client has used the new one (Part 4, 5.6.2.1). The model in
  `server_channel_tests.blood` has that, too.

### S2: sessions and a server that can be browsed

- [x] CreateSession, ActivateSession, CloseSession; time-outs; a limit for sessions; anonymous login only if asked for
- [x] Address space, `Nodes`, namespace 0
- [x] Browse, BrowseNext, TranslateBrowsePathsToNodeIds, RegisterNodes; continuation points with a limit per session
- [x] Read and Write with all attributes, index ranges, access levels, status per item
- [x] Example: `serve`; balaur's own `browse`, `write` and `check` against it
- [x] Interop with three foreign clients: asyncua, open62541, Milo

Done: `interop/serve.sh` runs balaur's client, asyncua 3.0.1, open62541 1.5.11 and Milo 1.1.8 against `interop/server`. All four open sessions,
browse 3000 nodes in one folder page by page, read and write with types and status codes as the specification has them. asyncua wrote and read a part of a matrix,
and open62541 took its session along to a new channel.

- A program makes an `AddressSpace`, gives it to `Server.new`, and provides the values through `Nodes`, for example with `Nodes.Memory` and `Values.set`.
  See `examples/serve.blood`.
- Namespace 0 is written by codegen as one text, `balaur_server/ns0.blood`, and read when the address space is made.
- Continuation points: 10 per session. Those of earlier requests make room for new ones; within one request the surplus nodes get
  `Bad_NoContinuationPoints`, which Part 4, 7.9 provides for.
- A moved session needs the same user and the same security as before.
- Diagnostics are off: their values are `Bad_NodeIdUnknown`, as Part 5, 6.3.3 allows. `ServerProfileArray` is empty, because nobody has tested the server against a profile.
- **Not there:** the attribute `DataTypeDefinition`. So clients that don't know a structure from the standard can't decode it, balaur's own `browse`
  among them: it shows `ServerStatus` as bytes, and only its parts with their values. Views, and adding nodes as a client, aren't there either.
- No limit for reading one large array beyond the message size: what doesn't fit is answered with `Bad_ResponseTooLarge`.

### S3: security

- [x] The three RSA policies, Sign and SignAndEncrypt
- [x] The client's certificate: a question of its own for `Trust`, the trust list, rejected certificates, revocation
- [x] The server's proof in CreateSession, the client's in ActivateSession; activating a session on another channel
- [x] Logins with password and certificate, through a service that the program provides; wrong logins are slowed down
- [x] The decryption of passwords gives no hint why it failed
- [x] Interop with all three clients, and with balaur's own

Done: `interop/serve.sh` starts a second server with security. balaur's client, asyncua 3.0.1, open62541 1.5.11 and Milo 1.1.8 each opened sessions with all three
policies in both modes, anonymously, with a password and with a user's certificate, and were refused with a wrong password, an unknown user and an unknown
client certificate. A client with a certificate from a CA was refused without a revocation list, let in with a clean one, and refused once the list named it.

- A program provides `UaCrypto`, `Trust` for the clients, and `Users` for the logins, and names in `ServerConfig` what it offers. `Server.new` refuses a
  configuration without any login. See `examples/guarded.blood`.
- The list for users has to be another one than that for clients, or every client's certificate would be a login.
- `CertificateQuestion.role` says whose certificate it is. The same list asks servers for the host and the URI, clients for the URI, and users for neither.
- On a channel without security a password is still encrypted, for the server's key. Who can change what is sent there can still take over the session afterwards.
- **Wrong logins:** the refusal comes after `login_delay_ms`, one second, whatever was wrong. While it waits, other logins on that connection aren't looked at, and
  are refused at once. After five in a row with one user name, a client certificate has to wait for `lockout_ms` before it can try that name again, and after fifty with
  any names, before it can log in at all. Who comes without a certificate can't be told from others: there, as many wrong logins as `max_connections` can wait at
  once, also of clients that hung up, and until one is done no other login without a certificate is looked at. So guessing stays possible, at that rate, and can keep others
  from logging in. Short passwords aren't safe on a server that lets in unsecured channels.
- When another user takes over a session, its subscriptions stay, but what was collected for the one before is thrown away, and marked as lost.
- A client's certificate is checked again at each renewal of the channel, at most `max_lifetime_ms` later. A user's is only checked at the login.
- If the folder for users trusts a CA, every certificate from that CA is a login, those of applications included.
- A broken or wrongly encrypted password is always `Bad_IdentityTokenInvalid`, with the same delay.
- An anonymous session can't move to another channel with mode Sign, because everybody on the way could have read its token (Part 4, 5.7.3.1).
- Asking for anything else before ActivateSession ends the session, as the same section says.
- `Users.password` runs in the server's only thread: a slow password hash holds everybody up.
- **Found on the way:** certificates that `balaur_certs.self_signed` wrote were only meant for clients. `Application.server` makes one for a server.

### S4: subscriptions

- [x] The state machine of Part 4, 5.14.1, pure, checked against a model; keep-alives, lifetimes, priorities
- [x] Monitored items: sampling, queues with overflow, deadbands, triggering left out at first
- [x] Publish, Republish, TransferSubscriptions; limits for everything that a client can create
- [x] balaur's `Feed` against it in virtual time, with broken connections
- [x] Interop with all three clients, and with balaur's own

Done: `interop/serve.sh` has balaur's client, asyncua 3.0.1, open62541 1.5.11 and Milo 1.1.8 watch a variable while it changes. Each got every change, in order.
balaur's client also stayed away until its session had ended, and took the subscription over with the values from that time.

- `publisher.blood` is the state table, `items.blood` looks at values and keeps them, `subscriptions.blood` makes the messages and answers Publish requests.
  The conformance test compares the table with a shorter model in every state that can be reached.
- The server looks at values, and nothing tells it about changes: what changes twice between two looks is seen once. `min_sampling_ms` is 50, and a program's
  `Nodes.read` runs that often for each item, in the server's only thread.
- **Values are lost only in two places, and both are marked:** in an item's queue, when it's full or the subscription has more than `max_queued_bytes` waiting, with
  the overflow bit; and messages that were sent but not acknowledged, of which at least the last one and at most twice `max_publish_requests` are kept. The client sees a gap
  in the numbers, and gets `Bad_MessageNotAvailable`. As the specification wants it, a queue of one isn't marked.
- A value that doesn't fit into any message that the client takes arrives as the status `Bad_ResponseTooLarge`, so that it doesn't hold up the others.
- Subscriptions outlive their session until their lifetime ends, at most `max_lifetime_ms`. Only the same user can take one over. Anonymous clients need
  the same certificate for that, so without security they can't, and balaur's client creates a new one.
- **Not there:** triggering (SetTriggering gets `Bad_ServiceUnsupported`), deadbands in percent. Events came with S7.
- **Found on the way:** a client's `maxResponseMessageSize` was stored but not applied. Now a longer response becomes `Bad_ResponseTooLarge`.

### S5: hardening, then a release

- [x] Hostile input like in `hostile_tests.blood`, for every request
- [x] Load: many clients, slow ones, and ones that never read their answers
- [ ] The UA Compliance Test Tool, if somebody has access to it; it isn't free
- [x] `docs/audit.md` for the server

Done, except for the Compliance Test Tool, which nobody here has. So whether the server conforms is only known as far as the tests and the four foreign clients go.

- `balaur_server/hostile_tests.blood` sends each of the 25 requests cut short at every byte, then 6,000 damaged ones, and checks after each that what the server keeps is
  within its limits. That found a response limit that was taken from the wrong session.
- Two reviews by AI models, one of logins and trust and one of the network side, found 23 defects, none of them a trap. They're in [audit.md](audit.md), and
  `review_tests.blood` and `limits_tests.blood` have the tests.
- While these were fixed, a test with real sockets showed that the server ended when it had no file descriptors left. `interop/clients/descriptors.py` tries that now.
- `interop/clients/load.py`: 60 clients with 12,000 items that change five times a second, 300 connections that say nothing, and 10 clients that ask for 800 MB and read nothing. Others
  waited about 10, 1 and 300 ms at most, and the server had less than 40 MB whenever it was measured. That was on one machine, over the loopback.
- Requests are worked off one at a time, and only as long as no more than 256 KiB of answers come out of one turn and no more than `max_unsent` wait. `Server.is_behind` and `resume` are for programs
  with a loop of their own.
- Values have a budget: an item whose value has no room in `max_value_bytes` or `max_all_bytes` gets `Bad_OutOfMemory` and is tried again at each look. Beyond 16 MB of values in
  one turn the others have to wait for 50 ms, so with many large values sampling gets slower than asked for.

### S6: methods (0.6.0)

- [x] Nodes for methods, with their arguments; Call with all checks; rights for each user
- [x] The example `serve` has a method, and balaur's own `call` uses it
- [x] Interop with all three clients, and with balaur's own

`AddressSpace.method` adds a method below an object or an object type, and a layer for the service `Methods` does the work. See `TankMethods` in `examples/serve.blood`.

- **The server checks first:** that the object or its type has the method, that it's executable, that `Methods.allows` lets the user call it, and that the arguments have the declared
  number and types. The program only has to look at their values, and says with `MethodError.Arguments` which one won't do.
- It checks the outputs, too. If they aren't what was declared, the client gets `Bad_InternalError`, **although the method has run**.
- **A method runs in the server's only thread**, so everybody waits until it's done. What takes long should be started by the method, with its progress in a variable. There is no
  way to answer later. `max_calls`, 100, limits the calls in one request.
- The client always gets to know what has run: if the response has no room for all statuses, nothing runs, and if the outputs of one method have no room, only that one gets
  `Bad_ResponseTooLarge`. The exception is a connection that breaks.
- If the client names the type's method, but the object has one of its own with the same name, that one runs, with its own rights.
- **Not there:** optional arguments (HasOptionalInputArgumentDescription), diagnostic texts, and the standard's own methods on the Server object, such as GetMonitoredItems.

### S7: events and alarms (0.7.0)

- [x] Events from the program, with filters, through all objects above their source
- [x] Alarms: acknowledge, confirm, comment, switch off and on, and ConditionRefresh
- [x] The example `serve` has both, and balaur's own `alarms` shows them
- [x] Interop with all three clients, and with balaur's own

```blood
s.event_source(tank, level)?              // who watches the tank gets the events of its level
server.report(now, Event { event_type, source: level, message: "..", severity: 100 })?
server.add_alarm(now, AlarmInfo { condition, name: "High", alarm_type, source: level })?
server.set_alarm(now, condition, AlarmChange { active: true, severity: 600, message: ".." })?
```

- **The program's loop reports, between two calls of `Host.turn`.** A method runs in the middle of the server and can't reach it, so it leaves a note for the loop, like
  `Pending` in `interop/server/main.blood`.
- `set_alarm` may be called as often as the program likes: it makes an event only if something has changed. Give a limit two thresholds, or a value close to it raises the
  alarm again and again. `AddressSpace.event_type` makes event types of the program's own, with fields.
- An object reports events if it's the Server, or if `event_source` has made it one; others get `Bad_NotSupported`. `Nodes.hears` decides which user gets the events of which source, and
  `Methods.handles` who may acknowledge and so on. By default everybody hears everything and may do all but switch an alarm off and on.
- Filters can use all comparisons, `Like`, `Between`, `InList`, `OfType`, `And`, `Or` and `Not`. **`Cast`, `BitwiseAnd` and `BitwiseOr` are missing**, though the specification allows them
  for events; they get `Bad_FilterOperatorUnsupported`. A filter has limits: `max_filter_elements`, 16 KiB, and a number of steps for each event.
- **Events are lost only in an item's queue, and that is marked** with an event of the type EventQueueOverflowEventType. If a condition's event was among them, a RefreshRequired follows.
- ConditionRefresh fills at most half of a queue at a time and goes on when the client has taken that, so it doesn't push out what is new.
- Only a condition's newest event can be acknowledged, confirmed or commented on; an older one gets `Bad_EventIdUnknown`.
- Fields that the standard calls mandatory, but that the program doesn't give in `fields`, such as the limits of a limit alarm, are null.
- **Different from the standard:** ClientUserId is `certificate` and the thumbprint for users with a certificate. It should be the subject's name, which the server can't read without a
  parser for certificates.
- **Not there:** branches, which would keep an older state that nobody has acknowledged; shelving, suppressing and silencing; audit events; conditions as nodes to browse; a history.
  **The state of alarms is gone when the program ends.** One that is active is reported anew after the start, and has to be acknowledged again.

Later, if wanted: structures of the program's own, loading a node set from a file.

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
