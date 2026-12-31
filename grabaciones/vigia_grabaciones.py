#!/usr/bin/env python3
"""Vigía de las grabaciones de Mixxx en un equipo que graba (juegos, dj, arcolinux).

Cada 30 s mira la carpeta de grabaciones de Mixxx (la lee de mixxx.cfg). Una grabación cerrada (nadie la tiene
abierta y lleva 60 s sin cambiar):
  - si dura menos de MINIMO segundos, se borra con su .cue: no cuenta como sesión;
  - si es WAV, se pasa a FLAC (flac --verify) y se borra el WAV;
  - el FLAC y el .cue se mueven a <carpeta de Syncthing «Grabaciones»>/<equipo>/, de donde los coge pepecono
    (publicar_grabaciones.py) para preguntar por Telegram si se publican.
Junto a ellos deja <grabación>.tipo con el tipo de sesión (PODCAST, AWAKENINGS o DJ), que apunta coleccion.py (repo hass,
modo-dj) al abrir Mixxx. Si no se sabe, no lo crea.
Uso: vigia_grabaciones.py DESTINO [--equipo NOMBRE] [--una-vez]
     vigia_grabaciones.py --tipo GRABACION     solo dice su tipo
"""
import argparse
import configparser
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

MINIMO = 300       # segundos: lo más corto no es una sesión
QUIETO = 60        # segundos sin cambios para darla por terminada
CFGS = [Path.home() / ".mixxx/mixxx.cfg", Path.home() / ".var/app/org.mixxx.Mixxx/.mixxx/mixxx.cfg"]

SESIONES = Path.home() / ".local/state/mixxx_sesiones.jsonl"


def log(*a):
    print(*a, flush=True)


def carpeta_mixxx():
    for c in CFGS:
        if c.exists():
            cp = configparser.RawConfigParser(delimiters=(" ",), strict=False, interpolation=None)
            cp.optionxform = str
            try:
                cp.read(c, encoding="utf-8")
                d = cp.get("Recording", "Directory", fallback="").strip()
            except configparser.Error:
                d = ""
            if d:
                return Path(d)
    for d in (Path.home() / "Música/Mixxx/Recordings", Path.home() / "Music/Mixxx/Recordings"):
        if d.exists():
            return d
    return None


def tipo(f):
    """El tipo de la última sesión de Mixxx abierta antes de empezar la grabación; "" si no se sabe."""
    m = re.match(r"(\d{4}-\d\d-\d\d)_(\d\d)h(\d\d)m(\d\d)s", f.stem)
    if not m:
        return ""
    empieza, res = time.mktime(time.strptime(" ".join(m.groups()), "%Y-%m-%d %H %M %S")), ""
    try:
        for linea in SESIONES.read_text(encoding="utf-8").splitlines():
            s = json.loads(linea)
            if empieza - 86400 < s["inicio"] <= empieza + 1:
                res = str(s["tipo"]).upper()
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return res if res in ("PODCAST", "AWAKENINGS", "DJ") else ""


def abierto(f):
    return subprocess.run(["fuser", "-s", str(f)], stderr=subprocess.DEVNULL).returncode == 0


def duracion(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def mover(origen, destino):
    """Copia con otro nombre y renombra: Syncthing no ve el fichero a medias (*.parcial está en .stignore)."""
    tmp = destino.with_name(destino.name + ".parcial")
    shutil.copy2(origen, tmp)
    os.replace(tmp, destino)
    origen.unlink()


def repasar(rec, dest):
    ahora = time.time()
    for f in sorted([*rec.glob("*.wav"), *rec.glob("*.flac")]):
        try:
            if ahora - f.stat().st_mtime < QUIETO or abierto(f):
                continue
        except FileNotFoundError:
            continue
        cue = f.with_suffix(".cue")
        d = duracion(f)
        if d is None:
            if ahora - f.stat().st_mtime > 3600:
                log(f"✗ {f.name}: no se puede leer la duración; se deja donde está")
            continue
        if d < MINIMO:
            log(f"🗑 {f.name}: {d:.0f} s < {MINIMO} s, se borra")
            f.unlink()
            cue.unlink(missing_ok=True)
            continue
        if f.suffix == ".wav":
            flac = f.with_suffix(".flac")
            log(f"→ {f.name}: WAV a FLAC")
            r = subprocess.run(["flac", "-s", "-f", "-5", "--verify", "-o", str(flac), str(f)])
            if r.returncode != 0:
                log(f"✗ {f.name}: falló flac, se deja el WAV")
                flac.unlink(missing_ok=True)
                continue
            f.unlink()
            f = flac
        dest.mkdir(parents=True, exist_ok=True)
        if cue.exists():
            mover(cue, dest / cue.name)   # el cue antes: pepecono pregunta en cuanto ve el FLAC
        if t := tipo(f):
            (dest / (f.stem + ".tipo")).write_text(t + "\n", encoding="utf-8")
        mover(f, dest / f.name)
        log(f"✓ {f.name}: {d / 60:.0f} min, movida a {dest} ({t or 'sin tipo'})")


def main():
    if sys.argv[1:2] == ["--tipo"] and len(sys.argv) == 3:
        return print(tipo(Path(sys.argv[2])))
    ap = argparse.ArgumentParser()
    ap.add_argument("destino", type=Path, help="carpeta de Syncthing «Grabaciones»")
    ap.add_argument("--equipo", default=socket.gethostname().split(".")[0])
    ap.add_argument("--una-vez", action="store_true")
    a = ap.parse_args()
    if not a.destino.is_dir():
        sys.exit(f"No existe {a.destino}")
    dest = a.destino / a.equipo
    while True:
        rec = carpeta_mixxx()
        if rec and rec.is_dir():
            repasar(rec, dest)
        if a.una_vez:
            break
        time.sleep(30)


if __name__ == "__main__":
    main()
