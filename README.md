# balaur

An OPC UA (IEC 62541) client library in [Blood](https://github.com/anomalyco/blood).
In Romanian folklore a balaur is a many-headed dragon, ridden by those who learned the right words.

> [!WARNING]
> **Not for production or critical infrastructure.** Blood is pre-alpha. This library and the
> crypto bindings it uses are unaudited.

**Status: phase 1 finished: the binary codec. It can't connect to a server yet.** See
[docs/PLAN.md](docs/PLAN.md) for the plan, and [docs/phase0.md](docs/phase0.md) and
[docs/phase1.md](docs/phase1.md) for what was found on the way.

## Tested with

| Security policy | Server | Version | Result |
|---|---|---|---|
| none yet | none yet | | |

## Development

Needs Blood 0.0.28 (pinned in `workspace.blood`), Clang 16+ and [just](https://just.systems).

```sh
just all    # check, test, lint, and compare the generated files
just gen    # regenerate balaur/ua/ from the official schemas
```
