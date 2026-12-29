#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# Measures speed and memory in front of nginx, in less than a minute. Usage: tools/speed.sh [PROGRAM]
# Needs nginx, wrk, curl and python3.
set -u
cd "$(dirname "$0")/.."; tools=$PWD/tools/program; work=$(mktemp -d); chmod 755 "$work"; MitralS=$(realpath "${1:-$work/MitralS}" 2>/dev/null); ulimit -n 20000
[ $# -gt 0 ] || blood build mitrals.main --opt s -o "$MitralS" || exit 1
mkdir "$work/www"; echo "hello, world" > "$work/www/small"; head -c 30000 /dev/urandom > "$work/www/page"; head -c 200000000 /dev/zero > "$work/www/big"
echo "worker_processes 1; daemon off; pid $work/pid; error_log $work/errors; events { worker_connections 15000; }
http { access_log off; keepalive_requests 1000000; client_body_temp_path $work/b; proxy_temp_path $work/p; fastcgi_temp_path $work/f; uwsgi_temp_path $work/u; scgi_temp_path $work/s;
server { listen 127.0.0.1:18444 backlog=4096; root $work/www; } }" > "$work/nginx.conf"
nginx -c "$work/nginx.conf" 2>/dev/null & nginx=$!
"$MitralS" --home --name localhost --to 127.0.0.1:18444 --dir "$work/keys" --port 18443 2>/dev/null & MitralS=$!
trap 'kill $nginx $MitralS 2>/dev/null; rm -rf "$work"' EXIT; sleep 1; at=https://localhost:18443; ca=$work/keys/authority.pem
rate() { wrk -t2 -c64 -d5 --latency "$@" | grep -E "Requests/sec|Socket|Non-2xx|99%" | tr -s ' \n' ' '; echo; }
memory() { grep VmRSS /proc/$MitralS/status | tr -s '\t ' ' '; }
echo "at the start:      $(memory)"
echo "nginx alone:       $(rate http://127.0.0.1:18444/small)"
echo "small answers:     $(rate $at/small)"
echo "30 kB each:        $(rate $at/page)"
echo "a new visitor each: $(rate -H 'Connection: close' $at/small)"
for version in 1.3 1.2; do echo "200 MB, TLS $version:   $(curl -s --noproxy '*' --cacert "$ca" --tls-max $version -o /dev/null -w '%{speed_download} bytes in a second' $at/big)"; done
python3 "$tools/many.py" 18443 "$ca" 5000 3 $MitralS; sleep 1
echo "after all left:    $(memory)"
