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
            "voice_settings": {"stability": config.VOICE_STABILITY, "similarity_boost": 0.85, "style": config.VOICE_STYLE, "use_speaker_boost": True, "speed": config.VOICE_SPEED},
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

    comm = edge_tts.Communicate(text, config.EDGE_VOICE[config.LANG], rate="+4%", boundary="WordBoundary")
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


def caption_chunks(words: list[dict], max_chars: int = 34, max_words: int = 7) -> list[dict]:
    """Agrupa palabras en frases completas para subtítulos (hasta 2 líneas).

    Corta en la puntuación y nunca deja la frase colgando en palabras como "de", "que", "te".
    """
    def clean(t):
        return t.lower().strip(".,;:!?¿¡\"'")

    chunks, cur = [], []
    for w in words:
        candidate = " ".join(x["text"] for x in cur + [w])
        if cur and (len(candidate) > max_chars or len(cur) >= max_words):
            carry = []
            while len(cur) > 1 and (clean(cur[-1]["text"]) in FUNCTION_WORDS
                                    or clean(cur[-1]["text"]) in NUMBER_WORDS
                                    or clean(cur[-1]["text"]).isdigit()):
                carry.insert(0, cur.pop())
            chunks.append(cur)
            cur = carry
        cur.append(w)
        if w["text"][-1:] in ".?!,;:":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    # une trozos de 1 palabra con el anterior si caben
    merged = []
    for c in chunks:
        if merged and len(c) == 1 and len(" ".join(x["text"] for x in merged[-1] + c)) <= max_chars + 6 \
                and merged[-1][-1]["text"][-1:] not in ".?!":
            merged[-1] = merged[-1] + c
        else:
            merged.append(c)
    # una palabra suelta tipo "Mira," se une con la frase siguiente
    final = []
    i = 0
    while i < len(merged):
        c = merged[i]
        if len(c) == 1 and i + 1 < len(merged) and c[0]["text"][-1:] not in ".?!" \
                and len(" ".join(x["text"] for x in c + merged[i + 1])) <= max_chars + 6:
            merged[i + 1] = c + merged[i + 1]
        else:
            final.append(c)
        i += 1
    merged = final
    out = []
    for i, c in enumerate(merged):
        start = c[0]["start"]
        end = merged[i + 1][0]["start"] if i + 1 < len(merged) else c[-1]["end"]
        text = " ".join(x["text"] for x in c).replace(";", ",")
        ws = [{"text": x["text"].replace(";", ","), "start": x["start"], "end": x["end"]} for x in c]
        out.append({"text": text, "start": start, "end": end, "words": ws})
    return out


# --- Pausas naturales entre frases -------------------------------------------
import subprocess

NUMBER_WORDS = {
    "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce",
    "quince", "veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa",
    "cien", "ciento", "mil", "millón", "millones", "one", "two", "three", "five", "ten", "twenty",
    "thirty", "forty", "fifty", "hundred", "thousand", "million",
}

FUNCTION_WORDS = {
    "y", "o", "a", "e", "u", "de", "del", "al", "la", "el", "lo", "los", "las", "un", "una",
    "que", "se", "te", "me", "le", "les", "nos", "no", "es", "en", "por", "con", "para", "sin",
    "mi", "tu", "su", "sus", "tus", "mis", "muy", "más", "pero", "si", "ya",
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "your", "my", "is", "it",
    "that", "but", "if", "so", "at", "by", "you", "we",
}


def add_pauses(audio_in: Path, words: list[dict], audio_out: Path,
               sentence_pause: float = 0.28, colon_pause: float = 0.15) -> list[dict]:
    """Inserta silencios después de cada frase y corre los tiempos de las palabras."""
    cuts = []  # (tiempo_de_corte, duración_silencio)
    for i, w in enumerate(words[:-1]):
        end_ch = w["text"][-1:]
        if end_ch in ".?!":
            pause = sentence_pause
        elif end_ch in ":;":
            pause = colon_pause
        else:
            continue
        t = (w["end"] + words[i + 1]["start"]) / 2
        cuts.append((t, pause))
    if not cuts:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio_in), str(audio_out)], check=True)
        return words

    bounds = [0.0] + [c[0] for c in cuts] + [None]
    parts, labels = [], []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        trim = f"atrim=start={a:.3f}" + (f":end={b:.3f}" if b is not None else "")
        parts.append(f"[0:a]{trim},asetpts=PTS-STARTPTS[s{k}]")
        labels.append(f"[s{k}]")
        if k < len(cuts):
            parts.append(f"aevalsrc=0:d={cuts[k][1]:.3f}:s=44100:c=mono[z{k}]")
            labels.append(f"[z{k}]")
    fc = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(labels)}:v=0:a=1[out]"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(audio_in), "-filter_complex", fc,
         "-map", "[out]", "-ar", "44100", "-ac", "1", str(audio_out)],
        check=True,
    )
    shifted, offset, ci = [], 0.0, 0
    for w in words:
        while ci < len(cuts) and w["start"] >= cuts[ci][0]:
            offset += cuts[ci][1]
            ci += 1
        shifted.append({"text": w["text"], "start": w["start"] + offset, "end": w["end"] + offset})
    return shifted
