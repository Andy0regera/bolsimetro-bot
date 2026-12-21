"""Muestra corta de voz para comparar al oído: cómo suena hoy vs. los cambios nuevos.

Genera 3 audios del MISMO texto y los manda a tu Telegram:
  A) Antes: como suena hoy (v2, todas las pausas recortadas a 0.22 s, sin pausas marcadas).
  B) Nuevo v2: misma voz y modelo, con respiro al final de cada frase y pausas en los momentos fuertes.
  C) Nuevo v4: el modelo nuevo de ElevenLabs (más expresivo), con las mismas pausas.
Gasta unos 3 x len(MUESTRA_TEXTO) caracteres de ElevenLabs.

Uso: python -m bot.muestra_voz   (variable opcional MUESTRA_TEXTO)
"""
import os
import subprocess
from pathlib import Path

import requests

from . import config, voice
from .render import LOUDNORM, VOICE_CHAIN

TEXTO = {
    "es": ("Si cobras Seguro Social, ojo con esto. En enero tu cheque sube, pero [pausa] Medicare te quita "
           "una parte antes de que lo veas. Mira, si cobras mil ochocientos dólares, te quedan unos treinta "
           "dólares más, no cincuenta. [pausa] Y aquí está lo que casi nadie sabe."),
    "en": ("If you get Social Security, heads up. Your check goes up in January, but [pause] Medicare takes "
           "a cut before you ever see it. Look, if you get eighteen hundred dollars, you keep about thirty "
           "more, not fifty. [pause] And here's what almost nobody knows."),
}


def _send_audio(path: Path, caption: str):
    with open(path, "rb") as fh:
        r = requests.post(
            f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendAudio",
            data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": caption, "title": caption[:60]},
            files={"audio": fh}, timeout=120,
        )
    r.raise_for_status()


def _finish(wav: Path, out_mp3: Path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-af", f"{VOICE_CHAIN},{LOUDNORM}",
                    "-ar", "44100", "-b:a", "160k", str(out_mp3)], check=True)


def main():
    texto = os.getenv("MUESTRA_TEXTO", "").strip() or TEXTO.get(config.LANG, TEXTO["es"])
    plano = voice.PAUSE_MARK.sub(" ", texto)
    out = config.OUTPUT / "muestra_voz"
    out.mkdir(parents=True, exist_ok=True)
    print(f"Texto de la muestra: {len(plano)} caracteres (x3 audios)")

    pruebas = [
        ("A_antes", "A) Antes: como suena hoy", "eleven_multilingual_v2", plano, 0.22),
        ("B_nuevo_v2", "B) Nuevo: misma voz, con respiro y pausas", "eleven_multilingual_v2", texto, None),
        ("C_nuevo_v4", "C) Nuevo: modelo v4 de ElevenLabs", "eleven_v4", texto, None),
    ]
    for nombre, titulo, modelo, txt, sentence_gap in pruebas:
        config.VOICE_MODEL = modelo
        voice.LAST_WARNING = ""
        raw = out / f"{nombre}.mp3"
        tight = out / f"{nombre}.wav"
        words = voice.synthesize(txt, raw)
        if voice.LAST_WARNING:
            titulo += f" (aviso: {voice.LAST_WARNING[:150]})"
        voice.tighten_gaps(raw, words, tight, sentence_gap=sentence_gap)
        final = out / f"{nombre}_final.mp3"
        _finish(tight, final)
        _send_audio(final, titulo)
        print("enviado:", titulo)


if __name__ == "__main__":
    main()
