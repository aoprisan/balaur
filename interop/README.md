# interop

`run.sh` (or `just interop [asyncua] [open62541] [milo] [simulator]`) builds the reference servers into
`out/interop` at pinned versions, starts them on this machine, and runs `client/` against each. It
needs Python 3 with venv, OpenSSL 3 with its headers, git, CMake, a C compiler, a JDK and Maven, but only for the servers named.
Ports 24801, 24802, 24804 and 12686 have to be free. This machine's name has to
resolve to 127.0.0.1, or else Milo's limit on reconnects gets in the way. Results: [docs/interop.md](../docs/interop.md).

`simulator` is the other way round: `simulator.py` runs asyncua against balaur's own test server.

`serve.sh` (or `just interop-server`) starts balaur's own server, `server/`, and runs balaur's client and the foreign ones in `clients/` against it,
once without security and once with it. It makes all keys and certificates itself.
It takes their libraries from `out/interop`, so `just interop` has to have run once. It uses ports 24810 to 24812: without security, with it, and a server that may have only 40 files open. `clients/load.py` is the load test.

`vectors.py` writes `balaur/vectors_tests.blood`: every generated structure, and the frames of a
connection, as asyncua encodes them. `crypto_vectors.py` writes the test data of `balaur_awslc`,
`balaur_experimental_crypto` and `balaur_certs`; it needs the network.

`BALAUR_CRYPTO=experimental interop/run.sh` uses the cryptography in pure Blood instead of AWS-LC.
`timing/run.sh` (or `just check-timing`) looks for timing leaks in it with Valgrind.
