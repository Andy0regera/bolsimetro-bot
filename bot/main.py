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
from .render import build_video
from .telegram import send_text, send_video
from . import voice
from .voice import caption_chunks, synthesize
from .writer import pick_clips, write_script

HISTORY = config.ROOT / "data" / f"history_{config.LANG}.json"


def load_history():
    try:
        return json.loads(HISTORY.read_text())
    except Exception:
        return []


def save_history(hist, topic):
    hist.append({"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "topic": topic})
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(hist[-60:], ensure_ascii=False, indent=2))


def check_config():
    missing = [k for k in ("ANTHROPIC_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if not getattr(config, k)]
    if missing:
        sys.exit("Faltan estos Secrets en GitHub: " + ", ".join(missing))


def run():
    check_config()
    brand = config.BRAND[config.LANG]
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = config.OUTPUT / f"{day}_{config.LANG}"
    out.mkdir(parents=True, exist_ok=True)

    print("1/5 Buscando noticias…")
    headlines = fetch_headlines(config.LANG)
    if not headlines:
        send_text(f"⚠️ {brand['name']}: no encontré noticias hoy. Intenta de nuevo más tarde.")
        sys.exit("Sin noticias")

    print("2/5 Escribiendo guion con Claude…")
    hist = load_history()
    script = write_script(headlines, [h["topic"] for h in hist])
    (out / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2))

    print("3/5 Generando voz…")
    raw = out / "voz.mp3"
    words = synthesize(script["script"], raw)
    audio = out / "voz_pausas.wav"
    words = voice.add_pauses(raw, words, audio)
    captions = caption_chunks(words)

    print("4/5 Armando video…")
    queries = script.get("broll_queries") or [script.get("broll_query", "")]
    cands = fetch_candidates(queries)
    chosen = pick_clips(script, cands)
    clips = download(chosen, out / "clips")
    video = build_video(script, captions, audio, out / f"{brand['name']}_{day}.mp4", clips)

    print("5/5 Enviando a Telegram…")
    src = script["source_headline"]
    tags = " ".join(script.get("hashtags", [])[:6])
    meter = brand["labels"][script["verdict"]]
    send_video(video, f"{script['video_title']}\n\n🟢🟡🔴 {meter}: {script.get('verdict_reason', '')}", video.with_suffix(".jpg"))
    send_text(
        "📋 LISTO PARA COPIAR\n\n"
        f"TÍTULO:\n{script['video_title']}\n\n"
        f"DESCRIPCIÓN:\n{script.get('description', '')}\n\n"
        f"Fuente: {src.get('source', '')} — {src.get('title', '')}\n"
        f"{brand['disclaimer']}\n\n"
        f"{tags}"
    )
    save_history(hist, script.get("hook_title", src.get("title", "")))
    if voice.LAST_WARNING:
        send_text("⚠️ " + voice.LAST_WARNING)
    print("✅ Listo:", video)


if __name__ == "__main__":
    run()
