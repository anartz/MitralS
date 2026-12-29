# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# Requests that two programs could read in two ways, which is how one is smuggled within another.
# MitralS has to refuse them or to pass on only what is clear. All are sent at once, each with a host
# of its own. Usage: ambiguous.py PORT AUTHORITY PORT-BEHIND, where nobody listens behind yet.
import re, socket, ssl, sys, threading
PORT, CA, BEHIND = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])
G, H, C = b"GET / HTTP/1.1\r\nHost: a\r\n", b"POST / HTTP/1.1\r\nHost: a\r\n", b"Transfer-Encoding: chunked\r\n"
LIE, EVIL, END = b"X-Forwarded-For: 6.6.6.6", b"GET /evil HTTP/1.1\r\nHost: evil\r\n\r\n", b"0\r\n\r\n"
# For each its name, what is sent, and the right status. Those with 400 may have reached the server
# behind only up to the fault.
CASES = [
    ("a folded line", G + b"X: b\r\n " + LIE + b"\r\n\r\n", 400),
    ("a bare CR in a value", G + b"X: b\r" + LIE + b"\r\n\r\n", 400),
    ("a bare LF at the end of a line", G + b"X: b\n" + LIE + b"\r\n\r\n", 400),
    ("bare LF everywhere", b"GET / HTTP/1.1\nHost: a\n" + LIE + b"\n\n", 400),
    ("a zero byte in a value", G + b"X: b\0c\r\n\r\n", 400),
    ("two hosts", G + b"Host: b\r\n\r\n", 400),
    ("a space before a colon", G + b"X-Forwarded-For : 6.6.6.6\r\n\r\n", 400),
    ("a space before the colon of chunked", H + b"Transfer-Encoding : chunked\r\n\r\n" + END + EVIL, 400),
    ("underscores instead of dashes", G + b"X_Forwarded_For: 6.6.6.6\r\nX-Forwarded_For: 6.6.6.6\r\n\r\n", 200),
    ("a length with a plus", H + b"Content-Length: +3\r\n\r\nabc", 400),
    ("two different lengths", H + b"Content-Length: 3\r\nContent-Length: 30\r\n\r\nabc" + EVIL, 400),
    ("the same length twice", H + b"Content-Length: 3\r\nContent-Length: 3\r\n\r\nabc", 200),
    ("a list of lengths", H + b"Content-Length: 3, 3\r\n\r\nabc", 400),
    ("a negative length", H + b"Content-Length: -1\r\n\r\n", 400),
    ("a length in hexadecimal", H + b"Content-Length: 0x3\r\n\r\nabc", 400),
    ("a length above 64 bits", H + b"Content-Length: 18446744073709551619\r\n\r\nabc", 400),
    ("a length and chunked", H + b"Content-Length: 4\r\n" + C + b"\r\n" + END + EVIL, 400),
    ("chunked, identity", H + b"Transfer-Encoding: chunked, identity\r\n\r\n" + END, 400),
    ("xchunked", H + b"Transfer-Encoding: xchunked\r\n\r\n" + END, 400),
    ("chunked twice", H + C + C + b"\r\n" + END, 400),
    ("gzip, chunked", H + b"Transfer-Encoding: gzip, chunked\r\n\r\n" + END, 501),
    ("chunked after an odd space", H + b"Transfer-Encoding:\x0bchunked\r\n\r\n" + END, 400),
    ("Transfer_Encoding", H + b"Transfer_Encoding: chunked\r\nContent-Length: 5\r\n\r\n" + END, 200),
    ("Content_Length", H + b"Content_Length: 50\r\nContent-Length: 3\r\n\r\nabc", 200),
    ("a length only for the next one", H + b"Connection: content-length\r\nContent-Length: 3\r\n\r\nabc", 400),
    ("a host only for the next one", G + b"Connection: host, x-forwarded-for\r\n\r\n", 400),
    ("a chunk with a bare LF", H + C + b"\r\n3\nabc\r\n" + END, 400),
    ("a chunk above 64 bits", H + C + b"\r\nfffffffffffffffff\r\nabc\r\n" + END, 400),
    ("the size of a chunk with 0x", H + C + b"\r\n0x3\r\nabc\r\n" + END, 400),
    ("a chunk with something more", H + C + b"\r\n3;a=b\r\nabc\r\n" + END, 200),
    ("a chunk without its end", H + C + b"\r\n3\r\nabcX\r\n" + END, 400),
    ("a header after the last chunk", H + C + b"\r\n3\r\nabc\r\n0\r\n" + LIE + b"\r\n\r\n", 200),
    ("another server in the first line", b"GET http://a/x HTTP/1.1\r\nHost: b\r\n\r\n", 200),
    ("a space in the address", b"GET /a b HTTP/1.1\r\nHost: a\r\n\r\n", 400),
    ("bytes above 127 in the address", b"GET /\xff\xe1 HTTP/1.1\r\nHost: a\r\n\r\n", 400),
    ("bytes above 127 in a value", G + b"X: \xff\xe1\r\n\r\n", 200),
    ("HTTP/1.2", b"GET / HTTP/1.2\r\nHost: a\r\n\r\n", 200),
    ("HTTP/2 without asking", b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n", 505),
    ("no version", b"GET /\r\n\r\n", 400),
    ("OPTIONS *", b"OPTIONS * HTTP/1.1\r\nHost: a\r\n\r\n", 200),
    ("a request behind another one", G + b"\r\n" + EVIL, 200),
]
HOST = re.compile(rb"(Host: |http://)a(?=[\r\n/])")
seen, answers, lock = {}, {}, threading.Lock()

def behind(c):
    data = b""; c.settimeout(1)
    try:
        while x := c.recv(65536): data += x
    except OSError: pass
    who = re.search(rb"Host: ([^\r]*)", data)
    with lock: seen.setdefault(who[1].decode() if who else "?", []).append(data)
    try: c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"); c.close()
    except OSError: pass

def listen(l):
    while True: threading.Thread(target=behind, args=(l.accept()[0],), daemon=True).start()

def send(n, data):
    s = context.wrap_socket(socket.create_connection(("127.0.0.1", PORT), 20), server_hostname="localhost")
    s.sendall(HOST.sub(lambda m: m[1] + b"case%d" % n, data)); got = b""
    try:
        while x := s.recv(9999): got += x; s.settimeout(2)
    except OSError: pass
    answers[n] = got; s.close()

context = ssl.create_default_context(cafile=CA)
threading.Thread(target=listen, args=(socket.create_server(("127.0.0.1", BEHIND), backlog=128),), daemon=True).start()
all_of = [threading.Thread(target=send, args=(n, data)) for n, (_, data, _) in enumerate(CASES)]
for t in all_of: t.start()
for t in all_of: t.join()
bad = 0
for n, (name, data, want) in enumerate(CASES):
    status = answers.get(n, b"")[9:12].decode(); there = b"".join(seen.get("case%d" % n, []))
    fault = f"answered '{status}', not {want}" if status != str(want) else "a lie went through" if b"6.6.6.6" in there else "something was smuggled" if b"/evil" in there or there.count(b" HTTP/1.1\r\n") > 1 else ""
    if fault: bad = 1; print(f"WRONG {name}: {fault}: {there[:200]}")
if "evil" in seen and len(seen["evil"]) != 1: bad = 1; print("WRONG the second request of a connection came", len(seen["evil"]), "times")
if "?" in seen: bad = 1; print("WRONG something without a host went through:", seen["?"][0][:200])
if not bad: print(f"ok    {len(CASES)} ambiguous requests")
sys.exit(bad)
