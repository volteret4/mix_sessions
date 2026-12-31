# Grabaciones automáticas

Las sesiones que se graban en Mixxx (juegos, dj, arcolinux) acaban publicadas sin lanzar `publish.sh` a mano.

1. **Equipo que graba**: `vigia_grabaciones.py` (servicio de usuario `vigia-grabaciones`) mira la carpeta de
   grabaciones de `mixxx.cfg`. Al cerrarse una grabación: menos de 300 s se borra; WAV pasa a FLAC; FLAC y `.cue` se
   mueven a la carpeta de Syncthing **Grabaciones** (id `grabaciones`), subcarpeta del equipo.
2. **pepecono**: `publicar_grabaciones.py` (servicio `publicar-grabaciones`) publica cada FLAC nuevo con título
   automático: `publish.sh` sube el MP3 como release y actualiza la web; el FLAC se queda. Llega un mensaje de
   @dietpi_stats_bot (token en ~/.config/mix_sessions/telegram.encrypted.env) con la caja de respuesta abierta: lo que se responda es el título (web y release);
   «borrar» quita la release, la sesión de la web y el FLAC.

   **Tipo de sesión** (el grupo en la web): PODCAST, AWAKENINGS o DJ. Es el elegido para ese Mixxx en la web Bailables (hass,
   `modo-dj`) o en su menú; al abrirlo se apunta y el vigía lo deja junto al FLAC, en `<grabación>.tipo`. Un segundo mensaje
   de Telegram permite cambiarlo con botones. Si no se sabe, la sesión sale en «Otras».

   El mismo servicio atiende `/awakenings [nombre]`, en el grupo de los avisos o por privado (solo a quien está en ese grupo): dice cuántas canciones tiene la lista `_awakenings` de Mixxx
   (Sesión DJ, `SESION_DJ_URL`, por defecto :8802) y pregunta con botones dónde guardarla: Calle, Tranquilo (`relax`),
   Limpieza o Lectura. Al pulsar, la guarda en la carpeta Awakenings de Navidrome a través de la web awakenings de
   tumtumpa (`AWAKENINGS_URL`, por defecto :8788). Atajo sin preguntar: `/awakenings <modo> [nombre]`.

| Equipo | Carpeta Grabaciones |
|---|---|
| pepecono | `/mnt/NFS/moode/Grabaciones` (en el contenedor de Syncthing, `/data/Grabaciones`) |
| juegos | `~/Música/Grabaciones` (contenedor `~/contenedores/syncthing`, `/data/Grabaciones`) |
| dj, arcolinux | la que se pase a `instalar.sh` |

Instalar: `./instalar.sh ~/Música/Grabaciones` en el equipo que graba (acepta la carpeta si su Syncthing es nativo);
`./instalar.sh --pepecono` en pepecono. Estado de lo preguntado: `~/.local/state/mix_sessions/grabaciones.json`.
