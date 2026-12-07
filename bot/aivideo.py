"""Escenas de video generadas con IA en Replicate.

- Wan 2.2 Fast (480p, ~5 s por clip): barato, para todo el video.
- Opcional: la primera escena (el gancho) en alta calidad con Kling 2.5 Turbo Pro.
Si algo falla, devuelve los clips que sí salieron (el bot usa clips de stock como respaldo).
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from . import config

API = "https://api.replicate.com/v1"

STYLE = (", cinematic photorealistic shot, natural soft light, shallow depth of field, "
         "slow smooth camera movement, 35mm film look, rich colors, vertical framing, "
         "no text, no letters, no signs, no signage, no screens with text, no captions, no logos, no watermark")
NEGATIVE = "text, letters, words, captions, subtitles, logo, watermark, distorted hands, deformed face, blurry, low quality"

# precio aproximado por clip (para el aviso en Telegram)
PRICE = {"wan": 0.05, "kling": 0.35}


def _headers():
    return {"Authorization": f"Bearer {config.REPLICATE_API_TOKEN}", "Content-Type": "application/json"}


_lock = threading.Lock()
_last = [0.0]
GAP = 10.5  # Replicate limita a 6 pedidos por minuto con poco saldo: uno cada ~10 s


def _create(model: str, inputs: dict):
    """Crea la predicción respetando el límite de Replicate (reintenta si dice 429)."""
    for _ in range(8):
        with _lock:
            wait = _last[0] + GAP - time.time()
            if wait > 0:
                time.sleep(wait)
            r = requests.post(f"{API}/models/{model}/predictions", headers=_headers(), json={"input": inputs}, timeout=90)
            _last[0] = time.time()
        if r.status_code != 429:
            return r
        try:
            ra = float(r.json().get("retry_after", 10))
        except Exception:
            ra = 10
        time.sleep(ra + 1)
    return r


def _run(model: str, inputs: dict, timeout: int = 420) -> str:
    r = _create(model, inputs)
    if r.status_code >= 400:
        raise RuntimeError(f"Replicate {r.status_code}: {r.text[:300]}")
    pred = r.json()
    t0 = time.time()
    while pred.get("status") not in ("succeeded", "failed", "canceled"):
        if time.time() - t0 > timeout:
            raise TimeoutError("Replicate tardó demasiado")
        time.sleep(4)
        pred = requests.get(pred["urls"]["get"], headers=_headers(), timeout=60).json()
    if pred["status"] != "succeeded":
        raise RuntimeError(f"Replicate: {pred.get('error') or pred['status']}")
    out = pred["output"]
    return out[0] if isinstance(out, list) else out


def _wan(prompt: str) -> str:
    return _run("wan-video/wan-2.2-t2v-fast", {
        "prompt": prompt + STYLE, "aspect_ratio": "9:16", "resolution": "480p",
        "num_frames": 81, "frames_per_second": 16, "interpolate_output": True, "go_fast": True,
    })


def _kling(prompt: str) -> str:
    return _run("kwaivgi/kling-v2.5-turbo-pro", {
        "prompt": prompt + STYLE, "aspect_ratio": "9:16", "duration": 5, "negative_prompt": NEGATIVE,
    }, timeout=1200)  # Kling a veces hace fila varios minutos


def generate(scenes: list[str], out_dir: Path, hook_hd: bool = False, indices: list[int] | None = None,
             tag: str = "ai") -> tuple[list[Path], float]:
    """Genera un clip por escena (en paralelo). Devuelve (clips en orden, costo aproximado)."""
    if not config.REPLICATE_API_TOKEN or not scenes:
        return [], 0.0
    out_dir.mkdir(parents=True, exist_ok=True)

    def job(i_prompt):
        i, prompt = i_prompt
        i = indices[i] if indices else i
        use_kling = hook_hd and i == 0
        for attempt in range(2):
            try:
                url = _kling(prompt) if use_kling else _wan(prompt)
                p = out_dir / f"{tag}{i:02d}.mp4"
                p.write_bytes(requests.get(url, timeout=180).content)
                return i, p, PRICE["kling" if use_kling else "wan"]
            except Exception as e:
                print(f"[ia] escena {i} intento {attempt + 1} falló: {e}")
                if use_kling:  # si Kling falla, el gancho sale con Wan
                    use_kling = False
        return i, None, 0.0

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = sorted(ex.map(job, enumerate(scenes)), key=lambda x: x[0])
    clips = [p for _, p, _ in results if p]
    cost = sum(c for _, _, c in results)
    print(f"[ia] {len(clips)}/{len(scenes)} escenas listas · costo aprox ${cost:.2f}")
    return clips, cost


def review(clips: list[Path], script: dict, max_bad: int = 3, min_clips: int = 5) -> list[Path]:
    """Claude mira un cuadro de cada escena y descarta las que tienen letras raras,
    caras/manos deformes o nada que ver con la noticia. Si quedan muy pocas, no descarta."""
    import base64
    import re
    import subprocess

    import anthropic

    if len(clips) < min_clips:
        return clips
    content = [{"type": "text", "text": (
        f"Estas son {len(clips)} escenas (numeradas desde 0) generadas con IA para un video sobre: "
        f"{script.get('hook_title', '')}.\n"
        "Sé TOLERANTE: el video se ve en un celular y pasa rápido. Descarta SOLO las que tengan un defecto "
        "que cualquiera notaría a simple vista: letras inventadas grandes y protagonistas, caras o manos "
        "claramente deformes, imagen rota/borrosa, o algo que no tiene nada que ver con el tema. "
        "Detalles pequeños o texto chiquito en el fondo NO son motivo para descartar. "
        f"Máximo {max_bad}. Responde SOLO con los números (de la peor a la menos mala) separados por coma, "
        "o NINGUNA si todas sirven.")}]
    ok = []
    for i, c in enumerate(clips):
        jpg = c.with_suffix(".jpg")
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "2.5", "-i", str(c), "-frames:v", "1",
                            "-vf", "scale=360:-2", str(jpg)], check=True)
            content.append({"type": "text", "text": f"Escena {i}:"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": base64.b64encode(jpg.read_bytes()).decode()}})
            ok.append(i)
        except Exception:
            pass
    try:
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        msg = client.messages.create(model=config.CLAUDE_MODEL, max_tokens=200,
                                     messages=[{"role": "user", "content": content}])
        text = "".join(getattr(b, "text", "") for b in msg.content)
        nums = [] if "NINGUNA" in text.upper() else [int(x) for x in re.findall(r"\d+", text)]
        bad = set([n for n in nums if 0 <= n < len(clips)][:max_bad])
    except Exception as e:
        print(f"[ia] revisión de escenas falló: {e}")
        return clips
    keep = [c for i, c in enumerate(clips) if i not in bad]
    if min_clips > 1 and len(keep) < 6:  # no dejar el video con muy pocas escenas
        print(f"[ia] revisión marcó {sorted(bad)}, pero quedarían muy pocas: uso todas")
        return clips
    print(f"[ia] revisión: descarto {sorted(bad)} → quedan {len(keep)} escenas")
    return keep


def _idx(p: Path) -> int:
    return int("".join(ch for ch in p.stem if ch.isdigit()) or 0)


def generate_reviewed(scenes: list[str], out_dir: Path, script: dict, hook_hd: bool = False):
    """Genera las escenas, descarta las malas y vuelve a generar UNA vez las descartadas
    (con otra semilla salen distintas), para que el video no repita tantas escenas."""
    clips, cost = generate(scenes, out_dir, hook_hd=hook_hd)
    keep = review(clips, script)
    kept_idx = {_idx(c) for c in keep}
    redo = [i for i in range(len(scenes)) if i not in kept_idx]
    if redo and len(keep) < len(scenes):
        print(f"[ia] vuelvo a generar {len(redo)} escenas: {redo}")
        extra, c2 = generate([scenes[i] for i in redo], out_dir, hook_hd=False, indices=redo, tag="re")
        cost += c2
        if extra:  # solo se revisan las nuevas; las que ya pasaron se quedan
            extra = review(extra, script, max_bad=len(extra), min_clips=1)
            keep = keep + extra
    return sorted(keep, key=_idx), cost
