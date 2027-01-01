#!/usr/bin/env bash
# balaur's own server against clients of others, and its own. Uses what `interop/run.sh` has built in out/interop:
# run `just interop` once before. Usage: interop/serve.sh
set -euo pipefail
cd "$(dirname "$0")/.."

work=$PWD/out/interop
inst=$work/open62541-v1.5.11-alarms
port=24810 url=opc.tcp://127.0.0.1:24810
[ -x "$work/venv/bin/python" ] && [ -d "$inst" ] && compgen -G "$work/milo-lib/milo-sdk-client-*.jar" > /dev/null || { echo "first: just interop" >&2; exit 1; }

blood build interop_server.main -o "$work/server" > /dev/null
blood build interop_client.main -o "$work/client" > /dev/null
for c in interop/clients/*.c; do
    cc -O1 -o "$work/$(basename "$c" .c)" "$c" -I"$inst/include" "$inst"/lib*/libopen62541.a -lssl -lcrypto -lpthread
done

"$work/server" "$port" > "$work/server.log" 2>&1 &
server=$!
trap 'kill "$server" 2> /dev/null || true' EXIT
for _ in $(seq 50); do grep -q ready "$work/server.log" && break; sleep 0.1; done

failed=0
step() { # name command...
    local name=$1
    shift
    if timeout 60 "$@" > "$work/serve-$name.txt" 2> "$work/serve-$name.log"; then echo "$name: passed"; else echo "$name: FAILED, see $work/serve-$name.log"; failed=1; fi
    grep '^  ' "$work/serve-$name.txt" || true
}

step channel-balaur "$work/client" "$url" channel 5
step channel-asyncua "$work/venv/bin/python" interop/clients/asyncua_channel.py "$url"
step channel-open62541 "$work/open62541_channel" "$url"

step session-balaur "$work/client" "$url" services 1:Numbers/1:Level
step session-asyncua "$work/venv/bin/python" interop/clients/asyncua_session.py "$url"
step session-open62541 "$work/open62541_session" "$url"
step session-milo java -cp "$work/milo-lib/*" interop/clients/MiloSession.java "$url"

kill -0 "$server" || { echo "the server has died"; cat "$work/server.log"; failed=1; }
exit $failed
