#!/usr/bin/env bash
# Builds the reference servers into out/interop (once), starts them on this machine, and runs
# interop/client against each, also while the server restarts. Usage: interop/run.sh [asyncua] [open62541] [milo]
set -euo pipefail
cd "$(dirname "$0")/.."

ASYNCUA=3.0.1
OPEN62541=v1.5.11
OPEN62541_COMMIT=0efcedd79fde32de822acac48d1fc38007cea9ea
work=$PWD/out/interop
mkdir -p "$work"
servers=("$@")
[ ${#servers[@]} -gt 0 ] || servers=(asyncua open62541 milo)

pids=()
stop() { for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }

build_asyncua() {
    [ -x "$work/venv/bin/python" ] || python3 -m venv "$work/venv"
    "$work/venv/bin/pip" install -q "asyncua==$ASYNCUA"
}

build_open62541() {
    local src=$work/open62541 inst=$work/open62541-$OPEN62541
    if [ ! -d "$inst" ]; then
        rm -rf "$src"
        git clone -q -c advice.detachedHead=false --depth 1 --branch "$OPEN62541" https://github.com/open62541/open62541 "$src"
        [ "$(git -C "$src" rev-parse HEAD)" = "$OPEN62541_COMMIT" ] || { echo "open62541: unexpected commit" >&2; return 1; }
        cmake -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DCMAKE_INSTALL_PREFIX="$inst.new"
        cmake --build "$src/build" -j "$(nproc)" --target install
        mv "$inst.new" "$inst"
    fi
    cc -O1 -o "$work/open62541_server" interop/servers/open62541_server.c -I"$inst/include" "$inst"/lib*/libopen62541.a -lpthread
}

build_milo() {
    [ -d "$work/milo-lib" ] && return
    mvn -q -f interop/servers/milo/pom.xml dependency:copy-dependencies -DoutputDirectory="$work/milo-lib.new"
    mv "$work/milo-lib.new" "$work/milo-lib"
}

command_of() { # name; sets url, port, seconds, level and command
    # `level` is the path from Objects to an Int32 variable that can be written.
    # Milo gives tokens at least 60 s, so its first renewal comes after 45 s.
    case $1 in
        asyncua) url=opc.tcp://127.0.0.1:48401/asyncua port=48401 seconds=5 level=1:Numbers/1:Level
            command=("$work/venv/bin/python" interop/servers/asyncua_server.py 48401) ;;
        open62541) url=opc.tcp://localhost:48402 port=48402 seconds=5 level=1:Numbers/1:Level
            command=("$work/open62541_server" 48402) ;;
        milo) url=opc.tcp://localhost:12686/milo port=12686 seconds=48 level=2:HelloWorld/2:ScalarTypes/2:Int32
            mkdir -p "$work/milo-tmp"
            command=(java -Djava.io.tmpdir="$work/milo-tmp" -cp "$work/milo-lib/*" org.eclipse.milo.examples.server.ExampleServer) ;;
    esac
}

start() { # name port command...
    local name=$1 port=$2
    shift 2
    "$@" >> "$work/$name.log" 2>&1 &
    pids+=($!)
    for _ in $(seq 100); do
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
    wait "$channel" || result=1
    cat "$work/$1-channel.txt" "$work/$1-session.txt"
    timeout 60 "$work/client" "$url" restart "$level" > "$work/$1-restart.txt" 2>&1 &
    local client=$!
    for _ in $(seq 100); do grep -q waiting "$work/$1-restart.txt" && break; sleep 0.1; done
    kill -9 "${pids[0]}"
    wait "${pids[0]}" 2>/dev/null || true
    pids=()
    sleep 1
    start "$1" "$port" "${command[@]}"
    wait "$client" || result=1
    cat "$work/$1-restart.txt"
    return $result
}

runs=()
for s in "${servers[@]}"; do
    (exercise "$s") > "$work/$s.txt" 2>&1 &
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
