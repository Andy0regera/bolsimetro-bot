"""Bolsímetro / WalletMeter — fase 1.

Noticia del día → guion (Claude) → voz → video con el medidor → Telegram.
Uso:  python -m bot.main
"""
import json
import sys
from datetime import datetime, timezone

from . import config
from .broll import download, fetch_candidates
from .news import fetch_headlines
from .render import audio_duration, build_video
from .render_cine import build_video_cine
from . import aivideo
from .telegram import send_buttons, send_text, send_video
from . import voice
from .voice import caption_chunks, synthesize
from .writer import pick_clips, serie_del_dia, write_script

HISTORY = config.ROOT / "data" / f"history_{config.LANG}.json"


def load_history():
    try:
        return json.loads(HISTORY.read_text())
    except Exception:
        return []


def save_history(hist, topic, script=None):
    entry = {"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "topic": topic}
    if script:  # datos extra para armar el video largo de los viernes
        for k in ("verdict", "verdict_reason", "palabra_clave", "formato", "serie"):
            if script.get(k):
                entry[k] = script[k]
        if script.get("fuentes"):
            entry["fuentes"] = script["fuentes"][:3]
    hist.append(entry)
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(hist[-60:], ensure_ascii=False, indent=2))


def check_config():
    missing = [k for k in ("ANTHROPIC_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if not getattr(config, k)]
    if missing:
        sys.exit("Faltan estos Secrets en GitHub: " + ", ".join(missing))


BASE_TAGS = {
    "es": ["#finanzaspersonales", "#dinero", "#noticias", "#bolsimetro", "#economia", "#ahorro"],
    "en": ["#personalfinance", "#money", "#news", "#walletmeter", "#economy", "#savings"],
}


def _hashtags(script, brand) -> str:
    """Devuelve 5-6 hashtags con '#' (4 del tema + la marca), aunque Claude los mande sin '#' o vacíos."""
    raw = script.get("hashtags") or []
    if isinstance(raw, str):
        raw = raw.replace(",", " ").split()
    tags = []
    for t in raw:
        t = "#" + "".join(ch for ch in str(t).strip().lstrip("#") if ch.isalnum() or ch == "_")
        if len(t) > 2 and t.lower() not in (x.lower() for x in tags):
            tags.append(t)
    tags = tags[:4]  # pocos y específicos: ayudan más a la búsqueda que muchos genéricos
    if script.get("serie_hashtag"):  # la serie va siempre, para que la gente encuentre los demás
        tags = tags[:3] + [script["serie_hashtag"]]
    base = BASE_TAGS.get(config.LANG, BASE_TAGS["es"])
    brand_tag = base[3]  # #bolsimetro / #walletmeter
    for t in [brand_tag] + base:
        if len(tags) >= 5 and brand_tag.lower() in (x.lower() for x in tags):
            break
        if t.lower() not in (x.lower() for x in tags):
            tags.append(t)
    return " ".join(tags[:6])


def _package_for_publishing(video, script, brand, tags, fuentes):
    """Deja el video y sus textos en output/final/ (GitHub lo guarda) y pregunta en Telegram si se publica."""
    import json
    import os
    import shutil
    final = config.OUTPUT / "final"
    final.mkdir(parents=True, exist_ok=True)
    shutil.copy(video, final / "video.mp4")
    thumb = video.with_suffix(".jpg")
    if thumb.exists():
        shutil.copy(thumb, final / "thumb.jpg")
    post = {
        "lang": config.LANG,
        "title": script["video_title"],
        "description": script.get("description", ""),
        "disclaimer": brand["disclaimer"],
        "hashtags": tags,
        "fuentes": fuentes,
    }
    (final / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=1))
    run_id = os.getenv("GITHUB_RUN_ID")
    if run_id and config.UPLOADPOST_API_KEY:
        send_buttons(
            "📤 ¿Publico este video en TikTok, Instagram y YouTube?\n"
            "(Si lo tocas antes del mediodía se publica al instante)",
            [("✅ Publicar", f"pub:{run_id}"), ("❌ Descartar", f"skip:{run_id}")],
        )


def run():
    check_config()
    brand = config.BRAND[config.LANG]
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = config.OUTPUT / f"{day}_{config.LANG}"
    out.mkdir(parents=True, exist_ok=True)

    serie = serie_del_dia(config.LANG)
    print("1/5 Buscando noticias…" + (f" (serie del día: {serie['nombre']})" if serie else ""))
    headlines = fetch_headlines(config.LANG, extra_queries=serie["queries"] if serie else None)
    if not headlines:
        send_text(f"⚠️ {brand['name']}: no encontré noticias hoy. Intenta de nuevo más tarde.")
        sys.exit("Sin noticias")

    print("2/5 Escribiendo guion con Claude…")
    hist = load_history()
    script = write_script(headlines, [h["topic"] for h in hist], serie)
    if script.get("serie"):
        script["description"] = (script.get("description", "").rstrip()
                                 + f"\n\n📅 {script['serie']}: un video nuevo cada semana.")
    (out / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2))

    print("3/5 Generando voz…")
    raw = out / "voz.mp3"
    words = synthesize(script["script"], raw)
    audio = out / "voz_pausas.wav"
    tight = out / "voz_ritmo.wav"
    words = voice.tighten_gaps(raw, words, tight)
    words = voice.add_pauses(tight, words, audio)
    captions = caption_chunks(words)
    print(f"   Voz: {audio_duration(audio):.1f} s (formato: {script.get('formato', '?')})")

    print("4/5 Armando video…")
    video_path = out / f"{brand['name']}_{day}.mp4"
    video, cost, mode = None, 0.0, "stock"
    scenes = script.get("scenes") or []
    if config.REPLICATE_API_TOKEN and scenes:
        print(f"   Generando {len(scenes)} escenas con IA (gancho HD: {config.HOOK_HD})…")
        ai_clips, cost = aivideo.generate_reviewed(scenes[:16], out / "ia", script, hook_hd=config.HOOK_HD)
        music = config.ROOT / "assets" / "music" / f"{script['verdict']}.mp3"
        if len(ai_clips) >= 4:
            try:
                video = build_video_cine(script, captions, audio, video_path, ai_clips, music)
                mode = "ia+gancho HD" if config.HOOK_HD else "ia"
            except Exception as e:
                print(f"[cine] falló, uso la versión de stock: {e}")
    if video is None:
        queries = script.get("broll_queries") or [script.get("broll_query", "")]
        cands = fetch_candidates(queries)
        chosen = pick_clips(script, cands)
        clips = download(chosen, out / "clips")
        video = build_video(script, captions, audio, video_path, clips)

    print("5/5 Enviando a Telegram…")
    src = script["source_headline"]
    tags = _hashtags(script, brand)
    meter = brand["labels"][script["verdict"]]
    if serie:
        send_text(f"📅 {serie['nombre']}: " + ("este video es de la serie." if script.get("serie") else
                  "hoy no hubo una noticia útil de ese tema, así que el video es de otro."))
    send_video(video, f"{script['video_title']}\n\n🟢🟡🔴 {meter}: {script.get('verdict_reason', '')}", video.with_suffix(".jpg"))
    fuentes = script.get("fuentes") or []
    send_text(
        "📋 LISTO PARA COPIAR\n\n"
        f"TÍTULO:\n{script['video_title']}\n\n"
        f"DESCRIPCIÓN:\n{script.get('description', '')}\n\n"
        f"Fuente: {src.get('source', '')} — {src.get('title', '')}\n"
        + ("Verificado en:\n" + "\n".join(fuentes[:3]) + "\n" if fuentes else "")
        + f"{brand['disclaimer']}\n\n{tags}"
    )
    vid_secs = audio_duration(video)
    if vid_secs < 61:
        send_text(f"⚠️ Este video dura {vid_secs:.0f} segundos. TikTok solo paga videos de más de 1 minuto: "
                  "si quieres, descártalo y corre el bot otra vez.")
    if mode != "stock":
        send_text(f"🎬 Versión: escenas con IA ({mode}) · costo aprox ${cost:.2f}")
    elif config.REPLICATE_API_TOKEN:
        send_text("⚠️ Las escenas con IA fallaron hoy; el video salió con clips de stock.")
    _package_for_publishing(video, script, brand, tags, fuentes)
    save_history(hist, script.get("hook_title", src.get("title", "")), script)
    if voice.LAST_WARNING:
        send_text("⚠️ " + voice.LAST_WARNING)
    print("✅ Listo:", video)


if __name__ == "__main__":
    run()
