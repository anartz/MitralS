# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# A web server to stand behind Mitral in tests. It shows what arrives, byte by byte where that matters.
import socket, sys, threading, time, hashlib, base64
def recv_head(c, b=b""):
    while b"\r\n\r\n" not in b:
        d = c.recv(65536)
        if not d: return None, b
        b += d
    h, r = b.split(b"\r\n\r\n", 1); return h, r
def more(c):
    d = c.recv(65536)
    if not d: raise OSError("it left")
    return d
def body(c, h, r):
    low = h.lower(); n = 0
    if b"transfer-encoding: chunked" in low:
        out = b""
        while True:
            while b"\r\n" not in r: r += more(c)
            size, r = r.split(b"\r\n", 1); size = int(size, 16)
            while len(r) < size + 2: r += more(c)
            out += r[:size]; r = r[size+2:]
            if size == 0: return out
    for l in low.split(b"\r\n"):
        if l.startswith(b"content-length:"): n = int(l.split(b":")[1])
    if b"expect: 100-continue" in low: c.sendall(b"HTTP/1.1 100 Continue\r\n\r\n")
    s = hashlib.sha256(r); got = len(r)
    if n > 1000000:
        while got < n:
            d = c.recv(65536)
            if not d: break
            s.update(d); got += len(d)
        return ("%d %s" % (got, s.hexdigest())).encode()
    while len(r) < n: r += more(c)
    return r
def serve(c):
    try:
        h, r = recv_head(c)
        if h is None: return
        verb, path, _ = h.split(b"\r\n")[0].split(b" ")
        if path == b"/ws":
            key = [l.split(b": ")[1] for l in h.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
            acc = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
            c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
            if r: c.sendall(r)
            while d := c.recv(65536): c.sendall(d)
        elif path == b"/early": c.sendall(b"HTTP/1.1 413 Too Big\r\nContent-Length: 3\r\n\r\nno\n")
        elif path == b"/close": return
        elif path == b"/junk": c.sendall(b"SSH-2.0-x\r\n\r\n")
        elif path == b"/cut": c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nshort")
        elif path == b"/cutchunk": c.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nshort\r\n")
        elif path == b"/chunked":
            c.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
            for i in range(3): c.sendall(b"5\r\nhello\r\n"); time.sleep(0.05)
            c.sendall(b"0\r\nX-Late: 1\r\n\r\n")
        elif path == b"/until": c.sendall(b"HTTP/1.0 200 OK\r\n\r\nuntil the end")
        elif path == b"/slow":
            c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n\r\n")
            for i in range(5): c.sendall(b"data: %d\n\n" % i); time.sleep(0.2)
        elif path == b"/hints": c.sendall(b"HTTP/1.1 103 Early Hints\r\nLink: </a.css>\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        elif path == b"/latin": c.sendall(b"HTTP/1.1 200 OK\r\nContent-Disposition: attachment; filename=\"a\xf1o.pdf\"\r\nContent-Length: 2\r\n\r\nok")
        elif path == b"/none": c.sendall(b"HTTP/1.1 204 No Content\r\n\r\n")
        elif path.startswith(b"/big/"):
            n = int(path[5:]); c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % n); p = bytes(range(256)) * 256
            while n > 0: c.sendall(p[:n]); n -= min(n, len(p))
        else:
            b = body(c, h, r); t = h + b"\n--\n" + b
            c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\n\r\n" % len(t) + (b"" if verb == b"HEAD" else t))
    except (OSError, ValueError): pass
    finally: c.close()
s = socket.create_server(("127.0.0.1", int(sys.argv[1])), backlog=512)
while True: threading.Thread(target=serve, args=(s.accept()[0],), daemon=True).start()
