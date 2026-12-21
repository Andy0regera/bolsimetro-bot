"""Prueba sin costo del armado del video largo: voz falsa (un tono) y clips de prueba hechos con ffmpeg.

No llama a Claude, ElevenLabs ni a los bancos de clips. Revisa que el fondo dure todo el video
y que los clips se vean en cada sección (no solo en la intro).

Uso:  python -m tools.prueba_fondo [segundos_por_parte]
"""
import subprocess
import sys
from pathlib import Path

from bot import semanal, voice

DUR = float(sys.argv[1]) if len(sys.argv) > 1 else 40
W = Path("output/prueba_fondo").resolve()
subprocess.run(["rm", "-rf", str(W)], check=True)
W.mkdir(parents=True)


def fake_synth(text, out, previous_text="", next_text=""):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f=220:d={DUR}",
                    "-ar", "44100", str(out)], check=True)
    ws = text.split()
    step = DUR / len(ws)
    return [{"text": w, "start": i * step, "end": (i + 1) * step - 0.05} for i, w in enumerate(ws)]


def same(audio, words, out, **_):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio), str(out)], check=True)
    return words


semanal.synthesize = fake_synth
voice.tighten_gaps = same
voice.add_pauses = same

# clips parecidos a los de Pixabay: distintos tamaños y cuadros por segundo
srcs = ["testsrc2=s=1920x1080:r=25", "mandelbrot=s=1280x720:r=30",
        "testsrc=s=3840x2160:r=24", "rgbtestsrc=s=1280x720:r=60"]
clips = []
for i, s in enumerate(srcs):
    p = W / f"clip{i}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", s, "-t", "12",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(p)], check=True)
    clips.append(p)

script = {"titulo": "t", "intro": "hola esto es la intro del video", "cierre": "adios y gracias por ver",
          "secciones": [{"titulo": f"Tema {k}", "texto": "texto de la seccion numero uno dos tres",
                         "veredicto": "golpea", "broll_queries": ["a"]} for k in range(3)]}
cpp = [clips[:2], clips[1:3], clips[2:4], clips[:1], clips[3:4]]
video, chapters = semanal.build_weekly(script, W, cpp)


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(p)], capture_output=True, text=True, check=True).stdout)


print(subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0])
for p in sorted(W.glob("bg*.mp4")):
    print(f"{p.name}: {dur(p):.2f} s")
fondo, total = dur(W / "fondo.mp4"), dur(video)
print(f"fondo.mp4: {fondo:.2f} s · video: {total:.2f} s · capítulos: {chapters}")


def frame_std(t):
    """Qué tanto cambia la imagen en un cuadro del fondo (0 = color liso)."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(W / "fondo.mp4"), "-frames:v", "1",
                          "-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    if not out:
        return 0.0
    m = sum(out) / len(out)
    return (sum((b - m) ** 2 for b in out) / len(out)) ** 0.5


malos = []
for t, title in chapters:
    mid = t + DUR / 2 + (semanal.CARD_SECS if title.startswith("Tema") else 0)
    s = frame_std(mid)
    print(f"  {title} (segundo {mid:.0f}): variación {s:.1f}")
    if s < 3:
        malos.append(title)
if fondo < total - 1 or malos:
    sys.exit(f"❌ FALLA: fondo {fondo:.1f} s de {total:.1f} s; partes sin clips: {malos}")
print("✅ El fondo cubre todo el video y hay clips en cada parte")
