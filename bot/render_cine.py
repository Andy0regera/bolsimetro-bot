"""Versión "cine": escenas de IA en pantalla completa, cortes cada ~2.5 s,
gancho grande al inicio, subtítulos palabra por palabra y el medidor grande al final."""
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from . import config
from .config import C
from .render import (ANGLES, COLORS, FONT_BOLD, FONT_HEAD, FONT_SEMI, FONT_XB, FPS, H, SS, W,
                     audio_duration, build_audio, draw_gauge, ease_out_back, f, fit_text, s)

PAD = 54
SHOT = 2.5          # segundos por toma
HOOK_SECS = 3.4     # tiempo que se ve el titular grande


def build_background(clips: list[Path], total: float, out: Path) -> Path:
    """Cada clip de ~5 s se parte en 2 tomas con movimientos distintos (acercar / alejar-panear)."""
    work = out.parent / "cine"
    work.mkdir(exist_ok=True)
    n = int(total // SHOT) + 1
    parts = []
    for k in range(n):
        rep = (k // 2) // len(clips)       # 0 = primera vez que sale la escena, 1+ = repetida
        idx = (k // 2) % len(clips)
        if rep % 2 == 1:                   # si hay que repetir, en orden inverso y en espejo
            idx = len(clips) - 1 - idx
        clip = clips[idx]
        half = k % 2
        start = half * SHOT + (0.7 if rep else 0)
        frames = int(SHOT * FPS)
        base = 1.0 if not rep else 1.2     # las repetidas van más cerca para que se vean distintas
        if half == 0:   # acercamiento lento al centro
            z = f"zoompan=z='{base}+0.10*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        else:           # empieza cerca y se desliza a un lado
            z = f"zoompan=z='{base + 0.12}':x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)'"
        flip = "hflip," if rep % 2 == 1 else ""
        vf = (f"{flip}scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
              f"unsharp=5:5:0.6,{z}:d=1:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p,setpts=N/{FPS}/TB")
        p = work / f"t{k:03d}.mp4"
        cmd = ["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", str(clip),
               "-t", f"{SHOT:.2f}", "-vf", vf, "-r", str(FPS), "-an", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "21", "-g", str(FPS), "-bf", "0", str(p)]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            parts.append(p)
        except subprocess.CalledProcessError as e:
            print(f"[cine] toma {k} falló: {e.stderr[-200:]}")
    if not parts:
        raise RuntimeError("no se pudo armar ninguna toma")
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
                    "-vf", f"setpts=N/{FPS}/TB", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "21", "-bf", "0", str(out)], check=True, cwd=work)
    return out


def _stroke_text(d, xy, text, font, fill, stroke=6, anchor="lm"):
    d.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=s(stroke), stroke_fill=(0, 0, 0))


class Cine:
    def __init__(self, hook_title, fuente=""):
        self.brand = config.BRAND[config.LANG]
        self.hook_title = hook_title
        base = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
        # Degradados oscuros arriba y abajo para que se lea todo
        grad = Image.new("L", (1, H * SS))
        for y in range(H * SS):
            t = y / (H * SS)
            a = 0
            if t < 0.16:
                a = int(170 * (1 - t / 0.16))
            elif t > 0.70:
                a = int(200 * ((t - 0.70) / 0.30))
            grad.putpixel((0, y), a)
        shade = Image.new("RGBA", base.size, (0, 0, 0, 255))
        shade.putalpha(grad.resize(base.size))
        base = Image.alpha_composite(base, shade)
        d = ImageDraw.Draw(base)
        # Logo + nombre
        d.rounded_rectangle([s(PAD), s(PAD), s(PAD + 70), s(PAD + 70)], radius=s(16), fill=C["gold"])
        draw_gauge(d, PAD + 35, PAD + 48, 24, 9, 45, None, dark_needle=True)
        _stroke_text(d, (s(PAD + 88), s(PAD + 35)), self.brand["name"], f(FONT_BOLD, 42), C["text"], 3)
        # Etiqueta HOY
        tag_font = f(FONT_XB, 30)
        tw = d.textlength(self.brand["tag"], font=tag_font) / SS
        x1 = W - PAD
        d.rounded_rectangle([s(x1 - tw - 44), s(PAD + 11), s(x1), s(PAD + 59)], radius=s(12), fill=C["tag"])
        d.text((s(x1 - tw / 2 - 22), s(PAD + 35)), self.brand["tag"], font=tag_font, fill=(255, 255, 255), anchor="mm")
        # Fuente verificada (da confianza y nos separa de las cuentas falsas de "noticias")
        fuente = (fuente or "").strip()[:28]
        if fuente:
            label = ("Fuente: " if config.LANG == "es" else "Source: ") + fuente
            sf = f(FONT_BOLD, 30)
            fw = d.textlength("✓ " + label, font=sf) / SS
            y = PAD + 92
            d.rounded_rectangle([s(PAD), s(y), s(PAD + fw + 36), s(y + 50)], radius=s(25), fill=(11, 22, 38, 200))
            d.text((s(PAD + 18), s(y + 25)), "✓ " + label, font=sf, fill=(120, 220, 140), anchor="lm")
        self.base = base

    def _hook(self, d):
        """Titular grande del gancho, en una tarjeta oscura semitransparente."""
        box_w = W - 2 * PAD
        font, lines, size = fit_text(d, self.hook_title.upper(), FONT_HEAD, 92, box_w - 80, 4, 52)
        lh = size * 1.08
        h = lh * len(lines) + 70
        y0 = 360
        d.rounded_rectangle([s(PAD), s(y0), s(W - PAD), s(y0 + h)], radius=s(30), fill=(11, 22, 38, 215))
        d.rectangle([s(PAD), s(y0 + 30), s(PAD + 12), s(y0 + h - 30)], fill=C["gold"])
        for i, line in enumerate(lines):
            col = C["gold"] if i == 0 else C["text"]
            d.text((s(W / 2), s(y0 + 35 + lh / 2 + i * lh)), line, font=font, fill=col, anchor="mm")

    def _top_title(self, d):
        """Título fijo arriba, todo el video (después del gancho grande): quien llega a mitad del video
        sabe de qué trata, y la portada que elige YouTube muestra el tema."""
        box_w = W - 2 * PAD
        font, lines, size = fit_text(d, self.hook_title, FONT_XB, 50, box_w - 70, 2, 34)
        lh = size * 1.15
        h = lh * len(lines) + 40
        y0 = 212
        d.rounded_rectangle([s(PAD), s(y0), s(W - PAD), s(y0 + h)], radius=s(22), fill=(11, 22, 38, 225))
        d.rectangle([s(PAD), s(y0 + 18), s(PAD + 10), s(y0 + h - 18)], fill=C["gold"])
        for i, line in enumerate(lines):
            d.text((s(W / 2 + 5), s(y0 + 20 + lh / 2 + i * lh)), line, font=font, fill=C["text"], anchor="mm")

    def _karaoke(self, d, words, active):
        """Subtítulos grandes sin caja: letra blanca con borde negro, la palabra dicha en dorado."""
        max_w = W - 2 * PAD - 40
        size = 78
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
            if len(lines) <= 2 or size <= 48:
                break
            size -= 6
        lh = size * 1.3
        cy = 1180
        top = cy - lh * (len(lines) - 1) / 2
        for li, line in enumerate(lines):
            total = sum(x[2] for x in line) + space * (len(line) - 1)
            x = W / 2 - total / 2
            y = top + li * lh
            for i, w, ww in line:
                if i == active:
                    pad = 12
                    d.rounded_rectangle([s(x - pad), s(y - size * 0.64), s(x + ww + pad), s(y + size * 0.64)],
                                        radius=s(14), fill=C["gold"])
                    d.text((s(x), s(y)), w, font=font, fill=C["bg"], anchor="lm")
                else:
                    _stroke_text(d, (s(x), s(y)), w, font, (255, 255, 255), 7)
                x += ww + space

    def frame(self, words=None, active=None, show_hook=False, meter=None):
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        if meter is not None:
            self._meter(img, *meter)
            d = ImageDraw.Draw(img)
        else:
            if show_hook:
                self._hook(d)
            elif words:
                self._top_title(d)
            if words:
                self._karaoke(d, words, active)
        return img.resize((W, H), Image.LANCZOS)

    def _meter(self, img, angle, verdict, label, reason, dim):
        """Panel grande del medidor sobre el video oscurecido."""
        veil = Image.new("RGBA", img.size, (5, 10, 20, int(170 * dim)))
        img.alpha_composite(veil)
        d = ImageDraw.Draw(img)
        x0, y0, x1, y1 = PAD + 20, 560, W - PAD - 20, 1340
        d.rounded_rectangle([s(x0), s(y0), s(x1), s(y1)], radius=s(44), fill=C["card"] + (240,))
        d.text((s(W / 2), s(y0 + 70)), self.brand["meter_title"], font=f(FONT_SEMI, 36), fill=C["muted"], anchor="mm")
        cx, cy = W / 2, y0 + 400
        draw_gauge(d, cx, cy, 230, 62, angle, verdict)
        txt = label or self.brand["measuring"]
        lf = f(FONT_HEAD, 64)
        tw = d.textlength(txt, font=lf) / SS
        py = y0 + 520
        pill = COLORS[verdict] if verdict else C["line"]
        fg = C["bg"] if verdict else C["text"]
        d.rounded_rectangle([s(cx - tw / 2 - 46), s(py - 52), s(cx + tw / 2 + 46), s(py + 52)], radius=s(52), fill=pill)
        d.text((s(cx), s(py)), txt, font=lf, fill=fg, anchor="mm")
        if reason:
            rf, rl, rs = fit_text(d, reason, FONT_BOLD, 44, x1 - x0 - 90, 3, 30)
            for i, line in enumerate(rl):
                d.text((s(cx), s(py + 110 + i * rs * 1.2)), line, font=rf, fill=C["text"], anchor="mm")
            self._follow(d, y1 + 110)

    def _follow(self, d, cy):
        """Botón grande para seguir la cuenta, al final de todos los videos."""
        ff, hf = f(FONT_HEAD, 46), f(FONT_BOLD, 46)
        a, b = self.brand["follow"], self.brand["handle"]
        gap = 20
        wa, wb = d.textlength(a, font=ff) / SS, d.textlength(b, font=hf) / SS
        total = wa + gap + wb
        x0 = W / 2 - total / 2
        d.rounded_rectangle([s(x0 - 40), s(cy - 50), s(x0 + total + 40), s(cy + 50)], radius=s(50), fill=C["gold"])
        d.text((s(x0), s(cy)), a, font=ff, fill=C["bg"], anchor="lm")
        d.text((s(x0 + wa + gap), s(cy)), b, font=hf, fill=C["bg"], anchor="lm")
        _stroke_text(d, (s(W / 2), s(cy + 100)), self.brand["follow_sub"], f(FONT_BOLD, 36), C["text"], 4, "mm")


def build_video_cine(script: dict, captions: list[dict], audio: Path, out_mp4: Path, clips: list[Path],
                     music: Path | None = None):
    work = out_mp4.parent / "frames_cine"
    work.mkdir(parents=True, exist_ok=True)
    for old in work.glob("*.png"):
        old.unlink()
    brand = config.BRAND[config.LANG]
    lay = Cine(script["hook_title"], script.get("fuente_corta", ""))
    reason = script.get("verdict_reason", "")
    narr = audio_duration(audio)
    reveal_hold = 3.4
    total = narr + reveal_hold + 0.6
    bg = build_background(clips, total + 0.5, out_mp4.parent / "fondo_cine.mp4")

    entries, n = [], 0

    def add(img, dur):
        nonlocal n
        p = work / f"f{n:04d}.png"
        img.save(p)
        entries.append((p, dur))
        n += 1

    first = captions[0]["start"] if captions else 0
    if first > 0.05:
        add(lay.frame(show_hook=True), first)
    for i, c in enumerate(captions):
        end = captions[i + 1]["start"] if i + 1 < len(captions) else narr
        ws = c.get("words") or [{"text": c["text"], "start": c["start"]}]
        texts = [w["text"] for w in ws]
        for j, w in enumerate(ws):
            w_start = c["start"] if j == 0 else w["start"]
            w_end = ws[j + 1]["start"] if j + 1 < len(ws) else end
            dur = max(w_end - w_start, 1 / FPS)
            hook_on = w_start < HOOK_SECS
            if hook_on and w_end > HOOK_SECS:  # el titular se quita a mitad de la palabra
                add(lay.frame(texts, j, True), max(HOOK_SECS - w_start, 1 / FPS))
                add(lay.frame(texts, j, False), max(w_end - HOOK_SECS, 1 / FPS))
            else:
                add(lay.frame(texts, j, hook_on), dur)

    verdict = script["verdict"]
    target = ANGLES[verdict]
    label = brand["labels"][verdict]
    used = 0
    # el panel aparece (fundido) y la aguja va al veredicto
    for k in range(1, 7):
        add(lay.frame(meter=(90, None, "…", "", k / 6)), 1 / FPS)
        used += 1
    if verdict == "neutral":
        path = [90, 125, 60, 105, 80, 95, 88, 91, 90]
        for a0, a1 in zip(path, path[1:]):
            for k in range(1, 4):
                add(lay.frame(meter=(a0 + (a1 - a0) * k / 3, None, "…", "", 1)), 1 / FPS)
                used += 1
    else:
        steps = 18
        for k in range(1, steps + 1):
            ang = 90 + (target - 90) * ease_out_back(k / steps)
            add(lay.frame(meter=(ang, None, "…", "", 1)), 1 / FPS)
            used += 1
    final = lay.frame(meter=(target, verdict, label, reason, 1))
    add(final, total - narr - used / FPS)

    mixed = build_audio(audio, narr, total, out_mp4.parent / "audio_final.wav", music)
    lst = work / "list.txt"
    with open(lst, "w") as fh:
        for p, dur in entries:
            fh.write(f"file '{p.name}'\nduration {dur:.4f}\n")
        fh.write(f"file '{entries[-1][0].name}'\n")
    fc = (f"[2:v]fps={FPS},setpts=N/{FPS}/TB,setsar=1[b];"
          f"[0:v]fps={FPS},setpts=N/{FPS}/TB,format=rgba[ov];"
          f"[b][ov]overlay=0:0:eof_action=repeat,format=yuv420p[v]")
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(mixed),
           "-stream_loop", "-1", "-i", str(bg), "-filter_complex", fc, "-map", "[v]", "-map", "1:a",
           "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
    subprocess.run(cmd, check=True, cwd=work, capture_output=True)
    # miniatura: escena del gancho + titular
    thumb = out_mp4.with_suffix(".jpg")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.5", "-i", str(out_mp4), "-frames:v", "1", str(thumb)],
                   check=False)
    return out_mp4
