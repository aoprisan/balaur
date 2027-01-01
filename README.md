# balaur

An OPC UA (IEC 62541) client library and server in [Blood](https://github.com/anomalyco/blood).
In Romanian folklore a balaur is a many-headed dragon, ridden by those who learned the right words.

> [!WARNING]
> **Not for production or critical infrastructure.** Blood is pre-alpha. This library and the
> crypto bindings it uses are unaudited. [docs/audit.md](docs/audit.md) has what an auditor needs, and the known limits.

**Status: all planned phases finished.** It opens a session, unsecured or signed and encrypted, browses, reads, writes,
subscribes, calls methods, follows events and alarms, and reconnects. Unknown servers are refused until somebody trusts them. See
[docs/PLAN.md](docs/PLAN.md) for the plan, and [phase0](docs/phase0.md), [phase1](docs/phase1.md),
[phase2](docs/phase2.md), [phase3](docs/phase3.md), [phase4](docs/phase4.md),
[phase5](docs/phase5.md) and [phase6](docs/phase6.md) for what was found on the way.

The server is new: sessions, browsing, reading, writing and subscriptions, unsecured or signed and encrypted, with logins. It has methods,
events and alarms, but no history. [docs/server.md](docs/server.md) has what it does and what it doesn't.

## Try it

```sh
blood run examples.browse.main -- opc.tcp://localhost:4840
```

It prints the nodes below Objects, three levels deep, with the values of the variables.

```sh
blood run examples.subscribe.main -- opc.tcp://localhost:4840 60 /0:Server/0:ServerStatus/0:CurrentTime
```

It prints each change for a minute, and reconnects if the connection breaks. Node ids such as `"ns=2;s=Pump"` work, too,
and `"nsu=http://widgets.com/;s=Pump"`, which stays right when the server numbers its namespaces anew.
Structures that only the server knows are shown with their fields; [types](docs/types.md) tells how to read and write them.

```sh
blood run examples.write.main -- opc.tcp://localhost:4840 /2:Hall/2:Pump Speed=2.5 Mode=Service
```

It changes two fields of a structure. For other variables, give just the value, or all values of an array: they're sent in the type that the variable wants.

```sh
mkdir me && OPCUA_PASSWORD=... blood run examples.secure.main -- opc.tcp://localhost:4840 me miha
```

It makes a key and a certificate, and reads the server's clock through an encrypted session. The first run
says that the server isn't trusted; [phase5](docs/phase5.md) tells what to do then.

```sh
blood run examples.call.main -- opc.tcp://localhost:4840 /2:Hall /2:Hall/2:start 2.5
blood run examples.alarms.main -- opc.tcp://localhost:4840 60
blood run examples.check.main -- opc.tcp://localhost:4840
```

The first calls a method; without its values it says what the method wants. The second shows what is wrong on the server, and every change
for a minute. The third tries a device without changing anything, and prints a report.

### The server

```sh
blood run examples.serve.main -- 4840
```

A tank that fills and empties, for everybody on this computer. `examples.call.main -- opc.tcp://localhost:4840 /2:Tank /2:Tank/2:Fill 10` pours something in, and above 80 litres there is an alarm, for `examples.alarms.main`. Watch it with `examples.subscribe.main -- opc.tcp://localhost:4840 60 "ns=2;s=Tank.Level"`.
`examples/guarded.blood` is the same with security, a trust list and a password. A program makes an `AddressSpace`, sets values, and calls `Host.turn` in a loop.

## Use it in your project

Without security, `balaur` is enough:

```sh
blood pkg add github:aoprisan/balaur@v0.6.0 --path=balaur --caps Clock,Net,Random
```

For encrypted connections, or a server, write the packages into `package.blood` and run `blood pkg lock`:

```blood
Package {
    name: "app"
    version: "0.1.0"
    // Lets functions outside of `main` provide `balaur_awslc.AwsLc`.
    ffi: Ffi { symbols: [] }
    deps: [
        Dep { name: "balaur", source: .Git { url: "https://github.com/aoprisan/balaur.git", tag: "v0.6.0", path: "balaur" }, caps: [.Clock, .Net, .Random] },
        Dep { name: "balaur_server", source: .Git { url: "https://github.com/aoprisan/balaur.git", tag: "v0.6.0", path: "balaur_server" }, caps: [.Clock, .Net, .Random] },
        Dep { name: "balaur_certs", source: .Git { url: "https://github.com/aoprisan/balaur.git", tag: "v0.6.0", path: "balaur_certs" }, caps: [.Clock, .Fs, .Net, .Random] },
        Dep { name: "balaur_awslc", source: .Git { url: "https://github.com/aoprisan/balaur.git", tag: "v0.6.0", path: "balaur_awslc" }, caps: [.Clock, .Fs, .Net, .Random], allow_ffi: true },
    ]
    grants: [Grant { via: ["balaur_certs", "tls"], source: .Blood, caps: [.Fs] }]
}
```

v0.1.0 doesn't work as a dependency: it didn't declare the capabilities that it needs.

Not released yet:

- The server has events and alarms: `Server.report`, `add_alarm` and `set_alarm`, see [server](docs/server.md).

Clients need no changes. A `match` on `SpaceError` needs the new `.Circle`. Everybody who may use the server also gets its events and may acknowledge its alarms, unless
the program's `Nodes.hears` and `Methods.handles` say otherwise.

New in 0.6.0:

- The server has methods: `AddressSpace.method` and the service `Methods`, see [server](docs/server.md).

Clients need no changes. What needs a change in a program with a server: everything that provides `balaur_server.Nodes` also has to provide `balaur_server.Methods`, which is
`balaur_server.Methods.None` if there are none, and functions that pass it on need it in their `needs`. A `match` on `NodeKind` or `SpaceError` needs the new
`.Method` and `.TooLarge`.

New in 0.5.0:

- A server, `balaur_server`, and the examples `serve` and `guarded`: [server](docs/server.md).
- `balaur_certs.Application.server` makes a self-signed certificate that is also good for a server.

Clients need no changes. A `Trust` layer of your own that is to be used for a server has to look at `role` in the question.

New in 0.4.0:

- Calling methods, and the example `call`: [methods](docs/methods.md).
- Events with filters, alarms and conditions, and the example `alarms`: [events](docs/events.md).
- `e.message()` says in one readable, safe line what went wrong. **Fixed:** the examples printed the server's whole answer when a login was refused.
- The example `check` tries a device and prints a report.

- `SessionConfig.server_uri` says which server is expected: [phase5](docs/phase5.md).
- **Fixed:** what three security reviews found, see [audit](docs/audit.md).

What may need a change in your program or its folders:

- A `match` on `Notice` needs the new `.Events`.
- A file in the trust list's `crl` folder that can't be used is an error now (`Unavailable`), and so is a list with a signature that
  can't be verified. Before, some were ignored. Notes can stay if they're named `*.txt` or `*.md`: [revocation](docs/revocation.md).
- `reconnect` fails with `NotTheServer` if the server's application URI isn't the one from before. If that change was intended,
  open a new session.

New in 0.3.0:

- Structures, enumerations and option sets that only the server knows: [types](docs/types.md).
- Values and arrays from text in the type of the variable (`TypeBook.parse`, `parse_array`), node ids and paths from text, and the example `write`.
- Login with a user certificate: [phase5](docs/phase5.md).
- `find_servers`, registered nodes, parts of arrays, deadband filters, and pausing single items of a subscription.
- **Fixed:** if a server numbered its namespaces anew when it restarted, `reconnect` could go on watching other nodes than
  before. Now it follows them, and node ids can be written with the namespace's URI: [phase4](docs/phase4.md).

What may need a change in your program: a `match` on `Identity` needs the new `.Certificate`, and a `UaCrypto` layer of
your own needs `user_certificate` and `user_sign`, which can just fail with `.Unsupported`.

New in 0.2.0: revocation lists, see [revocation](docs/revocation.md). If you call `balaur_certs.check` yourself, it
now takes the lists, too, and a `match` on `TrustError` needs the new `.Revoked`.

## Tested with

| Security policy | Server | Version | Result |
|---|---|---|---|
| None | asyncua | 3.0.1 | channel, session, browse, read, write, subscribe, reconnect, methods, events: passed |
| None | open62541 | 1.5.11 | channel, session, browse, read, write, subscribe, reconnect, methods, events: passed |
| None | Eclipse Milo | 1.1.8 | channel, session, browse, read, write, subscribe, reconnect, methods, events: passed |
| Basic256Sha256, Aes128_Sha256_RsaOaep, Aes256_Sha256_RsaPss; Sign and SignAndEncrypt | asyncua, open62541 | as above | the same, with passwords: passed |
| Basic256Sha256; SignAndEncrypt | Eclipse Milo | as above | the same, with passwords: passed |

With a certificate from a CA and its revocation lists: asyncua and open62541, passed.
Structures that only the server knows: all three, with and without security, passed.
Alarms, with refreshing: asyncua and open62541, passed; acknowledging and confirming: open62541, passed.
A restart after which the namespaces have other indices: asyncua, passed.

balaur's server, with asyncua 3.0.1, open62541 1.5.11, Eclipse Milo 1.1.8 and balaur as clients: session, browse, read, write, subscribe, methods, events, alarms, all three policies
in both modes, anonymously, with a password and with a user's certificate: passed. The official Compliance Test Tool has never seen it.

What exactly was tested: [docs/interop.md](docs/interop.md).

The cryptography is AWS-LC's. `balaur_experimental_crypto` does the same in pure Blood, as an
experiment only: **don't use it for anything real**. See [phase6](docs/phase6.md).

## Development

Needs Blood 0.0.30 (pinned in `workspace.blood`), Clang 16+ and [just](https://just.systems).

```sh
just all    # check, test, lint, and compare the generated files
just check-bindings   # only the C declarations, against the AWS-LC headers
just check-timing   # the experimental cryptography under Valgrind
just gen    # regenerate balaur/ua/ from the official schemas
just outside   # build the examples in a project of their own, from the last commit, which has to be on GitHub
just interop-server   # run the foreign clients against balaur's server
just interop asyncua   # run against a real server; without a name, against all of them
```

GitHub Actions runs `just all`, `just check-timing` and `just outside` on every pull request, and the servers
every Monday and when `interop/` or the test server changes.
