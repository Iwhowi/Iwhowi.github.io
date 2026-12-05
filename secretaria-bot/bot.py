#!/usr/bin/env python3
"""Secretaria: bot de Telegram con notas, secciones y recordatorios.

Solo usa la biblioteca estándar de Python (3.9+).
Configuración por variables de entorno:
  TELEGRAM_TOKEN      token que te da @BotFather (obligatorio)
  TELEGRAM_OWNER_ID   tu chat id (opcional; si no está, el primero que escribe queda como dueño)
  SECRETARIA_TZ       zona horaria (por defecto Europe/Madrid)
  SECRETARIA_DATA     fichero JSON donde se guardan las notas
"""
import datetime as dt
import json
import logging
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
OWNER_ENV = os.environ.get("TELEGRAM_OWNER_ID", "").strip()
ZONE = ZoneInfo(os.environ.get("SECRETARIA_TZ", "Europe/Madrid"))
DATA_FILE = os.environ.get(
    "SECRETARIA_DATA",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "secretaria_data.json"),
)

CATS = {
    "tareas": "✅ Tareas",
    "citas": "📅 Citas",
    "pisos": "🏠 Pisos",
    "ver": "🎬 Ver",
    "enlaces": "🔗 Enlaces",
    "notas": "📝 Notas",
}

HELP = """Escríbeme lo que quieras guardar y lo clasifico solo.

Recordatorios: pon la hora dentro del texto:
• Cita médico mañana 10:00
• Llamar al banco hoy 18:30
• Renovar seguro 2026-12-20 09:00
• Pagar luz 15/12 10:00
• Revisar correo en 2 horas

Comandos:
/hoy  lo de hoy y lo atrasado
/todo  todo lo pendiente
/tareas /citas /pisos /ver /enlaces /notas  por sección
/buscar texto
/hecho ID  marcar como hecho (o desmarcar)
/borrar ID
/mover ID sección   (ej.: /mover 4 pisos)
/ayuda"""

log = logging.getLogger("secretaria")


# ---------- Clasificación y fechas ----------

def detect(text):
    """Asigna una sección según palabras clave. Se puede cambiar con /mover."""
    if re.search(r"https?://", text, re.I):
        return "enlaces"
    if re.search(r"m[eé]dico|cita|doctor|dentista|hospital|revisi[oó]n|analític", text, re.I):
        return "citas"
    if re.search(r"piso|alquiler|habitaci[oó]n|inmobiliaria|idealista|fotocasa", text, re.I):
        return "pisos"
    if re.search(r"netflix|hbo|prime video|disney|movistar|pel[ií]cula|serie|documental", text, re.I):
        return "ver"
    if re.search(r"comprar|llamar|pagar|enviar|mandar|recoger|renovar|tengo que|recordar|hacer", text, re.I):
        return "tareas"
    return "notas"


REL = re.compile(r"\ben\s+(\d+)\s+(minutos?|min|horas?|h|d[ií]as?)\b", re.I)
ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2}))?\b")
DM = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?:\s+(?:a\s+las\s+)?(\d{1,2})[:.h](\d{2}))?\b", re.I)
TIME_PATS = [
    # "mañana 10:00", "hoy a las 18", "mañana 9.30"
    re.compile(r"\b(hoy|ma[ñn]ana)\s+(?:a\s+las\s+)?(\d{1,2})(?:[:.h](\d{2}))?\b", re.I),
    # "a las 10", "a las 10:30"
    re.compile(r"\ba\s+las\s+(\d{1,2})(?:[:.h](\d{2}))?\b", re.I),
    # "18:30", "18h30"
    re.compile(r"\b(\d{1,2})[:.h](\d{2})\b", re.I),
]


def _strip(text, m):
    rest = text[: m.start()] + " " + text[m.end():]
    return re.sub(r"\s+", " ", rest).strip(" ,.-—")


def parse_when(text, now):
    """Devuelve (fecha_aware_o_None, texto_sin_la_fecha)."""
    m = REL.search(text)
    if m:
        n, unit = int(m.group(1)), m.group(2).lower()
        if unit.startswith("min"):
            delta = dt.timedelta(minutes=n)
        elif unit.startswith("h"):
            delta = dt.timedelta(hours=n)
        else:
            delta = dt.timedelta(days=n)
        return now + delta, _strip(text, m)

    m = ISO.search(text)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        h, mi = int(m.group(4) or 9), int(m.group(5) or 0)
        try:
            return dt.datetime(y, mo, d, h, mi, tzinfo=ZONE), _strip(text, m)
        except ValueError:
            return None, text

    m = DM.search(text)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else now.year
        h, mi = int(m.group(4) or 9), int(m.group(5) or 0)
        try:
            when = dt.datetime(y, mo, d, h, mi, tzinfo=ZONE)
        except ValueError:
            return None, text
        if not m.group(3) and when < now - dt.timedelta(days=1):
            when = when.replace(year=y + 1)
        return when, _strip(text, m)

    for idx, pat in enumerate(TIME_PATS):
        m = pat.search(text)
        if not m:
            continue
        if idx == 0:
            day, h, mi = m.group(1).lower(), int(m.group(2)), int(m.group(3) or 0)
        else:
            day, h, mi = None, int(m.group(1)), int(m.group(2) or 0)
        if h > 23 or mi > 59:
            continue
        when = dt.datetime.combine(now.date(), dt.time(h, mi), tzinfo=ZONE)
        if day and day.startswith("ma"):
            when += dt.timedelta(days=1)
        elif not day and when <= now:
            when += dt.timedelta(days=1)
        return when, _strip(text, m)

    return None, text


# ---------- Almacenamiento ----------

def load():
    try:
        with open(DATA_FILE, encoding="utf-8") as f:
            st = json.load(f)
    except FileNotFoundError:
        st = {}
    st.setdefault("notes", [])
    st.setdefault("next_id", 1)
    st.setdefault("owner", OWNER_ENV or None)
    st.setdefault("offset", 0)
    return st


def save(st):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA_FILE)


def add_note(st, text, now):
    due, clean = parse_when(text, now)
    clean = clean or text
    note = {
        "id": st["next_id"],
        "text": clean,
        "cat": detect(clean),
        "due": due.isoformat() if due else None,
        "done": False,
        "alerted": False,
        "created": now.isoformat(),
    }
    st["next_id"] += 1
    st["notes"].append(note)
    return note


def find(st, arg):
    try:
        ident = int(arg.strip().lstrip("#"))
    except ValueError:
        return None
    return next((n for n in st["notes"] if n["id"] == ident), None)


def due_of(note):
    return dt.datetime.fromisoformat(note["due"]) if note["due"] else None


def select(st, view, now, arg=""):
    end_today = now.replace(hour=23, minute=59, second=59, microsecond=0)
    out = []
    for n in st["notes"]:
        if view == "hoy":
            ok = not n["done"] and n["due"] and due_of(n) <= end_today
        elif view == "todo":
            ok = not n["done"]
        elif view == "buscar":
            ok = arg.lower() in n["text"].lower()
        else:
            ok = not n["done"] and n["cat"] == view
        if ok:
            out.append(n)
    out.sort(key=lambda n: (due_of(n) is None, due_of(n) or now, n["id"]))
    return out


def render(notes, now, title):
    if not notes:
        return f"{title}: nada pendiente ✅"
    lines = [title + ":"]
    for n in notes:
        s = f"#{n['id']} {n['text']}"
        if n["due"]:
            late = due_of(n) < now
            s += f"\n    ⏰ {due_of(n).astimezone(ZONE).strftime('%d/%m %H:%M')}" + (" (atrasado)" if late else "")
        lines.append(s)
    return "\n".join(lines)


# ---------- Telegram ----------

def api(method, **params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}", data=data)
    with urllib.request.urlopen(req, timeout=40) as r:
        body = json.load(r)
    if not body.get("ok"):
        raise RuntimeError(body)
    return body


def send_text(chat_id, text):
    try:
        api("sendMessage", chat_id=chat_id, text=text[:4000])
    except Exception:
        log.exception("No pude enviar un mensaje")


def check_due(st, now):
    if not st.get("owner"):
        return
    for n in st["notes"]:
        if not n["done"] and n["due"] and not n["alerted"] and due_of(n) <= now:
            n["alerted"] = True
            send_text(st["owner"], f"⏰ Recordatorio: {n['text']}\n#{n['id']} · /hecho {n['id']} cuando esté hecho")


def handle(msg, st, now=None):
    now = now or dt.datetime.now(ZONE)
    chat = str(msg["chat"]["id"])
    if not st.get("owner"):
        st["owner"] = chat
        log.info("Dueño fijado al chat %s", chat)
    if chat != str(st["owner"]):
        return send_text(chat, "Este bot es privado.")

    text = (msg.get("text") or "").strip()
    if not text:
        return send_text(chat, "Solo entiendo texto. Escríbeme la nota.")

    cmd, _, arg = text.partition(" ")
    cmd = cmd.lower().split("@")[0]
    arg = arg.strip()

    if cmd in ("/start", "/ayuda", "/help"):
        return send_text(chat, HELP)
    if cmd == "/hoy":
        return send_text(chat, render(select(st, "hoy", now), now, "Hoy"))
    if cmd == "/todo":
        return send_text(chat, render(select(st, "todo", now), now, "Pendiente"))
    if cmd == "/buscar":
        return send_text(chat, render(select(st, "buscar", now, arg), now, f"Buscando «{arg}»"))
    if cmd[1:] in CATS:
        return send_text(chat, render(select(st, cmd[1:], now), now, CATS[cmd[1:]]))

    if cmd == "/hecho":
        n = find(st, arg)
        if not n:
            return send_text(chat, "No encuentro esa nota. Usa /todo para ver los números.")
        n["done"] = not n["done"]
        if not n["done"]:
            n["alerted"] = False
        save(st)
        return send_text(chat, f"#{n['id']} {'marcada como hecha' if n['done'] else 'desmarcada'} ✔")

    if cmd == "/borrar":
        n = find(st, arg)
        if not n:
            return send_text(chat, "No encuentro esa nota.")
        st["notes"].remove(n)
        save(st)
        return send_text(chat, f"#{n['id']} borrada.")

    if cmd == "/mover":
        parts = arg.split(maxsplit=1)
        n = find(st, parts[0]) if parts else None
        cat = parts[1].lower().strip() if len(parts) > 1 else ""
        if not n or cat not in CATS:
            return send_text(chat, "Uso: /mover ID sección (tareas, citas, pisos, ver, enlaces, notas)")
        n["cat"] = cat
        save(st)
        return send_text(chat, f"#{n['id']} movida a {CATS[cat]}")

    if cmd.startswith("/"):
        return send_text(chat, "Comando no reconocido. Escribe /ayuda.")

    n = add_note(st, text, now)
    save(st)
    reply = f"Guardado #{n['id']} en {CATS[n['cat']]}"
    if n["due"]:
        reply += f"\n⏰ Te aviso el {due_of(n).astimezone(ZONE).strftime('%d/%m a las %H:%M')}"
    send_text(chat, reply)


def run():
    if not TOKEN:
        sys.exit("Falta la variable TELEGRAM_TOKEN")
    st = load()
    log.info("Secretaria en marcha. Datos en %s", DATA_FILE)
    while True:
        try:
            r = api("getUpdates", offset=st["offset"], timeout=25, allowed_updates=json.dumps(["message"]))
            for u in r.get("result", []):
                st["offset"] = u["update_id"] + 1
                if "message" in u:
                    try:
                        handle(u["message"], st)
                    except Exception:
                        log.exception("Error procesando un mensaje")
                save(st)
            check_due(st, dt.datetime.now(ZONE))
            save(st)
        except Exception:
            log.exception("Fallo de red o de la API; reintento en 5 s")
            time.sleep(5)


def run_once():
    """Una sola pasada: procesa los mensajes pendientes y los avisos vencidos.

    Pensado para ejecutarse cada pocos minutos (GitHub Actions).
    Telegram guarda los mensajes 24 h, así que no se pierde nada entre pasadas.
    """
    if not TOKEN:
        sys.exit("Falta la variable TELEGRAM_TOKEN")
    st = load()
    r = api("getUpdates", offset=st["offset"], timeout=0, allowed_updates=json.dumps(["message"]))
    for u in r.get("result", []):
        st["offset"] = u["update_id"] + 1
        if "message" in u:
            try:
                handle(u["message"], st)
            except Exception:
                log.exception("Error procesando un mensaje")
    check_due(st, dt.datetime.now(ZONE))
    save(st)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if "--once" in sys.argv:
        run_once()
    else:
        run()
