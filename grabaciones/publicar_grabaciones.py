#!/usr/bin/env python3
"""Pregunta por Telegram por cada sesión nueva de la carpeta de Syncthing «Grabaciones» y la publica o la borra.

Corre en pepecono (servicio de usuario publicar-grabaciones). Los equipos que graban dejan el FLAC y su .cue en
Grabaciones/<equipo>/ (vigia_grabaciones.py). Por cada FLAC nuevo llega un mensaje con dos botones:
  - «Publicar con título automático», o responder al mensaje con el título: publish.sh sube el MP3 como release
    de mix_sessions y actualiza la web; el FLAC se queda en Grabaciones;
  - «Borrar» (o responder «borrar»): se borran el FLAC y el .cue, también en los demás equipos.
Bot de avisos (no el de la sesión de Claude): TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID en el entorno.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(os.environ.get("GRABACIONES", "/mnt/NFS/moode/Grabaciones"))
REPO = Path(__file__).resolve().parent.parent
ESTADO = Path.home() / ".local/state/mix_sessions/grabaciones.json"
PYTHON = str(Path.home() / "Scripts/python_venv/bin/python")
ESPERA_CUE = 120   # segundos que se espera al .cue si el FLAC llega antes
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT = str(os.environ["TELEGRAM_CHAT_ID"])


def log(*a):
    print(*a, flush=True)


def tg(metodo, espera=40, **datos):
    datos = {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in datos.items()}
    r = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{metodo}",
                               data=urllib.parse.urlencode(datos).encode())
    with urllib.request.urlopen(r, timeout=espera) as f:
        return json.load(f)["result"]


def cargar():
    try:
        return json.loads(ESTADO.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {"offset": 0, "sesiones": {}}


def guardar(e):
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(e, indent=1, ensure_ascii=False))
    tmp.replace(ESTADO)


def publicadas():
    try:
        return {s["id"] for s in json.loads((REPO / "sessions.json").read_text())}
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def duracion(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def fecha(sid):
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})_(\d{2})h(\d{2})m\d{2}s", sid)
    return f"{m[1]} {m[2]}:{m[3]}" if m else sid


BOTONES = {"inline_keyboard": [[{"text": "✅ Publicar con título automático", "callback_data": "pub"}],
                               [{"text": "🗑 Borrar", "callback_data": "del"}]]}


def preguntar(e, vistos):
    ya = publicadas()
    for flac in sorted(RAIZ.glob("*/*.flac")):
        sid = flac.stem
        if sid in e["sesiones"]:
            continue
        if sid in ya:
            e["sesiones"][sid] = {"estado": "publicada", "ruta": str(flac)}
            continue
        cue = flac.with_suffix(".cue")
        if not cue.exists() and time.time() - vistos.setdefault(sid, time.time()) < ESPERA_CUE:
            continue
        d = duracion(flac)
        if d is None:
            continue
        temas = len(re.findall(r"^\s*TRACK ", cue.read_text(errors="replace"), re.M)) if cue.exists() else 0
        texto = (f"🎛️ Sesión nueva de {flac.parent.name}: {fecha(sid)}, {d / 60:.0f} min, "
                 f"{temas or 'sin'} temas{'' if cue.exists() else ' (no hay .cue)'}.\n"
                 "Responde a este mensaje con un título para publicarla con él, o elige:")
        m = tg("sendMessage", chat_id=CHAT, text=texto, reply_markup=BOTONES)
        e["sesiones"][sid] = {"estado": "preguntada", "ruta": str(flac), "msg": m["message_id"]}
        guardar(e)
        log(f"? {sid}: preguntada")


def publicar(e, sid, titulo):
    s = e["sesiones"][sid]
    tg("editMessageReplyMarkup", chat_id=CHAT, message_id=s["msg"], reply_markup={"inline_keyboard": []})
    tg("sendMessage", chat_id=CHAT, text=f"⏳ Publicando {fecha(sid)}…", reply_to_message_id=s["msg"])
    r = subprocess.run([str(REPO / "publish.sh"), s["ruta"], titulo], cwd=REPO, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=3600, env={**os.environ, "PYTHON": PYTHON})
    salida = (r.stdout + r.stderr).strip()
    log(salida)
    if r.returncode == 0:
        s["estado"] = "publicada"
        url = re.search(r"https://\S+\.github\.io/\S+", salida)
        tg("sendMessage", chat_id=CHAT, text=f"✓ Publicada: {url[0] if url else 'hecho'}\nEl FLAC sigue en Grabaciones.")
    else:
        tg("sendMessage", chat_id=CHAT, reply_markup=BOTONES, reply_to_message_id=s["msg"],
           text=f"✗ Falló publish.sh:\n{salida[-1500:]}\nPuedes volver a intentarlo:")
    guardar(e)


def borrar(e, sid):
    s = e["sesiones"][sid]
    flac = Path(s["ruta"])
    flac.unlink(missing_ok=True)
    flac.with_suffix(".cue").unlink(missing_ok=True)
    s["estado"] = "borrada"
    guardar(e)
    tg("editMessageReplyMarkup", chat_id=CHAT, message_id=s["msg"], reply_markup={"inline_keyboard": []})
    tg("sendMessage", chat_id=CHAT, text=f"🗑 Borrada la sesión {fecha(sid)}.", reply_to_message_id=s["msg"])
    log(f"🗑 {sid}: borrada")


def atender(e, u):
    pendientes = {s["msg"]: sid for sid, s in e["sesiones"].items() if s["estado"] == "preguntada"}
    if q := u.get("callback_query"):
        if str(q["message"]["chat"]["id"]) != CHAT:
            return
        tg("answerCallbackQuery", callback_query_id=q["id"])
        # el botón puede estar en la pregunta o en el aviso de un fallo, que responde a la pregunta
        msg = q["message"].get("reply_to_message", {}).get("message_id", q["message"]["message_id"])
        if (sid := pendientes.get(q["message"]["message_id"]) or pendientes.get(msg)):
            publicar(e, sid, "") if q["data"] == "pub" else borrar(e, sid)
    elif (m := u.get("message")) and str(m["chat"]["id"]) == CHAT and m.get("text"):
        sid = pendientes.get(m.get("reply_to_message", {}).get("message_id"))
        if sid:
            texto = m["text"].strip()
            borrar(e, sid) if texto.lower() in {"borrar", "borra", "no"} else publicar(e, sid, texto)


def main():
    if not RAIZ.is_dir():
        sys.exit(f"No existe {RAIZ}")
    e, vistos = cargar(), {}
    while True:
        try:
            preguntar(e, vistos)
            for u in tg("getUpdates", espera=60, timeout=30, offset=e["offset"],
                        allowed_updates=["message", "callback_query"]):
                e["offset"] = u["update_id"] + 1
                guardar(e)
                atender(e, u)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as x:
            log("red:", x)
            time.sleep(30)


if __name__ == "__main__":
    main()
