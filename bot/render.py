"""Arma el video vertical 1080x1920 con la plantilla del medidor."""
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import config
from .config import C

W, H = 1080, 1920
SS = 2  # supersampling para bordes suaves
PAD = 58
FPS = 30

FONT_HEAD = config.FONTS / "InterDisplay-Black.otf"
FONT_BOLD = config.FONTS / "InterDisplay-Bold.otf"
FONT_XB = config.FONTS / "Inter-ExtraBold.otf"
FONT_SEMI = config.FONTS / "Inter-SemiBold.otf"

ANGLES = {"golpea": 150, "neutral": 90, "ayuda": 30}
COLORS = {"golpea": C["red"], "neutral": C["gold"], "ayuda": C["green"]}


def f(path, size):
    return ImageFont.truetype(str(path), size * SS)


def s(v):
    return int(round(v * SS))


def wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= max_w * SS or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_text(draw, text, path, size, max_w, max_lines, min_size=34):
    while size >= min_size:
        font = f(path, size)
        lines = wrap(draw, text, font, max_w)
        if len(lines) <= max_lines:
            return font, lines, size
        size -= 4
    font = f(path, min_size)
    lines = wrap(draw, text, font, max_w)[:max_lines]
    return font, lines, min_size


def draw_gauge(d, cx, cy, r, width, angle, active, dark_needle=False):
    """Medidor: rojo (izq) · amarillo · verde (der). angle en grados: 180=izq, 0=der."""
    segs = [("golpea", 180, 240), ("neutral", 240, 300), ("ayuda", 300, 360)]
    box = [s(cx - r), s(cy - r), s(cx + r), s(cy + r)]
    for key, a0, a1 in segs:
        col = COLORS[key]
        if active and key != active:
            col = tuple(int(c * 0.35 + b * 0.65) for c, b in zip(col, C["card"]))
        d.arc(box, a0, a1, fill=col, width=s(width))
    nl = r - width * 0.9
    tip = (cx + nl * math.cos(math.radians(angle)), cy - nl * math.sin(math.radians(angle)))
    needle = C["bg"] if dark_needle else C["text"]
    d.line([s(cx), s(cy), s(tip[0]), s(tip[1])], fill=needle, width=s(width * 0.38))
    tr = width * 0.19
    d.ellipse([s(tip[0] - tr), s(tip[1] - tr), s(tip[0] + tr), s(tip[1] + tr)], fill=needle)
    hr = width * 0.48
    d.ellipse([s(cx - hr), s(cy - hr), s(cx + hr), s(cy + hr)], fill=needle)


class Layout:
    def __init__(self, hook_title, has_broll, source_text, source_title=""):
        self.brand = config.BRAND[config.LANG]
        self.has_broll = has_broll
        self.source_text = source_text
        base = Image.new("RGBA", (W * SS, H * SS), C["bg"] + (255,))
        d = ImageDraw.Draw(base)

        # Barra superior: logo + nombre + etiqueta HOY
        d.rounded_rectangle([s(PAD), s(PAD), s(PAD + 76), s(PAD + 76)], radius=s(18), fill=C["gold"])
        draw_gauge(d, PAD + 38, PAD + 52, 26, 10, 45, None, dark_needle=True)
        d.text((s(PAD + 96), s(PAD + 38)), self.brand["name"], font=f(FONT_BOLD, 44), fill=C["text"], anchor="lm")
        tag_font = f(FONT_XB, 30)
        tw = d.textlength(self.brand["tag"], font=tag_font) / SS
        x1 = W - PAD
        d.rounded_rectangle([s(x1 - tw - 44), s(PAD + 14), s(x1), s(PAD + 62)], radius=s(12), fill=C["tag"])
        d.text((s(x1 - tw / 2 - 22), s(PAD + 38)), self.brand["tag"], font=tag_font, fill=(255, 255, 255), anchor="mm")

        # Titular gancho
        y = PAD + 76 + 44
        font, lines, size = fit_text(d, hook_title, FONT_HEAD, 76, W - 2 * PAD, 3)
        lh = size * 1.1
        for i, line in enumerate(lines):
            d.text((s(PAD), s(y + i * lh)), line, font=font, fill=C["text"])
        y += lh * len(lines) + 40

        # Zonas fijas desde abajo
        self.cta_y = H - PAD - 24
        self.meter_box = (PAD, H - PAD - 70 - 470, W - PAD, H - PAD - 70)
        self.cap_box = (PAD, self.meter_box[1] - 36 - 190, W - PAD, self.meter_box[1] - 36)
        self.clip_box = (PAD, y, W - PAD, self.cap_box[1] - 36)

        # Zona del clip (agujero transparente si hay video de fondo)
        cb = [s(v) for v in self.clip_box]
        if has_broll:
            mask = Image.new("L", base.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle(cb, radius=s(34), fill=255)
            base.paste((0, 0, 0, 0), (0, 0), mask)
        else:
            # Sin clip: tarjeta con el titular original y su fuente
            d.rounded_rectangle(cb, radius=s(34), fill=C["card"])
            x0, y0, x1, y1 = self.clip_box
            d.rectangle([s(x0 + 48), s(y0 + 56), s(x0 + 56), s(y1 - 56)], fill=C["gold"])
            hf, hl, hs = fit_text(d, source_title or "", FONT_BOLD, 50, x1 - x0 - 140, 5, 32)
            block = hs * 1.22 * len(hl) + 60
            ty = (y0 + y1) / 2 - block / 2
            for i, line in enumerate(hl):
                d.text((s(x0 + 88), s(ty + i * hs * 1.22)), line, font=hf, fill=C["text"])
            d.text((s(x0 + 88), s(ty + hs * 1.22 * len(hl) + 24)), source_text[:60], font=f(FONT_SEMI, 32), fill=C["muted"])

        # Panel del medidor
        mb = self.meter_box
        d.rounded_rectangle([s(v) for v in mb], radius=s(40), fill=C["card"])
        d.text((s(W / 2), s(mb[1] + 52)), self.brand["meter_title"], font=f(FONT_SEMI, 30), fill=C["muted"], anchor="mm")

        # Llamado a la acción
        d.text((s(W / 2), s(self.cta_y)), self.brand["cta"], font=f(FONT_SEMI, 34), fill=(201, 211, 224), anchor="mm")
        self.base = base

    def _karaoke(self, d, words, active):
        """Subtítulo palabra por palabra: la palabra que se dice va resaltada en dorado."""
        cb = self.cap_box
        d.rounded_rectangle([s(v) for v in cb], radius=s(26), fill=C["text"])
        max_w = cb[2] - cb[0] - 70
        size = 66
        while True:
            font = f(FONT_XB, size)
            space = d.textlength(" ", font=font) / SS
            lines, cur, cur_w = [], [], 0
            for i, w in enumerate(words):
                ww = d.textlength(w, font=font) / SS
                if cur and cur_w + space + ww > max_w:
                    lines.append(cur)
                    cur, cur_w = [], 0
                cur_w = cur_w + (space if cur else 0) + ww
                cur.append((i, w, ww))
            if cur:
                lines.append(cur)
            if (len(lines) <= 3 and size * 1.2 * len(lines) <= (cb[3] - cb[1]) - 30) or size <= 34:
                break
            size -= 4
        lh = size * 1.2
        top = (cb[1] + cb[3]) / 2 - lh * len(lines) / 2 + lh / 2
        for li, line in enumerate(lines):
            total = sum(x[2] for x in line) + space * (len(line) - 1)
            x = W / 2 - total / 2
            y = top + li * lh
            for i, w, ww in line:
                if i == active:
                    pad = 10
                    d.rounded_rectangle([s(x - pad), s(y - size * 0.62), s(x + ww + pad), s(y + size * 0.62)],
                                        radius=s(12), fill=C["gold"])
                d.text((s(x), s(y)), w, font=font, fill=C["bg"], anchor="lm")
                x += ww + space

    def frame(self, caption, angle, verdict, label_text=None, active=None):
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        # Subtítulo
        if isinstance(caption, list):
            self._karaoke(d, caption, active)
        elif caption:
            cb = self.cap_box
            d.rounded_rectangle([s(v) for v in cb], radius=s(26), fill=C["text"])
            size = 64
            while True:
                font, lines, size = fit_text(d, caption, FONT_XB, size, cb[2] - cb[0] - 60, 3, 32)
                if size * 1.15 * len(lines) <= (cb[3] - cb[1]) - 30 or size <= 32:
                    break
                size -= 4
            lh = size * 1.15
            top = (cb[1] + cb[3]) / 2 - lh * len(lines) / 2 + lh / 2
            for i, line in enumerate(lines):
                d.text((s(W / 2), s(top + i * lh)), line, font=font, fill=C["bg"], anchor="mm")
        # Medidor
        mb = self.meter_box
        cx, cy = W / 2, mb[1] + 300
        draw_gauge(d, cx, cy, 190, 52, angle, verdict)
        txt = label_text or self.brand["measuring"]
        lf = f(FONT_HEAD, 54)
        tw = d.textlength(txt, font=lf) / SS
        py = mb[3] - 62
        pill = COLORS[verdict] if verdict else C["line"]
        fg = C["bg"] if verdict else C["text"]
        d.rounded_rectangle([s(cx - tw / 2 - 40), s(py - 44), s(cx + tw / 2 + 40), s(py + 44)], radius=s(44), fill=pill)
        d.text((s(cx), s(py)), txt, font=lf, fill=fg, anchor="mm")
        return img.resize((W, H), Image.LANCZOS)


def ease_out_back(t):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def audio_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


# Cadena de voz tipo locución: quita retumbe grave, suaviza las "s", empareja el volumen
# entre frases (compresor suave) y le da un poco de presencia para que se entienda en el celular.
VOICE_CHAIN = (
    "highpass=f=75,"
    "equalizer=f=250:t=q:w=1.2:g=-2,"
    "equalizer=f=3500:t=q:w=1.0:g=2.5,"
    "deesser=i=0.4:m=0.5:f=0.5,"
    "acompressor=threshold=0.1:ratio=2.5:attack=8:release=180:makeup=1.6"
)
# Volumen final: -14 LUFS es el estándar de YouTube, TikTok e Instagram (ellos bajan lo que
# venga más fuerte, y -12 forzaba al limitador y aplastaba la voz).
LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=7"


def build_audio(narration: Path, narr: float, total: float, out_wav: Path, music: Path | None = None):
    """Voz + efecto de revelación (whoosh + campanita, generados aquí: sin derechos de autor),
    con la voz procesada como locución y el volumen al nivel de TikTok/Reels/YouTube (-14 LUFS)."""
    t0 = narr + 0.05
    whoosh = (
        "anoisesrc=d=0.6:c=pink:a=0.6,highpass=f=400,lowpass=f=4000,"
        "afade=t=in:d=0.35,afade=t=out:st=0.35:d=0.25,"
        f"adelay={int(t0*1000)}|{int(t0*1000)},aformat=channel_layouts=mono"
    )
    t1 = narr + 0.62
    ding = (
        "aevalsrc='0.35*sin(2*PI*1046*t)*exp(-3*t)+0.25*sin(2*PI*1568*t)*exp(-4*t)+0.15*sin(2*PI*2093*t)*exp(-5*t)':d=1.8:s=44100,"
        f"adelay={int(t1*1000)}|{int(t1*1000)},aformat=channel_layouts=mono"
    )
    inputs = ["-i", str(narration)]
    if music and Path(music).exists():
        # Música de fondo original: baja sola cuando hablas (ducking) y sube un poco en el final
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fc = (
            f"[0:a]aformat=sample_rates=44100:channel_layouts=mono,{VOICE_CHAIN},apad=whole_dur={total:.2f},asplit=2[v][vk];"
            f"[1:a]aformat=sample_rates=44100:channel_layouts=mono,atrim=0:{total:.2f},asetpts=PTS-STARTPTS,"
            f"volume=0.16,afade=t=in:d=0.6,afade=t=out:st={max(total-1.4, 0):.2f}:d=1.4[m0];"
            # la música baja cuando hablas y NO vuelve a subir en cada pausita (release largo)
            "[m0][vk]sidechaincompress=threshold=0.03:ratio=4:attack=20:release=900:makeup=1[m];"
            f"{whoosh}[w];{ding}[d];"
            "[v][w][d][m]amix=inputs=4:duration=first:normalize=0,"
            f"{LOUDNORM},aresample=44100[out]"
        )
    else:
        fc = (
            f"[0:a]aformat=sample_rates=44100:channel_layouts=mono,{VOICE_CHAIN},apad=whole_dur={total:.2f}[v];"
            f"{whoosh}[w];{ding}[d];"
            f"[v][w][d]amix=inputs=3:duration=first:normalize=0,"
            f"{LOUDNORM},aresample=44100[out]"
        )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc,
         "-map", "[out]", "-t", f"{total:.2f}", str(out_wav)],
        check=True,
    )
    return out_wav


def build_video(script: dict, captions: list[dict], audio: Path, out_mp4: Path, clips: list | None = None):
    work = out_mp4.parent / "frames"
    work.mkdir(parents=True, exist_ok=True)
    for old in work.glob("*.png"):
        old.unlink()

    sh = script.get("source_headline", {})
    src = sh.get("source", "")
    title = sh.get("title", "")
    if src and title.endswith(" - " + src):  # Google News agrega " - Fuente" al final
        title = title[: -len(src) - 3]
    brand = config.BRAND[config.LANG]
    from .broll import build_sequence
    narr_tmp = audio_duration(audio)
    broll = None
    if clips:
        probe = Layout(script["hook_title"], True, "", "")
        x0, y0, x1, y1 = [int(v) for v in probe.clip_box]
        broll = build_sequence(clips, x1 - x0, y1 - y0, narr_tmp + 4.5, out_mp4.parent / "broll_seq.mp4")
    lay = Layout(script["hook_title"], broll is not None, f"{brand['clip_fallback']}: {src}" if src else "", title)
    reason = script.get("verdict_reason", "")

    narr = audio_duration(audio)
    reveal_hold = 3.2
    total = narr + reveal_hold + 0.6
    entries = []  # (png, duración)
    n = 0

    def add(img, dur):
        nonlocal n
        p = work / f"f{n:04d}.png"
        img.save(p)
        entries.append((p, dur))
        n += 1

    # Antes de la primera palabra
    first = captions[0]["start"] if captions else 0
    if first > 0.05:
        add(lay.frame("", 90, None), first)
    for i, c in enumerate(captions):
        end = captions[i + 1]["start"] if i + 1 < len(captions) else narr
        ws = c.get("words") or [{"text": c["text"], "start": c["start"]}]
        texts = [w["text"] for w in ws]
        for j, w in enumerate(ws):
            w_start = c["start"] if j == 0 else w["start"]
            w_end = ws[j + 1]["start"] if j + 1 < len(ws) else end
            add(lay.frame(texts, 90, None, active=j), max(w_end - w_start, 1 / FPS))

    # Revelación: la aguja va al veredicto
    verdict = script["verdict"]
    target = ANGLES[verdict]
    steps = 18
    if verdict == "neutral":
        # la aguja duda: izquierda, derecha y se queda al centro
        path = [90, 125, 60, 105, 80, 95, 88, 91, 90]
        frames_per = 3
        for a0, a1 in zip(path, path[1:]):
            for k in range(1, frames_per + 1):
                ang = a0 + (a1 - a0) * k / frames_per
                add(lay.frame("", ang, None, "…"), 1 / FPS)
        steps = (len(path) - 1) * frames_per
        add(lay.frame("", 90, verdict, brand["labels"][verdict]), 1 / FPS)
        steps += 1
    else:
        for k in range(1, steps + 1):
            t = ease_out_back(k / steps)
            ang = 90 + (target - 90) * t
            add(lay.frame("", ang, verdict if k == steps else None, brand["labels"][verdict] if k == steps else "…"), 1 / FPS)
    final = lay.frame(reason, target, verdict, brand["labels"][verdict])
    add(final, total - narr - steps / FPS)

    mixed = build_audio(audio, narr, total, out_mp4.parent / "audio_final.wav")

    lst = work / "list.txt"
    with open(lst, "w") as fh:
        for p, dur in entries:
            fh.write(f"file '{p.name}'\nduration {dur:.4f}\n")
        fh.write(f"file '{entries[-1][0].name}'\n")

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(mixed)]
    if broll:
        x0, y0, x1, y1 = [int(v) for v in lay.clip_box]
        bw, bh = x1 - x0, y1 - y0
        cmd += ["-stream_loop", "-1", "-i", str(broll)]
        fc = (
            f"color=c=0x0B1626:s={W}x{H}:r={FPS}[bg];"
            f"[2:v]fps={FPS},setpts=N/{FPS}/TB,scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},setsar=1[b];"
            f"[bg][b]overlay={x0}:{y0}:eof_action=repeat[base];"
            f"[0:v]fps={FPS},setpts=N/{FPS}/TB,format=rgba[ov];"
            f"[base][ov]overlay=0:0:eof_action=repeat,format=yuv420p[v]"
        )
    else:
        fc = f"[0:v]fps={FPS},format=yuv420p[v]"
    cmd += [
        "-filter_complex", fc, "-map", "[v]", "-map", "1:a",
        "-t", f"{total:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4),
    ]
    subprocess.run(cmd, check=True, cwd=work, capture_output=True)
    final.convert("RGB").save(out_mp4.with_suffix(".jpg"), quality=90)  # miniatura
    return out_mp4
