# balaur

An OPC UA (IEC 62541) client library in [Blood](https://github.com/anomalyco/blood).
In Romanian folklore a balaur is a many-headed dragon, ridden by those who learned the right words.

> [!WARNING]
> **Not for production or critical infrastructure.** Blood is pre-alpha. This library and the
> crypto bindings it uses are unaudited.

**Status: phase 2 finished.** It opens a secure channel without security, keeps it alive, and
exchanges messages. There are no sessions yet, so it can't browse, read or write. See
[docs/PLAN.md](docs/PLAN.md) for the plan, and [phase0](docs/phase0.md), [phase1](docs/phase1.md) and
[phase2](docs/phase2.md) for what was found on the way.

## Tested with

| Security policy | Server | Version | Result |
|---|---|---|---|
| None | asyncua | 3.0.1 | channel only: passed |
| None | open62541 | 1.5.11 | channel only: passed |
| None | Eclipse Milo | 1.1.8 | channel only: passed |

What exactly was tested: [docs/interop.md](docs/interop.md).

## Development

Needs Blood 0.0.28 (pinned in `workspace.blood`), Clang 16+ and [just](https://just.systems).

```sh
just all    # check, test, lint, and compare the generated files
just gen    # regenerate balaur/ua/ from the official schemas
just interop asyncua   # run against a real server; without a name, against all three
```
