#!/usr/bin/env python3
"""Publica en mix_sessions cada sesión nueva de la carpeta de Syncthing «Grabaciones» y la renombra desde Telegram.

Corre en pepecono (servicio de usuario publicar-grabaciones). Los equipos que graban dejan el FLAC y su .cue en
Grabaciones/<equipo>/ (vigia_grabaciones.py). Por cada FLAC nuevo, publish.sh sube el MP3 como release y actualiza la
web con título automático; el FLAC se queda en Grabaciones. Llega un mensaje con la caja de respuesta ya abierta:
  - lo que se responda es el título (sessions.json y el título de la release, commit y push);
  - los botones de un segundo mensaje cambian su tipo (PODCAST, AWAKENINGS o DJ: el grupo de la web). De entrada es el
    elegido al abrir Mixxx, que llega en <grabación>.tipo;
  - «borrar»: fuera la release, la sesión de la web y el FLAC (también en los demás equipos).
Además, /awakenings [nombre]: dice cuántas canciones tiene la lista «_awakenings» de Mixxx (de cualquier equipo, la tocada
más tarde, vía Sesión DJ) y pregunta con botones dónde guardarla (BOTONES: calle, tranquilo, limpieza, lectura). Al
pulsar, la web awakenings la guarda en la carpeta Awakenings de Navidrome (/api/desde_mixxx). Atajo sin preguntar:
/awakenings <modo> [nombre], con cualquier modo de la web (también casa).
Bot @dietpi_stats_bot (no el de la sesión de Claude), en ~/.config/mix_sessions/telegram.encrypted.env: TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID en el entorno.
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
SESIONES = REPO / "sessions.json"
ESTADO = Path.home() / ".local/state/mix_sessions/grabaciones.json"
PYTHON = str(Path.home() / ".local/share/venvs/mix_sessions/bin/python")
ESPERA_CUE = 120   # segundos que se espera al .cue si el FLAC llega antes
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT = str(os.environ["TELEGRAM_CHAT_ID"])
BORRAR = {"borrar", "borra", "bórrala", "borrala"}
AWAKENINGS = os.environ.get("AWAKENINGS_URL", "http://127.0.0.1:8788").rstrip("/")
SESION_DJ = os.environ.get("SESION_DJ_URL", "http://127.0.0.1:8802").rstrip("/")
MODOS = ("calle", "casa", "relax", "limpieza", "lectura")
ALIAS = {"tranquilo": "relax", "tranquila": "relax"}
BOTONES = [("🏃 Calle", "calle"), ("🌿 Tranquilo", "relax"), ("🧹 Limpieza", "limpieza"), ("📖 Lectura", "lectura")]
TIPOS = {"PODCAST": "🎙️ Podcast", "AWAKENINGS": "🌅 Awakenings", "DJ": "🎧 DJ"}
NOMBRE_MODO = {m: t.split(" ", 1)[1] for t, m in BOTONES} | {"casa": "Casa"}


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
        e = json.loads(ESTADO.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        e = {}
    e.setdefault("offset", 0)
    e.setdefault("sesiones", {})
    return e


def guardar(e):
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(e, indent=1, ensure_ascii=False))
    tmp.replace(ESTADO)


def run(*cmd, **kw):
    r = subprocess.run(cmd, cwd=REPO, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=3600, **kw)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} {cmd[1] if len(cmd) > 1 else ''}: {(r.stderr or r.stdout).strip()[-800:]}")
    return (r.stdout + r.stderr).strip()


def web():
    try:
        return json.loads(SESIONES.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def cambiar_web(mensaje, cambio, *extra):
    """Aplica cambio() a sessions.json sobre lo último de GitHub, y commit + push."""
    run("git", "pull", "-q", "--rebase", "--autostash")
    s = cambio(web())
    SESIONES.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n")
    run("git", "add", "sessions.json", *extra)
    run("git", "commit", "-q", "-m", mensaje, "--", "sessions.json", *extra)
    run("git", "push", "-q")


def fecha(sid):
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})_(\d{2})h(\d{2})m\d{2}s", sid)
    return f"{m[1]} {m[2]}:{m[3]}" if m else sid


def pedir_titulo(e, sid, cabecera):
    m = tg("sendMessage", chat_id=CHAT, text=f"{cabecera}\n✏️ Responde con el título (o «borrar»).",
           reply_markup={"force_reply": True, "input_field_placeholder": f"Título de la sesión {fecha(sid)}"})
    e["sesiones"][sid]["msg"] = m["message_id"]
    guardar(e)
    tg("sendMessage", chat_id=CHAT, **mensaje_tipo(sid))


def mensaje_tipo(sid):
    t = next((x.get("group", "") for x in web() if x["id"] == sid), "")
    return {"text": f"Tipo de la sesión {fecha(sid)}: {TIPOS.get(t, 'sin decidir')}", "reply_markup": {"inline_keyboard": [
        [{"text": ("✓ " if k == t else "") + n, "callback_data": f"tipo:{sid}:{k}"} for k, n in TIPOS.items()]]}}


def boton_tipo(q):
    msg = q.get("message") or {}
    sid, _, t = q["data"][5:].rpartition(":")
    s = next((x for x in web() if x["id"] == sid), None)
    if str(msg.get("chat", {}).get("id")) != CHAT or t not in TIPOS or not s:
        return tg("answerCallbackQuery", callback_query_id=q["id"], text="Esa sesión ya no está en la web" if not s else "")
    if s.get("group") == t:
        return tg("answerCallbackQuery", callback_query_id=q["id"], text="Ya era " + TIPOS[t])
    tg("answerCallbackQuery", callback_query_id=q["id"], text="Cambiando a " + TIPOS[t])

    def cambio(ss):
        for x in ss:
            if x["id"] == sid:
                x["group"] = t
        return ss
    try:
        cambiar_web(f"Sesión {sid}: {t}", cambio)
    except (RuntimeError, subprocess.TimeoutExpired) as x:
        return tg("sendMessage", chat_id=CHAT, text=f"✗ {x}")
    tg("editMessageText", chat_id=CHAT, message_id=msg["message_id"], **mensaje_tipo(sid))


def repasar(e, vistos):
    ya = {s["id"]: s for s in web()}
    for flac in sorted(RAIZ.glob("*/*.flac")):
        sid = flac.stem
        s = e["sesiones"].setdefault(sid, {"ruta": str(flac)})
        if s.get("estado") in {"borrada", "error"} or s.get("msg"):
            continue
        if sid in ya:   # publicada antes de este vigía o sin mensaje: pedir título si sigue el automático
            s["estado"] = "publicada"
            if ya[sid]["title"].startswith("Sesión 20"):
                pedir_titulo(e, sid, f"🎛️ Sesión {fecha(sid)} ({flac.parent.name}) publicada con título automático.")
            else:
                s["msg"] = 0
            guardar(e)
            continue
        if not flac.with_suffix(".cue").exists() and time.time() - vistos.setdefault(sid, time.time()) < ESPERA_CUE:
            continue
        try:
            run(str(REPO / "publish.sh"), str(flac), "", env={**os.environ, "PYTHON": PYTHON})
        except (RuntimeError, subprocess.TimeoutExpired) as x:
            s["estado"] = "error"
            guardar(e)
            tg("sendMessage", chat_id=CHAT, text=f"✗ No se pudo publicar la sesión {fecha(sid)}:\n{x}")
            continue
        s["estado"] = "publicada"
        d = next((x["duration"] for x in web() if x["id"] == sid), 0)
        pedir_titulo(e, sid, f"🎛️ Sesión {fecha(sid)} ({flac.parent.name}, {d / 60:.0f} min) publicada.")


def renombrar(sid, titulo):
    titulo = titulo[:200]

    def cambio(ss):
        for x in ss:
            if x["id"] == sid:
                x["title"] = titulo
        return ss
    cambiar_web(f"Sesión {sid}: {titulo}", cambio)
    run("gh", "release", "edit", sid, "--title", titulo)


def borrar(e, sid):
    cue = REPO / "sessions" / f"{sid}.cue"
    extra = []
    if cue.exists():
        run("git", "rm", "-q", "--cached", str(cue.relative_to(REPO)))
        cue.unlink()
        extra = [str(cue.relative_to(REPO))]
    cambiar_web(f"Sesión {sid}: borrada", lambda ss: [x for x in ss if x["id"] != sid], *extra)
    subprocess.run(["gh", "release", "delete", sid, "--yes", "--cleanup-tag"], cwd=REPO, capture_output=True)
    flac = Path(e["sesiones"][sid]["ruta"])
    flac.unlink(missing_ok=True)
    flac.with_suffix(".cue").unlink(missing_ok=True)
    flac.with_suffix(".tipo").unlink(missing_ok=True)
    e["sesiones"][sid]["estado"] = "borrada"
    guardar(e)


def guardar_awakenings(modo, nombre=None):
    """La lista «_awakenings» de Mixxx → Navidrome, en ese modo → texto de la respuesta."""
    datos = {"modo": modo, **({"nombre": nombre} if nombre else {})}
    r = urllib.request.Request(AWAKENINGS + "/api/desde_mixxx", data=json.dumps(datos).encode(),
                               headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=120) as f:
            x = json.load(f)
    except urllib.error.HTTPError as h:
        try:
            return "✗ " + json.load(h).get("error", f"error {h.code}")
        except ValueError:
            return f"✗ awakenings: error {h.code}"
    lineas = [f"🌅 «{x['nombre']}» {'sustituida' if x['sustituida'] else 'guardada'} en Awakenings ({x['usuario']}): "
              f"{x['temas']} canciones, {x['minutos']} min, de Mixxx en {x['equipo']}."]
    if x["fuera"]:
        lineas.append(f"⚠️ {len(x['fuera'])} sin encontrar en Navidrome ({x['usuario']}), se han quedado fuera; "
                      "no debería pasar, hay que mirarlo: " + "; ".join(x["fuera"][:8]))
    if x.get("aviso"):
        lineas.append(x["aviso"])
    return "\n".join(lineas)


def hace(segundos):
    m = int(max(0, segundos) // 60)
    return f"hace {m} min" if m < 60 else f"hace {m // 60} h" if m < 2880 else f"hace {m // 1440} días"


MIEMBROS = {}  # user_id → (¿está en el grupo?, cuándo se miró)


def permitido(chat, usuario):
    """El grupo de los avisos, o un chat privado con alguien de ese grupo (se mira cada hora)."""
    if str(chat.get("id")) == CHAT:
        return True
    if chat.get("type") != "private" or not usuario.get("id"):
        return False
    uid = usuario["id"]
    si, cuando = MIEMBROS.get(uid, (False, 0))
    if time.time() - cuando > 3600:
        try:
            si = tg("getChatMember", chat_id=CHAT, user_id=uid)["status"] in ("creator", "administrator", "member")
        except urllib.error.URLError:
            si = False
        MIEMBROS[uid] = (si, time.time())
    return si


def preguntar_awakenings(e, m):
    """/awakenings [modo] [nombre]: con modo, la guarda ya; sin él, pregunta con botones."""
    partes = m["text"].strip().split(None, 1)[1:]
    partes = partes[0].split(None, 1) if partes else []
    modo = ALIAS.get(partes[0].lower(), partes[0].lower()) if partes else None
    if modo in MODOS:
        partes.pop(0)
        return tg("sendMessage", chat_id=m["chat"]["id"], text=guardar_awakenings(modo, partes[0].strip() if partes else None),
                  reply_to_message_id=m["message_id"])
    nombre = " ".join(" ".join(partes).split()) or None
    try:
        with urllib.request.urlopen(SESION_DJ + "/api/awakenings", timeout=15) as f:
            lista = json.load(f)
    except urllib.error.HTTPError as h:
        try:
            texto = "✗ " + json.load(h).get("error", f"Sesión DJ: error {h.code}")
        except ValueError:
            texto = f"✗ Sesión DJ: error {h.code}"
        return tg("sendMessage", chat_id=m["chat"]["id"], text=texto, reply_to_message_id=m["message_id"])
    canciones = lista.get("canciones", [])
    if not canciones:
        return tg("sendMessage", chat_id=m["chat"]["id"], text=f"✗ La lista «_awakenings» de {lista.get('equipo')} está vacía.",
                  reply_to_message_id=m["message_id"])
    minutos = round(sum(c.get("duracion", 0) for c in canciones) / 60)
    texto = (f"🌅 «_awakenings» de Mixxx en {lista['equipo']}: {len(canciones)} canciones, {minutos} min "
             f"(tocada {hace(time.time() - lista.get('cambiada', 0))})."
             + (f"\nNombre: «{nombre}»." if nombre else "") + "\n¿Dónde la guardo?")
    teclado = {"inline_keyboard": [[{"text": t, "callback_data": "awk:" + mo} for t, mo in BOTONES[:2]],
                                   [{"text": t, "callback_data": "awk:" + mo} for t, mo in BOTONES[2:]],
                                   [{"text": "✗ Nada", "callback_data": "awk:-"}]]}
    r = tg("sendMessage", chat_id=m["chat"]["id"], text=texto, reply_to_message_id=m["message_id"], reply_markup=teclado)
    e.setdefault("awakenings", {})[f"{m['chat']['id']}:{r['message_id']}"] = {"nombre": nombre, "hora": time.time()}
    # solo las preguntas del último día
    e["awakenings"] = {k: v for k, v in e["awakenings"].items() if time.time() - v["hora"] < 86400}
    guardar(e)


def boton_awakenings(e, q):
    """Respuesta a los botones de preguntar_awakenings."""
    msg = q.get("message") or {}
    chat = msg.get("chat", {}).get("id")
    if not permitido(msg.get("chat", {}), q.get("from", {})) or not q.get("data", "").startswith("awk:"):
        return tg("answerCallbackQuery", callback_query_id=q["id"])
    pregunta = e.get("awakenings", {}).pop(f"{chat}:{msg['message_id']}", None)
    guardar(e)
    if pregunta is None:
        return tg("answerCallbackQuery", callback_query_id=q["id"], text="Esa pregunta ya está contestada o ha caducado")
    modo = q["data"][4:]
    if modo == "-":
        tg("answerCallbackQuery", callback_query_id=q["id"])
        return tg("editMessageText", chat_id=chat, message_id=msg["message_id"], text=msg["text"] + "\n→ No se guarda.")
    tg("answerCallbackQuery", callback_query_id=q["id"], text=f"Guardando en {NOMBRE_MODO.get(modo, modo)}…")
    try:
        texto = guardar_awakenings(modo, pregunta["nombre"])
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as x:
        texto = f"✗ La web awakenings no responde: {x}"
    tg("editMessageText", chat_id=chat, message_id=msg["message_id"],
       text=msg["text"].rsplit("\n", 1)[0] + f"\n→ {NOMBRE_MODO.get(modo, modo)}\n\n" + texto)


def atender(e, u):
    if u.get("callback_query", {}).get("data", "").startswith("tipo:"):
        return boton_tipo(u["callback_query"])
    if u.get("callback_query"):
        return boton_awakenings(e, u["callback_query"])
    m = u.get("message")
    if not m or not m.get("text"):
        return
    privado = str(m["chat"]["id"]) != CHAT
    if privado and not permitido(m["chat"], m.get("from", {})):
        return log(f"mensaje ignorado de {m['chat'].get('type')} {m['chat']['id']}: {m['text'][:40]!r}")
    if re.match(r"/awakenings(@\w+)?(\s|$)", m["text"].strip(), re.I):
        try:
            preguntar_awakenings(e, m)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as x:
            tg("sendMessage", chat_id=m["chat"]["id"], text=f"✗ Sesión DJ o la web awakenings no responden: {x}",
               reply_to_message_id=m["message_id"])
        return
    if privado:  # renombrar o borrar sesiones, solo en el grupo
        return
    por_msg = {s["msg"]: sid for sid, s in e["sesiones"].items() if s.get("msg") and s.get("estado") == "publicada"}
    sid = por_msg.get(m.get("reply_to_message", {}).get("message_id"))
    if not sid:
        return
    texto = m["text"].strip()
    try:
        if texto.lower() in BORRAR:
            borrar(e, sid)
            tg("sendMessage", chat_id=CHAT, text=f"🗑 Sesión {fecha(sid)} borrada.", reply_to_message_id=m["message_id"])
        else:
            renombrar(sid, texto)
            tg("setMessageReaction", chat_id=CHAT, message_id=m["message_id"],
               reaction=[{"type": "emoji", "emoji": "👍"}])
    except (RuntimeError, subprocess.TimeoutExpired) as x:
        tg("sendMessage", chat_id=CHAT, text=f"✗ {x}", reply_to_message_id=m["message_id"])


def anunciar_comando():
    """Que /awakenings salga en el menú «/» del bot, sin quitar los comandos que ponen otros servicios."""
    try:
        comandos = tg("getMyCommands")
        if not any(c["command"] == "awakenings" for c in comandos):
            tg("setMyCommands", commands=comandos + [
                {"command": "awakenings", "description": "Guardar la lista _awakenings de Mixxx en Navidrome"}])
    except (urllib.error.URLError, TimeoutError, KeyError) as x:
        log("menú de comandos:", x)


def main():
    if not RAIZ.is_dir():
        sys.exit(f"No existe {RAIZ}")
    anunciar_comando()
    e, vistos = cargar(), {}
    while True:
        try:
            repasar(e, vistos)
            for u in tg("getUpdates", espera=60, timeout=30, offset=e["offset"], allowed_updates=["message", "callback_query"]):
                e["offset"] = u["update_id"] + 1
                guardar(e)
                atender(e, u)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as x:
            log("red:", x)
            time.sleep(30)


if __name__ == "__main__":
    main()
