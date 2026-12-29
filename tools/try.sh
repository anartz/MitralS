#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# Starts the demo and lets several TLS clients talk to it. Usage: tools/try.sh [DEMO-PROGRAM]
# Needs curl, openssl and python3. Exits with 1 if anything is wrong.
set -u
cd "$(dirname "$0")/.."
work=$(mktemp -d); port=${PORT:-18443}; bad=0
demo=${1:-$work/demo}
[ $# -gt 0 ] || blood build mitrals_demo.main --opt s -o "$demo" || exit 1
"$demo" $port "$work/data" localhost cloud.local 127.0.0.1 > "$work/log" 2>&1 & server=$!
trap 'kill $server 2>/dev/null; rm -rf "$work"' EXIT
for _ in $(seq 50); do [ -s "$work/log" ] && break; sleep 0.1; done
ca=$work/data/authority.pem
check() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "WRONG $1: got '$2', not '$3'"; bad=1; fi; }
get() { curl -sS --noproxy '*' -m 10 --cacert "$ca" "$@" 2>&1; }
check "curl, by name" "$(get https://localhost:$port/)" "Hello over HTTPS"
check "curl, by another name" "$(get --resolve cloud.local:$port:127.0.0.1 https://cloud.local:$port/)" "Hello over HTTPS"
get --resolve evil.example:$port:127.0.0.1 https://evil.example:$port/ | grep -q "Hello"; check "a wrong name is refused" $? 1
curl -sS --noproxy '*' -m 10 https://localhost:$port/ 2>&1 | grep -q Hello; check "without the authority it is refused" $? 1
check "curl, with TLS 1.2" "$(get --tls-max 1.2 https://localhost:$port/)" "Hello over HTTPS"
openssl s_client -connect 127.0.0.1:$port -tls1_1 -cipher ALL@SECLEVEL=0 </dev/null 2>&1 | grep -q "alert number 70"; check "TLS 1.1 is refused" $? 0
openssl s_client -connect 127.0.0.1:$port -tls1_2 -cipher ECDHE-ECDSA-AES128-SHA:AES128-GCM-SHA256 </dev/null 2>&1 | grep -q "alert number 40"; check "weak ciphers are refused" $? 0
for suite in ECDHE-ECDSA-AES128-GCM-SHA256 ECDHE-ECDSA-AES256-GCM-SHA384 ECDHE-ECDSA-CHACHA20-POLY1305; do
    got=$(openssl s_client -connect 127.0.0.1:$port -servername localhost -CAfile "$ca" -verify_return_error -tls1_2 -cipher $suite </dev/null 2>/dev/null | grep -c "Cipher is $suite\|Verify return code: 0")
    check "openssl with $suite" $got 2
done
for suite in TLS_AES_128_GCM_SHA256 TLS_AES_256_GCM_SHA384 TLS_CHACHA20_POLY1305_SHA256; do
    got=$(openssl s_client -connect 127.0.0.1:$port -servername localhost -CAfile "$ca" -verify_return_error -ciphersuites $suite </dev/null 2>/dev/null | grep -c "Verify return code: 0\|Verification: OK")
    [ "$got" -gt 0 ]; check "openssl with $suite" $? 0
done
check "python" "$(python3 - "$ca" $port <<'P'
import socket, ssl, sys
c = ssl.create_default_context(cafile=sys.argv[1]); c.set_alpn_protocols(["h2", "http/1.1"])
with c.wrap_socket(socket.create_connection(("127.0.0.1", int(sys.argv[2])), 10), server_hostname="localhost") as s:
    s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n"); d = b""
    while b := s.recv(999): d += b
    print(s.version(), s.selected_alpn_protocol(), d.split(b"\r\n\r\n")[1].decode().strip())
P
)" "TLSv1.3 http/1.1 Hello over HTTPS"
check "the key's folder is private" "$(stat -c %a "$work/data")" 700
exit $bad
