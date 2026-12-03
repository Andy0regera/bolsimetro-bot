"""Convierte el guion en voz y devuelve los tiempos de cada palabra (para los subtítulos).

- Con ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID: usa tu voz clonada.
- Sin ellas: usa una voz de prueba gratuita (edge-tts).
"""
import asyncio
import base64
from pathlib import Path

import requests

from . import config


def _words_from_chars(chars, starts, ends):
    words, cur, w_start, w_end = [], "", None, None
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"text": cur, "start": w_start, "end": w_end})
            cur, w_start = "", None
            continue
        if w_start is None:
            w_start = s
        cur += ch
        w_end = e
    if cur:
        words.append({"text": cur, "start": w_start, "end": w_end})
    return words


def _elevenlabs(text: str, out_mp3: Path) -> list[dict]:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{config.ELEVENLABS_VOICE_ID}/with-timestamps"
    r = requests.post(
        url,
        headers={"xi-api-key": config.ELEVENLABS_API_KEY, "Content-Type": "application/json"},
        json={
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.4, "similarity_boost": 0.85, "style": 0.35, "use_speaker_boost": True, "speed": config.VOICE_SPEED},
        },
        timeout=180,
    )
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    data = r.json()
    out_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    al = data["alignment"]
    return _words_from_chars(
        al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    )


async def _edge_async(text: str, out_mp3: Path) -> list[dict]:
    import edge_tts

    comm = edge_tts.Communicate(text, config.EDGE_VOICE[config.LANG], rate="-6%", boundary="WordBoundary")
    words = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000_000
                words.append(
                    {"text": chunk["text"], "start": start, "end": start + chunk["duration"] / 10_000_000}
                )
    return words


LAST_WARNING = ""


def synthesize(text: str, out_mp3: Path) -> list[dict]:
    """Usa tu voz clonada; si falla, usa la voz de prueba y deja un aviso."""
    global LAST_WARNING
    if config.ELEVENLABS_API_KEY and config.ELEVENLABS_VOICE_ID:
        try:
            return _elevenlabs(text, out_mp3)
        except Exception as e:
            LAST_WARNING = f"No pude usar tu voz de ElevenLabs ({e}). Usé la voz de prueba."
            print("[voz]", LAST_WARNING)
    return asyncio.run(_edge_async(text, out_mp3))


def caption_chunks(words: list[dict], max_chars: int = 22, max_words: int = 4) -> list[dict]:
    """Agrupa palabras en frases cortas para los subtítulos grandes."""
    chunks, cur = [], []
    for w in words:
        candidate = " ".join(x["text"] for x in cur + [w])
        if cur and (len(candidate) > max_chars or len(cur) >= max_words):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if w["text"][-1:] in ".?!,;:":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    out = []
    for i, c in enumerate(chunks):
        start = c[0]["start"]
        end = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else c[-1]["end"]
        out.append({"text": " ".join(x["text"] for x in c), "start": start, "end": end})
    return out
