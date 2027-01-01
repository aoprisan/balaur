# For a security audit

What `balaur` promises, where the code for it is, how to check it, and what is known to be missing.

**Nobody independent has audited this library.** The reviews below were done by AI models, and so was much of the code. They found
real defects, but they don't replace an audit. Blood is a young language, and its own cryptography and its `tls` package
are unaudited, too. Don't rely on this for anything critical before that has changed.

## What it defends against

| Who | What they can do | What should hold |
|---|---|---|
| Somebody on the network, secured channel | read, change, drop, repeat and reorder everything | nothing is read or changed unnoticed; passwords and keys stay secret; no weaker policy than the caller asked for |
| Somebody on the network, no security | the same | no trap and no endless work; passwords never go out in clear; nothing else |
| A server that isn't trusted | answer the question for endpoints, and send any certificate | it gets nothing but that question |
| A trusted server that turned hostile | send anything that the protocol allows, or not | no trap, no memory beyond `Limits`, no endless work; lost data is reported |

The server in `balaur_server` has others to fear:

| Who | What they can do | What should hold |
|---|---|---|
| Anybody who reaches the port | connect, send anything, send nothing, never read, all of it many times | no trap; time and memory within the limits of `ServerConfig` and `HostConfig`; others are still served |
| A client whose certificate isn't trusted | the same, and a signed OPN | no work with the private key for it before its certificate is accepted |
| A client without a login, or with the login of another user | open channels, guess, try the sessions and subscriptions of others | nothing of theirs; guesses are slowed down; no hint why a login failed |
| A user who is logged in | everything that the protocol allows | only what `Nodes` and the access levels allow; limits for sessions, subscriptions, items and queues |

Out of scope: whoever can write to the trust folder or the program's memory, other programs of the same user, traffic
analysis, and a server that lies in its values. Also enough computers to use up the network or all `max_connections`.

## Scope

| Part | Lines to look at first | Why |
|---|---|---|
| Secured chunks, key derivation | `balaur/secure.blood` | order of decrypting, verifying and padding |
| The channel's life | `balaur/channel.blood` | sequence numbers, tokens, renewal, limits |
| Decoding | `balaur/codec.blood`, `builtin.blood`, `variant.blood`, `frame.blood`, `records.blood` | every byte comes from the network |
| Session and logins | `balaur/session.blood`, `reconnect.blood` | endpoint comparison, server's proof, passwords, which server it is |
| Certificates and revocation | `balaur_certs/check.blood`, `certificate.blood`, `revocation.blood`, `folder.blood` | whom to trust |
| AWS-LC | `balaur_awslc/` | the only FFI: lengths, return codes, freeing |
| Subscriptions | `balaur/sequence.blood`, `subscription.blood` | nothing lost without a notice |
| The server's channel | `balaur/server_channel.blood`, `proofs.blood` | the order of trusting, decrypting and verifying; tokens; what a stranger can cost |
| The server's sessions and logins | `balaur_server/session.blood`, `users.blood`, `handle.blood` | tokens, moving to another channel, delays and lockout |
| The server's services | `balaur_server/access.blood`, `browse.blood`, `methods.blood`, `items.blood`, `subscriptions.blood`, `filter.blood`, `events.blood`, `conditions.blood` | access rights, limits, lost values |
| The server's loop | `balaur_server/host.blood` | one thread for everybody: whoever holds it up holds up all |

`balaur_experimental_crypto` isn't meant to be used and needs no audit. `codegen/` only matters for its output,
`balaur/ua/`. AWS-LC itself, Blood's compiler, `std` and `tls` are trusted here, and would need audits of their own.
The library parses certificates with `tls.DerReader`, checks their signatures with `tls.rsa_pkcs1_verify`, and uses
SHA-2 and HMAC from `std.crypto`.

## What should always hold

1. Malformed input ends in a typed error. No trap, and no allocation from a length that wasn't checked.
2. Depth, lengths, elements, chunks and message size are limited while decoding, also inside of notifications.
3. A received chunk is decrypted, its signature compared in constant time, and only then its padding looked at. Every failure
   is the same `SecurityFailed`, and closes the channel.
4. An OPN answer has to be signed by the certificate that was trusted, for this client's certificate, policy and request.
5. Nothing falls back to a weaker policy or mode. The endpoint list from before the channel is compared with the signed one.
6. A password goes out encrypted or not at all.
7. A certificate that isn't on the trust list is refused. `Trust.Nobody` and `UaCrypto.Unsupported` are the defaults.
8. A certificate on its CA's newest list is refused, whatever `Strictness` says. A list that can't be used is an error.
9. `reconnect` only goes back to the server with the same application URI.
10. Every sequence number of a subscription comes out as a message or as lost.
11. No secret in errors, logs or `Show`.

And for the server:

12. Every request gets an answer, a fault or the end of its connection, and none of them a trap.
13. Only an active session on its own channel gets at nodes, and only with a login that the configuration offers.
14. Everything that a client can make has a limit: connections, sessions, nodes in a request, continuation points, subscriptions, items,
    queues, bytes that wait, Publish requests, messages to send again, and late answers.
15. A value that is dropped from a queue leaves the overflow bit behind, and a message that is dropped a gap in the numbers.
    An event that is dropped leaves an EventQueueOverflowEventType.
16. A refused login doesn't say whether the user exists. It comes after the same delay whatever was wrong. Only a login that can't be read has another code.
17. A user gets events only from sources that `Nodes.hears` allows, also in a refresh. A filter costs a limited number of steps for each event.

## Checking it

`just all` needs Blood in the version of `workspace.blood`, Python and Clang; `just interop` more, see [interop.md](interop.md).

| Command | What it shows |
|---|---|
| `just all` | all tests, lint, generated code, and the C declarations against AWS-LC's headers |
| `just vectors`, `just crypto-vectors` | the test vectors come from asyncua, NIST and Wycheproof |
| `just interop` | asyncua, open62541 and Milo as servers, asyncua as a client of the test server, openssl for keys |
| `just interop-server` | balaur's client, asyncua, open62541 and Milo as clients of the server, and the load test `interop/clients/load.py`, and a server that runs out of files |
| `just check-timing` | looks for timing leaks in the experimental cryptography only |

`hostile_tests.blood` feeds damaged and random bytes to the decoders, `channel_model_tests.blood` compares the channel with a model in
every reachable state, and the files `review_tests.blood` and `limits_tests.blood` have the findings below. For the server it's the same: `server_channel_tests.blood` and `publisher_tests.blood` have models,
and `balaur_server/hostile_tests.blood` sends every request cut short at every byte, and thousands of damaged ones, and looks at what the server keeps after each.
There's no fuzzing with coverage yet.

## Reviews before 0.4.0

Three, independent of each other, by AI models that only had the code: of the network side, of cryptography and trust, and of everything.
All findings were checked against the code. Nothing critical was found. Fixed, each with a test unless noted:

| Severity | What was wrong |
|---|---|
| high | One message that the server couldn't send again, or that was over the limit, blocked a subscription and `reconnect` for good |
| high | A server that refused every Publish request was asked again at once, without end and without an error; answers that never came used up the channel |
| high | Notices, continuation points and releases took time by the square of what the server sent |
| medium | A revocation list with an unsupported or wrong signature was ignored, and with it perhaps the entry for the server |
| medium | `reconnect` accepted another trusted server in place of the first one. New: `SessionConfig.server_uri`, for the first connection as well |
| medium | The session's limits didn't count inside of notifications |
| medium | `AlarmBook` remembered any number of refreshes, and took an event that came late for the newest state |
| low | Files in `crl` that were cut short to nothing, or had lost their header, were ignored |
| low | Copies of passwords, nonces and keys weren't wiped. For a generated private key a search of the process's memory shows the difference; the others were only read |
| low | A URL with other letters in the wrong place trapped; comparing endpoints took time by their square |
| low | After a `reconnect` that broke off, a new subscription could have the id of an old one; a new token could have the id of the previous one |
| low | One character that changes the direction of text got into messages for people |

## Reviews of the server, before 0.5.0

Two, by AI models that only had the code and this file: of logins, trust and cryptography, and of the network side as a hostile client. Each finding came with a test that showed it. Fixed, each with a
test unless noted:

| Severity | What was wrong |
|---|---|
| high | When another user took over a session, its subscriptions went on with the rights of the one before |
| high | A closed connection that still read a little could stay for ever, outside of every limit |
| high | The limit for unsent bytes was only looked at between portions of 64 KiB, and the requests in one could bring hundreds of MB of answers |
| high | The last value of every monitored item was kept without being counted, and an empty queue always took one more |
| high | A Read built all of its answer before it was found too long |
| high | An index range could have any number of zeros in front, and was kept and parsed at every look |
| high | Without file descriptors left the server ended. Found by a test, not by the reviews |
| medium | The lockout after wrong logins could be avoided with other certificates behind one's own, or by logging in as oneself in between |
| medium | The delay after a wrong login could be avoided by hanging up |
| medium | The lockout never ended for a client that kept trying |
| medium | The client's certificate wasn't checked again when the channel was renewed |
| medium | Waiting Publish requests kept everything that came in their header |
| medium | Subscriptions that nobody could take over, and anonymous sessions without a connection, kept others out for up to an hour |
| medium | A subscription that was taken over while it was late didn't get the Publish requests that were waiting |
| low | One OPN message could cost about 250 operations with the private key |
| low | All revocation lists were read before it was known whether the certificate is trusted |
| low | The code of a refused user certificate told whether it's known |
| low | Copies of the client's nonce and of answers weren't wiped. Only read, not tested |
| low | A ByteString was refused for an array of Byte; a path whose last name was missing matched everything; releasing continuation points gave results |
| low | One value that can't be encoded took a whole message with it; a message without values used up a number |
| low | Following paths had a limit for their steps, but not for the references looked at. Without a test |

## Known limits

- **Hash collisions.** Blood's `Map` has no secret, and some have keys from the server: conditions (at most 10,000), namespaces
  (at most 65,536) and type definitions (within `Limits.max_elements`). A hostile server can make these slow, within those numbers.
- **The first connection.** With `Strictness { host: false }` and without `SessionConfig.server_uri`, any trusted server can
  answer in the place of another.
- **No security, but a login with a certificate or an encrypted password.** Somebody in the middle can pass on the real server's nonce and use the
  login for a session of their own. That's how the protocol is; only a secured channel helps.
- **`rejected` holds 100 files.** Anybody who can answer in the place of a server can fill it. Then new ones are refused, too, but not saved.
- **Secrets in memory.** The private key stays as long as the `AwsLc` layer, and a password as long as its `Password`. `Identity.self_signed`
  leaves a copy of the key. Encoding a login on an encrypted channel without a policy of its own can leave parts of the password where
  buffers grew. Blood has no way to lock memory.
- **Late answers.** If `max_in_flight` requests all wait for answers that never came, the oldest is forgotten. If its answer comes after all,
  the channel closes, and `reconnect` is needed.
- **An OPN answer between the chunks of another message** closes the channel.
- Resolving a host name has no time limit of its own.

Of the server:

- **One thread.** A service of the program, such as `Nodes.read`, that takes long holds up everybody.
- **Guessing without a certificate.** Such clients can't be told apart, so their wrong logins share `max_connections` places for `login_delay_ms` each. Guessing goes on at that
  rate, and whoever does it can keep others without a certificate from logging in.
- **Limits are shared.** One client can use up the connections, the sessions, with several connections, or `max_all_items` and `max_all_bytes`, and others are refused for that time.
  Only a firewall, or `securities` without `unsecured`, decides who can try.
- **A user's certificate** is checked at the login and not again while the session lasts.
- **Session tokens** aren't wiped everywhere: the encoder's copies for CreateSession stay until the memory is used again.
- **Sums of times.** Nothing measures whether a wrong user name takes as long to refuse as a wrong password. That's up to the program's `Users`, and the delay only hides it in part.

## Never tested

The UA Compliance Test Tool, real devices, the server over days or over a real network, revocation lists from a real CA product, macOS, and timing on real hardware.
