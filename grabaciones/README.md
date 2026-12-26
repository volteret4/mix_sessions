# Grabaciones automáticas

Las sesiones que se graban en Mixxx (juegos, dj, arcolinux) acaban publicadas sin lanzar `publish.sh` a mano.

1. **Equipo que graba**: `vigia_grabaciones.py` (servicio de usuario `vigia-grabaciones`) mira la carpeta de
   grabaciones de `mixxx.cfg`. Al cerrarse una grabación: menos de 300 s se borra; WAV pasa a FLAC; FLAC y `.cue` se
   mueven a la carpeta de Syncthing **Grabaciones** (id `grabaciones`), subcarpeta del equipo.
2. **pepecono**: `publicar_grabaciones.py` (servicio `publicar-grabaciones`) pregunta por Telegram
   (@NodeRed_pollison_bot) por cada FLAC nuevo. «Publicar» o responder con el título: `publish.sh` sube el MP3 como
   release y actualiza la web; el FLAC se queda. «Borrar» o responder «borrar»: se borra en todos los equipos.

| Equipo | Carpeta Grabaciones |
|---|---|
| pepecono | `/mnt/NFS/moode/Grabaciones` (en el contenedor de Syncthing, `/data/Grabaciones`) |
| juegos | `~/Música/Grabaciones` (contenedor `~/contenedores/syncthing`, `/data/Grabaciones`) |
| dj, arcolinux | la que se pase a `instalar.sh` |

Instalar: `./instalar.sh ~/Música/Grabaciones` en el equipo que graba (acepta la carpeta si su Syncthing es nativo);
`./instalar.sh --pepecono` en pepecono. Estado de lo preguntado: `~/.local/state/mix_sessions/grabaciones.json`.
