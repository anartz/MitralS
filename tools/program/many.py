# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 anartz
# Opens many connections, each with one request, keeps them open, and asks again at the end. Arguments: port, authority, how many, version.
import asyncio, ssl, sys, time, os
port, ca, n, v = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
c = ssl.create_default_context(cafile=ca); c.minimum_version = c.maximum_version = getattr(ssl.TLSVersion, "TLSv1_" + v)
Q = b"GET /small HTTP/1.1\r\nHost: localhost\r\n\r\n"
def rss(): return next(int(l.split()[1]) for l in open("/proc/%s/status" % sys.argv[5]) if l.startswith("VmRSS"))
async def one(sem):
    async with sem:
        r, w = await asyncio.open_connection("127.0.0.1", port, ssl=c, server_hostname="localhost")
        w.write(Q); h = await r.readuntil(b"\r\n\r\n"); b = await r.readexactly(13); assert b == b"hello, world\n"; return r, w
async def main():
    a = rss(); t = time.time(); sem = asyncio.Semaphore(200)
    L = await asyncio.gather(*(one(sem) for _ in range(n)), return_exceptions=True); good = [x for x in L if isinstance(x, tuple)]; t = time.time() - t
    b = rss(); await asyncio.sleep(1); bad = 0
    async def again(r, w):
        nonlocal bad
        try: w.write(Q); await r.readuntil(b"\r\n\r\n"); await r.readexactly(13)
        except Exception as e: bad += 1
    await asyncio.gather(*(again(*x) for x in good))
    print("TLS 1.%s: %d of %d open at once, %.1f s; memory %d -> %d kB, %.1f kB each; failed the second time: %d; %s" % (v, len(good), n, t, a, b, (b - a) / max(1, len(good)), bad, {str(x)[:80] for x in L if not isinstance(x, tuple)} or ""))
    for _, w in good: w.transport.abort()
asyncio.run(main())
