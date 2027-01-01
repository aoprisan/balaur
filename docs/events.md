# Events and alarms

This is about the client. How a server makes them: S7 in [server.md](server.md).

## Events

Events arrive like values: an item in a subscription asks for them, and `next_notice` gives them as `Notice.Events`.

```blood
let fields = [balaur.event_field("Severity")?, balaur.event_field("Message")?]
let severe: balaur.EventTest = .Compare { field: fields[0].clone(), operator: .GreaterThanOrEqual, value: .UInt16(500) }
let server = balaur.NodeId.numeric(0, balaur.ids.SERVER)
let made = s.monitor(key, [balaur.watch_events(server, fields, severe)?])
```

- The Server object reports the events of the whole server. Other objects report those below them, if they report any.
- `ServerEvent.fields` has one value for each field that was asked for, in the same order, and `EventType` at the end if it wasn't among them.
  `.Empty` means that the event has no such field, a `.StatusCode` that its value isn't available.
- `EventTest` can combine tests with `All`, `Any` and `Not`. `All([])` lets everything through.
- **If the server's queue was full, an event with `overflow` takes the place of the lost ones.** `watch_events` asks for a queue of 1000;
  the server may give less, see `Monitored.queue_size`.
- After a restart of the server, node ids and names in the filter follow the namespaces, as the nodes do. If one of the namespaces is gone,
  the item is in `Reconnected.dropped`.

## Alarms and conditions

A condition has a state, and each change of it is an event. So to know what is wrong *now*, a client has to ask once for everything, and
then follow the changes (Part 9, 5.5.7):

```blood
let key = s.subscribe()?
s.monitor(key, [balaur.watch_alarms(server)?])
s.refresh_conditions(key)?
let book = balaur.AlarmBook.new()
// for each event in each Notice.Events:
match book.take(e) { .RefreshNeeded => { s.refresh_conditions(key)? } .. }
```

`book.alarms()` is what needs attention, the worst first. **While `book.is_incomplete()` the list may lack something.** That is so until the first
refresh has ended, and again when the server lost events or says that a refresh is needed. The book doesn't see the connection, so call
`mark_incomplete` and refresh again after `Notice.Lost` and `Notice.Recreated`. `examples/alarms.blood` does all of that.
An event that comes late (`ServerEvent.late`) never replaces a newer state, and makes the book incomplete by itself.

- `acknowledge`, `confirm` and `add_comment` are about one *state* of a condition. If it has changed since, the server answers `BadEventIdUnknown`
  or the like, and the newest `Alarm` has to be looked at first. That's on purpose.
- Give comments a language. One server drops them otherwise.
- `retain: false` means that nobody needs to look at it any more. `active: false` isn't the same: an alarm that is over can still wait to be acknowledged.
- A missing `Retain` counts as true: rather show too much. An event without an id, a time or the condition's node is `AlarmEvent.Other`.
- `ConditionRefresh` is for the whole subscription. Other items for events in it get the conditions once more, too.

Enabling, disabling and shelving have no functions of their own. They're methods of the condition: `Session.call_method`.

**Don't rely on this for safety.** An alarm on a screen that comes over a network and through this library isn't a protective
function, and the library is unaudited.
