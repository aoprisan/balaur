#!/usr/bin/env bash
# Looks in the compiled balaur_experimental_crypto for branches, addresses and divisions that depend on a
# secret. Needs Valgrind with its headers, Clang, objdump and openssl. x86-64 Linux only.
#
# It sees what these runs do on this machine with this compiler, not every input, and no other leaks,
# such as instructions that take longer for some values. Not a proof, and not an audit.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$PWD/out/timing
rm -rf "$work"
mkdir -p "$work/src"
for p in balaur balaur_certs balaur_experimental_crypto; do
    cp -r "$p" "$work/src/$p"
    find "$work/src/$p" -name '*_tests.blood' -delete
done
own=$work/src/balaur_experimental_crypto
cp interop/timing/main.blood interop/timing/shim.c "$own/"
sed -i -e 's/^    caps: .*/    caps: [.Clock, .Env, .Fs, .Net, .Process, .Random, .Stdio]\n    entry: "balaur_experimental_crypto.main"\n    ffi: Ffi { symbols: ["balaur_ct_*"], linux: Link { c_sources: ["shim.c"] } }/' "$own/package.blood"
sed -e 's/members: .*/members: ["balaur", "balaur_certs", "balaur_experimental_crypto"]/' workspace.blood > "$work/src/workspace.blood"
cd "$work/src"
blood pkg lock > /dev/null

failed=0
check() { # cpu expected-exit-code arguments...
    local cpu=$1 want=$2 got=0
    shift 2
    BLOOD_RT_NOCACHE=1 valgrind --error-exitcode=42 --track-origins=yes --num-callers=8 \
        "$work/program-$cpu" "$@" > "$work/$cpu-$1.log" 2>&1 || got=$?
    if [ "$got" = "$want" ] && { [ "$want" = 42 ] || grep -q "done, watched" "$work/$cpu-$1.log"; }; then
        echo "  $cpu, $1: ok"
    else
        echo "  $cpu, $1: FAILED with $got, see $work/$cpu-$1.log"
        return 1
    fi
}

openssl genrsa -traditional 2048 2> /dev/null | openssl rsa -traditional -outform DER -out "$work/key.der" 2> /dev/null
for cpu in x86-64-v3 generic; do
    BLOOD_CPU=$cpu blood build balaur_experimental_crypto.main --release --symbols -o "$work/program-$cpu" > "$work/build-$cpu.log" 2>&1 \
        || { cat "$work/build-$cpu.log"; exit 1; }
    runs=()
    # These two leak on purpose, and have to be found.
    check $cpu 42 branch & runs+=($!)
    check $cpu 42 address & runs+=($!)
    check $cpu 0 aes & runs+=($!)
    check $cpu 0 oaep & runs+=($!)
    check $cpu 0 rsa "$work/key.der" & runs+=($!)
    for r in "${runs[@]}"; do wait "$r" || failed=1; done
    # Division takes longer for some values, and Valgrind doesn't look at that.
    objdump -d --no-show-raw-insn "$work/program-$cpu" \
        | awk '/^[0-9a-f]+ </ { f = $2 } / i?div[bwlq]? / && f ~ /balaur_experimental_crypto/ { print f, $0 }' > "$work/div-$cpu.txt"
    functions=$(objdump -t "$work/program-$cpu" | grep -c balaur_experimental_crypto || true)
    if [ "$functions" -gt 0 ] && [ ! -s "$work/div-$cpu.txt" ]; then echo "  $cpu: no division"; else
        echo "  $cpu: FAILED, divisions or no symbols, see $work/div-$cpu.txt"
        failed=1
    fi
done
exit $failed
