"""Arma un fondo de 100 s con clips REALES de Pixabay y revisa cada escena (gratis: no usa Claude ni voz)."""
import subprocess
from pathlib import Path

from bot.broll import build_sequence, download, fetch_candidates

W = Path("output/prueba_reales").resolve()
subprocess.run(["rm", "-rf", str(W)], check=True)
W.mkdir(parents=True)


def probe(p, entries="format=duration:stream=codec_name,width,height,r_frame_rate,nb_frames"):
    return subprocess.run(["ffprobe", "-v", "error", "-show_entries", entries, "-of", "compact=p=0:nk=1", str(p)],
                          capture_output=True, text=True).stdout.strip().replace("\n", " | ")


def flat(p, t):
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(p), "-frames:v", "1",
                          "-vf", "scale=64:36,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    if not out:
        return "sin cuadro"
    m = sum(out) / len(out)
    return f"{(sum((b - m) ** 2 for b in out) / len(out)) ** 0.5:.1f}"


cands = fetch_candidates(["paying bills", "grocery store", "office worker"], per_query=3, limit=6)
print(f"{len(cands)} candidatos", flush=True)
clips = download(cands[:5], W / "clips")
for c in clips:
    print(f"  {c.name}: {c.stat().st_size // 1024} KB · {probe(c)}", flush=True)
seq = build_sequence(clips, 1920, 1080, 100, W / "bg.mp4")
print(f"bg.mp4: {probe(seq) if seq else 'nada'}", flush=True)
for p in sorted((W / "seq").glob("s*.mp4")):
    print(f"  {p.name}: {probe(p, 'format=duration:stream=nb_frames')} · variación {flat(p, 1.5)}", flush=True)
if seq:
    print("variación del fondo cada 5 s:", " ".join(f"{t}:{flat(seq, t)}" for t in range(0, 100, 5)), flush=True)
    from bot.broll import video_duration
    largo = video_duration(seq)
    if largo < 95:
        raise SystemExit(f"❌ FALLA: el fondo quedó de {largo:.1f} s y debía durar ~100 s")
    print(f"✅ El fondo con clips reales dura {largo:.1f} s", flush=True)
