# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# Clients of all manners for a long time. Writes one line in each minute. Arguments: port, process, minutes.
import ssl, socket, sys, time, random, os, threading, hashlib, base64
P, pid, end = int(sys.argv[1]), sys.argv[2], time.time() + float(sys.argv[3]) * 60
C = []
for v in ("TLSv1_2", "TLSv1_3"):
    c = ssl.create_default_context(); c.check_hostname = False; c.verify_mode = ssl.CERT_NONE; c.minimum_version = c.maximum_version = getattr(ssl.TLSVersion, v); C.append(c)
N = {}; lock = threading.Lock(); serials = {}
def count(k):
    with lock: N[k] = N.get(k, 0) + 1
def con():
    s = socket.create_connection(("127.0.0.1", P), 15); s.setsockopt(6, 1, 1); return random.choice(C).wrap_socket(s, server_hostname="soak.example.org")
def read_all(s, want):
    d = b""
    while want not in d:
        b = s.recv(65536)
        if not b: raise OSError("end")
        d = d[-200:] + b
def good():
    s = con(); d = hashlib.sha256(s.getpeercert(True)).hexdigest()[:8]
    with lock: serials.setdefault(d, time.time())
    for _ in range(random.randint(1, 6)):
        k = random.random()
        if k < .5: s.sendall(b"GET /a HTTP/1.1\r\nHost: x\r\n\r\n"); read_all(s, b"\n--\n")
        elif k < .7: n = random.randint(1, 900000); s.sendall(b"POST /u HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % n + b"z" * (n - 5) + b"final"[-n:]); read_all(s, b"final")
        elif k < .85: s.sendall(b"GET /chunked HTTP/1.1\r\nHost: x\r\n\r\n"); read_all(s, b"0\r\n\r\n")
        else:
            n = random.randint(1, 3000000); s.sendall(b"GET /big/%d HTTP/1.1\r\nHost: x\r\n\r\n" % n); d = b""
            while b"\r\n\r\n" not in d: d += s.recv(65536)
            left = n - len(d.split(b"\r\n\r\n", 1)[1])
            while left > 0:
                b = s.recv(65536)
                if not b: raise OSError("cut")
                left -= len(b)
    s.close()
def rude():
    k = random.randint(0, 6); r = socket.create_connection(("127.0.0.1", P), 15)
    if k == 0: r.sendall(os.urandom(random.randint(1, 3000)))
    elif k == 1: r.sendall(b"\x16\x03\x01\x02\x00\x01" + os.urandom(random.randint(0, 600)))
    elif k == 2: r.sendall(b"GET / HTTP/1.1\r\nHost: a\r\n\r\n"); r.recv(999)
    elif k == 3: time.sleep(random.random() * 20)
    else:
        r = C[random.randint(0, 1)].wrap_socket(r, server_hostname="soak.example.org")
        if k == 4: r.sendall(b"GET /big/90000000 HTTP/1.1\r\nHost: x\r\n\r\n"); r.recv(999)
        elif k == 5: r.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 900000\r\n\r\nabc")
        else: r.sendall(os.urandom(500)); 
    r.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0\0\0\0\0" if random.random() < .5 else b"\0" * 8); r.close()
def run(f, pause):
    while time.time() < end:
        try: f(); count(f.__name__)
        except (OSError, ValueError) as e: count(f.__name__ + " " + str(e)[:40] if f is good else f.__name__)
        time.sleep(random.random() * pause)
def tunnel():
    # One WebSocket for the whole time, with a word now and then.
    s = con(); s.settimeout(30); s.sendall(b"GET /ws HTTP/1.1\r\nHost: x\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Key: %s\r\n\r\n" % base64.b64encode(os.urandom(16))); read_all(s, b"\r\n\r\n")
    while time.time() < end:
        w = os.urandom(random.randint(1, 5000)); s.sendall(w); d = b""
        while len(d) < len(w):
            b = s.recv(9999)
            if not b: count("TUNNEL ENDED"); return
            d += b
        count("tunnel" if d == w else "TUNNEL WRONG"); time.sleep(random.choice([0.1, 2, 20]))
T = [threading.Thread(target=run, args=(good, .3), daemon=True) for _ in range(12)] + [threading.Thread(target=run, args=(rude, .3), daemon=True) for _ in range(12)] + [threading.Thread(target=tunnel, daemon=True) for _ in range(4)]
for t in T: t.start()
start = time.time()
while time.time() < end:
    time.sleep(60); st = open("/proc/%s/status" % pid).read(); cpu = open("/proc/%s/stat" % pid).read().split()
    print("%3d min, %s kB, %d files, %d s of work, certificates %d, %s" % ((time.time() - start) / 60, [l.split()[1] for l in st.split("\n") if l.startswith("VmRSS")][0], len(os.listdir("/proc/%s/fd" % pid)), (int(cpu[13]) + int(cpu[14])) / 100, len(serials), dict(sorted(N.items()))), flush=True)
time.sleep(25); print("after all left: %d files" % len(os.listdir("/proc/%s/fd" % pid)), [l for l in open("/proc/%s/status" % pid) if l.startswith("VmRSS")], flush=True)
