"""Clip de fondo gratis de Pexels (opcional). Si algo falla, el video sale sin clip."""
from pathlib import Path

import requests

from . import config


def fetch_broll(query: str, out: Path) -> Path | None:
    if not config.PEXELS_API_KEY or not query:
        return None
    try:
        r = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": config.PEXELS_API_KEY},
            params={"query": query, "per_page": 8, "size": "medium"},
            timeout=30,
        )
        r.raise_for_status()
        for v in r.json().get("videos", []):
            files = [x for x in v.get("video_files", []) if x.get("file_type") == "video/mp4" and x.get("width")]
            files = [x for x in files if 640 <= x["width"] <= 1920] or files
            if not files:
                continue
            best = sorted(files, key=lambda x: x["width"])[0]
            data = requests.get(best["link"], timeout=120)
            data.raise_for_status()
            out.write_bytes(data.content)
            return out
    except Exception as e:  # el clip es opcional
        print(f"[broll] sin clip: {e}")
    return None
