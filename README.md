# balaur

An OPC UA (IEC 62541) client library in [Blood](https://github.com/anomalyco/blood).
In Romanian folklore a balaur is a many-headed dragon, ridden by those who learned the right words.

> [!WARNING]
> **Not for production or critical infrastructure.** Blood is pre-alpha. This library and the
> crypto bindings it uses are unaudited.

**Status: phase 4 finished.** It opens a session without security, browses, reads, writes,
subscribes, and reconnects. There is no encryption yet, so it refuses to send passwords. See
[docs/PLAN.md](docs/PLAN.md) for the plan, and [phase0](docs/phase0.md), [phase1](docs/phase1.md),
[phase2](docs/phase2.md), [phase3](docs/phase3.md) and [phase4](docs/phase4.md) for what was found on the way.

## Try it

```sh
blood run examples.browse.main -- opc.tcp://localhost:4840
```

It prints the nodes below Objects, three levels deep, with the values of the variables.

```sh
blood run examples.subscribe.main -- opc.tcp://localhost:4840 60 0:Server/0:ServerStatus/0:CurrentTime
```

It prints each change for a minute, and reconnects if the connection breaks.

## Tested with

| Security policy | Server | Version | Result |
|---|---|---|---|
| None | asyncua | 3.0.1 | channel, session, browse, read, write, subscribe, reconnect: passed |
| None | open62541 | 1.5.11 | channel, session, browse, read, write, subscribe, reconnect: passed |
| None | Eclipse Milo | 1.1.8 | channel, session, browse, read, write, subscribe, reconnect: passed |

What exactly was tested: [docs/interop.md](docs/interop.md).

## Development

Needs Blood 0.0.28 (pinned in `workspace.blood`), Clang 16+ and [just](https://just.systems).

```sh
just all    # check, test, lint, and compare the generated files
just gen    # regenerate balaur/ua/ from the official schemas
just interop asyncua   # run against a real server; without a name, against all three
```
