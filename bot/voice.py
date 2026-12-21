"""Convierte el guion en voz y devuelve los tiempos de cada palabra (para los subtítulos).

- Con ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID: usa tu voz clonada.
- Sin ellas: usa una voz de prueba gratuita (edge-tts).
"""
import asyncio
import base64
import re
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


# --- Pausas marcadas en el guion ----------------------------------------------
# El guion puede traer [pausa] en los momentos fuertes. Se convierte en una pausa real de la voz
# (break en ElevenLabs v2, "..." en v4) y esa pausa NO se recorta después.
PAUSE_MARK = re.compile(r"\s*\[(?:pausa|pause)\]\s*", re.I)


def _prepare(text: str, model: str) -> str:
    if model.startswith("eleven_v4") or model.startswith("eleven_v3"):
        rep = " ... "
    else:
        rep = f' <break time="{config.VOICE_PAUSE_MARK:.2f}s" /> '
    return PAUSE_MARK.sub(rep, text).strip()


def _clean_words(words: list[dict]) -> list[dict]:
    """Quita de los subtítulos los pedazos de la etiqueta de pausa y marca la palabra anterior."""
    out = []
    for w in words:
        t = w["text"]
        if (t.startswith("<break") or t.startswith("time=") or t.endswith("/>") or t == "<"
                or not t.strip(".…")):
            if out:
                out[-1]["pause_after"] = True
            continue
        if t.endswith("...") or t.endswith("…"):
            w = dict(w, text=t.rstrip(".…"), pause_after=True)
        out.append(w)
    return out


def _post(url: str, body: dict) -> dict:
    r = requests.post(
        url,
        headers={"xi-api-key": config.ELEVENLABS_API_KEY, "Content-Type": "application/json"},
        json=body,
        timeout=240,
    )
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    return r.json()


def _elevenlabs_v2(text: str, out_mp3: Path, previous_text: str = "", next_text: str = "") -> list[dict]:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{config.ELEVENLABS_VOICE_ID}/with-timestamps"
    body = {
        "text": _prepare(text, "eleven_multilingual_v2"),
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": config.VOICE_STABILITY, "similarity_boost": config.VOICE_SIMILARITY,
                           "style": config.VOICE_STYLE, "use_speaker_boost": True, "speed": config.VOICE_SPEED},
    }
    # Texto de antes y de después: la voz mantiene el mismo tono entre las partes del video largo.
    if previous_text:
        body["previous_text"] = PAUSE_MARK.sub(" ", previous_text)[-600:]
    if next_text:
        body["next_text"] = PAUSE_MARK.sub(" ", next_text)[:600]
    data = _post(url, body)
    out_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    al = data["alignment"]
    return _clean_words(_words_from_chars(
        al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    ))


def _elevenlabs_v4(text: str, out_mp3: Path, previous_text: str = "", next_text: str = "") -> list[dict]:
    """Eleven v4 (más expresivo). Va por la API de diálogo con una sola voz. No tiene control de velocidad."""
    t = _prepare(text, config.VOICE_MODEL)
    if len(t) > 1950:
        raise RuntimeError(f"texto de {len(t)} caracteres, v4 acepta hasta 2000 por pedido")
    body = {
        "inputs": [{"text": t, "voice_id": config.ELEVENLABS_VOICE_ID}],
        "model_id": config.VOICE_MODEL,
        "settings": {"stability": config.VOICE_STABILITY, "similarity": config.VOICE_SIMILARITY},
    }
    if previous_text:
        body["previous_text"] = PAUSE_MARK.sub(" ", previous_text)[-100:]
    if next_text:
        body["future_text"] = PAUSE_MARK.sub(" ", next_text)[:100]
    data = _post("https://api.elevenlabs.io/v1/text-to-dialogue/with-timestamps", body)
    al = data.get("alignment") or data.get("normalized_alignment")
    if not al:
        raise RuntimeError("v4 no devolvió los tiempos de las palabras")
    out_mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    return _clean_words(_words_from_chars(
        al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    ))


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


def synthesize(text: str, out_mp3: Path, previous_text: str = "", next_text: str = "") -> list[dict]:
    """Usa tu voz clonada; si falla, usa la voz de prueba y deja un aviso.

    previous_text / next_text: lo que se dice justo antes y después (video largo), para que el tono
    siga igual entre partes. Con VOICE_MODEL=eleven_v4, si v4 falla se vuelve a v2 sin avisar al video."""
    global LAST_WARNING
    if config.ELEVENLABS_API_KEY and config.ELEVENLABS_VOICE_ID:
        if config.VOICE_MODEL.startswith("eleven_v4"):
            try:
                return _elevenlabs_v4(text, out_mp3, previous_text, next_text)
            except Exception as e:
                LAST_WARNING = f"La voz v4 falló ({e}). Usé la voz v2 de siempre."
                print("[voz]", LAST_WARNING)
        try:
            return _elevenlabs_v2(text, out_mp3, previous_text, next_text)
        except Exception as e:
            LAST_WARNING = f"No pude usar tu voz de ElevenLabs ({e}). Usé la voz de prueba."
            print("[voz]", LAST_WARNING)
    return asyncio.run(_edge_async(PAUSE_MARK.sub(", ", text), out_mp3))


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
               sentence_pause: float | None = None, colon_pause: float | None = None) -> list[dict]:
    """Inserta silencios después de cada frase y corre los tiempos de las palabras.

    Por defecto (VOICE_PAUSE=0) no inserta nada: la voz ya trae sus pausas naturales y los
    silencios añadidos la hacían sonar entrecortada. Si se usan, cada corte lleva un fundido
    corto para que no se oiga un "clic" ni un cambio brusco a silencio total."""
    if sentence_pause is None:
        sentence_pause = config.VOICE_PAUSE
    if colon_pause is None:
        colon_pause = sentence_pause / 2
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
    cuts = [c for c in cuts if c[1] > 0]
    if not cuts:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio_in), "-ar", "44100", "-ac", "1",
                        str(audio_out)], check=True)
        return words

    bounds = [0.0] + [c[0] for c in cuts] + [None]
    parts, labels = [], []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        trim = f"atrim=start={a:.3f}" + (f":end={b:.3f}" if b is not None else "")
        fades = ""
        if k > 0:
            fades += ",afade=t=in:d=0.02"
        if b is not None:
            fades += f",afade=t=out:st={max(b - a - 0.03, 0):.3f}:d=0.03"
        parts.append(f"[0:a]{trim},asetpts=PTS-STARTPTS{fades}[s{k}]")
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
        shifted.append(dict(w, start=w["start"] + offset, end=w["end"] + offset))
    return shifted


# --- Ritmo de los videos virales: sin silencios muertos ----------------------
def tighten_gaps(audio_in: Path, words: list[dict], audio_out: Path,
                 max_gap: float | None = None, lead: float = 0.05,
                 sentence_gap: float | None = None) -> list[dict]:
    """Acorta los silencios largos entre palabras y frases (como el "jump cut" de los videos virales)
    y la voz arranca casi en el segundo 0. Corta en el centro de cada pausa, con un fundido corto.

    No todas las pausas son iguales: dentro de la frase o tras una coma se deja max_gap; al final de
    una frase (. ? !) se deja sentence_gap, para que la voz respire y no suene cortada; y en las pausas
    marcadas con [pausa] se deja la pausa completa que pidió el guion."""
    if max_gap is None:
        max_gap = config.VOICE_MAX_GAP
    if sentence_gap is None:
        sentence_gap = config.VOICE_SENTENCE_GAP
    sentence_gap = max(sentence_gap, max_gap)

    def allowed(w):
        if w.get("pause_after"):
            return max(config.VOICE_PAUSE_MARK, sentence_gap)
        end = w["text"][-1:]
        if end in ".?!":
            return sentence_gap
        if end in ":":
            return (max_gap + sentence_gap) / 2
        return max_gap
    removes = []  # (inicio, fin) en el audio original
    if max_gap > 0 and words:
        if words[0]["start"] > lead + 0.02:
            removes.append((0.0, words[0]["start"] - lead))
        for a, b in zip(words, words[1:]):
            gap, keep_gap = b["start"] - a["end"], allowed(a)
            if gap > keep_gap + 0.02:
                mid, cut = (a["end"] + b["start"]) / 2, gap - keep_gap
                removes.append((mid - cut / 2, mid + cut / 2))
    if not removes:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio_in), "-ar", "44100", "-ac", "1",
                        str(audio_out)], check=True)
        return words
    keep, pos = [], 0.0
    for r0, r1 in removes:
        if r0 > pos:
            keep.append((pos, r0))
        pos = r1
    keep.append((pos, None))
    parts, labels = [], []
    for k, (a, b) in enumerate(keep):
        trim = f"atrim=start={a:.3f}" + (f":end={b:.3f}" if b is not None else "")
        fades = ",afade=t=in:d=0.012" if a > 0 else ""
        if b is not None:
            fades += f",afade=t=out:st={max(b - a - 0.015, 0):.3f}:d=0.015"
        parts.append(f"[0:a]{trim},asetpts=PTS-STARTPTS{fades}[k{k}]")
        labels.append(f"[k{k}]")
    fc = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(labels)}:v=0:a=1[out]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio_in), "-filter_complex", fc,
                    "-map", "[out]", "-ar", "44100", "-ac", "1", str(audio_out)], check=True)
    out, ri, removed = [], 0, 0.0
    for w in words:
        while ri < len(removes) and removes[ri][1] <= w["start"] + 1e-6:
            removed += removes[ri][1] - removes[ri][0]
            ri += 1
        out.append(dict(w, start=max(w["start"] - removed, 0.0), end=max(w["end"] - removed, 0.0)))
    print(f"[voz] quité {removed:.2f} s de silencios ({len(removes)} pausas acortadas)")
    return out


# --- Dos versiones del mismo audio: corta (YouTube) y larga (TikTok/Instagram) -------
def _tokens(text: str) -> list[str]:
    toks = PAUSE_MARK.sub(" ", text).split()
    return [re.sub(r"[^\wáéíóúüñ]", "", t.lower()) for t in toks if t.strip(".…")]


def _norm(w: str) -> str:
    return re.sub(r"[^\wáéíóúüñ]", "", w.lower())


def locate_segment(words: list[dict], before_text: str, segment_text: str) -> tuple[int, int] | None:
    """Índices [i0, i1) de las palabras del dato extra dentro del audio largo, o None si no se encuentran.
    Comprueba con las primeras y últimas palabras del dato para no cortar en el lugar equivocado."""
    seg = _tokens(segment_text)
    if not seg or not words:
        return None
    got = [_norm(w["text"]) for w in words]
    guess = len(_tokens(before_text))
    n = len(seg)
    head, tail = seg[:3], seg[-2:]
    for delta in sorted(range(-6, 7), key=abs):
        i0 = guess + delta
        if i0 <= 0 or i0 + len(head) > len(got) or got[i0:i0 + len(head)] != head:
            continue
        for d2 in sorted(range(-4, 5), key=abs):
            i1 = i0 + n + d2
            if i0 < i1 < len(got) and got[i1 - len(tail):i1] == tail:
                return i0, i1
    return None


def cut_segment(audio_in: Path, words: list[dict], i0: int, i1: int, audio_out: Path) -> list[dict]:
    """Quita del audio las palabras [i0, i1) (el dato extra) y corre los tiempos de las que siguen.
    Corta en el medio de la pausa antes y después del dato, con un fundido corto para que no se note."""
    t0 = (words[i0 - 1]["end"] + words[i0]["start"]) / 2
    t1 = (words[i1 - 1]["end"] + words[i1]["start"]) / 2
    fc = (f"[0:a]atrim=end={t0:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={max(t0 - 0.02, 0):.3f}:d=0.02[a];"
          f"[0:a]atrim=start={t1:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02[b];"
          "[a][b]concat=n=2:v=0:a=1[out]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio_in), "-filter_complex", fc,
                    "-map", "[out]", "-ar", "44100", "-ac", "1", str(audio_out)], check=True)
    gap = t1 - t0
    return words[:i0] + [dict(w, start=w["start"] - gap, end=w["end"] - gap) for w in words[i1:]]
