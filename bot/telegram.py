"""Manda el video y los textos listos para copiar a tu Telegram."""
from pathlib import Path

import requests

from . import config

API = "https://api.telegram.org/bot{token}/{method}"


def _call(method, **kw):
    r = requests.post(API.format(token=config.TELEGRAM_BOT_TOKEN, method=method), timeout=300, **kw)
    r.raise_for_status()
    return r.json()


def send_text(text: str):
    return _call("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": text[:4000]})


def send_video(video: Path, caption: str, thumb: Path | None = None):
    files = {"video": open(video, "rb")}
    if thumb and thumb.exists():
        files["thumbnail"] = open(thumb, "rb")
    try:
        return _call(
            "sendVideo",
            data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": caption[:1000], "supports_streaming": "true"},
            files=files,
        )
    finally:
        for fh in files.values():
            fh.close()
