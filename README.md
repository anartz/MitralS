# Mitral

HTTPS for programs written in [Blood](https://blood-lang.org/). *Mitral* is a working name: the
heart's valve that lets things through one way only.

- **A library.** A program opens a door, and gets encrypted connections from it.
- **A program** to put in front of any other server. *Not written yet.*
- **Certificates** from an authority of your own for names at home, or from files. *Automatic ones
  from Let's Encrypt aren't written yet.*

TLS 1.3 only. All the encryption comes from Blood's own `tls` package, which is young and has
**not been audited**.

```blood
let settings = mitral.Settings { source: .Local { title: "My server" }, names: ["localhost"], dir: "keys" }
let door = mitral.Door.open(settings)?
defer mitral.Door.close(move door)
// For each connection, in a task of its own:
let socket = door.greet(move fd, deadline)? ?? return
```

Needs Blood 0.0.23.

```sh
blood check && blood test        # 3 tests
tools/try.sh                     # curl, openssl and Python talk to the demo
blood run mitral_demo.main -- 8443 keys localhost
```

GPL-3.0-or-later.
