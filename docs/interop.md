# Interoperability

Run with `just interop`. All servers run on the same Linux machine, without security.

| Server | Version | Phase | Policy | Last run | Result |
|---|---|---|---|---|---|
| asyncua (Python) | 3.0.1 | 2 | None | 2026-12-31 | passed |
| open62541 (C) | 1.5.11, commit `0efcedd79fde` | 2 | None | 2026-12-31 | passed |
| Eclipse Milo (Java), `milo-server-examples` | 1.1.8 | 2 | None | 2026-12-31 | passed |

## What phase 2 runs

With 8192-byte buffers and a requested token lifetime of 2 s:

1. Hello, Acknowledge, OpenSecureChannel.
2. Two GetEndpoints requests at once, waited for in reverse order.
3. A GetEndpoints request of about 30 KB, in four chunks. The response took several chunks from
   open62541 (60 484 bytes) and Milo (10 953 bytes), and one from asyncua (506 bytes).
4. Read without a session, which has to give a ServiceFault.
5. Requests for 5 s, with 3 renewals on asyncua and open62541. For Milo 48 s, with 1 renewal.
6. CloseSecureChannel, then a second channel.

## What differs between servers

- open62541 answers `Bad_InvalidTimestamp` to a request whose header has no timestamp.
- Milo gave a longer token lifetime than the 2 s asked for: no renewal was due in 5 s, one was in 48 s.
- Read without a session is `Bad_UserAccessDenied` on asyncua and `Bad_SessionIdInvalid` on the others.

## Not covered by a real server

Sequence numbers that wrap, abort chunks, Error messages, use of the old token after a renewal,
renewals that fail, and responses that come out of order. These have unit tests with a simulated
server only. No server disagreed, so nothing was captured with Wireshark.
