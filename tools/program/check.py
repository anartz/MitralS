# SPDX-License-Identifier: MIT
# Copyright (C) 2026 anartz
# Checks the program MitralS from the outside. Arguments: the port for HTTPS, for HTTP, and the authority's file.
import socket, ssl, sys, time, hashlib, base64, os, select
P, H, CA = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
bad = 0
def ok(name, got, want):
    global bad
    if got == want: print("ok   ", name)
    else: bad = 1; print("WRONG", name, "\n   got ", repr(got)[:600], "\n   want", repr(want)[:600])
def ctx(v):
    c = ssl.create_default_context(cafile=CA); c.minimum_version = c.maximum_version = v
    c.set_alpn_protocols(["h2", "http/1.1"]); return c
V = {"1.3": ctx(ssl.TLSVersion.TLSv1_3), "1.2": ctx(ssl.TLSVersion.TLSv1_2)}
def con(v): return V[v].wrap_socket(socket.create_connection(("127.0.0.1", P), 20), server_hostname="localhost", suppress_ragged_eofs=False)
class Eof(Exception): pass
def answer(s, b=b"", head_only=False):
    # Reads one answer as a strict client does. Gives status, headers, body, how it ended, and what came after it.
    def more():
        nonlocal b
        d = s.recv(65536)
        if not d: raise Eof()
        b += d
    while b"\r\n\r\n" not in b: more()
    h, b = b.split(b"\r\n\r\n", 1); L = h.split(b"\r\n"); st = int(L[0].split()[1])
    hd = [(l.split(b": ", 1)[0].decode().lower(), l.split(b": ", 1)[1].decode()) for l in L[1:]]; d = dict(hd)
    if head_only or st in (204, 304) or st < 200: return st, d, b"", b
    if d.get("transfer-encoding") == "chunked":
        out = b""
        while True:
            while b"\r\n" not in b: more()
            z, b = b.split(b"\r\n", 1); z = int(z, 16)
            while len(b) < z + 2: more()
            out += b[:z]; b = b[z+2:]
            if z == 0: return st, d, out, b
    if "content-length" in d:
        n = int(d["content-length"])
        while len(b) < n: more()
        return st, d, b[:n], b[n:]
    try:
        while True: more()
    except Eof: return st, d, b, b""
def all_of(s):
    d = b""
    while b := s.recv(65536): d += b
    return d
def both_ways(s, data):
    # Sends all, and reads as much at the same time. With two threads, Python itself fails now and then.
    got, left = b"", memoryview(data); s.setblocking(False); limit = time.time() + 20
    while len(got) < len(data) and time.time() < limit:
        moved = False
        for work in ("send", "read"):
            try:
                if work == "send" and left: left = left[s.send(left[:65536]):]; moved = True
                if work == "read":
                    d = s.recv(65536); moved = True
                    if not d: return got
                    got += d
            except (ssl.SSLWantReadError, ssl.SSLWantWriteError): pass
        if not moved: select.select([s], [s] if left else [], [], 1)
    s.settimeout(20); return got
def answer_or_end(s):
    try: return answer(s)
    except (Eof, OSError): return ("no answer",)
def end(s):
    # How a connection ends: "end" is a proper one, "cut" is not.
    try: return "end" if s.recv(10) == b"" else "more"
    except ssl.SSLEOFError: return "cut"
    except ConnectionResetError: return "cut"
for v in V:
    n = lambda t: t + " (TLS " + v + ")"
    s = con(v); ok(n("ALPN"), (s.version(), s.selected_alpn_protocol()), ("TLSv" + v, "http/1.1"))
    s.sendall(b"GET /a?b HTTP/1.1\r\nHost: localhost\r\nX-Forwarded-For: 6.6.6.6\r\nX-Forwarded-Proto: http\r\nCookie: a=b\r\n\r\n")
    r = answer(s); ok(n("a plain request"), (r[0], r[2]), (200, b"GET /a?b HTTP/1.1\r\nHost: localhost\r\nCookie: a=b\r\nX-Forwarded-For: 127.0.0.1\r\nX-Forwarded-Proto: https\r\nX-Forwarded-Host: localhost\r\nConnection: close\n--\n"))
    s.sendall(b"HEAD /a HTTP/1.1\r\nHost: localhost\r\n\r\n"); r = answer(s, head_only=True); ok(n("HEAD in the same connection"), (r[0], "content-length" in r[1], r[3]), (200, True, b""))
    s.sendall(b"POST /p HTTP/1.1\r\nHost: localhost\r\nContent-Length: 5\r\n\r\nhelloGET /second HTTP/1.1\r\nHost: localhost\r\n\r\n")
    r = answer(s); q = answer(s, r[3]); ok(n("two requests at once"), (r[2][-9:], q[2][:11]), (b"\n--\nhello", b"GET /second"))
    s.sendall(b"PUT /c HTTP/1.1\r\nHost: localhost\r\nTransfer-Encoding: chunked\r\n\r\n4\r\nabcd\r\n"); time.sleep(0.05); s.sendall(b"3;x=1\r\nefg\r\n0\r\nT: 1\r\n\r\n")
    r = answer(s); ok(n("a body in chunks"), r[2][-8:], b"\nabcdefg")
    s.sendall(b"PROPFIND /dav HTTP/1.1\r\nHost: localhost\r\nDepth: 0\r\n\r\n"); r = answer(s); ok(n("a verb of WebDAV"), r[2][:13], b"PROPFIND /dav")
    s.sendall(b"GET /chunked HTTP/1.1\r\nHost: localhost\r\n\r\n"); r = answer(s); ok(n("an answer in chunks"), (r[2], "connection" in r[1]), (b"hello" * 3, False))
    s.sendall(b"GET /until HTTP/1.1\r\nHost: localhost\r\n\r\n"); r = answer(s); ok(n("an answer without a length"), (r[2], r[1].get("transfer-encoding")), (b"until the end", "chunked"))
    s.sendall(b"GET /hints HTTP/1.1\r\nHost: localhost\r\n\r\n"); r = answer(s); q = answer(s, r[3]); ok(n("early hints"), (r[0], r[1], q[2]), (103, {"link": "</a.css>"}, b"ok"))
    s.sendall(b"GET /none HTTP/1.1\r\nHost: localhost\r\n\r\n"); r = answer(s); ok(n("no content"), (r[0], r[1]), (204, {}))
    big = os.urandom(3_000_000); want = ("3000000 " + hashlib.sha256(big).hexdigest()).encode()
    s.sendall(b"POST /up HTTP/1.1\r\nHost: localhost\r\nExpect: 100-continue\r\nContent-Length: 3000000\r\n\r\n"); r = answer(s); s.sendall(big); q = answer(s, r[3])
    ok(n("sending 3 MB after 100 Continue"), (r[0], q[2].split(b"\n--\n")[1]), (100, want))
    s.sendall(b"GET /big/5000000 HTTP/1.1\r\nHost: localhost\r\n\r\n"); r = answer(s); ok(n("getting 5 MB"), hashlib.sha256(r[2]).hexdigest(), hashlib.sha256((bytes(range(256)) * 19532)[:5000000]).hexdigest())
    s.sendall(b"GET /x HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"); r = answer(s); ok(n("the end when wanted"), (r[1].get("connection"), end(s)), ("close", "end"))
    s = con(v); s.sendall(b"GET /slow HTTP/1.1\r\nHost: localhost\r\n\r\n"); t = time.time(); d = b""
    while b"data: 0" not in d: d += s.recv(9999)
    ok(n("events come at once"), time.time() - t < 0.15, True); s.close()
    s = con(v); s.sendall(b"GET /cut HTTP/1.1\r\nHost: localhost\r\n\r\n"); d = b""
    try:
        while b := s.recv(9999): d += b
        how = "end"
    except OSError: how = "cut"
    ok(n("an answer that is cut off is seen as such"), (d[-5:], how), (b"short", "cut"))
    s = con(v); s.sendall(b"GET /cutchunk HTTP/1.1\r\nHost: localhost\r\n\r\n")
    try: answer(s); how = "end"
    except (Eof, OSError): how = "cut"
    ok(n("the same in chunks"), how, "cut")
    for path, what in (("/close", "left without"), ("/junk", "can't be understood")):
        s = con(v); s.sendall(b"GET " + path.encode() + b" HTTP/1.1\r\nHost: localhost\r\n\r\n"); r = answer(s); ok(n("502 for " + path), (r[0], what in r[2].decode(), end(s)), (502, True, "end"))
    s = con(v); s.sendall(b"POST /early HTTP/1.1\r\nHost: localhost\r\nContent-Length: 200000\r\n\r\n" + b"x" * 100000); r = answer(s); ok(n("an answer before the whole request"), (r[0], r[2]), (413, b"no\n")); s.close()
    s = con(v); s.sendall(b"GET / HTTP/1.0\r\n\r\n"); r = answer(s); ok(n("HTTP/1.0"), (r[0], r[1].get("connection"), end(s)), (200, "close", "end"))
    s = con(v); s.sendall(b"GET /until HTTP/1.0\r\n\r\n"); r = answer(s); ok(n("HTTP/1.0 without a length"), (r[2], "transfer-encoding" in r[1]), (b"until the end", False))
    for raw in (b"GET / HTTP/1.1\r\n\r\n", b"POST / HTTP/1.1\r\nHost: a\r\nContent-Length: 3\r\nTransfer-Encoding: chunked\r\n\r\n", b"\x00\x01\x02 / x\r\n\r\n", b"PUT / HTTP/1.1\r\nHost: a\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\n"):
        s = con(v); s.sendall(raw); r = answer(s); ok(n("refused: " + repr(raw[:24])), (r[0], end(s)), (400, "end"))
        s = con(v); s.sendall(b"GET /a HTTP/1.1\r\nHost: x\r\n\r\n"); first = answer(s); s.sendall(raw); r = answer_or_end(s); ok(n("refused as the second: " + repr(raw[:24])), (first[0], r[0], end(s)), (200, 400, "end"))
    s = con(v); s.sendall(b"GET /latin HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"); ok(n("old letters in an answer"), b'filename="a\xf1o.pdf"\r\n' in all_of(s), True)
    s = con(v); s.sendall(b"GET / HTTP/1.2\r\nHost: x\r\nX: a\xf1o\r\nConnection: close\r\n\r\n"); d = all_of(s); ok(n("old letters in a request, and a version to come"), (b"X: a\xf1o\r\n" in d, b"GET / HTTP/1.1\r\n" in d), (True, True))
    s = con(v); s.sendall(b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n"); r = answer(s); ok(n("a head that is too long"), r[0] in (414, 431), True); s.close()
    s = con(v); key = base64.b64encode(os.urandom(16)); s.sendall(b"GET /ws HTTP/1.1\r\nHost: localhost\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: " + key + b"\r\n\r\nfirst")
    r = answer(s); d = r[3]
    while len(d) < 5: d += s.recv(99)
    data = os.urandom(700_000); got = both_ways(s, data)
    ok(n("a tunnel for WebSocket"), (r[0], r[1].get("upgrade"), r[1].get("connection"), d, got == data), (101, "websocket", "upgrade", b"first", True)); s.close()
def raw(port, data, host="127.0.0.1"):
    s = socket.create_connection((host, port), 10); s.sendall(data); d = b""
    try:
        while b := s.recv(9999): d += b
    except OSError: pass
    return d
def greeting(v):
    # The first message of a client, without a connection.
    out = ssl.MemoryBIO(); t = V[v].wrap_bio(ssl.MemoryBIO(), out, server_hostname="localhost")
    try: t.do_handshake()
    except ssl.SSLWantReadError: return out.read()
d = raw(P, greeting("1.2") + b"\x16\x03\x03\x00\x00")
ok("a server that speaks TLS 1.3 too says so in 1.2", d[35:43], b"DOWNGRD\x01")
ok("a record without anything in it, before there are keys", d[-7:], b"\x15\x03\x03\x00\x02\x02\x0a")
ok("HTTP at the port for HTTPS", raw(P, b"GET /q?w HTTP/1.1\r\nHost: localhost:%d\r\n\r\n" % P).split(b"\r\n")[:2], [b"HTTP/1.1 301 Moved Permanently", b"Location: https://localhost:%d/q?w" % P])
ok("the port for HTTP", raw(H, b"POST /q HTTP/1.1\r\nHost: localhost:%d\r\nContent-Length: 0\r\n\r\n" % H).split(b"\r\n")[:2], [b"HTTP/1.1 308 Permanent Redirect", b"Location: https://localhost:%d/q" % P])
ok("a wrong name in a redirection", raw(H, b"GET / HTTP/1.1\r\nHost: a.org/evil?x\r\n\r\n")[:12], b"HTTP/1.1 400")
if socket.has_ipv6 and os.path.exists("/proc/net/if_inet6"):
  s6 = socket.create_connection(("::1", P), 10); s6 = V["1.3"].wrap_socket(s6, server_hostname="localhost"); s6.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"); ok("the address of an IPv6 client", b"X-Forwarded-For: ::1\r\n" in answer(s6)[2], True)
sys.exit(bad)
