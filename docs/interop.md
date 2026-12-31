# Interoperability

Run with `just interop`. All servers run on the same Linux machine, without security.

| Server | Version | Phase | Policy | Last run | Result |
|---|---|---|---|---|---|
| asyncua (Python) | 3.0.1 | 2, 3 | None | 2026-12-31 | passed |
| open62541 (C) | 1.5.11, commit `0efcedd79fde` | 2, 3 | None | 2026-12-31 | passed |
| Eclipse Milo (Java), `milo-server-examples` | 1.1.8 | 2, 3 | None | 2026-12-31 | passed |

## What phase 2 runs

With 8192-byte buffers and a requested token lifetime of 2 s:

1. Hello, Acknowledge, OpenSecureChannel.
2. Two GetEndpoints requests at once, waited for in reverse order.
3. A GetEndpoints request of about 30 KB, in four chunks. The response took several chunks from
   open62541 (60 484 bytes) and Milo (10 953 bytes), and one from asyncua (506 bytes).
4. Read without a session, which has to give a ServiceFault.
5. Requests for 5 s, with 3 renewals on asyncua and open62541. For Milo 48 s, with 1 renewal.
6. CloseSecureChannel, then a second channel.

## What phase 3 runs

After the steps of phase 2, in a session with an anonymous login:

1. GetEndpoints, then open a session and read the server's limits. open62541 is set to low ones: 10
   nodes for Read, 2 for Write, 3 for Browse, 2 for TranslateBrowsePaths, 4 references at a time.
2. Browse everything below Objects twice, the second time two references at a time. Both have to give
   the same: 678 references on asyncua, 135 on open62541, 566 on Milo.
3. Stop a browse after one reference, 300 times, which is more than any of them has continuation
   points. A client changed to release none fails this on asyncua and Milo. open62541 frees old
   points itself, so it can't show a leak.
4. Translate three paths, one of which doesn't exist.
5. Read 30 attributes, 10 of nodes that don't exist, and check both times.
6. Write 6 values, one to a read-only node, read the last one back, then write one of the wrong type.
7. Log in with a password, which the client has to refuse.
8. Do nothing but `poll` for 4.5 s, with a session timeout of 2 s on open62541 and 5 s on the others,
   then read.

The browse example was run against all three.

## What differs between servers

- open62541 answers `Bad_InvalidTimestamp` to a request whose header has no timestamp.
- Milo gave a longer token lifetime than the 2 s asked for: no renewal was due in 5 s, one was in 48 s.
- Writing to a read-only node is `Bad_UserAccessDenied` on Milo and `Bad_NotWritable` on the others.
- For passwords, asyncua offers clear text, Milo wants them encrypted, and open62541 as set up here
  takes none.
- Read without a session is `Bad_UserAccessDenied` on asyncua and `Bad_SessionIdInvalid` on the others.

## Not covered by a real server

Sequence numbers that wrap, abort chunks, Error messages, use of the old token after a renewal,
renewals that fail, and responses that come out of order. These have unit tests with a simulated
server only. The same goes for late and wrong answers in a session. No server disagreed, so nothing
was captured with Wireshark.
