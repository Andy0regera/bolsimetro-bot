"""Manda el video y los textos listos para copiar a tu Telegram."""
import time
from pathlib import Path

import requests

from . import config

API = "https://api.telegram.org/bot{token}/{method}"


def _call(method, **kw):
    """Llama a Telegram; si la conexión se cae (pasa a veces), reintenta hasta 4 veces."""
    last = None
    for attempt in range(4):
        try:
            for fh in (kw.get("files") or {}).values():
                fh.seek(0)
            r = requests.post(API.format(token=config.TELEGRAM_BOT_TOKEN, method=method), timeout=300, **kw)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.exceptions.ConnectionError(f"Telegram {r.status_code}")
            r.raise_for_status()
            return r.json()
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            last = e
            print(f"[telegram] intento {attempt + 1} falló: {e}")
            time.sleep(5 * (attempt + 1))
    raise last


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


def send_buttons(text: str, buttons: list[tuple[str, str]]):
    """Mensaje con botones (texto, dato) en una fila."""
    import json
    kb = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in buttons]]}
    return _call("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": text[:4000],
                                      "reply_markup": json.dumps(kb)})


def remove_buttons(chat_id, message_id):
    try:
        _call("editMessageReplyMarkup", data={"chat_id": chat_id, "message_id": message_id,
                                               "reply_markup": '{"inline_keyboard": []}'})
    except Exception as e:
        print(f"[telegram] no pude quitar botones: {e}")
