"""Cuenta los cuadros de cada escena que arma broll.build_sequence con un clip corto (sin costo)."""
import subprocess
import time
from pathlib import Path

from bot.broll import build_sequence

W = Path("output/prueba_escenas").resolve()
subprocess.run(["rm", "-rf", str(W)], check=True)
W.mkdir(parents=True)
clip = W / "clip.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=25", "-t", "6",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True)
print(subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.splitlines()[0], flush=True)
t0 = time.time()
out = build_sequence([clip], 1920, 1080, 20, W / "bg.mp4")
print(f"build_sequence tardó {time.time() - t0:.0f} s", flush=True)


def frames(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v",
                        "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return r.stdout.strip() or "?"


for p in sorted((W / "seq").glob("s*.mp4")):
    print(f"  {p.name}: {frames(p)} cuadros", flush=True)
print(f"bg.mp4: {frames(out) if out else 'nada'} cuadros (esperado ~600)", flush=True)
