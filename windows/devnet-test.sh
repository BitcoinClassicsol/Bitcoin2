#!/usr/bin/env bash
# Linux/Mono integration test against a newly initialized development-only node.
set -euo pipefail
if [ "$#" -ne 1 ] || [ ! -x "$1" ]; then
    echo 'Usage: ./devnet-test.sh /absolute/path/to/bitcoin2d' >&2
    exit 2
fi
node="$(realpath "$1")"
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
pid=""
cleanup() {
    if [[ -n "$pid" ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    rm -rf -- "$tmp"
}
trap cleanup EXIT
export HOME="$tmp"
cd "$here"
mcs -target:exe -r:System.Runtime.Serialization -r:System.Xml -out:"$tmp/Tests.exe" Devnet.cs Tests.cs
"$node" -chain=bitcoin2dev -server=1 -rpcport=28443 -noconf -fallbackfee=0.0002 -listen=0 -connect=0 -dnsseed=0 -discover=0 >"$tmp/startup.log" 2>&1 &
pid="$!"
for n in {1..120}; do
    if ! kill -0 "$pid" 2>/dev/null; then
        tail -n 12 "$tmp/startup.log" >&2
        exit 1
    fi
    if grep -q 'Done loading' "$tmp/startup.log"; then
        mono "$tmp/Tests.exe" --fresh-devnet
        exit 0
    fi
    sleep 0.25
done
echo 'The disposable devnet node did not start within 30 seconds.' >&2
exit 1
