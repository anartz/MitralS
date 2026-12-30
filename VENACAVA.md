# Staying compatible with Vena Cava

Vena Cava is a cloud server for a home. It already builds with this library and serves its pages over
it. It keeps a copy of `lib/` as `pkg/MitralS`, with some lines more for Windows, which this repository
doesn't have. So an update merges the two; see below.

## What it calls

Keep these names, parameters and meanings. Adding is fine: new variants of `Trouble`, new functions,
new fields **with a default**.

```blood
pub enum Source { Plain, Local { title: str }, Files { chain: str, key: str }, Automatic { directory: str, contact: str } }
pub struct Settings { pub source: Source, pub names: Vec<str>, pub dir: str,
                      pub older: bool = true, pub port_80: bool = false, pub roots: str = "" }
pub struct Status { pub names: Vec<str>, pub until: std.time.Timestamp, pub authority: Option<str>, pub problem: str,
                    pub temporary: bool = false }

pub fn Door.open(settings: Settings) -> Door        needs { Fs, Clock, Random, tls.Tls }   fails { Trouble }
pub fn Door.close(move d: Door)                     needs { tls.Tls }
pub fn Door.greet(d: Door, move fd: std.os.Fd, deadline: u64) -> Option<http.Socket>
                                                    needs { Net, Poll, Clock, Random, tls.Tls }
                                                    fails { std.sys.IoError, tls.Error, Trouble }
pub fn Door.keep(d: Door)                           needs { Fs, Clock, Random, Net, Poll, Dns, TlsRoots, Unix, tls.Tls, std.tasks.Tasks }
pub fn Door.status(d: Door) -> Status
pub fn Door.is_plain(d: Door) -> bool
pub fn Door.is_public(d: Door) -> bool
pub fn Trouble.text(t: Trouble) -> str
```

Vena Cava runs `keep` in a task that has everything (`std.sys.Host` and `std.tasks.Tasks`), so it may
need more some day. `greet` runs in the tasks of the connections, so don't let its `needs` grow beyond
`Net, Poll, Clock, Random, tls.Tls`, and `close` has only `tls.Tls`.

## What is new for it

No function changed its name, its parameters or its meaning. With Blood 0.0.28 each of those above that
opens, uses or closes connections needs `tls.Tls`, which `main` provides once, as `tls.Unaudited`. Vena
Cava does that since 30 December 2026. To update its copy, in its folder and with the folder of this
repository in `$new`:

```sh
cp -r "$new/lib/." pkg/MitralS/
git diff pkg/MitralS      # put back the lines for Windows, which it shows as removed
blood pkg lock && blood check && blood test
```

Those lines are where `std.os.target()` is asked, `inner_pair` in `bridge.blood`, and the `needs` of what
leads to it. Tried with the newest Vena Cava of that day: its tests pass with this library too.

The folder `https` with the authority that people have installed on their phones stays as it is.

- `--email` works now: automatic certificates. Tried with Pebble, not yet with Let's Encrypt.
- `Door.open` refuses to make certificates while the clock says it is before 2026-12-29, as on a small
  computer without a clock of its own. `Trouble.text` says so. Once the clock is right, it opens.
- Clients with TLS 1.2 come in, as long as `keep` runs. `Settings.older: false` turns that off.
- One certificate holds all names, so `https://192.168.1.20` works with any of the addresses.
- `http://` at the port for HTTPS leads to `https://`.
- Worth adding there: show `Status.temporary`, as browsers warn until the first certificate has come.
  And perhaps a port 80, with `Settings.port_80: true` and `Door.turn_away` for each connection.

## Where it plugs in

```blood
// main.blood, when the server starts
let source: MitralS.Source = if o.names.is_empty() { .Plain }
    else if !o.cert.is_empty() { .Files { chain: o.cert.clone(), key: o.key.clone() } }
    else if !o.email.is_empty() { .Automatic { directory: "", contact: o.email.clone() } }
    else { .Local { title: "Vena Cava" } }
let door = MitralS.Door.open(MitralS.Settings { source, names: o.names.clone(), dir: "${o.data}/https" })?
...
scope {
    let keeper = fork { door.keep() }      // must return at once for a plain door
    ... guests.push(fork { next_guest(a, door, line) }) ...   // one task per connection
}

// wire.blood, first thing in the task of a connection
let socket = door.greet(move fd, std.sys.Clock.now() + HEAD_TIME)   // 15 seconds
```

From then on it only uses `http.Socket`: `read`, `write_all`, `close` and **`is_tls`**, by which it
decides about `Secure` cookies and `https://` links. A socket from `greet` must answer `is_tls()`
truthfully. Its options are `--https NAME,NAME`, `--https home`, `--email`, `--cert` and `--key`.

## What must hold

- `greet` is called by up to 160 tasks at once. Nobody may wait for a slow client of somebody else,
  so no lock is held while waiting. (`Door.greet` holds it only to begin the handshake.)
- It always takes `fd`: on every way out, the connection is passed on or closed.
- ALPN stays `http/1.1`. Vena Cava speaks no HTTP/2, and a browser that is offered `h2` would use it.
- Connections last long and carry files of many gigabytes, both ways, and WebDAV clients wait for
  `100 Continue`. The library must not buffer whole bodies or set a time limit on a connection.
- `Door.renew` replaces certificates while connections go on.
- A failed renewal keeps the old certificates and fills `Status.problem`. Vena Cava shows that and
  `Status.until` to the administrator, and offers `Status.authority` for download. It is shown to
  everybody, so it is the certificate alone and never the key.
- `Settings.dir` belongs to the library alone. `authority.pem` and `authority.key` in it must stay
  usable, as people have installed that authority on their phones. In the last of its ten years,
  `authority.pem` gets ten more, with the same name and key: phones with the old one go on until it
  ends, and `Status.authority` is the new one to install by then.
- `is_public()` is false for an own authority. Vena Cava sends `Strict-Transport-Security` only if
  it is true, as that header on `localhost` would lock people out of other programs.
- Lightness, measured in Vena Cava without HTTPS on 0.0.26: 4.5 MB of memory and 3 threads when
  nobody is there, and no use of the processor. With this base its program grew from 2.6 to 3.2 MB.

## To try both together

Vena Cava's source isn't in this package, as it is changing at the moment; ask the owner for it. It
has a `workspace.blood` with `members: [".", "pkg/MitralS"]`. With it:

```sh
blood build venacava.main --opt s -o venacava
./venacava --data /tmp/try --port 8400 --https home
curl --cacert /tmp/try/https/authority.pem https://localhost:8400/setup
```
