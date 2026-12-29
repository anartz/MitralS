#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# Checks the program with certificates of a public authority, played by Pebble. It needs no internet.
# Usage: PEBBLE=FOLDER tools/public.sh [PROGRAM]
# FOLDER is Pebble's source, https://github.com/letsencrypt/pebble, with the programs `pebble` and
# `pebble-challtestsrv` in it or in the PATH. Needs curl and python3 too.
set -u
cd "$(dirname "$0")/.."
work=$(mktemp -d); bad=0; running=""; MitralS=${1:-$work/MitralS}; export PATH="$PEBBLE:$PATH"
[ $# -gt 0 ] || blood build mitrals.main --opt s -o "$MitralS" || exit 1
trap 'kill $running 2>/dev/null; rm -rf "$work"' EXIT
root=$PEBBLE/test/certs/pebble.minica.pem; name=cloud.example.org
pebble-challtestsrv -defaultIPv6 "" -defaultIPv4 127.0.0.1 -http01 "" -https01 "" -tlsalpn01 "" -doh "" > "$work/dns" 2>&1 & running="$running $!"
(cd "$PEBBLE" && PEBBLE_VA_NOSLEEP=1 exec pebble -config test/config/pebble-config.json -strict -dnsserver 127.0.0.1:8053) > "$work/pebble" 2>&1 & running="$running $!"
python3 tools/program/behind.py 18444 & running="$running $!"; sleep 1
check() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "WRONG $1: got '$2', not '$3'"; bad=1; fi; }
get() { curl -sS --noproxy '*' -m 5 --cacert "$work/root" --resolve "*:5001:127.0.0.1" --resolve "*:5002:127.0.0.1" --resolve "*:5003:127.0.0.1" "$@" 2>&1; }
line() { head -1 | tr -d '\r'; }
start() { "$MitralS" --name $name,www.$name --email someone@example.org --to localhost:18444 --dir "$work/$1/keys" --port $2 --http $3 --authority https://localhost:14000/dir --roots "$root" 2>> "$work/$1.log" & last=$!; running="$running $last"; }
arrive() { for _ in $(seq 200); do get $1 | grep -q "^GET " && return; sleep 0.1; done; }
curl -s --noproxy '*' --cacert "$root" https://localhost:15000/roots/0 > "$work/root"
# Pebble looks for tls-alpn-01 at port 5001, and for http-01 at port 5002.
start first 5001 none; arrive https://$name:5001/
for version in 1.2 1.3; do check "by the port for HTTPS, TLS $version" "$(get --tls-max $version https://www.$name:5001/x | line)" "GET /x HTTP/1.1"; done
kill $last; wait $last 2>/dev/null; asked=$(grep -c "POST /order-plz" "$work/pebble"); start first 5001 none; sleep 1
check "after a restart at once" "$(get https://$name:5001/ | line)" "GET / HTTP/1.1"
check "without asking again" "$(grep -c "POST /order-plz" "$work/pebble")" "$asked"
kill $last; wait $last 2>/dev/null
start second 5003 5002; arrive https://$name:5003/
check "by the port for HTTP" "$(get -L http://$name:5002/y?z | line)" "GET /y?z HTTP/1.1"
check "keys are for their owner" "$(find "$work/first/keys" "$work/second/keys" -print0 | xargs -0 stat -c %a | sort -u | tr '\n' ' ')" "600 700 "
check "and in no log" "$(cat "$work"/*.log | grep -c "PRIVATE\|someone")" 0
exit $bad
