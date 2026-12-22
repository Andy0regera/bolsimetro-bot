"""Informe semanal de vistas de YouTube a tu Telegram.

Cada lunes lee los números públicos del canal (suscriptores y vistas de cada video) con la
YouTube Data API, los compara con la semana pasada y te manda:
- suscriptores de hoy y cuántos subieron,
- los Shorts de los últimos 7 días, del mejor al peor, marcando ganadores y flojos,
- qué videos viejos sumaron más vistas en la semana,
- el avance hacia las metas del 18 de enero.

Usa solo la clave YOUTUBE_API_KEY (gratis). Gasta unas 10 unidades de las 10,000 diarias gratis.
Guarda una foto de los números en data/vistas_youtube.json para comparar la próxima semana.

Correr a mano:  python -m bot.informe
Probar sin internet:  python -m bot.informe --prueba
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import requests

from . import config
from .telegram import send_text

API = "https://www.googleapis.com/youtube/v3/{}"
HANDLE = os.getenv("YT_HANDLE", "bolsimetro").lstrip("@")
SNAPSHOTS = config.ROOT / "data" / "vistas_youtube.json"
KEEP = 12  # semanas guardadas

# Metas del plan semanal (se pueden cambiar con variables de GitHub)
META_FECHA = os.getenv("META_FECHA", "2027-01-18")
META_SUBS = int(os.getenv("META_SUBS", "50"))
META_PROMEDIO = int(os.getenv("META_PROMEDIO", "250"))


def _get(method, key, **params):
    r = requests.get(API.format(method), params={**params, "key": key}, timeout=60)
    if r.status_code != 200:
        try:
            msg = r.json()["error"]["message"]
        except Exception:
            msg = r.text[:200]
        raise RuntimeError(f"YouTube {method} {r.status_code}: {msg}")
    return r.json()


def _segundos(iso):
    """PT1M5S -> 65."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def leer_canal(key):
    """Números públicos de hoy: suscriptores y cada video subido."""
    ch = _get("channels", key, part="contentDetails,statistics", forHandle="@" + HANDLE)
    if not ch.get("items"):
        raise RuntimeError(f"No encontré el canal @{HANDLE} en YouTube")
    item = ch["items"][0]
    stats = item["statistics"]
    uploads = item["contentDetails"]["relatedPlaylists"]["uploads"]

    ids, token = [], None
    while len(ids) < 300:
        p = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}
        if token:
            p["pageToken"] = token
        page = _get("playlistItems", key, **p)
        ids += [x["contentDetails"]["videoId"] for x in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token:
            break

    videos = {}
    for i in range(0, len(ids), 50):
        page = _get("videos", key, part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
        for v in page.get("items", []):
            st = v.get("statistics", {})
            videos[v["id"]] = {
                "title": v["snippet"]["title"],
                "published": v["snippet"]["publishedAt"],
                "seconds": _segundos(v["contentDetails"].get("duration")),
                "views": int(st.get("viewCount", 0)),
                "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)),
            }
    return {
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "subs": int(stats.get("subscriberCount", 0)),
        "total_views": int(stats.get("viewCount", 0)),
        "videos": videos,
    }


def _corto(titulo, n=45):
    t = re.sub(r"\s*#\w+", "", titulo).strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def armar_informe(hoy, antes, now=None):
    now = now or datetime.now(timezone.utc)
    semana = now - timedelta(days=7)
    vids = hoy["videos"]
    prev = (antes or {}).get("videos", {})

    lineas = ["📊 Informe semanal de YouTube (@" + HANDLE + ")", ""]

    # Suscriptores
    if antes:
        dif = hoy["subs"] - antes["subs"]
        lineas.append(f"👥 Suscriptores: {hoy['subs']} ({dif:+d} desde el {antes['date']})")
    else:
        lineas.append(f"👥 Suscriptores: {hoy['subs']} (primera semana medida)")

    # Shorts de los últimos 7 días
    nuevos = [
        (vid, v) for vid, v in vids.items()
        if datetime.fromisoformat(v["published"].replace("Z", "+00:00")) >= semana
    ]
    shorts = sorted([x for x in nuevos if x[1]["seconds"] <= 180], key=lambda x: -x[1]["views"])
    largos = [x for x in nuevos if x[1]["seconds"] > 180]
    promedio = round(sum(v["views"] for _, v in shorts) / len(shorts)) if shorts else 0

    lineas += ["", f"🎬 Shorts de los últimos 7 días: {len(shorts)}, promedio {promedio} vistas"]
    for i, (_, v) in enumerate(shorts, 1):
        if promedio and v["views"] > promedio:
            marca = "🟢"
        elif promedio and v["views"] < promedio / 2:
            marca = "🔴"
        else:
            marca = "⚪"
        lineas.append(f"{marca} {i}. {v['views']} · {_corto(v['title'])}")
    if shorts:
        lineas.append("🟢 ganador (más que el promedio) · 🔴 flojo (menos de la mitad)")

    for _, v in largos:
        lineas += ["", f"📺 Video largo: {v['views']} vistas · {_corto(v['title'])}"]

    # Videos viejos que siguieron sumando
    if antes:
        viejos = []
        for vid, v in vids.items():
            if vid in prev:
                gano = v["views"] - prev[vid]["views"]
                if gano > 0:
                    viejos.append((gano, v))
        viejos.sort(key=lambda x: -x[0])
        if viejos:
            lineas += ["", "🔁 Videos viejos que más vistas sumaron esta semana:"]
            for gano, v in viejos[:3]:
                lineas.append(f"+{gano} · {_corto(v['title'])}")
        total = hoy["total_views"] - antes.get("total_views", hoy["total_views"])
        lineas += ["", f"👀 Vistas del canal en la semana: {total:+d}"]

    # Metas
    lineas += [
        "",
        f"🎯 Metas al {META_FECHA}:",
        f"Suscriptores {hoy['subs']} de {META_SUBS}",
        f"Promedio por Short {promedio} de {META_PROMEDIO}",
    ]

    # Qué repetir
    ganadores = [v for _, v in shorts if promedio and v["views"] > promedio][:3]
    if ganadores:
        lineas += ["", "💡 Temas para repetir esta semana con otro ángulo:"]
        lineas += [f"- {_corto(v['title'])}" for v in ganadores]

    lineas += ["", "TikTok e Instagram se revisan a mano en la app."]
    return "\n".join(lineas)


def cargar_fotos():
    if SNAPSHOTS.exists():
        try:
            return json.loads(SNAPSHOTS.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def guardar_foto(fotos, hoy):
    fotos = [f for f in fotos if f.get("date") != hoy["date"]] + [hoy]
    SNAPSHOTS.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOTS.write_text(json.dumps(fotos[-KEEP:], ensure_ascii=False, indent=1), encoding="utf-8")


def _datos_prueba():
    now = datetime.now(timezone.utc)
    iso = lambda d: (now - timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
    antes = {"date": (now - timedelta(days=7)).strftime("%Y-%m-%d"), "subs": 6, "total_views": 1340,
             "videos": {"a": {"title": "Salario mínimo 2027 #shorts", "published": iso(12), "seconds": 55,
                              "views": 408, "likes": 9, "comments": 1}}}
    hoy = {"date": now.strftime("%Y-%m-%d"), "subs": 11, "total_views": 2210, "videos": {
        "a": {"title": "Salario mínimo 2027 #shorts", "published": iso(12), "seconds": 55, "views": 470, "likes": 10, "comments": 1},
        "b": {"title": "Seguro Social: tu cheque de enero #shorts", "published": iso(6), "seconds": 52, "views": 260, "likes": 5, "comments": 2},
        "c": {"title": "IRS: la pregunta nueva de tu declaración #shorts", "published": iso(5), "seconds": 49, "views": 180, "likes": 3, "comments": 0},
        "d": {"title": "La Fed y tu tarjeta #shorts", "published": iso(3), "seconds": 50, "views": 40, "likes": 0, "comments": 0},
        "e": {"title": "Lo que cambia en tu dinero en 2027", "published": iso(2), "seconds": 420, "views": 95, "likes": 4, "comments": 1},
    }}
    return hoy, antes


def main():
    if "--prueba" in sys.argv:
        hoy, antes = _datos_prueba()
        print(armar_informe(hoy, antes))
        return

    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not key:
        msg = ("📊 Informe semanal de YouTube: falta la clave YOUTUBE_API_KEY en los secretos de GitHub. "
               "Los pasos están en el README, sección «Informe semanal de vistas».")
        print(msg)
        if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
            send_text(msg)
        return

    fotos = cargar_fotos()
    antes = fotos[-1] if fotos else None
    if antes and antes.get("date") == datetime.now(timezone.utc).strftime("%Y-%m-%d"):
        antes = fotos[-2] if len(fotos) > 1 else None  # corrida repetida el mismo día
    try:
        hoy = leer_canal(key)
    except Exception as e:
        msg = f"📊 Informe semanal de YouTube: no pude leer el canal ({e})."
        print(msg)
        send_text(msg)
        raise
    texto = armar_informe(hoy, antes)
    print(texto)
    send_text(texto)
    guardar_foto(fotos, hoy)


if __name__ == "__main__":
    main()
