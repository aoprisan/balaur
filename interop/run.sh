#!/usr/bin/env bash
# Builds the reference servers into out/interop (once), starts them on this machine, and runs
# interop/client against each, also while the server restarts. `simulator` is the other way round: asyncua as
# the client of balaur's own test server. Usage: interop/run.sh [asyncua] [open62541] [milo] [simulator]
# BALAUR_CRYPTO=experimental uses balaur_experimental_crypto instead of AWS-LC, to try it out.
set -euo pipefail
cd "$(dirname "$0")/.."

ASYNCUA=3.0.1
OPEN62541=v1.5.11
OPEN62541_COMMIT=0efcedd79fde32de822acac48d1fc38007cea9ea
work=$PWD/out/interop
mkdir -p "$work"
servers=("$@")
[ ${#servers[@]} -gt 0 ] || servers=(asyncua open62541 milo simulator)

layer=()
[ "${BALAUR_CRYPTO:-}" != experimental ] || layer=(experimental)

pids=()
stop() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }

build_asyncua() {
    [ -x "$work/venv/bin/python" ] || python3 -m venv "$work/venv"
    "$work/venv/bin/pip" install -q "asyncua==$ASYNCUA"
}

build_simulator() {
    # Two at once in the same folder would get in each other's way.
    [[ " ${servers[*]} " == *" asyncua "* ]] || build_asyncua
}

build_open62541() {
    local src=$work/open62541 inst=$work/open62541-$OPEN62541-alarms
    if [ ! -d "$inst" ]; then
        rm -rf "$src"
        git clone -q -c advice.detachedHead=false --depth 1 --branch "$OPEN62541" https://github.com/open62541/open62541 "$src"
        [ "$(git -C "$src" rev-parse HEAD)" = "$OPEN62541_COMMIT" ] || { echo "open62541: unexpected commit" >&2; return 1; }
        cmake -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DUA_ENABLE_ENCRYPTION=OPENSSL \
            -DUA_NAMESPACE_ZERO=FULL -DUA_ENABLE_SUBSCRIPTIONS_ALARMS_CONDITIONS=ON -DCMAKE_INSTALL_PREFIX="$inst.new"
        cmake --build "$src/build" -j "$(nproc)" --target install
        mv "$inst.new" "$inst"
    fi
    cc -O1 -o "$work/open62541_server" interop/servers/open62541_server.c -I"$inst/include" "$inst"/lib*/libopen62541.a -lssl -lcrypto -lpthread
}

build_milo() {
    compgen -G "$work/milo-lib/milo-sdk-client-*.jar" > /dev/null && return
    rm -rf "$work/milo-lib" "$work/milo-lib.new"
    # With its full name and version, Maven needn't ask the internet what `dependency` is.
    mvn -q -f interop/servers/milo/pom.xml "org.apache.maven.plugins:maven-dependency-plugin:3.7.0:copy-dependencies" -DoutputDirectory="$work/milo-lib.new"
    mv "$work/milo-lib.new" "$work/milo-lib"
}

command_of() { # name; sets url, port, seconds, level and command
    # Ports stay below 32768: Linux takes those above for outgoing connections, and then they can't be used here.
    # `level` is the path from Objects to an Int32 variable that can be written.
    # Milo's own certificate has the name of this machine, but not localhost.
    # Milo gives tokens at least 60 s, so its first renewal comes after 45 s.
    case $1 in
        asyncua) url=opc.tcp://127.0.0.1:24801/asyncua port=24801 seconds=5 level=1:Numbers/1:Level
            command=("$work/venv/bin/python" interop/servers/asyncua_server.py 24801 "$work/asyncua-own") ;;
        open62541) url=opc.tcp://localhost:24802 port=24802 seconds=5 level=1:Numbers/1:Level
            command=("$work/open62541_server" 24802 "$work/open62541-own") ;;
        milo) url=opc.tcp://$(hostname):12686/milo port=12686 seconds=48 level=2:HelloWorld/2:ScalarTypes/2:Int32
            mkdir -p "$work/milo-tmp"
            command=(java -Djava.io.tmpdir="$work/milo-tmp" -cp "$work/milo-lib/*" org.eclipse.milo.examples.server.ExampleServer) ;;
    esac
}

# Two users who log in with a certificate. The servers know the first.
make_users() {
    rm -rf "$work/users"
    mkdir -p "$work/users"
    local name
    for name in user stranger; do
        openssl req -x509 -newkey rsa:2048 -noenc -sha256 -days 365 -keyout "$work/users/$name.key" -out "$work/users/$name.pem" \
            -subj "/O=Example/CN=$name" -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=clientAuth" \
            -addext "keyUsage=critical,digitalSignature,nonRepudiation,keyEncipherment,dataEncipherment" 2> /dev/null
        openssl x509 -in "$work/users/$name.pem" -outform DER -out "$work/users/$name.der"
    done
}

# A server's certificate, made as docs/phase5.md says. The client is on its list.
make_own() { # name uri bits
    local dir=$work/$1-own
    rm -rf "$dir" "$work/$1-client"
    mkdir -p "$dir/trusted" "$work/$1-client/pki"
    cp "$work/client-own/own.der" "$dir/trusted/client.der"
    cp "$work/client-own/own.pem" "$work/client-own/own.key" "$work/$1-client/"
    cp "$work/users/user.der" "$dir/trusted/user.der"
    cp "$work/users/"*.{pem,key} "$work/$1-client/"
    openssl req -x509 -newkey "rsa:$3" -noenc -sha256 -days 365 -keyout "$dir/server.key" -out "$dir/server.pem" \
        -subj "/O=Example/CN=$1" -addext "subjectAltName=URI:$2,DNS:localhost,IP:127.0.0.1" \
        -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=serverAuth,clientAuth" \
        -addext "keyUsage=critical,digitalSignature,nonRepudiation,keyEncipherment,dataEncipherment,keyCertSign" 2> /dev/null
    openssl x509 -in "$dir/server.pem" -outform DER -out "$dir/server.der"
}

# The same with a certificate from a CA, which the client trusts, and two revocation lists of that CA.
make_ca_own() { # name uri
    local dir=$work/$1-ca-own client=$work/$1-ca-client ca=$work/$1-ca
    rm -rf "$dir" "$client" "$ca"
    mkdir -p "$dir/trusted" "$client/pki/trusted" "$ca"
    cp "$work/client-own/own.der" "$dir/trusted/client.der"
    cp "$work/users/user.der" "$dir/trusted/user.der"
    cp "$work/client-own/own.pem" "$work/client-own/own.key" "$client/"
    openssl req -x509 -newkey rsa:3072 -noenc -sha256 -days 365 -keyout "$ca/ca.key" -out "$client/pki/trusted/ca.pem" \
        -subj "/O=Example/CN=$1 CA" -addext "keyUsage=critical,keyCertSign,cRLSign" 2> /dev/null
    openssl req -newkey rsa:2048 -noenc -sha256 -keyout "$dir/server.key" -out "$ca/server.csr" -subj "/O=Example/CN=$1" 2> /dev/null
    printf '%s\n' "subjectAltName=URI:$2,DNS:localhost,IP:127.0.0.1" "basicConstraints=critical,CA:FALSE" \
        "extendedKeyUsage=serverAuth,clientAuth" "authorityKeyIdentifier=keyid" \
        "keyUsage=critical,digitalSignature,nonRepudiation,keyEncipherment,dataEncipherment" > "$ca/server.ext"
    openssl x509 -req -in "$ca/server.csr" -CA "$client/pki/trusted/ca.pem" -CAkey "$ca/ca.key" -days 365 -sha256 \
        -extfile "$ca/server.ext" -out "$dir/server.pem" 2> /dev/null
    openssl x509 -in "$dir/server.pem" -outform DER -out "$dir/server.der"

    printf '%s\n' "[ca]" "default_ca=it" "[it]" "database=$ca/index" "crlnumber=$ca/number" "default_md=sha256" \
        "default_crl_days=30" "crl_extensions=ext" "[ext]" "authorityKeyIdentifier=keyid" > "$ca/ca.cnf"
    touch "$ca/index"
    echo 01 > "$ca/number"
    local sign=(openssl ca -config "$ca/ca.cnf" -cert "$client/pki/trusted/ca.pem" -keyfile "$ca/ca.key")
    "${sign[@]}" -gencrl -out "$client/clean.crl" 2> /dev/null
    "${sign[@]}" -revoke "$dir/server.pem" -crl_reason keyCompromise 2> /dev/null
    "${sign[@]}" -gencrl -out "$client/revoked.crl" 2> /dev/null
}

prepare() { # name
    case $1 in
        asyncua)
            make_own asyncua urn:freeopcua:python:server 2048
            make_ca_own asyncua urn:freeopcua:python:server ;;
        open62541)
            make_own open62541 urn:localhost:open62541 4096
            make_ca_own open62541 urn:localhost:open62541 ;;
        milo)
            # It makes its own certificate, once.
            make_own milo urn:unused 2048
            mkdir -p "$work/milo-tmp/server/security/pki/trusted/certs"
            rm -f "$work/milo-tmp/server/security/pki/trusted/certs/"*
            cp "$work/client-own/own.der" "$work/milo-tmp/server/security/pki/trusted/certs/" ;;
    esac
}

# The client's keys, certificate, signatures and secrets, checked by openssl, and the other way round.
against_openssl() { # bits
    local dir=$work/openssl-$1 pss=(-sigopt rsa_padding_mode:pss -sigopt rsa_pss_saltlen:32 -sigopt rsa_mgf1_md:sha256)
    rm -rf "$dir"
    mkdir -p "$dir"
    "$work/client" openssl make "$1" "$dir" "${layer[@]}"
    openssl pkey -in "$dir/own.key" -check -noout > /dev/null
    openssl verify -x509_strict -check_ss_sig -CAfile "$dir/own.pem" "$dir/own.pem" > /dev/null
    openssl x509 -in "$dir/own.pem" -noout -checkend 0 > /dev/null
    openssl x509 -in "$dir/own.pem" -noout -ext subjectAltName | grep -q "URI:urn:localhost:balaur:interop, DNS:localhost, IP Address:127.0.0.1"
    [ "$(openssl x509 -in "$dir/own.pem" -noout -pubkey)" = "$(openssl pkey -in "$dir/own.key" -pubout)" ]
    openssl x509 -in "$dir/own.pem" -noout -pubkey > "$dir/public.pem"
    openssl dgst -sha256 -verify "$dir/public.pem" -signature "$dir/sha1.sig" "$dir/text" > /dev/null
    openssl dgst -sha256 "${pss[@]}" -verify "$dir/public.pem" -signature "$dir/sha256.sig" "$dir/text" > /dev/null
    openssl dgst -sha256 -sign "$dir/own.key" -out "$dir/openssl-sha1.sig" "$dir/text"
    openssl dgst -sha256 "${pss[@]}" -sign "$dir/own.key" -out "$dir/openssl-sha256.sig" "$dir/text"
    local h oaep
    for h in sha1 sha256; do
        oaep=(-pkeyopt rsa_padding_mode:oaep -pkeyopt "rsa_oaep_md:$h" -pkeyopt "rsa_mgf1_md:$h")
        openssl pkeyutl -decrypt -inkey "$dir/own.key" "${oaep[@]}" -in "$dir/$h.oaep" | cmp - "$dir/text"
        openssl pkeyutl -encrypt -pubin -inkey "$dir/public.pem" "${oaep[@]}" -in "$dir/text" -out "$dir/openssl-$h.oaep"
    done
    "$work/client" openssl check "$1" "$dir" "${layer[@]}"
    echo "  openssl accepts the key, the certificate, the signatures and the secrets of $1 bits"
}

start() { # name port command...
    local name=$1 port=$2
    shift 2
    "$@" >> "$work/$name.log" 2>&1 &
    pids+=($!)
    for _ in $(seq 300); do
        (exec 3<> "/dev/tcp/127.0.0.1/$port") 2>/dev/null && return
        kill -0 "${pids[-1]}" 2>/dev/null || break
        sleep 0.2
    done
    echo "$name didn't start, see $work/$name.log" >&2
    return 1
}

echo "building (the first time takes a few minutes)"
blood build interop_client.main -o "$work/client" > /dev/null
builds=()
for s in "${servers[@]}"; do "build_$s" > "$work/$s-build.log" 2>&1 & builds+=($!); done
for i in "${!builds[@]}"; do
    wait "${builds[$i]}" || { echo "building ${servers[$i]} failed, see $work/${servers[$i]}-build.log" >&2; exit 1; }
done

echo "openssl"
for bits in 2048 3072 4096; do against_openssl "$bits"; done
rm -rf "$work/client-own"
cp -r "$work/openssl-3072" "$work/client-own"
make_users
for s in "${servers[@]}"; do prepare "$s"; done

# Kills the server while a client listens, and starts it again.
restart() { # name part...
    local name=$1 out=$work/$1-$2.txt result=0
    shift
    timeout 60 "$work/client" "$url" "$@" > "$out" 2>&1 &
    local client=$!
    for _ in $(seq 100); do grep -q waiting "$out" && break; sleep 0.1; done
    kill -9 "${pids[0]}"
    wait "${pids[0]}" 2>/dev/null || true
    pids=()
    sleep 1
    start "$name" "$port" "${command[@]}"
    wait "$client" || result=1
    cat "$out"
    return $result
}

# The server once more, with its certificate from a CA. Milo makes its own, so it can't take part.
revocation() { # name
    kill "${pids[0]}"
    wait "${pids[0]}" 2>/dev/null || true
    pids=()
    start "$1" "$port" "${command[@]/%$1-own/$1-ca-own}"
    timeout 60 "$work/client" "$url" revocation "$level" "$work/$1-ca-client" "${layer[@]}"
}

# Everything for one server, in a subshell of its own. The last client watches the server restart.
exercise() { # name
    pids=()
    trap stop EXIT
    local url port seconds level command
    command_of "$1"
    : > "$work/$1.log"
    start "$1" "$port" "${command[@]}"
    timeout 100 "$work/client" "$url" channel "$seconds" > "$work/$1-channel.txt" 2>&1 &
    local channel=$! result=0
    timeout 100 "$work/client" "$url" session "$level" > "$work/$1-session.txt" 2>&1 || result=1
    timeout 200 "$work/client" "$url" secure "$level" "$work/$1-client" "${layer[@]}" > "$work/$1-secure.txt" 2>&1 || result=1
    wait "$channel" || result=1
    # The others have reasons to refuse it, see docs/phase5.md.
    if [ "$1" = milo ] && ! grep -q "TransferSubscriptions: accepted" "$work/$1-secure.txt"; then result=1; fi
    cat "$work/$1-channel.txt" "$work/$1-session.txt" "$work/$1-secure.txt"
    # It listens on all addresses. Containers often have no IPv6.
    if [ "$1" = open62541 ]; then
        if grep -q "^0*1 " /proc/net/if_inet6 2> /dev/null; then
            echo "over IPv6:"
            timeout 60 "$work/client" "opc.tcp://[::1]:$port" channel "$seconds" || result=1
        else
            echo "  over IPv6: not tried, this machine has none"
        fi
    fi
    restart "$1" restart "$level" || result=1
    restart "$1" secure-restart "$level" "$work/$1-client" "${layer[@]}" || result=1
    if [ "$1" = asyncua ]; then
        # Comes back with another namespace in between.
        command+=(shifted)
        restart "$1" shifted-restart "" || result=1
    fi
    [ "$1" = milo ] || revocation "$1" || result=1
    return $result
}

# balaur's test server, which Blood can only start as a test. It ends by itself and then checks the client.
simulator() {
    pids=()
    trap stop EXIT
    : > "$work/simulator.log"
    start simulator 24804 env BLOOD_NO_VERDICT_CACHE=1 blood test --tag simulator
    "$work/venv/bin/python" interop/simulator.py opc.tcp://127.0.0.1:24804 2> "$work/simulator-client.log" ||
        { cat "$work/simulator-client.log"; return 1; }
    wait "${pids[0]}" || { cat "$work/simulator.log"; return 1; }
    echo "  seen from the server: ok"
}

runs=()
for s in "${servers[@]}"; do
    (if [ "$s" = simulator ]; then simulator; else exercise "$s"; fi) > "$work/$s.txt" 2>&1 &
    runs+=($!)
done

failed=0
for i in "${!runs[@]}"; do
    s=${servers[$i]}
    if wait "${runs[$i]}"; then result=passed; else result=FAILED failed=1; fi
    echo "$s: $result"
    cat "$work/$s.txt"
done
exit $failed
