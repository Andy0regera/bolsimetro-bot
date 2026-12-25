"""Revisa si tocaste "✅ Publicar" en Telegram y, si es así, sube el video a TikTok, Instagram y YouTube
con Upload-Post. Lo corre el "Video diario" (esperando tu toque) y, de respaldo, el workflow "Publicar"."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

from . import config
from .telegram import _call, remove_buttons, send_buttons, send_text

UPLOAD_URL = "https://api.upload-post.com/api/upload"


def _updates():
    r = _call("getUpdates", data={"timeout": 0, "allowed_updates": json.dumps(["callback_query"])})
    return r.get("result", [])


def _ack(last_update_id):
    """Marca los botones como ya leídos para no publicar dos veces."""
    _call("getUpdates", data={"offset": last_update_id + 1, "timeout": 0})


def _answer(cb_id, text):
    try:
        _call("answerCallbackQuery", data={"callback_query_id": cb_id, "text": text})
    except Exception:
        pass  # si pasó mucho rato desde el toque, Telegram ya no deja responder: no importa


def _download(run_id: str, dest: Path) -> Path:
    """Baja el video guardado por GitHub en esa corrida."""
    subprocess.run(["gh", "run", "download", run_id, "-R", os.environ["GITHUB_REPOSITORY"], "-D", str(dest)],
                   check=True, capture_output=True)
    vids = list(dest.rglob("final/video.mp4")) or [p for p in dest.rglob("*.mp4") if p.name == "video.mp4"]
    if not vids:
        raise FileNotFoundError("no encontré el video final en esa corrida (¿es un video viejo?)")
    return vids[0].parent


def _upload(folder: Path, run_id: str) -> dict:
    """Si la corrida trae versión corta: la larga va a TikTok e Instagram y la corta a YouTube (2 envíos).
    Si no (videos viejos o el video largo de los viernes), un solo envío como antes."""
    largo = json.loads((folder / "post.json").read_text()).get("formato") == "largo"
    if largo or not (folder / "video_corto.mp4").exists() or config.yt_prueba_larga():
        # semana de prueba: la versión larga va a las 3 redes, aunque la corrida traiga corta
        body = _upload_one(folder, run_id)
        body["_largo"] = largo
        return body
    hechos, errores = [], []
    for nombre, plats, archivo, sufijo in (("TikTok e Instagram", ["tiktok", "instagram"], "video.mp4", "-tt"),
                                           ("YouTube", ["youtube"], "video_corto.mp4", "-yt")):
        try:
            body = _upload_one(folder, run_id, plats, archivo, sufijo)
            hechos.append(nombre)
        except Exception as e:
            errores.append(f"{nombre}: {e}")
    if not hechos:
        raise RuntimeError(" · ".join(errores))
    body["_donde"] = " y ".join(hechos)
    if errores:
        body["warnings"] = (body.get("warnings") or []) + errores
    return body


def _upload_one(folder: Path, run_id: str, plataformas: list[str] | None = None,
                archivo: str = "video.mp4", sufijo: str = "") -> dict:
    post = json.loads((folder / "post.json").read_text())
    title = post["title"][:95]
    tags = post.get("hashtags", "")
    caption = f"{post['title']}\n\n{post.get('description', '')}\n\n{post.get('disclaimer', '')}\n\n{tags}".strip()
    yt_desc = caption
    if post.get("fuentes"):
        yt_desc += "\n\nFuentes:\n" + "\n".join(post["fuentes"][:3])
    largo = post.get("formato") == "largo"  # video largo de los viernes: solo YouTube
    if plataformas is None:
        plataformas = ["youtube"] if largo else ["tiktok", "instagram", "youtube"]
    platforms = [("platform[]", x) for x in plataformas]
    data = [
        ("user", config.UPLOADPOST_USER),
        *platforms,
        ("title", title),
        ("description", caption[:2000]),
        # TikTok
        ("tiktok_title", caption[:2200]),
        ("privacy_level", "PUBLIC_TO_EVERYONE"),
        ("post_mode", "DIRECT_POST"),
        ("cover_timestamp", "1500"),
        # Instagram
        ("instagram_description", caption[:2200]),
        ("media_type", "REELS"),
        ("share_to_feed", "true"),
        # YouTube
        ("youtube_title", title[:100] if largo else (title + " #Shorts")[:100]),
        ("youtube_description", yt_desc[:4900]),
        ("privacyStatus", "public"),
        ("categoryId", "25"),
        ("selfDeclaredMadeForKids", "false"),
        ("containsSyntheticMedia", "true"),
        # Etiqueta de contenido hecho con IA en todas las redes
        ("is_ai_generated", "true"),
        ("async_upload", "true"),
        ("request_id", f"bolsimetro-{run_id}{sufijo}"),
    ]
    for t in tags.split()[:10]:
        data.append(("tags[]", t.lstrip("#")))
    files = {"video": ("video.mp4", open(folder / archivo, "rb"), "video/mp4")}
    thumb = folder / "thumb.jpg"
    if largo and thumb.exists():  # la miniatura solo se puede elegir en videos largos
        files["thumbnail"] = ("thumb.jpg", open(thumb, "rb"), "image/jpeg")
    try:
        r = requests.post(UPLOAD_URL, headers={"Authorization": f"Apikey {config.UPLOADPOST_API_KEY}",
                                               "Idempotency-Key": f"bolsimetro-{run_id}{sufijo}"},
                          data=data, files=files, timeout=900)
    finally:
        for _, fh, _ in files.values():
            fh.close()
    try:
        body = r.json()
    except Exception:
        body = {"raw": r.text[:500]}
    if r.status_code >= 400 or body.get("success") is False:
        raise RuntimeError(f"Upload-Post {r.status_code}: {json.dumps(body)[:400]}")
    nombres = {"tiktok": "TikTok", "instagram": "Instagram", "youtube": "YouTube"}
    body["_donde"] = ", ".join(nombres[x] for x in plataformas)
    return body


LOCAL_FINAL = Path("output/final")


def publish_run(run_id: str):
    try:
        if run_id == os.getenv("GITHUB_RUN_ID") and (LOCAL_FINAL / "video.mp4").exists():
            body = _upload(LOCAL_FINAL, run_id)  # el video está aquí mismo: no hace falta bajarlo
        else:
            with tempfile.TemporaryDirectory() as tmp:
                folder = _download(run_id, Path(tmp))
                body = _upload(folder, run_id)
        warn = body.get("warnings") or []
        send_text(f"✅ Video enviado a {body.get('_donde', 'tus redes')}. En unos minutos aparece en tus cuentas."
                  + (f"\n⚠️ Avisos: {warn}" if warn else ""))
        print("publicado", json.dumps(body)[:500])
        if not body.get("_largo"):
            try:
                send_buttons("🔥 Si este video pasa las 1,000 vistas en TikTok o YouTube, toca aquí y hago la "
                             "parte 2 (cuesta lo mismo que un video diario).",
                             [("➕ Hacer parte 2", f"p2:{run_id}")])
            except Exception as e:
                print("no pude mandar el botón de parte 2:", e)
    except Exception as e:
        print("error publicando:", e)
        send_text(f"⚠️ No pude publicar el video: {e}\nPuedes subirlo a mano esta vez.")


def _tema_de_corrida(run_id: str) -> str:
    """Busca en el historial el tema del video que salió en esa corrida."""
    for lang in ("es", "en"):
        f = config.ROOT / "data" / f"history_{lang}.json"
        try:
            hist = json.loads(f.read_text())
        except Exception:
            continue
        for e in reversed(hist):
            if str(e.get("run_id", "")) == str(run_id):
                return e.get("topic", "")
    return ""


def pedir_parte2(run_id: str):
    """Lanza el Video diario con el tema de ese video como parte 2."""
    tema = _tema_de_corrida(run_id)
    if not tema:
        send_text("⚠️ No encontré el tema de ese video en el historial. Puedes pedir la parte 2 desde GitHub: "
                  "Actions → Video diario → Run workflow, y escribe el tema en el campo \"parte2\".")
        return
    titulo = f"Parte 2: {tema}"
    try:  # si ya la pediste hace poco (dos toques), no la hago dos veces
        r = subprocess.run(["gh", "run", "list", "--workflow", "video-diario.yml", "-R", os.environ["GITHUB_REPOSITORY"],
                            "--limit", "20", "--json", "displayTitle"], check=True, capture_output=True, text=True)
        if any(x.get("displayTitle", "").strip() == titulo.strip() for x in json.loads(r.stdout or "[]")):
            send_text(f"👌 La parte 2 de \"{tema}\" ya está pedida.")
            return
    except Exception as e:
        print("no pude revisar si la parte 2 ya estaba pedida:", e)
    try:
        subprocess.run(["gh", "workflow", "run", "video-diario.yml", "-R", os.environ["GITHUB_REPOSITORY"],
                        "-f", f"parte2={tema}"], check=True, capture_output=True, text=True)
        send_text(f"🎬 Listo, estoy haciendo la parte 2 de: {tema}\nTe llega aquí en unos 15 minutos para aprobarla.")
    except subprocess.CalledProcessError as e:
        print("no pude lanzar la parte 2:", e.stderr[-300:])
        send_text("⚠️ No pude empezar la parte 2. Puedes pedirla desde GitHub: Actions → Video diario → "
                  f"Run workflow, con este tema en el campo \"parte2\": {tema}")


def _process(ups) -> set:
    """Atiende los toques de botón. Devuelve las corridas que ya quedaron resueltas (publicadas o descartadas)."""
    done = set()
    for u in ups:
        cb = u.get("callback_query")
        if not cb:
            continue
        msg = cb.get("message", {})
        if str(msg.get("chat", {}).get("id")) != str(config.TELEGRAM_CHAT_ID):
            continue  # solo obedece a tu chat
        action, _, run_id = (cb.get("data") or "").partition(":")
        if action == "p2" and run_id:  # parte 2: no cuenta como publicar ni descartar
            try:
                remove_buttons(msg["chat"]["id"], msg["message_id"])
            except Exception:
                pass
            _answer(cb["id"], "Haciendo la parte 2…")
            pedir_parte2(run_id)
            continue
        if not run_id or run_id in done:
            continue
        done.add(run_id)
        try:
            remove_buttons(msg["chat"]["id"], msg["message_id"])
        except Exception:
            pass
        if action == "skip" and run_id == "prueba":
            _answer(cb["id"], "¡Funciona!")
            send_text("✅ ¡El botón funciona! El bot nuevo recibe tus toques correctamente.")
            continue
        if action == "skip":
            _answer(cb["id"], "Descartado")
            send_text("❌ Listo, ese video NO se publica.")
            continue
        if action != "pub":
            continue
        _answer(cb["id"], "Publicando…")
        publish_run(run_id)
    return done


def esperar(max_minutes: int):
    """Se queda escuchando Telegram (sin gastar nada) y publica en cuanto tocas el botón."""
    if not config.UPLOADPOST_API_KEY:
        print("Falta UPLOADPOST_API_KEY: no espero.")
        return
    mine = os.getenv("GITHUB_RUN_ID", "")
    end = time.time() + max_minutes * 60
    offset = None
    print(f"Esperando tu toque hasta {max_minutes} minutos (corrida {mine})…")
    while time.time() < end:
        data = {"timeout": 50}
        if offset is not None:
            data["offset"] = offset
        try:
            ups = _call("getUpdates", data=data).get("result", [])
        except Exception as e:
            print("getUpdates falló, reintento:", e)
            time.sleep(15)
            continue
        if not ups:
            continue
        offset = ups[-1]["update_id"] + 1
        _call("getUpdates", data={"offset": offset, "timeout": 0})  # marcar como leídos
        if mine and mine in _process(ups):
            print("Listo: tu video quedó resuelto.")
            return
    send_text("⏰ Ya no estoy esperando el botón de hoy. Si lo tocas ahora, se publica en la tarde "
              "(puede tardar un poco).")


def run():
    if not config.UPLOADPOST_API_KEY:
        print("Falta UPLOADPOST_API_KEY: no hago nada.")
        return
    manual = os.getenv("PUBLISH_RUN_ID", "").strip()
    if manual.lower() == "prueba":  # prueba de botones sin publicar nada
        send_buttons("🧪 Prueba del bot nuevo: toca el botón de abajo.", [("👍 Probar botón", "skip:prueba")])
        print("Mensaje de prueba enviado.")
        return
    if manual:  # publicar a mano una corrida concreta (botón "Run workflow" con el número)
        print("Publicación manual de la corrida", manual)
        publish_run(manual)
        return
    try:
        info = _call("getWebhookInfo", data={}).get("result", {})
        print(f"[debug] webhook='{info.get('url', '')}' pendientes={info.get('pending_update_count')}")
    except Exception as e:
        print("[debug] getWebhookInfo falló:", e)
    ups = _updates()
    print(f"[debug] updates recibidos: {len(ups)}")
    if not ups:
        print("Sin botones nuevos.")
        return
    _process(ups)
    _ack(ups[-1]["update_id"])


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--esperar":
        esperar(int(sys.argv[2]))
    else:
        run()
