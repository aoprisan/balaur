# Interoperability

Run with `just interop`. All servers run on the same Linux machine. The channel's part
runs next to the others, and the restarts come last.

| Server | Version | Phase | Policy | Last run | Result |
|---|---|---|---|---|---|
| asyncua (Python) | 3.0.1 | all | None, and all three with both modes | 2027-01-01 | passed |
| open62541 (C) | 1.5.11, commit `0efcedd79fde` | all | None, and all three with both modes | 2027-01-01 | passed |
| Eclipse Milo (Java), `milo-server-examples` | 1.1.8 | all | None, `Basic256Sha256` with SignAndEncrypt | 2027-01-01 | passed |

Phase 6 ran everything secured once more with `BALAUR_CRYPTO=experimental`, on the same day and with the same results.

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
   the same: 678 references on asyncua, 135 on open62541, 566 or 622 on Milo, which
   adds nodes in the first seconds after its start.
3. Stop a browse after one reference, 300 times, which is more than any of them has continuation
   points. A client changed to release none fails this on asyncua and Milo. open62541 frees old
   points itself, so it can't show a leak.
4. Translate three paths, one of which doesn't exist.
5. Read 30 attributes, 10 of nodes that don't exist, and check both times.
6. Write 6 values, one to a read-only node, read the last one back, then write one of the wrong type.
7. Log in with a password, which the client has to refuse.
8. Do nothing but `poll` for 4.5 s, with a session timeout of 2 s on open62541 and 5 s on the others,
   then read.

9. Read every structure below Objects, learn the types, and write each again from its fields: the bytes have to be the
   same. Then change a field of a structure that only this server knows, and read it back. See [types](types.md).
10. `find_servers`: open62541 and Milo name only themselves. asyncua also names a second server that registered with it, and
    balaur opened a session at the address it gave. A discovery server of its own, such as the LDS, wasn't tried.
11. Register three nodes, read and write by the new ids, and give them back. All three gave the same ids as they got, so
    that other ids work too is known only from balaur's own test server.
12. Two elements of an array: write them, read them, one alone, and a range whose end is too high. A range beyond the
    end is `BadIndexRangeNoData` on all three.

The browse and write examples were run against all three.

## Methods, events and alarms (0.4.0)

In one session, next to all the rest (`interop/client/events.blood`):

1. Call a method, compare the result and the declared arguments, then call it without arguments and with wrong ones.
2. Watch the events of the Server object from a severity of 500 up, leaving out conditions, and make events of 100, 700, 499 and 500:
   only 700 and 500 may arrive. Milo's example server gives all its events the severity 2, so there it's only a test that some arrive.
3. asyncua and open62541: refresh without alarms, start one, learn of it again from another refresh, end it. On open62541
   also acknowledge it with a comment, acknowledge the old state again, which has to fail, and confirm.

asyncua has no methods for acknowledging, and its condition is of ConditionType itself, see below. Milo's example server has no conditions. The examples
`call`, `alarms` and `check` were run against all three. open62541 is built with its full namespace 0 and its
support for alarms, which it calls experimental.

## Events and alarms of balaur's server

`just interop-server`, next to everything else that it runs. The server has one object that reports events, an event type of its own and one alarm.

1. balaur's client does the same as with open62541 above.
2. asyncua reads the fields of the event type from the server's nodes and watches only that type, then makes 30 events for a queue of 10: one of the 11 that arrive says that
   others were lost. Then it refreshes, acknowledges and confirms the alarm.
3. open62541 filters by severity and with `Like`. Acknowledging twice is refused.
4. Milo sees the same event of the alarm again in a refresh, between its start and its end.

## What phase 4 runs

One session writes a variable, another watches it, with an interval of 100 ms:

1. Five changes, one after the other, then three seconds without any.
2. Three changes while nobody listens, then `reconnect`. The session has to be the same, the first message
   has to come by Republish, and no value may be missing.
3. Publishing off and on, new settings, and a second subscription with an item that doesn't exist. One item is paused while
   its value changes three times: then only the newest value arrives.
   Milo sometimes sent its last sample from before the pause once more, and then the newest.
4. Ten changes in one interval with a queue of three. open62541 marked the overflow.
5. Six changes with an absolute deadband of 5, of which only the three larger ones may arrive. On
   open62541 also five percent of a variable with a range from 0 to 200, where 10, 18, 21, 30, 32 becomes 10, 21, 32.
6. Changes for 9 s without a sign of life from the watching session, longer than its timeout, then
   `reconnect`. The session was gone on all three, and the subscription couldn't be transferred, so it was
   created anew. asyncua's source shows that it refuses anonymous users. For the other two it isn't known
   whether they refused or had already deleted the subscription.
7. The server is killed and started again: `reconnect` needed several attempts and created the
   subscription anew.

## What phase 5 runs

First, for keys of 2048, 3072 and 4096 bits, `openssl` checks what the library made, and the other way round.
Then, with a client key of 3072 bits, a certificate made by the library, and only that on the servers'
lists. The servers' keys have 2048 bits, open62541's 4096.

1. An unknown server is refused. Its certificate is moved from `rejected` to `trusted`.
2. For each policy and mode that the server offers: log in, anonymous and with a password, then write and
   read 2000 values at a time, with new keys every 1.5 s where the server allows it.
3. A wrong password, another application URI than in the certificate (all three refuse it), and an encrypted
   password on a channel without security (all three accept it).
4. Reading structures and writing them again, and then all of phase 4, encrypted and with a password. After the session had ended, **Milo transferred the
   subscription** and no value was missing. open62541's source refuses a transfer once the old session
   is gone. For asyncua it isn't known why it didn't.
5. The restart, encrypted.
   Then, on asyncua, a restart after which the watched node's namespace has the index 3 instead of 2, and another
   node with another value has the old id. `reconnect` followed the right one.
6. Log in with a user's certificate, with each policy that the server offers, and once more after `reconnect`. All
   three accept it, also on a channel without security. asyncua and open62541 refuse a user that they don't know;
   Milo's example server takes everybody.

`examples/secure.blood` was run against open62541, with a certificate from the library and one from `openssl`.

## What differs between servers

- **asyncua's `OfType` doesn't know subtypes**: only an event of exactly this type passes. So `watch_alarms` sees no AlarmConditionType there.
- asyncua can't answer a select clause whose path is null instead of empty, and only offers ConditionRefresh if the program sets
  `bind_condition_methods`. Without it the answer is `BadNothingToDo`.
- **open62541 1.5.11 silently ignores a comment without a language.** Its events after an acknowledgement have no Time.
- Too few arguments of a method are `BadArgumentsMissing` on all three. Two texts instead of numbers are `BadInvalidArgument` on asyncua and
  open62541. Milo's method takes one number, and two texts are `BadTooManyArguments`.
- **asyncua doesn't describe the standard's own structures**, such as `Argument` or `ServerStatusDataType`: they have
  no DataTypeDefinition there. `x.decode_as<balaur.ua.Argument>(..)` reads those. open62541 and Milo describe them.
- open62541 makes no node for the encoding of a type that an application adds, so only `learn_variables` finds that type.
- **A percent deadband needs a variable with an `EURange`, and asyncua doesn't say so**: it accepts the filter for
  any variable with `Good`. open62541 answers `BadMonitoredItemFilterUnsupported`.
- **asyncua doesn't mark a queue overflow**: it kept 3 of 10 values and never sets the bit. Its source
  has no trace of it. Milo chose to sample once a second, so it saw one value and nothing overflowed.
- **open62541 1.5.11 crashes when a client reads the diagnostics of a subscription whose session has ended.**
  `fillSubscriptionDiagnostics` follows the pointer to the session, which is null then. The interop client leaves those
  nodes out.
- open62541 answers `Bad_InvalidTimestamp` to a request whose header has no timestamp.
- Milo gave a longer token lifetime than the 2 s asked for: no renewal was due in 5 s, one was in 48 s.
- Writing to a read-only node is `Bad_UserAccessDenied` on Milo and `Bad_NotWritable` on the others.
- On a channel without security all three want passwords encrypted. Only open62541 leaves its certificate
  out of the CreateSession response there.
- Read without a session is `Bad_UserAccessDenied` on asyncua and `Bad_SessionIdInvalid` on the others.

## Not covered by a real server

Sequence numbers that wrap, abort chunks, Error messages, use of the old token after a renewal,
renewals that fail, and responses that come out of order. The same goes for late and wrong answers in a
session, and for lost and late notifications. All of these are tested with balaur's own test server: in
memory, and since 2027-01-01 over TCP too. No server disagreed, so nothing was captured with Wireshark.

## The test server

`balaur/toy_server_tests.blood` can misbehave on request, and `balaur/toy_socket_tests.blood` puts it behind a
socket on this machine. It's test code: it isn't part of the library, knows no names, has no Objects folder
and serves one connection at a time, over TCP only without security.

- `just test` runs balaur against it over TCP, with the faults above. Some runs split the server's bytes
  into pieces of 1 or 7.
- `interop/run.sh simulator` runs asyncua against it, to find mistakes that the client and its test server
  share: endpoints, reading, writing, continuation points, and a subscription for 4 s without a gap, while
  tokens are renewed, the old one is used a little longer and the sequence numbers wrap. In the end the server
  checks that all continuation points were released and messages acknowledged.

It found one on the first day: the test server left `CreatedAt` in its security tokens empty. balaur doesn't
use that field, but asyncua does, and ended the connection after the first renewal.

## Revocation lists

asyncua and open62541 run once more with a certificate that `openssl` issued from a CA. The client trusts only
the CA. Milo makes its own certificate, so it doesn't take part.

1. Without a list the server is refused.
2. With a list that doesn't name the server, the client logs in and looks up a node.
3. With a list that names it, it is refused, also without `Strictness.revocation`.

Last run: 2027-01-01, passed.
