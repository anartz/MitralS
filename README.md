# MitralS

![A drop passes through a valve that opens one way only. HTTPS for any web server, written in Blood](docs/MitralS.png)

*[Español más abajo](#mitrals-en-español)*

HTTPS for any web server, and for programs written in [Blood](https://blood-lang.org/). The name is
that of the heart's valve that lets things through one way only.

- **A program** to put in front of a web server. The server itself stays as it is.
- **A library** for programs in Blood. They open a door, and get encrypted connections from it.

Certificates come by themselves from Let's Encrypt, or from an authority of your own for names at
home, or from files.

> **All the encryption is unaudited.** Blood's authors call their TLS library unaudited and not for
> production. The part for TLS 1.2 in this repository is newer still, and nobody has audited it
> either. Don't trust MitralS with anything that must stay secret.

## The program

Needs Linux and Blood 0.0.29. The library works on Windows too; the program hasn't been tried there.

```sh
blood build mitrals.main --opt s -o MitralS
sudo ./MitralS --name cloud.example.org --to 127.0.0.1:3000 --dir /var/lib/MitralS
```

That is all. For the certificates, the name has to lead to this computer, and port 443 or port 80 has
to be reachable from the internet. With this you agree to the
[terms of Let's Encrypt](https://letsencrypt.org/repository/). Renewal happens by itself, after two
thirds of the time that a certificate lasts. `MitralS --help` lists all options.

**At home**, for names and addresses that no public authority can vouch for:

```sh
./MitralS --home --name 192.168.1.20,cloud.local --to 127.0.0.1:3000 --port 8443
```

Then install `authority.pem` from its folder once on each device. Never give away `authority.key`. The
authority lasts ten years. In the last of them there is a new `authority.pem` to install, and until it
ends the old one works too.

**With your own certificates**: `--cert chain.pem --key key.pem`. They are looked at again each hour.

**As a service**: [`program/MitralS.service`](program/MitralS.service) is for systemd. It gives the
program a user of its own that may do nothing but this.

What it does with visits:

- It speaks TLS 1.3 and 1.2, and HTTP/1.1. Everything goes through piece by piece, so files can be
  of any size. WebSocket and events go through too.
- It sets `X-Forwarded-For`, `X-Forwarded-Proto` and `X-Forwarded-Host`, and drops those that the
  client sent.
- Whoever comes with `http://` is sent to `https://`, at port 80 and at the port for HTTPS too.
- Requests that two servers could understand in two ways are refused.
- The limit of open files (`ulimit -n`) decides how many visits fit: half of it, less 24. So 1,024
  files give 488 visits, and the 8,192 of the service give 4,072. More than 65,536 aren't used.
- When it is full, those have to go first who say nothing, and then those who were served and are idle.
  Nobody is sent away while a request is being answered.

What it doesn't do: HTTP/2 and HTTP/3, several web servers behind it, HTTPS to the server behind it,
certificates of clients. TLS 1.0 and 1.1 are left out on purpose: they are broken, and browsers
don't speak them any more ([RFC 8996](https://www.rfc-editor.org/rfc/rfc8996)).

### Other processors

By default, Blood builds for a PC with AVX2 (since about 2013, but many small ones lack it) or for
ARMv8.2 (Raspberry Pi 5). On others the program stops with “Illegal instruction”. For all of 64 bits:

```sh
BLOOD_CPU=generic blood build mitrals.main --opt s -o MitralS
# for ARM, on a PC with clang, lld and gcc-aarch64-linux-gnu:
BLOOD_CPU=generic blood build mitrals.main --opt s --target aarch64-unknown-linux-gnu -o MitralS
```

## The library

```blood
// Once, in `main`. All connections have to come from the same TLS:
provide { tls.Unaudited, std.tasks.PoolTasks } { serve() }

// In `serve`, which has `tls.Tls` among its `needs`:
let settings = MitralS.Settings { source: .Local { title: "My server" }, names: ["localhost"], dir: "keys" }
let door = MitralS.Door.open(settings)?
defer MitralS.Door.close(move door)
scope {
    // Renews the certificates in time, and lets in clients that only know TLS 1.2.
    let keeper = fork { door.keep() }
    ...
}

// For each connection, in a task of its own:
let socket = door.greet(move fd, deadline)? ?? return
```

[`demo/src/main.blood`](demo/src/main.blood) is a whole program with it. For certificates from Let's
Encrypt, the source is `.Automatic { directory: "", contact: "" }`. A program that serves everybody in
one loop, as [`program/src/gate.blood`](program/src/gate.blood) does, uses `Door.receive` and
`Door.advance` instead of `greet`.

## Measured

On 31 December 2026, on a machine with 4 cores, with nginx behind it and the clients on the same
machine. Speeds are the middle one of five runs, with the least and the most. `tools/speed.sh` measures
the same on yours. The wake-ups and the visit at its worst are from the day before, with Blood 0.0.28.

| | |
|---|---|
| Size of the program | 1.6 MB |
| Memory when nobody is there | 4 MB |
| Wake-ups when nobody is there | one an hour, after a dozen in the first hour |
| Small answers | 17,100 a second (16,600 to 17,400) |
| New visitors, each with a handshake | 2,670 a second (2,560 to 2,730) |
| One big file, TLS 1.3 | 899 MB a second (647 to 979) |
| One big file, TLS 1.2 | 851 MB a second (827 to 943) |
| 5,000 connections that are kept open | 14.5 kB each (14.0 to 15.9) |
| A visit at its worst, stuck in both directions | 186 kB |

One thread does all this. nginx alone, without encryption, gives 99,000 small answers.

## Checked

```sh
blood check && blood test        # the parts
tools/try.sh                     # the library: curl, openssl and Python talk to the demo
tools/program.sh                 # the program: 84 checks from the outside
PEBBLE=folder tools/public.sh    # certificates of a public authority, played by Pebble
```

- Chromium 159: pages, forms, uploads, events and WebSocket. With TLS 1.2 too, by a copy of the program
  that offers nothing newer.
- Ten years of renewals and wrong clocks, simulated. See [`HANDOFF.md`](HANDOFF.md) for all limits.
- `tools/program.sh` also passes on an emulated PC of 2008 and an emulated Raspberry Pi 4.
- **Not checked**: Let's Encrypt itself, other browsers, real ARM hardware, IPv6, a run of days.

## Thanks

To [**ph0sgene**](https://github.com/ph0sgene), who read the code and reported what led to three fixes in the part for TLS 1.2
(31 December 2026).

[MIT](LICENSE).

---

# MitralS en español

HTTPS para cualquier servidor web, y para programas escritos en [Blood](https://blood-lang.org/).
El nombre es el de la válvula del corazón que deja pasar en un solo sentido.

- **Un programa** que se pone delante de un servidor web. El servidor se queda como está.
- **Una biblioteca** para programas en Blood. Abren una puerta y reciben de ella conexiones cifradas.

Los certificados llegan solos desde Let's Encrypt, o de una autoridad propia para los nombres de casa,
o de ficheros.

> **Nada del cifrado está auditado.** Los autores de Blood dicen que su biblioteca TLS no está auditada
> ni es para producción. La parte de TLS 1.2 de este repositorio es todavía más nueva, y tampoco la ha
> auditado nadie. No le confíes a MitralS nada que deba seguir secreto.

## El programa

Necesita Linux y Blood 0.0.29. La biblioteca funciona también en Windows; el programa no se ha probado ahí.

```sh
blood build mitrals.main --opt s -o MitralS
sudo ./MitralS --name nube.example.org --to 127.0.0.1:3000 --dir /var/lib/MitralS
```

Nada más. Para los certificados, el nombre tiene que llevar a este ordenador, y el puerto 443 o el 80
tiene que ser accesible desde internet. Con esto aceptas las
[condiciones de Let's Encrypt](https://letsencrypt.org/repository/). La renovación va sola, cuando han
pasado dos tercios de lo que dura un certificado. `MitralS --help` enseña todas las opciones.

**En casa**, para nombres y direcciones de los que ninguna autoridad pública puede responder:

```sh
./MitralS --home --name 192.168.1.20,nube.local --to 127.0.0.1:3000 --port 8443
```

Después instala `authority.pem`, que está en su carpeta, una vez en cada aparato. No des nunca
`authority.key`. La autoridad dura diez años. En el último hay un `authority.pem` nuevo para instalar, y
hasta que termine sirve también el viejo.

**Con certificados tuyos**: `--cert cadena.pem --key clave.pem`. Los vuelve a mirar cada hora.

**Como servicio**: [`program/MitralS.service`](program/MitralS.service) es para systemd. Le da al programa
un usuario propio que no puede hacer nada más.

Qué hace con las visitas:

- Habla TLS 1.3 y 1.2, y HTTP/1.1. Todo pasa trozo a trozo, así que los ficheros pueden ser de cualquier
  tamaño. También pasan WebSocket y los eventos.
- Pone `X-Forwarded-For`, `X-Forwarded-Proto` y `X-Forwarded-Host`, y quita los que mande el cliente.
- A quien llega con `http://` lo manda a `https://`, tanto en el puerto 80 como en el de HTTPS.
- Rechaza las peticiones que dos servidores podrían entender de dos maneras.
- Cuántas visitas caben lo decide el límite de ficheros abiertos (`ulimit -n`): la mitad, menos 24. Así,
  1.024 ficheros dan 488 visitas, y los 8.192 del servicio dan 4.072. No usa más de 65.536.
- Cuando está lleno, salen primero los que no dicen nada, y después los que ya fueron atendidos y están
  sin hacer nada. A nadie se le echa mientras recibe una respuesta.

Qué no hace: HTTP/2 ni HTTP/3, varios servidores detrás, HTTPS hacia el servidor de detrás, certificados
de clientes. TLS 1.0 y 1.1 faltan a propósito: están rotos, y los navegadores ya no los hablan
([RFC 8996](https://www.rfc-editor.org/rfc/rfc8996)).

### Otros procesadores

Si no se le dice otra cosa, Blood compila para un PC con AVX2 (desde 2013 más o menos, pero a muchos
pequeños les falta) o para ARMv8.2 (Raspberry Pi 5). En los demás, el programa se para con «Illegal
instruction». Para todos los de 64 bits:

```sh
BLOOD_CPU=generic blood build mitrals.main --opt s -o MitralS
# para ARM, en un PC con clang, lld y gcc-aarch64-linux-gnu:
BLOOD_CPU=generic blood build mitrals.main --opt s --target aarch64-unknown-linux-gnu -o MitralS
```

## La biblioteca

El ejemplo está [más arriba](#the-library), y [`demo/src/main.blood`](demo/src/main.blood) es un programa
entero con ella. `Door.open` abre la puerta, `Door.keep` renueva los certificados en una tarea propia y
deja entrar a los clientes que solo saben TLS 1.2, y `Door.greet` convierte cada conexión en una cifrada.
Para certificados de Let's Encrypt, la fuente es `.Automatic { directory: "", contact: "" }`. El programa
elige su TLS una sola vez, en `main`, con `provide { tls.Unaudited, ... }`.

## Medido

El 31 de diciembre de 2026, en una máquina de 4 núcleos, con nginx detrás y los clientes en la misma
máquina. Las velocidades son la del medio de cinco veces, con la menor y la mayor. `tools/speed.sh` mide
lo mismo en la tuya. Los despertares y la visita en el peor caso son del día anterior, con Blood 0.0.28.

| | |
|---|---|
| Tamaño del programa | 1,6 MB |
| Memoria cuando no hay nadie | 4 MB |
| Despertares cuando no hay nadie | uno por hora, tras una docena en la primera |
| Respuestas pequeñas | 17.100 por segundo (de 16.600 a 17.400) |
| Visitantes nuevos, cada uno con su saludo TLS | 2.670 por segundo (de 2.560 a 2.730) |
| Un fichero grande, TLS 1.3 | 899 MB por segundo (de 647 a 979) |
| Un fichero grande, TLS 1.2 | 851 MB por segundo (de 827 a 943) |
| 5.000 conexiones que se quedan abiertas | 14,5 kB cada una (de 14,0 a 15,9) |
| Una visita en el peor caso, atascada en los dos sentidos | 186 kB |

Todo esto lo hace un solo hilo. nginx solo, sin cifrar, da 99.000 respuestas pequeñas.

## Comprobado

Las órdenes están [más arriba](#checked).

- Chromium 159: páginas, formularios, subidas, eventos y WebSocket. También con TLS 1.2, con una copia del
  programa que no ofrece nada más nuevo.
- Diez años de renovaciones y relojes equivocados, simulados. Todos los límites están en
  [`HANDOFF.md`](HANDOFF.md).
- `tools/program.sh` pasa también en un PC de 2008 y en una Raspberry Pi 4, los dos emulados.
- **Sin comprobar**: Let's Encrypt de verdad, otros navegadores, un ARM real, IPv6, días seguidos en
  marcha.

## Gracias

A [**ph0sgene**](https://github.com/ph0sgene), que leyó el código e informó de lo que llevó a tres arreglos en la parte de TLS 1.2
(31 de diciembre de 2026).

[MIT](LICENSE).
