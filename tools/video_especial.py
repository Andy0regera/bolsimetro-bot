"""Video especial: arma un video a partir de un guion ya escrito y revisado (un JSON en data/especial/).

No busca noticias ni escribe guion, no guarda historial y no tiene botón de publicar:
solo manda el video a Telegram para que lo revises. El video diario no cambia.

Uso:  python -m tools.video_especial data/especial/cuba-2026-12-28.json
"""
import json
import sys
from pathlib import Path

from bot import config, voice
from bot.broll import download, fetch_candidates
from bot.render import audio_duration, build_video
from bot.telegram import send_buttons, send_text, send_video
from bot.voice import caption_chunks, synthesize


def run(path: str):
    missing = [k for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if not getattr(config, k)]
    if missing:
        sys.exit("Faltan estos Secrets en GitHub: " + ", ".join(missing))
    script = json.loads(Path(path).read_text())
    if not script.get("script"):
        script["script"] = " ".join(x for x in (script.get("script_inicio"), script.get("dato_extra"),
                                               script.get("script_cierre")) if x)
    brand = config.BRAND[config.LANG]
    out = config.OUTPUT / ("especial_" + Path(path).stem)
    out.mkdir(parents=True, exist_ok=True)

    print("1/3 Generando voz…")
    raw = out / "voz.mp3"
    words = synthesize(script["script"], raw)
    tight, audio = out / "voz_ritmo.wav", out / "voz_pausas.wav"
    words = voice.tighten_gaps(raw, words, tight)
    words = voice.add_pauses(tight, words, audio)
    captions = caption_chunks(words)
    print(f"   Voz: {audio_duration(audio):.1f} s")

    print("2/3 Armando video…")
    clips = []
    if script.get("broll_queries"):
        cands = fetch_candidates(script["broll_queries"])
        from bot.writer import pick_clips  # Claude descarta clips que no encajan
        chosen = pick_clips(script, cands) if config.ANTHROPIC_API_KEY else []
        clips = download(chosen, out / "clips")
    video = build_video(script, captions, audio, out / f"{brand['name']}_especial.mp4", clips)

    print("3/3 Enviando a Telegram…")
    secs = audio_duration(video)
    send_video(video, f"🧪 VIDEO ESPECIAL, SOLO PARA REVISAR ({secs:.0f} s)\n\n{script['video_title']}\n\n"
                      f"🔴🟡🟢 {brand['labels'][script['verdict']]}: {script.get('verdict_reason', '')}",
               video.with_suffix(".jpg"))
    fuentes = script.get("fuentes") or []
    send_text(
        "📋 TEXTOS DEL VIDEO ESPECIAL (no se publicó nada)\n\n"
        f"TÍTULO:\n{script['video_title']}\n\n"
        f"DESCRIPCIÓN:\n{script.get('description', '')}\n\n"
        + (f"💬 COMENTARIO PARA FIJAR:\n{script['comentario_fijado']}\n\n" if script.get("comentario_fijado") else "")
        + ("Verificado en:\n" + "\n".join(fuentes[:5]) + "\n" if fuentes else "")
        + f"{brand['disclaimer']}\n\n{' '.join(script.get('hashtags', []) + [brand['handle'].replace('@', '#')])}"
    )
    if voice.LAST_WARNING:
        send_text("⚠️ " + voice.LAST_WARNING)
    final = config.OUTPUT / "final"
    final.mkdir(parents=True, exist_ok=True)
    import os
    import shutil
    shutil.copy(video, final / "video.mp4")
    # Textos para publicar, igual que el video diario (el workflow "Publicar" los usa si tocas ✅).
    tags = " ".join(script.get("hashtags", []) + [brand["handle"].replace("@", "#")])
    post = {"lang": config.LANG, "title": script["video_title"], "description": script.get("description", ""),
            "disclaimer": brand["disclaimer"], "hashtags": tags, "fuentes": fuentes}
    (final / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=1))
    run_id = os.getenv("GITHUB_RUN_ID")
    if os.getenv("PUBLICAR", "").strip().lower() in ("si", "sí", "yes") and run_id and config.UPLOADPOST_API_KEY:
        send_buttons("📤 ¿Publico este video especial en TikTok, Instagram y YouTube?\n"
                     "No sale nada hasta que toques ✅ Publicar.",
                     [("✅ Publicar", f"pub:{run_id}"), ("❌ Descartar", f"skip:{run_id}")])
    print("✅ Listo:", video)


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "data/especial/cuba-2026-12-28.json")
