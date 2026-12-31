# Phase 2: transport and secure channel, policy None

Blood 0.0.28, Part 4 and Part 6 v1.05.

## How it's laid out

| Path | What |
|---|---|
| `balaur/frame.blood` | bytes of HEL, ACK, ERR, OPN, MSG and CLO; splitting the stream; sequence number rules |
| `balaur/channel.blood` | the channel as a pure state machine: event and time in, actions out |
| `balaur/link.blood` | `Link`, the byte stream, and its TCP layer |
| `balaur/link_script.blood` | `Link.Script`, which plays a script in tests |
| `balaur/connection.blood` | runs a channel over a `Link` |
| `balaur/crypto.blood` | `UaCrypto`, and the layer that refuses everything |
| `balaur/service.blood` | tells a response from a ServiceFault |
| `balaur/endpoint.blood` | `opc.tcp` URLs |

## Things to know when using it

- **Nothing runs in the background.** The token is renewed only inside `wait`, `poll` or `request`. A
  caller that stays away for a whole token lifetime finds the channel closed with `.TokenExpired`.
- A response that comes after its request timed out isn't dropped: `take_late` gives it.
- A lost or closed connection stays closed. Reconnecting is phase 4.
- Requests need a timestamp in their header; open62541 refuses them otherwise.

## Decisions

- **Every failed check on a received chunk is `.SecurityFailed`** and closes the channel: channel id,
  token id, sequence number, request id, policy URI, header lengths. Part 6, 6.7.7 asks for one error.
- **Renewal starts at 75 % of the lifetime**, counted from when the token was asked for. It has to be
  answered within `open_timeout_ms`, and before the token runs out, or the channel closes.
- **The old token** is accepted until the server uses the new one, and for at most 125 % of its
  lifetime. The client sends with the new one at once.
- Token times use the local monotonic clock. The server's `CreatedAt` is ignored, since its clock may
  be wrong.
- Chunks of two messages may not be mixed. Part 6, 6.7.3 says that a message's chunks are sent
  sequentially.
- The server's limits are checked before anything is sent, so the client never has to abort.
- A response over the client's limits closes the channel, because the server was told those limits.
- A policy other than None is refused twice: by `UaCrypto.check_policy`, and by the channel itself,
  since it can't sign or encrypt yet. A layer that claims support isn't enough.
- A URL with a user name or password in it is refused, because Hello would send it unencrypted.

## Open points

- **LegacySequenceNumbers for policy None.** Part 6 leaves this to Part 7, and that page couldn't be
  reached. It matters for the first number (0 if not legacy) and for when numbers wrap. The client
  starts at 1, as asyncua does, and wraps from UInt32.Max to 0, which both rules allow. It accepts
  either way of wrapping, and any first number. Check this for the RSA policies in phase 5.
- `UaCrypto` was designed without an implementation behind it, so phase 5 may have to change it.

## What was checked

- Frame bytes against Table 74 and against asyncua (`just vectors`).
- The channel's life as a `verify.spec` model, explored in full and compared step by step with the
  real channel, which is fed real bytes. Three deliberately wrong models are noticed.
- Renewal, timeouts and late responses in virtual time, both in the channel and in the connection.
- Damaged, random and cut-up streams never trap, and never make the client hold more than a chunk of
  unread input.
- The TCP layer against a local socket.
- Three real servers: [interop.md](interop.md).

Not checked: speed, IPv6 over a real socket, cancelling a task that waits, and the cases listed at
the end of `interop.md`.
