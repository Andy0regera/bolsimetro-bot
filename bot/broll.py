"""Clips de fondo gratis (Pixabay; Pexels como respaldo). Si algo falla, el video sale sin clips."""
import subprocess
from pathlib import Path

import requests

from . import config


def _pixabay(query: str, per_page: int = 6) -> list[str]:
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": config.PIXABAY_API_KEY, "q": query[:100], "safesearch": "true",
                "per_page": 15, "video_type": "film", "lang": "en"},
        timeout=30,
    )
    r.raise_for_status()
    words = {w.lower() for w in query.split() if len(w) > 2}
    hits = r.json().get("hits", [])
    def score(h):
        tags = {t.strip().lower() for t in h.get("tags", "").split(",")}
        tag_words = {w for t in tags for w in t.split()}
        return len(words & tag_words)
    hits = sorted(hits, key=score, reverse=True)
    if words:
        hits = [h for h in hits if score(h) > 0] or hits[:2]
    urls = []
    for hit in hits:
        v = hit.get("videos", {})
        for size in ("small", "medium", "tiny"):
            if v.get(size, {}).get("url"):
                urls.append(v[size]["url"])
                break
    return urls


def _pexels(query: str, per_page: int = 6) -> list[str]:
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": config.PEXELS_API_KEY},
        params={"query": query, "per_page": per_page, "size": "medium"},
        timeout=30,
    )
    r.raise_for_status()
    urls = []
    for v in r.json().get("videos", []):
        files = [x for x in v.get("video_files", []) if x.get("file_type") == "video/mp4" and x.get("width")]
        files = [x for x in files if 640 <= x["width"] <= 1920] or files
        if files:
            urls.append(sorted(files, key=lambda x: x["width"])[0]["link"])
    return urls


def fetch_clips(queries: list[str], out_dir: Path, wanted: int = 5) -> list[Path]:
    """Descarga varios clips distintos para ir cambiando de escena cada pocos segundos."""
    if not (config.PIXABAY_API_KEY or config.PEXELS_API_KEY):
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    clips, seen = [], set()
    per_query = max(2, -(-wanted // max(len(queries), 1)))
    for q in queries:
        if not q:
            continue
        try:
            urls = _pixabay(q) if config.PIXABAY_API_KEY else _pexels(q)
        except Exception as e:
            print(f"[broll] búsqueda '{q}' falló: {e}")
            continue
        taken = 0
        for u in urls:
            if u in seen or taken >= per_query or len(clips) >= wanted:
                continue
            try:
                data = requests.get(u, timeout=120)
                data.raise_for_status()
                p = out_dir / f"clip{len(clips)}.mp4"
                p.write_bytes(data.content)
                clips.append(p)
                seen.add(u)
                taken += 1
            except Exception as e:
                print(f"[broll] descarga falló: {e}")
        if len(clips) >= wanted:
            break
    print(f"[broll] {len(clips)} clips")
    return clips


def build_sequence(clips: list[Path], box_w: int, box_h: int, total: float, out: Path,
                   seg: float = 3.6, fps: int = 30) -> Path | None:
    """Une los clips en escenas de ~3.6 s con un paneo lento (efecto de movimiento)."""
    if not clips:
        return None
    work = out.parent / "seq"
    work.mkdir(exist_ok=True)
    n = max(1, int(total // seg) + 1)
    parts = []
    for k in range(n):
        clip = clips[k % len(clips)]
        start = (k // len(clips)) * seg  # si se repite un clip, usa otra parte
        sw, sh = int(box_w * 1.18), int(box_h * 1.18)
        direction = "(iw-ow)*t/{d}".format(d=seg) if k % 2 == 0 else "(iw-ow)*(1-t/{d})".format(d=seg)
        vf = (
            f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
            f"crop={box_w}:{box_h}:x='{direction}':y='(ih-oh)/2',setsar=1,fps={fps},format=yuv420p"
        )
        p = work / f"s{k:03d}.mp4"
        cmd = ["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(clip), "-ss", f"{start:.2f}",
               "-t", f"{seg:.2f}", "-vf", vf + ",setpts=N/" + str(fps) + "/TB", "-r", str(fps), "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-g", str(fps), "-bf", "0", str(p)]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            parts.append(p)
        except subprocess.CalledProcessError as e:
            print(f"[broll] escena {k} falló: {e.stderr[-200:]}")
    if not parts:
        return None
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-vf", f"setpts=N/{fps}/TB", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23", "-bf", "0", str(out)], check=True, cwd=work)
    return out
