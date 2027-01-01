# To whoever goes on with this

**HTTPS for Blood, good enough to put a home server on the internet, with a repository of its own.**
Read `README.md` first, then this file, then `VENACAVA.md`, which says what the first user of the
library (a cloud server called Vena Cava) relies on.

## Where things are

| | |
|---|---|
| `lib/src/door.blood` | what a program sees: settings, status, opening, renewing, `greet` |
| `lib/src/arrival.blood` | a connection on its way in. The first bytes decide: TLS 1.3, TLS 1.2, a check by an authority, or plain HTTP |
| `lib/src/line.blood` | an open connection of any kind, for programs that serve everybody in one loop |
| `lib/src/hello.blood`, `older.blood` | reading a client's first message, and the server for TLS 1.2 |
| `lib/src/bridge.blood` | how `greet` gives back an `http.Socket` for TLS 1.2: `http` only takes a session of 1.3, so there is one inside of the program, and `keep` carries the bytes |
| `lib/src/automatic.blood` | the client for ACME (RFC 8555), with `tls-alpn-01` and `http-01` |
| `lib/src/authority.blood`, `certificate.blood` | an authority of one's own, and writing certificates and requests |
| `program/src/head.blood` | the heads and bodies of HTTP/1.1, and what is refused |
| `program/src/visit.blood` | one client, and for each of its requests one connection to the server behind |
| `program/src/gate.blood` | the one loop that serves all visits |

## What works

| | State |
|---|---|
| `Source.Local`, `Source.Files`, `Source.Plain` | work, tested; files with P-256, P-384 and RSA keys, and with a chain |
| `Source.Automatic` | works with Pebble: both kinds of checks, renewal, restart in the middle, refusals. **Never tried with Let's Encrypt** |
| One certificate for all names | works |
| TLS 1.2 | works: ECDHE with AES-GCM or ChaCha20, X25519 or P-256, extended master secret, protection against downgrades. No session resumption |
| Plain HTTP at the port for HTTPS, and port 80 | work |
| The program | works; see `README.md` for what is checked and what isn't |

Choices that aren't obvious:

- Plain HTTP is answered with `301` for `GET` and `HEAD`, as old browsers don't know `308`, and with
  `308` for all else, which keeps the verb and the body.
- With a key of RSA, TLS 1.2 is only for clients that know RSA-PSS (about 2017). The automatic
  certificates have P-256 keys, where this doesn't matter.
- Until the first certificate from a public authority is there, a temporary one is served that
  browsers don't trust (`Status.temporary`).
- An authority is asked at most once in an hour. After a failure the pause doubles, up to a day, with
  some randomness, and it is kept over a restart.
- The program opens a new connection to the server behind for each request. That is on the same
  computer in most cases, and it saves much that can go wrong.

## Limits, calculated and then measured

| | In the code | Measured |
|---|---|---|
| A client says nothing, or its first message byte by byte | 15 s | 15.0 s |
| Half a head, or a head byte by byte | 30 s | 30.0 s |
| Nothing between two requests | 120 s | 120.1 s |
| A body that stops | 600 s | 600.1 s |
| The server behind drops everything | 10 s, then `504` | 10.0 s |
| A client vanishes in the middle of a download | 600 s | 599.3 s |
| The network of an idle client is cut (TCP keep-alive: 120 + 6 × 30) | 300 s | 305.6 s |
| Visits with 256, 1,024 and 20,000 files | 104, 488 and 9,976 | never more, and all new ones served |
| Attempts to renew in the last third of a certificate, all of them failing | 1, 2, 4, 8, 16, 24, 24… hours apart, and up to a quarter more | simulated: 30 to 32 in 30 days, 6 in 53 hours |

Times and clocks, simulated with a clock that a small library moves ahead under the program, and with
Vena Cava in the same way:

| | In the code | Measured |
|---|---|---|
| A certificate for home | 90 days, renewed after 60 | new ones at day 60, 120, 180… up to 400 |
| An authority for home | 3,650 days, new dates in the last 365, with the same name and key | a device from the first day works until day 3,650, one with the new `authority.pem` goes on |
| The clock is behind by months, and put right 3 s and 20 s after the start | the next look is at 4 s and at 32 s | good again after 1.3 s and 12.3 s |
| The clock is ahead, and put right 3 s after the start | the same | 1.3 s |
| The clock says 1970 | no certificate is made, and it says why | starts well once the clock is right |

A first message in many small records is read anew each time some of it comes. With 60,000 records
each further one cost 621 µs, more than a whole handshake (about 340 µs). `HELLO_RECORDS` ends that:
it is 22 µs now. Greetings cut into 1,511 records still get in with TLS 1.3, and into 178 with 1.2.

The session inside of the program (`bridge.blood`) has a certificate that lasts 90 days too, but both
ends take the time when it was made for the present. With the real time, clients with TLS 1.2 were shut
out after 90 days.

When it is full, `turn_to_go` in `visit.blood` decides who leaves. With 256 files and about 20,000
silent connections a second, 332 to 361 of 480 ordinary visitors still got their page; with 1,024
files, all but one of 490. An order that took visitors who weren't served yet for idle ones was
worse (209 to 295), so measure when you change it.

Under load for 12 minutes, with 36,714 ordinary visits, 5,771 rude ones and 397 tunnels, nothing went
wrong, and memory went from 5.8 to 5.9 MB. In 5 minutes more, a certificate was renewed in the middle of
15,345 visits, and none noticed. 8,749 greetings and requests with random faults didn't stop it either.

Chromium 159 ignores `--ssl-version-max=tls1.2`. To try TLS 1.2 with it, build a copy without the line
with `speaks_newer` in `listen` (`arrival.blood`), and with `false` for `newer` in `begin_paper`.

Until 31 December 2026, a client of TLS 1.2 could send records without anything in them for as long as it
liked, before there were keys. `Door.advance` didn't come back meanwhile, so no time limit counted, and the
one thread of the program served nobody else: one connection with 320 Mbit/s kept another visitor waiting
for 24.7 of 25 s. In Vena Cava, each such connection took a whole core. Now the first of these records ends
the connection, and the other visitor doesn't notice (46 ms at most, as without the attack). Whatever
`Door.advance` does has to come to an end by itself, however much a client sends.

Until 1 January 2027, a big upload with TLS 1.2 through `Door.greet` sometimes stopped halfway for good: 5 of 40
with 200 MB each, several at once, and none of 102 with TLS 1.3. `carry` in `bridge.blood` held a piece for an end
where something still waited to be sent, so the poller had to tell when that was gone. But reading from the same end
sends what waits there as well (`tls.io.Stream.read` says so), and then there was nothing left to tell about.
`couple_step` looks again in that case now: 0 of 71 stopped, and slow clients cost no more of the processor than
before. The program doesn't use the bridge. It had 0 of 371 uploads and downloads stop.

If a client in Python reads and writes one TLS connection from two threads, Python itself fails now and
then (9 of 600 tunnels, 0 of 600 with one thread). Don't take that for a fault of the server.

## What to do next

1. **One visit to Let's Encrypt's staging server** with a real name
   (`--authority https://acme-staging-v02.api.letsencrypt.org/directory`), and only then the real one.
2. Firefox, Safari, an old Android; a real computer with ARM; IPv6; some days without a pause.
3. A first release with a tag, so that others can write
   `blood pkg add github:anartz/MitralS@v0.1.0 --path lib`. Ask the owner before it.
4. Somebody else has to look at the encryption: `older.blood`, `hello.blood` and `certificate.blood`.
5. If there is a need: HTTP/2, several servers behind it by name.

## Windows

The library works there since 30 December 2026. Three things are different, each where `std.os.target()`
is asked:

- Windows has no pairs of connected sockets, which `bridge.blood` needs for TLS 1.2. `inner_pair` makes one
  over a port that only this computer reaches and that is open for a moment. The end that connects sends 16
  random bytes, and the other one checks them, as another program could have come to the port first. This
  is why `Door.carry` needs `Random`.
- Files have no modes there, so `authority.blood` doesn't change them. The folder says who may read the key.
- `door_tests.blood` leaves out the modes for the same reason.

It was tried inside Vena Cava on Windows Server 2022 and 2025: the tests of this library, and visits with TLS
1.2 and 1.3. `program/` and `demo/` weren't tried there.

## Tests that need no internet

[Pebble](https://github.com/letsencrypt/pebble) is a small ACME server made for testing by Let's
Encrypt. It runs locally and does real `tls-alpn-01` and `http-01` checks. It refuses some valid
requests on purpose, so that clients learn to try again. Give it its own root through a test-only
trust store: `Settings.roots`, or `--roots` for the program. `tools/public.sh` does all that. Don't
test against Let's Encrypt's real server.

## Blood 0.0.30

**Always the newest version of Blood**, here and in Vena Cava: that is the owner's rule. On 1 January
2027 it is 0.0.30 (`toolchain: "0.0.30"`).

    https://github.com/anomalyco/blood/releases/download/v0.0.30/blood-0.0.30-linux-x86_64.tar.gz
    SHA-256 634709a5df3dcea0b6922ad6d48c426cfe92987f1457c4a13e678ab4915cf1ab

Unpack it to `~/.blood/toolchains/v0.0.30` and run `blood toolchain default 0.0.30` with it. In that
folder, `share/skill/SKILL.md`, `std.sig` and `pkg.sig` describe the language and every function of this
version. Most examples on the web are for others.

When there is a newer one, change `toolchain` in `workspace.blood`, run `blood pkg lock`, mend what `blood check`
refuses, repeat all checks, and measure the speeds in the README again. Both repositories change
together, as Vena Cava has a copy of `lib/`.

From 0.0.29 to 0.0.30 nothing had to change. On Linux both make the same program, byte for byte: for a PC, for
any PC of 64 bits and for ARM. So what was measured and checked with 0.0.29 holds for 0.0.30. The parts and the
three scripts for checks in `tools/` were run again all the same, and all went well. For Windows one function
differs, in how it copies two bytes; it wasn't tried there. To build for ARM, Blood asks for clang 18 or newer now.

From 0.0.28 to 0.0.29 one line had to change, in `bridge.blood`: `tls.Tls.open_client` asks which groups the
client offers. An empty list means X25519 and then P-256, as 0.0.28 always did. Both versions, measured five
times each and taking turns:

| | 0.0.28 | 0.0.29 |
|---|---|---|
| Size of the program | 1,725,000 bytes | 1,629,496 bytes |
| Small answers | 16,073 a second | 17,118 |
| Answers of 30 kB | 11,670 a second | 12,473 |
| New visitors, each with a handshake | 2,436 a second | 2,670 |
| One big file, TLS 1.3 | 885 MB a second | 899 |
| One big file, TLS 1.2 | 635 MB a second | 851 |
| Memory of an idle connection | 15.4 kB | 14.5 kB |

This machine was slower than the one of the day before, so compare only within a table: 0.0.28 gave 18,584
small answers there and 16,073 here. The big file with TLS 1.3 went from 647 to 979 MB a second with 0.0.29,
too far apart to tell the two versions from each other.

With 0.0.29, everything in `tools/` was repeated, `tools/program.sh` also on an emulated PC of 2008 and an
emulated Raspberry Pi 4. So were Chromium 159 with both versions of TLS, 3 minutes of `long.py`, and 14,205
damaged greetings and requests, during which none of 6,009 ordinary visits failed. All went well. The library
also compiles for Windows. **Not repeated**: the tests on Windows itself, the simulated years and clocks, the
authority that behaves badly, and a renewal in the middle of visits.

Since 0.0.29, Blood refuses to work in a folder that asks for an older one. `BLOOD_TOOLCHAIN=local` in front of a
command allows it.

From 0.0.26 to 0.0.28:

- `Grant` in `workspace.blood` names its `source`.
- TLS is a service now, `tls.Tls`, that the program provides once in `main` (`tls.Unaudited`). Whatever
  reads, writes or closes an encrypted connection has it among its `needs`, `http.Socket` too. A
  connection only works with the provider that made it, so the library never provides one of its own.
- `tls.Server` and `tls.Conn` take the place of `tls.TlsServer` and `tls.ServerHandshake`. They have to be
  given back with `tls.Tls.close_server` and `tls.Tls.close`, which is why `Door.close` needs `tls.Tls`.

Blood keeps all connections in a table since then, and each takes 2.6 kB more. Memory doesn't grow over
repeated waves of 3,000 visitors. Both versions, measured five times each and taking turns:

| | 0.0.26 | 0.0.28 |
|---|---|---|
| Size of the program | 1,678,000 bytes | 1,711,560 bytes |
| Small answers | 18,849 a second | 18,584 |
| Answers of 30 kB | 13,460 a second | 12,795 |
| New visitors, each with a handshake | 2,877 a second | 2,924 |
| One big file, TLS 1.3 | 1,072 MB a second | 994 |
| One big file, TLS 1.2 | 761 MB a second | 775 |
| Memory of an idle connection | 12.5 kB | 15.1 kB |

With 0.0.28, everything in `tools/` was repeated, and also: Chromium 159 with both versions of TLS, 400 days
and ten and a half years of renewals, clocks that are put right, 19 ways in which an authority can behave
badly, 5,786 damaged greetings and requests, and a renewal in the middle of 3,042 visits. All went well.

From 0.0.23 to 0.0.26 only `automatic.blood` had to change: `http.Pool` is gone, and the authority is
asked through `http.Client` now (`http.ClientFetch`, with a new connection for each question, so that
nothing stays open or waits in between). Both versions, measured five times each and taking turns:

| | 0.0.23 | 0.0.26 |
|---|---|---|
| Size of the program | 1,789,704 bytes | 1,678,000 bytes |
| Small answers | 17,238 a second | 18,914 |
| New visitors, each with a handshake | 3,029 a second | 2,884 |
| One big file, TLS 1.3 | 1,008 MB a second | 1,033 |
| One big file, TLS 1.2 | 775 MB a second | 776 |
| Memory of an idle connection | 12.4 kB | 12.2 kB |

Handshakes got a little slower. The least of 0.0.23 (2,931) is above the most of 0.0.26 (2,922).

What cost time here, found with 0.0.23:

- `linear` values (`Fd`, `TlsServer`, `Socket`, `Task`) must be used up on every way out. `defer`
  is the easy way.
- A borrowed `Option<Door>` as a parameter is refused in another package. That is why there is
  `Source.Plain` and no optional door.
- Don't mark `Door` as `linear`: `fork` couldn't take it along then. It must be closed even so.
- `return` can't leave a `fork`. Put the body in a function.
- Waiting on a channel, a semaphore or `accept` inside a `scope` wakes up several times a second.
  160 waiting tasks cost 778 wake-ups a second in Vena Cava; one task per live connection costs 3.
- `catch` arms name the type (`tls.CertWriteError.BadHost`), not just `.BadHost`.
- The poller refuses to look for nothing. `MitralS.watch` takes the connection out instead.
- `connect_finish` says that all is well before the poller has said anything. Ask it only after that.
- `std.sys.Waker`: a poller has one, with one token.
- A `linear` field can't be overwritten: `std.mem.replace`, and use up the old one.
- Waiting in the poller inside of a `scope` wakes up more than once in a second. The program only has
  a `scope` while it gets certificates.
- Memory of a crowd stays with the program until `std.mem.trim_heap()`.
- A package in `deps` can't also have a `Grant`.
- A tail expression in front of `catch` must be on the same line as the `catch`.

## Known around Blood

- Blood's `http.BoundServer.run_tls` serves HTTPS with a fixed certificate. It has no renewal.
- `github.com/DeandreT/tunica`: TLS client and server protocols for Blood, by somebody else. Found
  in a search and not examined.
- No ACME client in Blood was found (29 December 2026), which doesn't prove there is none.
- Blood's authors say that their TLS is **unaudited and not for production**. Say so plainly
  wherever this product is offered, and don't call it safe.

## Rules of the house

- English first, Spanish second, in texts, pictures and documentation.
- Light: no standing threads, no polling, no C, small programs. Measure and write it down.
- MIT headers, short plain comments, no abbreviations in names.
- Keep keys readable for their owner only, and never write one to a log.
- The name is MitralS, chosen by the owner and spelled exactly like that, in code too: the package and
  the namespace of the library are `MitralS`. A program can't be called so inside: `blood check` and
  `blood build` 0.0.30 refuse a `main` whose namespace begins with a capital. So the program
  is `mitrals`, and the demo `mitrals_demo`. The repository is `github.com/anartz/MitralS`.
- Ask the owner before the first release.
