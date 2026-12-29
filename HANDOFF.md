# To whoever goes on with this

You get a small, working base and the job of making it a product: **HTTPS for Blood, good enough to
put a home server on the internet, with a repository of its own.** Read this file first, then
`VENACAVA.md`, which says what the first user of the library (a cloud server called Vena Cava)
relies on. `lib/` is less than 400 lines; read it all.

## What works now

| | State |
|---|---|
| `Door` with an authority of its own (`Source.Local`) | works, tested |
| `Door` with certificates from files (`Source.Files`) | works; tried by hand with an RSA certificate and curl, no test yet |
| No encryption, same code path (`Source.Plain`) | works, used by Vena Cava |
| Renewing while connections are open (`Door.renew`, `Door.keep`) | `renew` tested, `keep` (the hourly loop) not |
| `Source.Automatic` (ACME) | only its place in the interface: it refuses |
| Program in front of other servers | missing |

Checked on Linux x86-64 with Blood 0.0.23: `blood check`, 3 tests, and `tools/try.sh`, where curl,
OpenSSL (all three TLS 1.3 ciphers) and Python get in, while a wrong name, a client without the
authority and TLS 1.2 are refused. Chromium opened Vena Cava's page through it, told to accept the
unknown authority. Not checked: other browsers, a device with the authority installed, ARM, speed,
many connections at once.

## What to do, in this order

1. **Automatic certificates** (`Source.Automatic`), RFC 8555.
   - `directory: ""` means Let's Encrypt; let another address be given, for its staging server and
     for tests. `contact` is the owner's e-mail address: send it to the authority and to nobody else.
   - Account key and signatures: ES256 with `tls.ecdsa_p256_sign`. It answers DER, while JWS wants
     the two numbers as 64 bytes (`r || s`), so convert.
   - The certificate request (PKCS#10) has to be written by you: `tls` 0.0.23 has no function for
     it. `tls.DerReader` reads DER; for writing look at `pkg/tls/x509/write.blood` in Blood's
     source, whose helpers are private.
   - Prove control of the name with **`tls-alpn-01`** (RFC 8737) first, as it only needs port 443.
     Add **`http-01`** (needs port 80) second. For `tls-alpn-01` the door must see the client's
     ALPN offer `acme-tls/1` *before* it picks the certificate, and `tls.TlsServer` picks by name
     only. So read the first record yourself and choose which `TlsServer` answers. Then feed the
     bytes on: `tls.io.Wire.queue_read`, `TlsServer.handshake`, `ServerHandshake.step`,
     `tls.io.Stream.from_session`, `http.Socket.from_tls`. `greet` answers `.None` for such a visit.
   - Keep the account, the key and the chain in `Settings.dir`, durably, and use them after a
     restart. Never ask for a new certificate when a good one is on the disk: authorities limit
     how many they give.
   - `Door.open` must not wait for the authority for minutes. Decide what is served until the
     first certificate is there (suggestion: one of the own authority), and put it in `Status`.
   - Renew by the dates inside the certificate, never after a fixed number of days: Let's Encrypt
     is making its certificates shorter-lived. After a failure wait longer each time, with some
     randomness, and never more often than hourly.
2. **Several names in one certificate.** `tls.cert_leaf_p256` writes only one name each. Browsers
   that open `https://192.168.1.20` send no name, so with several addresses only the first one's
   certificate is found. One certificate for all names solves it.
3. **Plain HTTP on the HTTPS port.** Somebody types `http://host:8400`. The first byte then isn't
   `0x16`; answer `308` to the same address with `https://` instead of cutting the line.
4. **Port 80**: a function that answers `http-01` and sends everybody else to HTTPS.
5. **The program**: `mitrals --name cloud.example.org --to 127.0.0.1:3000`. Stream bodies both ways,
   pass WebSocket upgrades, set `X-Forwarded-Proto/-Host/-For` and *drop* the ones the client sent.
6. Browsers, ARM (`--target aarch64-unknown-linux-gnu`), many connections, speed, a run of days.
7. README in English first and Spanish second, examples, then a first release with a tag, so that
   others can write `blood pkg add github:anartz/MitralS@v0.1.0 --path lib`.

## Tests that need no internet

[Pebble](https://github.com/letsencrypt/pebble) is a small ACME server made for testing by Let's
Encrypt. It runs locally and does real `tls-alpn-01` and `http-01` checks. It refuses some valid
requests on purpose, so that clients learn to try again. Give it its own root through a test-only
trust store (`tls.TrustStore.from_pem`). Don't test against Let's Encrypt's real server.

## Blood 0.0.23

The version is the owner's choice: keep to exactly that one (`toolchain: "0.0.23"`).

    https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-linux-x86_64.tar.gz
    SHA-256 22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a

Unpack it to `~/.blood/toolchains/v0.0.23` and run `blood toolchain default 0.0.23` with it. A newer
default `blood` refuses the pin. In that folder, `share/skill/SKILL.md`, `std.sig` and `pkg.sig`
describe the language and every function of this version. Most examples on the web are for others.

What cost time here:

- `linear` values (`Fd`, `TlsServer`, `Socket`, `Task`) must be used up on every way out. `defer`
  is the easy way.
- A borrowed `Option<Door>` as a parameter is refused in another package. That is why there is
  `Source.Plain` and no optional door.
- Don't mark `Door` as `linear`: `fork` couldn't take it along then. It must be closed even so.
- `return` can't leave a `fork`. Put the body in a function.
- Waiting on a channel, a semaphore or `accept` inside a `scope` wakes up several times a second.
  160 waiting tasks cost 778 wake-ups a second in Vena Cava; one task per live connection costs 3.
- `catch` arms name the type (`tls.CertWriteError.BadHost`), not just `.BadHost`.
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
- GPL-3.0-or-later headers, short plain comments, no abbreviations in names.
- Keep keys readable for their owner only, and never write one to a log.
- The name is MitralS, chosen by the owner and spelled exactly like that, in code too: the package and
  the namespace of the library are `MitralS`. A program can't be called so inside: `blood build` 0.0.23
  refuses a `main` whose namespace begins with a capital, though `blood check` takes it. So the demo is
  `mitrals_demo`, and the program will be `mitrals`. The repository is `github.com/anartz/MitralS`.
