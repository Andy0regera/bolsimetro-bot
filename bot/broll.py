"""Clips de fondo gratis (Pixabay; Pexels como respaldo). Si algo falla, el video sale sin clips."""
import subprocess
from pathlib import Path

import requests

from . import config


def _pixabay(query: str, per_page: int = 15) -> list[dict]:
    r = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": config.PIXABAY_API_KEY, "q": query[:100], "safesearch": "true",
                "per_page": per_page, "video_type": "film", "lang": "en"},
        timeout=30,
    )
    r.raise_for_status()
    out = []
    for hit in r.json().get("hits", []):
        v = hit.get("videos", {})
        for size in ("small", "medium", "tiny"):
            if v.get(size, {}).get("url"):
                out.append({"url": v[size]["url"], "thumb": v[size].get("thumbnail") or v.get("tiny", {}).get("thumbnail"),
                            "tags": hit.get("tags", ""), "query": query})
                break
    return out


def _pexels(query: str, per_page: int = 10) -> list[dict]:
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": config.PEXELS_API_KEY},
        params={"query": query, "per_page": per_page, "size": "medium"},
        timeout=30,
    )
    r.raise_for_status()
    out = []
    for v in r.json().get("videos", []):
        files = [x for x in v.get("video_files", []) if x.get("file_type") == "video/mp4" and x.get("width")]
        files = [x for x in files if 640 <= x["width"] <= 1920] or files
        if files:
            out.append({"url": sorted(files, key=lambda x: x["width"])[0]["link"], "thumb": v.get("image"),
                        "tags": query, "query": query})
    return out


def fetch_candidates(queries: list[str], per_query: int = 6, limit: int = 20) -> list[dict]:
    """Busca clips posibles (con miniatura) para que Claude elija los que sí tienen que ver."""
    if not (config.PIXABAY_API_KEY or config.PEXELS_API_KEY):
        return []
    cands, seen = [], set()
    for q in queries:
        if not q:
            continue
        try:
            found = _pixabay(q) if config.PIXABAY_API_KEY else _pexels(q)
        except Exception as e:
            print(f"[broll] búsqueda '{q}' falló: {e}")
            continue
        for c in found[:per_query]:
            if c["url"] not in seen and c.get("thumb"):
                seen.add(c["url"])
                cands.append(c)
    return cands[:limit]


def download(cands: list[dict], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    clips = []
    for c in cands:
        try:
            data = requests.get(c["url"], timeout=120)
            data.raise_for_status()
            p = out_dir / f"clip{len(clips)}.mp4"
            p.write_bytes(data.content)
            clips.append(p)
        except Exception as e:
            print(f"[broll] descarga falló: {e}")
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
    join_scenes(parts, out, fps)
    got = video_duration(out)
    if got < min(total, len(parts) * seg) - 1:
        print(f"[broll] ⚠️ el fondo quedó de {got:.1f} s y se esperaban {total:.1f} s")
    return out


def video_duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def join_scenes(parts: list[Path], out: Path, fps: int = 30) -> Path:
    """Une videos con el filtro concat (no con el "concat demuxer").

    Con clips reales de Pixabay (25 y 29.97 cuadros por segundo, con y sin audio) el concat demuxer
    paraba después de las primeras escenas y el resto del fondo quedaba vacío (pantalla azul).
    El filtro concat vuelve a numerar cada cuadro, así que no importa de qué clip venga."""
    inputs, fc = [], ""
    for k, p in enumerate(parts):
        inputs += ["-i", str(p)]
        fc += f"[{k}:v]fps={fps},setpts=N/{fps}/TB,format=yuv420p,setsar=1[v{k}];"
    fc += "".join(f"[v{k}]" for k in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0[v]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", "[v]",
                    "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-bf", "0",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out
