# Phase 4: subscriptions

Blood 0.0.28, Part 4 v1.05: 5.13, 5.14, 6.7, 7.21 and 7.25.

## How it's laid out

| Path | What |
|---|---|
| `balaur/subscription.blood` | subscriptions, monitored items, Publish and Republish, `Session.next_notice` |
| `balaur/sequence.blood` | puts the messages of one subscription in order; pure |
| `balaur/reconnect.blood` | `Session.reconnect` |
| `balaur/toy_subscriptions_tests.blood` | subscriptions of the simulated server, after the state table in 5.14.1.2 |
| `examples/subscribe.blood` | prints changes, and reconnects |

```blood
let key = s.subscribe()?
let made = try s.monitor(key, [balaur.watch(node)])
while true {
    match (try s.next_notice(1000)) {
        .Ok(.Some(notice)) => handle(notice)
        .Ok(.None) => ()
        .Err(_) => { let report = s.reconnect(.Anonymous)?; note(report) }
    }
}
```

## Things to know when using it

- **Nothing runs in the background.** `next_notice` and `poll` receive, acknowledge and keep things
  alive. Between calls the server queues changes: up to `queue_size` for each item, and up to
  `lifetime_count` intervals before it ends the subscription.
- **What can go missing, and how it shows:**

  | What happened | What the caller gets |
  |---|---|
  | The server's queue for an item overflowed | `ItemValue.overflow` |
  | A message is gone, and Republish doesn't have it | `Notice.Lost`, with the numbers |
  | Such a message arrives after all | `Notice.Data` with `late: true` |
  | The server had forgotten the subscription | `Notice.Recreated` |
  | The server ended it | `Notice.Ended` |
  | It can't be created again | `Notice.Ended`, and `Fate.Refused` in the report |
  | An item can't be created again | `Reconnected.dropped` |

- **With `queue_size` 0 or 1 the server drops values without a sign.** That is the standard (7.21). The
  default here is 10. The library also has to believe the server: asyncua 3.0.1 never sets the overflow
  bit, so values that it drops go unnoticed.
- **Handles and `Subscription` stay the same** when a subscription is created anew. Only the server's id
  changes.
- After `Lost` or `Recreated`, read the values to be up to date. After `Recreated` the current values
  also come by themselves.
- If a CreateMonitoredItems request times out, the server may still have created the items. Their values
  come with handles that the caller hasn't seen.

## Decisions

- **`reconnect` is a call, not automatic**, so the caller decides when, and hands over the login again:
  the library doesn't keep passwords. It opens a channel, tries ActivateSession, creates a session only
  if the server refuses that, then transfers, and only then creates anew, as 6.7 says. If it fails, it
  can be called again; nothing is forgotten and nothing is reported twice.
- **Republish before Publish.** After reconnecting, and at every gap, the missing messages are fetched
  first, because new ones could push them out of the server's queue (6.7). A gap is asked for at most
  100 numbers back; what lies before that counts as lost, so a server that jumps ahead can't cause
  millions of requests.
- **Backoff** starts at 0.5 s and doubles up to 30 s, with half of each wait random, for up to 10 attempts.
  The random numbers come from `std.sys.Random`, which the program provides. A refused login, a bad URL
  and the like end it at once.
- **Publish requests:** 3 by default, and always one more than there are subscriptions. If the server
  answers `Bad_TooManyPublishRequests`, the number goes down. A request whose successor has been answered
  counts as lost and is replaced.
- **Silence is an error.** If a subscription says nothing for twice its keep-alive time plus the request
  timeout, `next_notice` fails with `SubscriptionSilent`. Only time spent listening counts.
- **At most `max_notices` (1000) wait for the caller**, roughly: beyond that no Publish request is sent.
  The server's queues then fill up and say so.
- **An acknowledgement is dropped when its subscription is gone**, because a restarted server may give the
  same id to another subscription.
- Messages aren't acknowledged if the server says that it keeps none (5.14.5).
- **A Republish that gets no answer** fails once with a timeout, so that the caller sees the bad
  connection. If it happens again, the message counts as lost.

## Limits of the tests

- **Transfer was never accepted by a real server.** Part 4, 5.14.7 lets a server move the subscription of
  an anonymous user only if the channel is signed, which needs phase 5. With all three the
  subscription was created anew. (Phase 5: Milo accepts it on a secured channel.) Successful transfers are tested with the simulated server only.
- Lost and late messages, and gaps that can't be closed, are simulated as well.

## Left out

- SetMonitoringMode, SetTriggering and events (the latter since 0.4.0, see [events](events.md)). The brief doesn't ask for them. A notification that isn't a
  data change comes out as `Notice.Other`.
- The method ResendData, which 6.7 offers as an alternative to reading the values after a loss: methods
  were out of scope until 0.4.0.
- Durable subscriptions (6.8).

## Open points

- After a security failure 6.7 wants the client to fetch the endpoints again before it reconnects. That
  belongs to phase 5.
- With several subscriptions one that is stuck can only be given up by reconnecting or `unsubscribe`.

## Added later: namespaces after a restart

The index in `ns=2;s=Pump` is a place in the server's NamespaceArray, and a server may number its namespaces anew when it
restarts. Up to 0.2.0 `reconnect` creates subscriptions anew with the old indices, so it can watch another node
without saying so. With asyncua the old id led to another variable after such a restart.

- The session reads the NamespaceArray with its limits, and again with each new session. Everything that is watched keeps
  the URI of its namespace. When it has to be created anew it gets today's index, and `Reconnected.namespaces_changed` says
  if indices mean something else now.
- What was in a namespace that is gone ends up in `dropped`. If the subscription survives on the server, a namespace may also be
  missing for a while.
- Watching a node in a namespace that the session doesn't know reads the list again, because a server may add some.
- If the server doesn't tell its namespaces, `reconnect` uses the old indices and lists the items in `unplaced`. If it told them
  before and doesn't now, `reconnect` fails with `BadResponse`, unless nothing outside namespace 0 is watched.
- Since 0.4.0 the same holds for the `data_encoding` of an item and for everything in a filter for events. Indices in other filters aren't
  moved, such as for a vendor's own aggregate. The standard's are in namespace 0.
- Node ids that the program keeps are its own matter: `Namespaces.moved` translates them, and `Namespaces.parse` and `text_of`
  read and write the form with the URI, `nsu=http://widgets.com/;s=Pump`, which is the one for files.

An id from `register_nodes` has the same trouble, only worse: it belongs to one session (Part 4, 5.9.5). `Session.monitor`
therefore watches the node that it stands for, so that a subscription made anew doesn't take the alias along.
