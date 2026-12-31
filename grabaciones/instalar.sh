#!/usr/bin/env bash
# Instala el vigía de grabaciones de Mixxx en un equipo que graba (juegos, dj, arcolinux).
# Uso: ./instalar.sh DESTINO [EQUIPO]
#   DESTINO: carpeta local de la carpeta de Syncthing «Grabaciones» (id grabaciones), p. ej. ~/Música/Grabaciones
#   EQUIPO:  nombre de la subcarpeta (por defecto, el nombre del equipo)
# Si el Syncthing del equipo es nativo y tiene pendiente la carpeta «grabaciones» que ofrece pepecono, la acepta en DESTINO.
# En pepecono: ./instalar.sh --pepecono (publica las sesiones nuevas y se renombran respondiendo por Telegram).
set -euo pipefail
cd "$(dirname "$0")"
unidades=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
mkdir -p "$unidades"

if [[ ${1:-} == --pepecono ]]; then
    cp publicar-grabaciones.service "$unidades/"
    systemctl --user daemon-reload
    systemctl --user enable --now publicar-grabaciones.service
    systemctl --user restart publicar-grabaciones.service
    systemctl --user --no-pager is-active publicar-grabaciones.service
    exit
fi

[[ $# -ge 1 ]] || { sed -n '2,7p' "$0"; exit 1; }
for p in python3 ffprobe flac fuser; do command -v $p >/dev/null || { echo "Falta $p" >&2; exit 1; }; done
destino=$(realpath -m "$1")
equipo=${2:-$(uname -n | cut -d. -f1)}
mkdir -p "$destino/$equipo"
grep -qx '\*.parcial' "$destino/.stignore" 2>/dev/null || echo '*.parcial' >> "$destino/.stignore"

# Syncthing nativo: aceptar la carpeta pendiente
for cfg in "${XDG_STATE_HOME:-$HOME/.local/state}/syncthing/config.xml" "$HOME/.config/syncthing/config.xml"; do
    [[ -f $cfg ]] || continue
    clave=$(grep -oP '(?<=<apikey>)[^<]+' "$cfg")
    gui=$(sed -n '/<gui/,/<\/gui>/p' "$cfg" | grep -oP '(?<=<address>)[^<]+' | head -1)  # no la de otro equipo
    CLAVE=$clave GUI=$gui DESTINO=$destino python3 -I - <<'PY' || echo "⚠ no se pudo aceptar la carpeta en Syncthing: hazlo en su web, con ruta $destino"
import json, os, urllib.request
g = "http://" + os.environ["GUI"].replace("0.0.0.0", "127.0.0.1") + "/rest"
h = {"X-API-Key": os.environ["CLAVE"], "Content-Type": "application/json"}
def api(r, d=None):
    q = urllib.request.Request(g + r, headers=h, method="GET" if d is None else "PUT",
                               data=None if d is None else json.dumps(d).encode())
    b = urllib.request.urlopen(q, timeout=15).read()
    return json.loads(b) if b.strip() else None
if any(f["id"] == "grabaciones" for f in api("/config/folders")):
    print("Syncthing: la carpeta grabaciones ya estaba")
else:
    pend = api("/cluster/pending/folders").get("grabaciones")
    if not pend:
        raise SystemExit("Syncthing: pepecono aún no ofrece la carpeta grabaciones (¿está conectado?)")
    f = api("/config/defaults/folder")
    f.update(id="grabaciones", label="Grabaciones", path=os.environ["DESTINO"], type="sendreceive",
             devices=[{"deviceID": d, "introducedBy": "", "encryptionPassword": ""} for d in pend["offeredBy"]])
    api("/config/folders/grabaciones", f)
    print("Syncthing: carpeta grabaciones aceptada en", os.environ["DESTINO"])
PY
    break
done

mkdir -p ~/.local/lib/mix_sessions
cp vigia_grabaciones.py ~/.local/lib/mix_sessions/
sed "s|@DESTINO@|$destino --equipo $equipo|" vigia-grabaciones.service > "$unidades/vigia-grabaciones.service"
systemctl --user daemon-reload
systemctl --user enable --now vigia-grabaciones.service
systemctl --user restart vigia-grabaciones.service
echo "✓ Vigía instalado: grabaciones de Mixxx → $destino/$equipo"
