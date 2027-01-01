#!/usr/bin/env bash
# balaur's own server against clients of others, and its own. Uses what `interop/run.sh` has built in out/interop:
# run `just interop` once before. Usage: interop/serve.sh
set -euo pipefail
cd "$(dirname "$0")/.."

work=$PWD/out/interop
inst=$work/open62541-v1.5.11-alarms
port=24810 url=opc.tcp://127.0.0.1:24810
safe_port=24811 safe=opc.tcp://127.0.0.1:24811
[ -x "$work/venv/bin/python" ] && [ -d "$inst" ] && compgen -G "$work/milo-lib/milo-sdk-client-*.jar" > /dev/null || { echo "first: just interop" >&2; exit 1; }

blood build interop_server.main -o "$work/server" > /dev/null
blood build interop_client.main -o "$work/client" > /dev/null
# Side by side, as linking takes a minute for each.
building=()
for c in interop/clients/*.c; do
    cc -O1 -o "$work/$(basename "$c" .c)" "$c" -I"$inst/include" "$inst"/lib*/libopen62541.a -lssl -lcrypto -lpthread &
    building+=($!)
done
for b in "${building[@]}"; do wait "$b"; done

# Key and certificate, as the other servers have them in interop/run.sh. With `ca`, signed by that.
certificate() { # file name purposes subjectAltName... [ca]
    local sign=()
    [ -z "${5-}" ] || sign=(-CA "$5/ca.pem" -CAkey "$5/ca.key")
    openssl req -x509 -newkey rsa:2048 -noenc -sha256 -days 365 -keyout "$1.key" -out "$1.pem" -subj "/O=Example/CN=$2" \
        -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=$3" ${4:+-addext "subjectAltName=$4"} "${sign[@]}" \
        -addext "keyUsage=critical,digitalSignature,nonRepudiation,keyEncipherment,dataEncipherment" 2> /dev/null
    openssl x509 -in "$1.pem" -outform DER -out "$1.der"
}

# `host` is the server's folder, `guest` the client's, `hired` that of a client with a certificate from a CA.
host=$work/serve-host guest=$work/serve-guest hired=$work/serve-hired ca=$work/serve-ca
rm -rf "$host" "$guest" "$hired" "$ca"
mkdir -p "$host/pki/"{trusted,crl} "$host/users/trusted" "$guest/pki" "$hired/pki/trusted" "$ca"
certificate "$host/own" balaur serverAuth,clientAuth "URI:urn:localhost:balaur:interop:server,DNS:localhost,IP:127.0.0.1"
certificate "$guest/own" guest serverAuth,clientAuth URI:urn:localhost:balaur:interop
certificate "$guest/user" user clientAuth ""
# Also used as an application's.
certificate "$guest/stranger" stranger clientAuth URI:urn:localhost:balaur:interop
cp "$host/own.pem" "$guest/server.pem"
cp "$host/own.der" "$guest/server.der"
cp "$host/own.der" "$hired/pki/trusted/server.der"
cp "$guest/own.der" "$host/pki/trusted/guest.der"
cp "$guest/user.der" "$host/users/trusted/user.der"

openssl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 -keyout "$ca/ca.key" -out "$ca/ca.pem" -subj "/O=Example/CN=CA" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" 2> /dev/null
certificate "$hired/own" hired clientAuth URI:urn:localhost:balaur:interop:hired "$ca"
cp "$ca/ca.pem" "$host/pki/trusted/ca.pem"
printf '%s\n' "[ca]" "default_ca=it" "[it]" "database=$ca/index" "crlnumber=$ca/number" "default_md=sha256" \
    "default_crl_days=30" "crl_extensions=ext" "[ext]" "authorityKeyIdentifier=keyid" > "$ca/ca.cnf"
touch "$ca/index"
echo 01 > "$ca/number"
sign=(openssl ca -config "$ca/ca.cnf" -cert "$ca/ca.pem" -keyfile "$ca/ca.key")
"${sign[@]}" -gencrl -out "$ca/clean.crl" 2> /dev/null
"${sign[@]}" -revoke "$hired/own.pem" -crl_reason keyCompromise 2> /dev/null
"${sign[@]}" -gencrl -out "$ca/revoked.crl" 2> /dev/null

"$work/server" "$port" > "$work/server.log" 2>&1 &
server=$!
"$work/server" "$safe_port" "$host" > "$work/server-safe.log" 2>&1 &
guarded=$!
# This one may have only so many files open.
(ulimit -n 40; exec "$work/server" 24812) > "$work/server-few.log" 2>&1 &
few=$!
trap 'kill "$server" "$guarded" "$few" 2> /dev/null || true' EXIT
for _ in $(seq 50); do grep -q ready "$work/server.log" && grep -q ready "$work/server-safe.log" && grep -q ready "$work/server-few.log" && break; sleep 0.1; done

failed=0
step() { # name command...
    local name=$1
    shift
    if timeout 120 "$@" > "$work/serve-$name.txt" 2> "$work/serve-$name.log"; then echo "$name: passed"; else echo "$name: FAILED, see $work/serve-$name.log"; failed=1; fi
    grep '^  ' "$work/serve-$name.txt" || true
}

step channel-balaur "$work/client" "$url" channel 5
step channel-asyncua "$work/venv/bin/python" interop/clients/asyncua_channel.py "$url"
step channel-open62541 "$work/open62541_channel" "$url"

step session-balaur "$work/client" "$url" services 1:Numbers/1:Level
step methods-balaur "$work/client" "$url" methods 1:Numbers/1:Level
step session-asyncua "$work/venv/bin/python" interop/clients/asyncua_session.py "$url"
step session-open62541 "$work/open62541_session" "$url"
step session-milo java -cp "$work/milo-lib/*" interop/clients/MiloSession.java "$url"

step subscriptions-asyncua "$work/venv/bin/python" interop/clients/asyncua_subscriptions.py "$url"
step subscriptions-open62541 "$work/open62541_subscriptions" "$url"
step subscriptions-milo java -cp "$work/milo-lib/*" interop/clients/MiloSubscriptions.java "$url"

step events-balaur "$work/client" "$url" events 1:Numbers/1:Level
step events-asyncua "$work/venv/bin/python" interop/clients/asyncua_events.py "$url"
step events-open62541 "$work/open62541_events" "$url"
step events-milo java -cp "$work/milo-lib/*" interop/clients/MiloEvents.java "$url"

step load "$work/venv/bin/python" interop/clients/load.py "$url" "$server"
step descriptors "$work/venv/bin/python" interop/clients/descriptors.py opc.tcp://127.0.0.1:24812 "$few"

step secure-balaur "$work/client" "$safe" secure-services 1:Numbers/1:Level "$guest"
step secure-asyncua "$work/venv/bin/python" interop/clients/asyncua_secure.py "$safe" "$guest"
step secure-open62541 "$work/open62541_secure" "$safe" "$guest"
step secure-milo java -cp "$work/milo-lib/*" interop/clients/MiloSecure.java "$safe" "$guest"

# A client with a certificate from a CA, and the revocation lists of that.
login() { # name expected
    step "$1" "$work/client" "$safe" login - "$hired"
    if [ "$(grep -c accepted "$work/serve-$1.txt")" != "$2" ]; then echo "$1: FAILED, another answer"; failed=1; fi
}
login no-list 0
cp "$ca/clean.crl" "$host/pki/crl/ca.crl"
login clean-list 1
cp "$ca/revoked.crl" "$host/pki/crl/ca.crl"
login revoked 0

kill -0 "$guarded" || { echo "the server with security has died"; cat "$work/server-safe.log"; failed=1; }
kill -0 "$few" || { echo "the server with few files has died"; cat "$work/server-few.log"; failed=1; }
kill -0 "$server" || { echo "the server has died"; cat "$work/server.log"; failed=1; }
exit $failed
