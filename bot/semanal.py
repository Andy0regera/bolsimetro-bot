"""Video LARGO de los viernes (horizontal 1920x1080, 6-10 minutos) solo para YouTube.

Toma los temas de la semana (data/history_es.json), Claude confirma los datos con la búsqueda web
y escribe un resumen con capítulos. Usa clips de stock (gratis), NO escenas de IA (para no gastar
en Replicate). Te lo manda a Telegram para que lo apruebes con un botón.

Por qué: YouTube paga por horas vistas en videos largos (4,000 horas en 12 meses). Los Shorts
no suman horas. Un video largo a la semana es la forma más rápida de juntarlas.

Uso:  python -m bot.semanal
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import anthropic
from PIL import Image, ImageDraw, ImageFont

from . import config, voice
from .broll import build_sequence, download, fetch_candidates, join_scenes, video_duration
from .config import C
from .render import (ANGLES, COLORS, FONT_BOLD, FONT_HEAD, FONT_SEMI, FONT_XB, LOUDNORM, SS, VOICE_CHAIN,
                     audio_duration, draw_gauge, s)
from .telegram import send_buttons, send_text, send_video
from .voice import caption_chunks, synthesize
from .writer import WEB_SEARCH, pick_clips

W, H = 1920, 1080
FPS = 30
CARD_SECS = 2.6          # tarjeta de capítulo entre secciones
CLIPS_POR_NOTICIA = 10   # clips distintos por noticia (antes 5: se veían 3 o 4 repetidos)
ESCENA_SECS = 4.5        # cuánto dura cada escena de clip
HISTORY = config.ROOT / "data" / f"history_{config.LANG}.json"

SYSTEM = """Eres el guionista de "Bolsímetro", un canal para hispanos en Estados Unidos que explica cómo las noticias de dinero afectan el bolsillo de una familia trabajadora.
Esta vez escribes el VIDEO LARGO DE LA SEMANA para YouTube (horizontal, de 7 a 9 minutos): un resumen de las noticias de dinero más importantes de la semana.

Reglas:
- ANTES de escribir, busca cada tema en la web (herramienta web_search) y confirma los datos en fuentes confiables (sitios oficiales .gov o medios conocidos). Usa SOLO datos confirmados y actualizados; si algo cambió desde que salió la noticia, di lo nuevo. Nunca inventes cifras, fechas ni citas.
- Sin opiniones políticas ni de partidos. No des asesoría financiera personal; solo consejos generales y prudentes.
- Este video NO repite los videos cortos: aporta análisis propio. En cada tema explica qué pasó, a quién le aplica y a quién no, LO QUE SIGNIFICA PARA TI con UNA CUENTA CONCRETA EN DÓLARES para una persona típica, y qué hacer con fechas concretas.
- Tono conversacional de latino en Estados Unidos, como un amigo que te explica con calma pero con energía. Mezcla frases cortas con otras medianas unidas con comas, "y" o "pero", para que suene a conversación y no a frases sueltas. Nada de sonar a noticiero.
- Escribe los números con palabras, como se dicen en voz alta. No uses puntos suspensivos ni punto y coma.
- La INTRO (60 a 90 palabras) dice en la primera frase el tema más fuerte con una cifra o fecha, y adelanta los demás temas para que la gente se quede.
- De 4 a 5 SECCIONES, ordenadas de la que más afecta el bolsillo a la que menos. Cada sección de 200 a 260 palabras. Puedes usar un personaje inventado como ejemplo, presentado claramente como ejemplo.
- Entre secciones, la última frase de cada sección invita a seguir viendo la siguiente, sin decir "no te vayas".
- El CIERRE (60 a 90 palabras) junta lo más importante: las fechas que hay que apuntar esta semana que viene. Termina invitando a suscribirse para el resumen del próximo viernes y a dejar en los comentarios qué tema quieren que se explique.
- Escribe todo en español."""

TOOL = {
    "name": "entregar_semanal",
    "description": "Entrega el guion del video largo de la semana.",
    "input_schema": {
        "type": "object",
        "properties": {
            "titulo": {"type": "string", "description": "Título para YouTube, máx 60 caracteres, con la palabra clave del tema principal al inicio. Sin #shorts."},
            "miniatura": {"type": "string", "description": "Texto GRANDE para la miniatura, 2 a 4 palabras, en mayúsculas (ej: 'TU CHEQUE BAJA')."},
            "descripcion": {"type": "string", "description": "2-3 frases para la descripción de YouTube. La primera empieza con la palabra clave del tema principal."},
            "hashtags": {"type": "array", "items": {"type": "string"}, "description": "3 hashtags específicos de los temas, con #."},
            "intro": {"type": "string", "description": "Intro hablada, 60-90 palabras."},
            "secciones": {
                "type": "array", "minItems": 4, "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "titulo": {"type": "string", "description": "Título corto del capítulo, máx 40 caracteres."},
                        "texto": {"type": "string", "description": "Texto hablado de la sección, 200-260 palabras."},
                        "veredicto": {"type": "string", "enum": ["golpea", "neutral", "ayuda"]},
                        "broll_queries": {"type": "array", "items": {"type": "string"},
                                          "description": "6 búsquedas EN INGLÉS de 1-3 palabras con escenas literales, cotidianas y DISTINTAS entre sí del tema (ej: 'paying bills', 'grocery store', 'pharmacy counter', 'mailbox letter'). Variedad de lugares, personas y objetos. Nada abstracto ni nombres de personas."},
                    },
                    "required": ["titulo", "texto", "veredicto", "broll_queries"],
                },
            },
            "cierre": {"type": "string", "description": "Cierre hablado, 60-90 palabras."},
            "fuentes": {"type": "array", "items": {"type": "string"}, "description": "3-6 enlaces (URL) donde confirmaste los datos."},
        },
        "required": ["titulo", "miniatura", "descripcion", "hashtags", "intro", "secciones", "cierre", "fuentes"],
    },
}


# ---------------------------------------------------------------------------- guion
def temas_de_la_semana(days: int = 7) -> list[dict]:
    try:
        hist = json.loads(HISTORY.read_text())
    except Exception:
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    seen, out = set(), []
    for h in hist:
        key = h.get("topic", "").strip().lower()
        if h.get("date", "") >= since and key and key not in seen:
            seen.add(key)
            out.append(h)
    return out


REQUIRED = TOOL["input_schema"]["required"]
SEC_REQUIRED = TOOL["input_schema"]["properties"]["secciones"]["items"]["required"]


def _maybe_json(v):
    """A veces el modelo manda una lista u objeto como texto JSON: lo convertimos."""
    if isinstance(v, str) and v.strip()[:1] in "[{":
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


def normalize_script(data: dict) -> tuple[dict, list[str]]:
    """Arregla formas comunes y devuelve (guion, problemas). Sin problemas = guion usable."""
    data = {k: _maybe_json(v) for k, v in dict(data).items()}
    # nombres parecidos que a veces usa el modelo
    for alt in ("sections", "secciónes", "capitulos", "capítulos"):
        if "secciones" not in data and alt in data:
            data["secciones"] = data.pop(alt)
    if isinstance(data.get("secciones"), dict):
        data["secciones"] = list(data["secciones"].values())
    problems = [f"falta '{k}'" for k in REQUIRED if not data.get(k)]
    secs = data.get("secciones")
    if secs is not None and not isinstance(secs, list):
        problems.append("'secciones' debe ser una lista de objetos")
        secs = []
    secs = [_maybe_json(s) for s in (secs or [])]
    clean = []
    for i, sec in enumerate(secs, 1):
        if not isinstance(sec, dict):
            problems.append(f"la sección {i} no es un objeto")
            continue
        sec["broll_queries"] = _maybe_json(sec.get("broll_queries"))
        if isinstance(sec.get("broll_queries"), str):
            sec["broll_queries"] = [q.strip() for q in sec["broll_queries"].split(",") if q.strip()]
        faltan = [k for k in SEC_REQUIRED if not sec.get(k) and k != "veredicto"]
        if faltan:
            problems.append(f"a la sección {i} le falta: {', '.join(faltan)}")
            continue
        if sec.get("veredicto") not in ANGLES:
            sec["veredicto"] = "neutral"
        clean.append(sec)
    if secs and len(clean) < 3:
        problems.append(f"hay {len(clean)} secciones completas y se necesitan de 4 a 5")
    data["secciones"] = clean
    if isinstance(data.get("hashtags"), str):
        data["hashtags"] = data["hashtags"].split()
    return data, problems


def _save_debug(name: str, obj):
    """Deja el guion fallido en output/final para que quede en el respaldo de GitHub."""
    try:
        final = config.OUTPUT / "final"
        final.mkdir(parents=True, exist_ok=True)
        (final / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
    except Exception:
        pass


MAX_TOKENS = 64000  # el modelo piensa antes de escribir y ese pensamiento también cuenta aquí


def _pedir(client, **kw):
    """Llama a Claude en modo streaming (con 64k tokens una llamada normal se corta por tiempo)."""
    with client.messages.stream(model=config.CLAUDE_MODEL, max_tokens=MAX_TOKENS, system=SYSTEM, **kw) as st:
        return st.get_final_message()


def write_weekly(temas: list[dict]) -> dict:
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    listing = "\n".join(
        f"- {t['date']}: {t['topic']}" + (f" (veredicto: {t['verdict']})" if t.get("verdict") else "")
        for t in temas
    )
    user = (f"Temas que cubrimos esta semana en los videos cortos:\n{listing}\n\n"
            "Elige los 4 o 5 que más afectan el bolsillo (puedes unir temas parecidos), confírmalos con la "
            "búsqueda web y entrega el guion llamando a la herramienta entregar_semanal.")
    messages = [{"role": "user", "content": user}]
    web = dict(WEB_SEARCH, max_uses=8)
    tools = [web, TOOL]
    intentos = []
    try:
        for intento in range(3):
            msg = None
            for _ in range(6):  # las búsquedas largas pueden pausar el turno
                # tool_choice "auto": este modelo no acepta que lo obliguemos a usar una herramienta
                msg = _pedir(client, tools=tools, tool_choice={"type": "auto"}, messages=messages)
                if msg.stop_reason != "pause_turn":
                    break
                messages.append({"role": "assistant", "content": msg.content})
            call = next((b for b in msg.content if getattr(b, "type", "") == "tool_use"), None)
            if call is None:
                problems = [f"no llamó a entregar_semanal (stop={msg.stop_reason})"]
                raw = {}
            else:
                raw = dict(call.input) if isinstance(call.input, dict) else {}
                data, problems = normalize_script(raw)
                if not problems and msg.stop_reason != "max_tokens":
                    if intento:
                        print(f"   El guion salió bien en el intento {intento + 1}.")
                    return data
            if msg.stop_reason == "max_tokens":
                problems.append("se acabó el espacio de respuesta")
            print(f"   Intento {intento + 1}: guion incompleto ({'; '.join(problems)}), "
                  f"stop={msg.stop_reason}, campos={sorted(raw)}, tokens={getattr(msg.usage, 'output_tokens', '?')}")
            intentos.append({"stop": msg.stop_reason, "problemas": problems, "entrada": raw})
            # pedimos el guion otra vez, ya sin búsqueda, explicando qué faltó
            messages.append({"role": "assistant", "content": msg.content})
            aviso = ("El guion llegó incompleto: " + "; ".join(problems) + ". Llama AHORA a la herramienta "
                     "entregar_semanal con el guion COMPLETO: todos los campos, y 'secciones' como una lista de 4 o 5 "
                     "objetos, cada uno con titulo, texto, veredicto y broll_queries. Usa lo que ya encontraste; no "
                     "busques más y no escribas nada fuera de la herramienta.")
            if call is not None:
                messages.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": call.id, "is_error": True, "content": aviso}]})
            else:
                messages.append({"role": "user", "content": aviso})
    except Exception as e:
        intentos.append({"error": repr(e)})
        _save_debug("guion_fallido.json", intentos)
        raise
    _save_debug("guion_fallido.json", intentos)
    raise RuntimeError("Claude no entregó un guion semanal completo tras 3 intentos: "
                       + " | ".join("; ".join(i["problemas"]) for i in intentos))


# ---------------------------------------------------------------------------- dibujo
def _font(path, size):
    return ImageFont.truetype(str(path), size)


def _wrap(d, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def overlay_frame(caption: str, chapter: str) -> Image.Image:
    """Capa transparente sobre los clips: marca arriba, capítulo y subtítulo abajo."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    brand = config.BRAND[config.LANG]["name"].upper()
    fb = _font(FONT_HEAD, 40)
    tw = d.textlength(brand, font=fb)
    d.rounded_rectangle([48, 40, 48 + tw + 48, 112], radius=18, fill=C["bg"] + (235,))
    d.text((72, 76), brand, font=fb, fill=C["gold"], anchor="lm")
    if chapter:
        fc = _font(FONT_SEMI, 32)
        cw = d.textlength(chapter, font=fc)
        d.rounded_rectangle([W - 48 - cw - 44, 44, W - 48, 108], radius=16, fill=C["card"] + (225,))
        d.text((W - 48 - 22, 76), chapter, font=fc, fill=C["text"], anchor="rm")
    if caption:
        fcap = _font(FONT_XB, 58)
        lines = _wrap(d, caption, fcap, W - 360)[:2]
        lh = 74
        box_h = lh * len(lines) + 44
        y0 = H - 70 - box_h
        widest = max(d.textlength(l, font=fcap) for l in lines)
        d.rounded_rectangle([(W - widest) / 2 - 36, y0, (W + widest) / 2 + 36, y0 + box_h],
                            radius=24, fill=(0, 0, 0, 175))
        for i, l in enumerate(lines):
            d.text((W / 2, y0 + 22 + lh * i + lh / 2), l, font=fcap, fill=C["text"], anchor="mm",
                   stroke_width=3, stroke_fill=(0, 0, 0))
    return img


def chapter_card(num: int, total: int, title: str, verdict: str) -> Image.Image:
    """Tarjeta de capítulo a pantalla completa con el medidor."""
    big = Image.new("RGBA", (W * SS, H * SS), C["bg"] + (255,))
    d = ImageDraw.Draw(big)
    fsmall = ImageFont.truetype(str(FONT_SEMI), 40 * SS)
    d.text((s(140), s(300)), f"TEMA {num} DE {total}", font=fsmall, fill=C["gold"], anchor="lm")
    ft = ImageFont.truetype(str(FONT_HEAD), 96 * SS)
    lines = _wrap(d, title.upper(), ft, s(1000))[:3]
    for i, l in enumerate(lines):
        d.text((s(140), s(420 + 118 * i)), l, font=ft, fill=C["text"], anchor="lm")
    draw_gauge(d, 1480, 600, 230, 54, ANGLES[verdict], verdict)
    fl = ImageFont.truetype(str(FONT_XB), 54 * SS)
    d.text((s(1480), s(720)), config.BRAND[config.LANG]["labels"][verdict], font=fl,
           fill=COLORS[verdict], anchor="mm")
    return big.resize((W, H), Image.LANCZOS)


def final_card(text: str) -> Image.Image:
    img = Image.new("RGBA", (W, H), C["bg"] + (255,))
    d = ImageDraw.Draw(img)
    brand = config.BRAND[config.LANG]["name"].upper()
    d.text((W / 2, 420), brand, font=_font(FONT_HEAD, 120), fill=C["gold"], anchor="mm")
    d.text((W / 2, 560), text, font=_font(FONT_BOLD, 56), fill=C["text"], anchor="mm")
    d.text((W / 2, 680), config.BRAND[config.LANG]["disclaimer"], font=_font(FONT_SEMI, 30),
           fill=C["muted"], anchor="mm")
    return img


def thumbnail(text: str, verdict: str, bg_clip: Path | None, out: Path) -> Path:
    """Miniatura 1280x720: foto de fondo oscurecida, texto grande y el medidor."""
    TW, TH = 1280, 720
    base = Image.new("RGB", (TW, TH), C["bg"])
    if bg_clip:
        frame = out.with_name("thumb_bg.jpg")
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.5", "-i", str(bg_clip), "-frames:v", "1",
                            "-vf", f"scale={TW}:{TH}:force_original_aspect_ratio=increase,crop={TW}:{TH}",
                            str(frame)], check=True)
            base = Image.open(frame).convert("RGB")
        except Exception as e:
            print(f"[miniatura] sin foto de fondo: {e}")
    shade = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for x in range(TW):  # degradado oscuro a la izquierda para que el texto se lea
        a = int(235 * max(0.0, 1 - x / (TW * 0.78)))
        sd.line([(x, 0), (x, TH)], fill=C["bg"] + (a,))
    img = Image.alpha_composite(base.convert("RGBA"), shade)
    big = img.resize((TW * SS, TH * SS))
    d = ImageDraw.Draw(big)
    size = 132
    while size > 70:
        ft = ImageFont.truetype(str(FONT_HEAD), size * SS)
        lines = _wrap(d, text.upper(), ft, s(760))
        if len(lines) <= 3:
            break
        size -= 8
    y = TH / 2 - (len(lines) - 1) * size * 0.55
    for i, l in enumerate(lines[:3]):
        d.text((s(64), s(y + i * size * 1.08)), l, font=ft, fill=C["text"], anchor="lm",
               stroke_width=s(5), stroke_fill=(0, 0, 0))
    draw_gauge(d, 1050, 300, 150, 36, ANGLES[verdict], verdict)
    fl = ImageFont.truetype(str(FONT_XB), 40 * SS)
    d.text((s(1050), s(380)), config.BRAND[config.LANG]["labels"][verdict], font=fl, fill=COLORS[verdict],
           anchor="mm", stroke_width=s(3), stroke_fill=(0, 0, 0))
    big.resize((TW, TH), Image.LANCZOS).convert("RGB").save(out, quality=92)
    return out


# ---------------------------------------------------------------------------- armado
def _silence(secs: float, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-t", f"{secs:.3f}", str(out)], check=True)
    return out


def _bg_color(secs: float, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"color=c=0x{C['card'][0]:02X}{C['card'][1]:02X}{C['card'][2]:02X}:s={W}x{H}:r={FPS}",
                    "-t", f"{secs:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-bf", "0", str(out)], check=True)
    return out


def _fmt_time(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def build_weekly(script: dict, work: Path, clips_por_parte: list[list[Path]]) -> tuple[Path, list[tuple[float, str]]]:
    """Arma el video. Devuelve (video, capítulos [(segundo, título)])."""
    secciones = script["secciones"]
    partes = [("Intro", script["intro"], None)]
    partes += [(sec["titulo"], sec["texto"], sec["veredicto"]) for sec in secciones]
    partes += [("Lo que tienes que apuntar", script["cierre"], None)]

    audio_parts, bg_parts, entries, chapters = [], [], [], []
    t = 0.0
    frames = work / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    nimg = 0

    def add_img(img, dur):
        nonlocal nimg
        p = frames / f"o{nimg:05d}.png"
        img.save(p)
        entries.append((p, dur))
        nimg += 1

    for i, (titulo, texto, veredicto) in enumerate(partes):
        if veredicto:  # tarjeta de capítulo
            num = i
            chapters.append((t, titulo))
            add_img(chapter_card(num, len(secciones), titulo, veredicto), CARD_SECS)
            audio_parts.append(_silence(CARD_SECS, work / f"sil{i}.wav"))
            bg_parts.append(_bg_color(CARD_SECS, work / f"bgc{i}.mp4"))
            t += CARD_SECS
        elif i == 0:
            chapters.append((0.0, "Intro"))
        else:
            chapters.append((t, titulo))
        raw = work / f"voz{i}.mp3"
        # Lo que se dice antes y después: la voz sigue con el mismo tono de una parte a otra.
        antes = partes[i - 1][1] if i > 0 else ""
        despues = partes[i + 1][1] if i + 1 < len(partes) else ""
        words = synthesize(texto, raw, previous_text=antes, next_text=despues)
        wav = work / f"voz{i}.wav"
        tight = work / f"voz{i}_ritmo.wav"
        words = voice.tighten_gaps(raw, words, tight, max_gap=0.35, sentence_gap=0.5)
        words = voice.add_pauses(tight, words, wav)
        dur = audio_duration(wav)
        audio_parts.append(wav)
        caps = caption_chunks(words, max_chars=46, max_words=9)
        label = f"{i}/{len(secciones)} · {titulo}" if veredicto else ""
        first = caps[0]["start"] if caps else dur
        if first > 0.05:
            add_img(overlay_frame("", label), first)
        for k, c in enumerate(caps):
            end = caps[k + 1]["start"] if k + 1 < len(caps) else dur
            add_img(overlay_frame(c["text"], label), max(end - c["start"], 1 / FPS))
        clips = clips_por_parte[i] if i < len(clips_por_parte) else []
        seq = build_sequence(clips, W, H, dur + 0.5, work / f"bg{i}.mp4", seg=ESCENA_SECS) if clips else None
        if seq is None:
            seq = _bg_color(dur + 0.5, work / f"bg{i}.mp4")
        cut = work / f"bgcut{i}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(seq), "-t", f"{dur:.3f}",
                        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-bf", "0",
                        str(cut)], check=True)
        bg_parts.append(cut)
        t += dur

    end_secs = 4.0
    add_img(final_card("Suscríbete para el resumen del próximo viernes"), end_secs)
    audio_parts.append(_silence(end_secs, work / "sil_end.wav"))
    bg_parts.append(_bg_color(end_secs, work / "bg_end.mp4"))
    total = t + end_secs

    # fondo continuo
    bg = join_scenes(bg_parts, work / "fondo.mp4", FPS)
    largo = video_duration(bg)
    print(f"   Fondo: {largo:.1f} s de {total:.1f} s")
    if largo < total - 1:
        raise RuntimeError(f"el fondo del video quedó de {largo:.0f} s y el video dura {total:.0f} s")

    # voz + música de fondo que baja cuando hablas
    inputs = []
    for p in audio_parts:
        inputs += ["-i", str(p)]
    music = config.ASSETS / "music" / "neutral.mp3"
    fc = "".join(f"[{k}:a]aformat=sample_rates=44100:channel_layouts=mono[a{k}];" for k in range(len(audio_parts)))
    fc += "".join(f"[a{k}]" for k in range(len(audio_parts))) + f"concat=n={len(audio_parts)}:v=0:a=1,{VOICE_CHAIN}[v0];"
    if music.exists():
        m = len(audio_parts)
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fc += (f"[v0]asplit=2[v][vk];"
               f"[{m}:a]aformat=sample_rates=44100:channel_layouts=mono,atrim=0:{total:.2f},asetpts=PTS-STARTPTS,"
               f"volume=0.10,afade=t=in:d=1,afade=t=out:st={max(total - 2, 0):.2f}:d=2[m0];"
               "[m0][vk]sidechaincompress=threshold=0.03:ratio=4:attack=20:release=900:makeup=1[m];"
               f"[v][m]amix=inputs=2:duration=first:normalize=0,{LOUDNORM},aresample=44100[out]")
    else:
        fc += f"[v0]{LOUDNORM},aresample=44100[out]"
    mixed = work / "audio_semanal.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[out]",
                    "-t", f"{total:.2f}", str(mixed)], check=True)

    # capas con subtítulos sobre el fondo
    lst = frames / "list.txt"
    with open(lst, "w") as fh:
        for p, dur in entries:
            fh.write(f"file '{p.name}'\nduration {dur:.4f}\n")
        fh.write(f"file '{entries[-1][0].name}'\n")
    out = work / "semanal.mp4"
    fc = (f"[1:v]fps={FPS},setpts=N/{FPS}/TB,format=rgba[ov];"
          f"[0:v]fps={FPS},setpts=N/{FPS}/TB[b];[b][ov]overlay=0:0:eof_action=repeat,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(bg), "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-i", str(mixed), "-filter_complex", fc, "-map", "[v]", "-map", "2:a", "-t", f"{total:.2f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS),
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True, cwd=frames)
    return out, chapters


def preview(video: Path, out: Path) -> Path:
    """Copia liviana (480p) para verla en Telegram, que no acepta videos de más de 50 MB."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", "scale=854:480",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "31", "-c:a", "aac", "-b:a", "64k",
                    "-movflags", "+faststart", str(out)], check=True)
    return out


# ---------------------------------------------------------------------------- principal
def run():
    if config.LANG != "es":
        sys.exit("El video largo semanal es solo para el Bolsímetro (es).")
    missing = [k for k in ("ANTHROPIC_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID") if not getattr(config, k)]
    if missing:
        sys.exit("Faltan estos Secrets en GitHub: " + ", ".join(missing))
    temas = temas_de_la_semana()
    if len(temas) < 3:
        send_text("ℹ️ Video largo de la semana: hubo menos de 3 temas esta semana, así que hoy no lo armo.")
        return
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    work = config.OUTPUT / f"semanal_{day}"
    work.mkdir(parents=True, exist_ok=True)

    print(f"1/4 Escribiendo el guion semanal con {len(temas)} temas…")
    script = write_weekly(temas)
    (work / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2))

    print("2/4 Buscando clips de stock…")
    secciones = script["secciones"]
    general = [q for sec in secciones[:3] for q in sec["broll_queries"][:2]]
    queries_por_parte = ([general] + [sec["broll_queries"] for sec in secciones]
                         + [["family budget", "calendar planning", "writing notes", "family kitchen table"]])
    clips_por_parte, usados = [], set()
    for i, qs in enumerate(queries_por_parte):
        texto = script["intro"] if i == 0 else (script["cierre"] if i > len(secciones) else secciones[i - 1]["texto"])
        # más búsquedas y más clips por noticia, sin repetir los que ya salieron en otra parte del video
        cands = [c for c in fetch_candidates(qs, per_query=6, limit=36) if c["url"] not in usados][:24]
        want = 5 if i == 0 or i > len(secciones) else CLIPS_POR_NOTICIA
        chosen = pick_clips({"hook_title": script["titulo"], "script": texto}, cands, want=want)
        usados.update(c["url"] for c in chosen)
        clips_por_parte.append(download(chosen, work / f"clips{i}"))
    # si una noticia se quedó sin clips, usa los de la parte anterior en vez de dejar el fondo azul
    for i in range(1, len(clips_por_parte)):
        if not clips_por_parte[i]:
            print(f"   La parte {i} no tiene clips: uso los de la parte anterior.")
            clips_por_parte[i] = clips_por_parte[i - 1]

    print("3/4 Generando voz y video…")
    video, chapters = build_weekly(script, work, clips_por_parte)
    total = audio_duration(video)
    main_verdict = secciones[0]["veredicto"]
    first_clip = next((c for cl in clips_por_parte for c in cl), None)
    thumb = thumbnail(script["miniatura"], main_verdict, first_clip, work / "thumb.jpg")

    capitulos = "\n".join(f"{_fmt_time(t)} {title}" for t, title in chapters)
    brand = config.BRAND[config.LANG]
    tags = " ".join(("#" + t.lstrip("#")) for t in (script.get("hashtags") or [])[:3]) + " #bolsimetro"
    description = f"{script['descripcion']}\n\nCapítulos:\n{capitulos}"

    print("4/4 Empaquetando y avisando en Telegram…")
    import shutil
    final = config.OUTPUT / "final"
    final.mkdir(parents=True, exist_ok=True)
    shutil.copy(video, final / "video.mp4")
    shutil.copy(thumb, final / "thumb.jpg")
    post = {
        "lang": config.LANG,
        "formato": "largo",
        "title": script["titulo"][:95],
        "description": description,
        "disclaimer": brand["disclaimer"],
        "hashtags": tags,
        "fuentes": script.get("fuentes") or [],
    }
    (final / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=1))

    prev = preview(video, work / "vista_previa.mp4")
    if prev.stat().st_size < 49 * 1024 * 1024:
        send_video(prev, f"🎬 Video largo de la semana ({_fmt_time(total)} min) · vista previa en baja calidad\n\n"
                         f"{script['titulo']}", thumb)
    else:
        send_text("🎬 El video largo de la semana está listo, pero pesa mucho para Telegram. "
                  "Lo puedes bajar desde GitHub, en la corrida de hoy (Actions → Video semanal).")
    send_text(f"📋 TÍTULO:\n{script['titulo']}\n\nDESCRIPCIÓN:\n{description}\n\n{brand['disclaimer']}\n\n{tags}")
    if voice.LAST_WARNING:
        send_text("⚠️ " + voice.LAST_WARNING)
    run_id = os.getenv("GITHUB_RUN_ID")
    if run_id and config.UPLOADPOST_API_KEY:
        send_buttons("📤 ¿Publico este video largo en YouTube (solo YouTube, con su miniatura)?",
                     [("✅ Publicar", f"pub:{run_id}"), ("❌ Descartar", f"skip:{run_id}")])
    print("✅ Listo:", video, f"({_fmt_time(total)})")


def main():
    try:
        run()
    except Exception as e:
        print("❌ Falló el video largo:", repr(e))
        try:
            send_text("⚠️ El video largo de la semana no se pudo armar hoy. No se publicó nada. "
                      f"Detalle técnico: {str(e)[:300]}")
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
