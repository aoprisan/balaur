# balaur

An OPC UA (IEC 62541) client library in [Blood](https://github.com/anomalyco/blood).
In Romanian folklore a balaur is a many-headed dragon, ridden by those who learned the right words.

> [!WARNING]
> **Not for production or critical infrastructure.** Blood is pre-alpha. This library and the
> crypto bindings it uses are unaudited.

**Status: all planned phases finished.** It opens a session, unsecured or signed and encrypted, browses, reads, writes,
subscribes, and reconnects. Unknown servers are refused until somebody trusts them. See
[docs/PLAN.md](docs/PLAN.md) for the plan, and [phase0](docs/phase0.md), [phase1](docs/phase1.md),
[phase2](docs/phase2.md), [phase3](docs/phase3.md), [phase4](docs/phase4.md),
[phase5](docs/phase5.md) and [phase6](docs/phase6.md) for what was found on the way.

## Try it

```sh
blood run examples.browse.main -- opc.tcp://localhost:4840
```

It prints the nodes below Objects, three levels deep, with the values of the variables.

```sh
blood run examples.subscribe.main -- opc.tcp://localhost:4840 60 0:Server/0:ServerStatus/0:CurrentTime
```

It prints each change for a minute, and reconnects if the connection breaks.

```sh
mkdir me && OPCUA_PASSWORD=... blood run examples.secure.main -- opc.tcp://localhost:4840 me miha
```

It makes a key and a certificate, and reads the server's clock through an encrypted session. The first run
says that the server isn't trusted; [phase5](docs/phase5.md) tells what to do then.

## Tested with

| Security policy | Server | Version | Result |
|---|---|---|---|
| None | asyncua | 3.0.1 | channel, session, browse, read, write, subscribe, reconnect: passed |
| None | open62541 | 1.5.11 | channel, session, browse, read, write, subscribe, reconnect: passed |
| None | Eclipse Milo | 1.1.8 | channel, session, browse, read, write, subscribe, reconnect: passed |
| Basic256Sha256, Aes128_Sha256_RsaOaep, Aes256_Sha256_RsaPss; Sign and SignAndEncrypt | asyncua, open62541 | as above | the same, with passwords: passed |
| Basic256Sha256; SignAndEncrypt | Eclipse Milo | as above | the same, with passwords: passed |

What exactly was tested: [docs/interop.md](docs/interop.md).

The cryptography is AWS-LC's. `balaur_experimental_crypto` does the same in pure Blood, as an
experiment only: **don't use it for anything real**. See [phase6](docs/phase6.md).

## Development

Needs Blood 0.0.28 (pinned in `workspace.blood`), Clang 16+ and [just](https://just.systems).

```sh
just all    # check, test, lint, and compare the generated files
just check-bindings   # only the C declarations, against the AWS-LC headers
just check-timing   # the experimental cryptography under Valgrind
just gen    # regenerate balaur/ua/ from the official schemas
just interop asyncua   # run against a real server; without a name, against all three
```

GitHub Actions runs `just all` and `just check-timing` on every pull request, and the servers every Monday
and when `interop/` changes.
