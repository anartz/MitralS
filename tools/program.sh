#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# Checks the program from the outside, with both versions of TLS. Usage: tools/program.sh [PROGRAM...]
# Behind a program there can be more words, such as an emulator in front of it:
#   tools/program.sh qemu-aarch64-static -L /usr/aarch64-linux-gnu ./MitralS
# Needs curl, openssl and python3. Exits with 1 if anything is wrong.
set -u
cd "$(dirname "$0")/.."
work=$(mktemp -d); port=${PORT:-18443}; bad=0; running=""
if [ $# -gt 0 ]; then program=("$@"); else program=("$work/MitralS"); blood build mitrals.main --opt s -o "$work/MitralS" || exit 1; fi
trap 'kill $running 2>/dev/null; rm -rf "$work"' EXIT
check() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "WRONG $1: got '$2', not '$3'"; bad=1; fi; }
get() { curl -sS --noproxy '*' -m 15 "$@" 2>&1; }
line() { head -1 | tr -d '\r'; }
# start NAME PORT OPTION... : waits until it says what it has to say about certificates.
start() {
    local name=$1 port=$2; shift 2
    "${program[@]}" --dir "$work/$name" --port $port "$@" 2> "$work/$name.log" & running="$running $!"
    for _ in $(seq 100); do grep -q "good until\|yet\|MitralS:" "$work/$name.log" && break; sleep 0.1; done
}

python3 tools/program/behind.py $((port+1)) & running="$running $!"
start home $port --home --name localhost,127.0.0.1 --to 127.0.0.1:$((port+1)) --http $((port+2))
python3 tools/program/check.py $port $((port+2)) "$work/home/authority.pem" || bad=1

start doubt $((port+9)) --home --name localhost --to 127.0.0.1:$((port+10))
python3 tools/program/ambiguous.py $((port+9)) "$work/doubt/authority.pem" $((port+10)) || bad=1

# Nobody behind it, then somebody, then nobody again.
start alone $((port+3)) --home --name localhost --to localhost:$((port+4)); ca=$work/alone/authority.pem
check "nobody is behind it" "$(get --cacert "$ca" -o /dev/null -w '%{http_code}' https://localhost:$((port+3))/)" 502
python3 tools/program/behind.py $((port+4)) & behind=$!; sleep 0.7
check "somebody has come" "$(get --cacert "$ca" https://localhost:$((port+3))/ | line)" "GET / HTTP/1.1"
kill $behind; wait $behind 2>/dev/null
check "and has gone" "$(get --cacert "$ca" -o /dev/null -w '%{http_code}' https://localhost:$((port+3))/)" 502
start again $port --home --name localhost --to localhost:1
check "a port that is in use" "$(grep -c "can't open port $port" "$work/again.log")" 1

# Certificates from files, with another one between them and the root.
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$work/root.key" -out "$work/root.pem" -subj "/CN=Test root" -days 30 2>/dev/null
openssl req -newkey rsa:2048 -nodes -keyout "$work/middle.key" -out "$work/middle.csr" -subj "/CN=Test middle" 2>/dev/null
openssl x509 -req -in "$work/middle.csr" -CA "$work/root.pem" -CAkey "$work/root.key" -days 20 -out "$work/middle.pem" -extfile <(printf 'basicConstraints=critical,CA:TRUE\nkeyUsage=keyCertSign') 2>/dev/null
next=$((port+5))
for kind in P-256 P-384 rsa:2048; do
    key="-newkey ec -pkeyopt ec_paramgen_curve:$kind"; [ $kind = rsa:2048 ] && key="-newkey $kind"
    openssl req $key -nodes -keyout "$work/$kind.key" -out "$work/leaf.csr" -subj "/CN=localhost" 2>/dev/null
    openssl x509 -req -in "$work/leaf.csr" -CA "$work/middle.pem" -CAkey "$work/middle.key" -days 10 -out "$work/leaf.pem" -extfile <(printf 'subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth') 2>/dev/null
    cat "$work/leaf.pem" "$work/middle.pem" > "$work/$kind.pem"
    start files-$next $next --name localhost --cert "$work/$kind.pem" --key "$work/$kind.key" --to 127.0.0.1:$((port+1))
    for version in 1.3 1.2; do check "a $kind certificate from a file, TLS $version" "$(get --cacert "$work/root.pem" --tls-max $version https://localhost:$next/ | line)" "GET / HTTP/1.1"; done
    next=$((next+1))
done
start wrong $next --name localhost --cert "$work/P-256.pem" --key "$work/P-384.key" --to localhost:1
check "a key of another certificate" "$(grep -c "belongs to another certificate" "$work/wrong.log")" 1
start names $next --name localhost --to localhost:1
check "a public authority for a private name" "$(grep -c "no public authority" "$work/names.log")" 1
exit $bad
