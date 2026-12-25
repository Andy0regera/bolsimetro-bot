"""Ajustes del bot. Todo lo secreto viene de variables de entorno (GitHub Secrets)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
OUTPUT = ROOT / "output"

# Idioma del canal: "es" (Bolsímetro) o "en" (WalletMeter)
LANG = os.getenv("BOT_LANG", "es").lower()

# Claves (GitHub Secrets)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "").strip()
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "").strip()  # clips de stock (respaldo)
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN", "").strip()  # escenas con IA
UPLOADPOST_API_KEY = os.getenv("UPLOADPOST_API_KEY", "").strip()    # publicar en TikTok/IG/YouTube
UPLOADPOST_USER = os.getenv("UPLOADPOST_USER", "default").strip()  # nombre del perfil en Upload-Post

# Gancho en alta calidad (Kling) para la primera escena: "si" o "no"
HOOK_HD = os.getenv("HOOK_HD", "no").strip().lower() in ("si", "sí", "yes", "true", "1")

# Modelo de voz de ElevenLabs: "eleven_v4" (más expresivo, elegido en la muestra del 21 dic 2026;
# no tiene control de velocidad) o "eleven_multilingual_v2" (el de antes). Si v4 falla, el bot
# vuelve solo a v2 y te avisa en Telegram.
VOICE_MODEL = os.getenv("VOICE_MODEL", "eleven_v4").strip() or "eleven_v4"
# Velocidad de tu voz en ElevenLabs: 0.7 (lento) a 1.2 (rápido). 1.0 = normal.
VOICE_SPEED = float(os.getenv("VOICE_SPEED", "1.05"))  # ritmo de los videos virales de noticias
# Energía de la voz. Estabilidad muy baja y style muy alto suenan exagerados y disparejos
# (cambios bruscos de tono entre frases). Estos valores dan una voz con energía pero pareja.
VOICE_STABILITY = float(os.getenv("VOICE_STABILITY", "0.45"))
VOICE_STYLE = float(os.getenv("VOICE_STYLE", "0.35"))
VOICE_SIMILARITY = float(os.getenv("VOICE_SIMILARITY", "0.80"))
# Silencio EXTRA (segundos) que se agrega después de cada frase. 0 = solo las pausas naturales
# de la voz. Antes eran 0.28 s después de cada punto: por eso la voz se sentía cortada.
VOICE_PAUSE = float(os.getenv("VOICE_PAUSE", "0"))
# Pausa MÁXIMA entre palabras o frases en los videos cortos (los virales no dejan silencios muertos).
# 0 = no tocar las pausas. En el video largo de los viernes se usa una pausa más calmada (0.35 s).
VOICE_MAX_GAP = float(os.getenv("VOICE_MAX_GAP", "0.22"))
# Pausa que se deja al TERMINAR una frase (. ? !). Antes también se recortaba a 0.22 s y la voz
# saltaba de una frase a otra sin respirar: eso es lo que sonaba "cortado".
VOICE_SENTENCE_GAP = float(os.getenv("VOICE_SENTENCE_GAP", "0.36"))
# Pausa de los momentos fuertes que el guion marca con [pausa] (antes del dato clave, del re-enganche
# y del veredicto). Esa pausa no se recorta.
VOICE_PAUSE_MARK = float(os.getenv("VOICE_PAUSE_MARK", "0.5"))

CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

# Semana de prueba: hasta esta fecha (incluida, hora de Nueva York) la versión LARGA también va a
# YouTube y no se arma la corta. El informe del lunes 4 de enero compara con las semanas anteriores.
# Pon YT_LARGO_HASTA=no (o una fecha pasada) para volver a la versión corta en YouTube.
YT_LARGO_HASTA = os.getenv("YT_LARGO_HASTA", "2027-01-01").strip()

# Parte 2: si viene un tema (botón "➕ Hacer parte 2" o el campo del Run workflow), el video de hoy
# es la continuación de ese video.
PARTE2 = os.getenv("PARTE2_TEMA", "").strip()


def yt_prueba_larga(now=None) -> bool:
    """True mientras dure la semana de prueba de la versión larga en YouTube."""
    from datetime import date, datetime
    from zoneinfo import ZoneInfo
    try:
        hasta = date.fromisoformat(YT_LARGO_HASTA)
    except ValueError:
        return False
    hoy = (now or datetime.now(ZoneInfo("America/New_York"))).date()
    return hoy <= hasta

# Voz de prueba gratuita mientras no haya voz clonada
EDGE_VOICE = {"es": "es-US-AlonsoNeural", "en": "en-US-AndrewNeural"}

BRAND = {
    "es": {
        "name": "Bolsímetro",
        "tag": "HOY",
        "meter_title": "EL BOLSÍMETRO DICE",
        "measuring": "MIDIENDO…",
        "cta": "Síguenos para la medición de mañana",
        "follow": "SÍGUENOS",
        "handle": "@bolsimetro",
        "follow_sub": "Una noticia de tu bolsillo cada día",
        "labels": {"golpea": "TE GOLPEA", "neutral": "NEUTRAL", "ayuda": "TE AYUDA"},
        "clip_fallback": "Fuente",
        "disclaimer": "Contenido creado con ayuda de IA. Solo informativo, no es asesoría financiera.",
    },
    "en": {
        "name": "WalletMeter",
        "tag": "TODAY",
        "meter_title": "WALLETMETER SAYS",
        "measuring": "MEASURING…",
        "cta": "Follow for tomorrow's reading",
        "follow": "FOLLOW",
        "handle": "@walletmeter",
        "follow_sub": "A money story every day",
        "labels": {"golpea": "HURTS YOU", "neutral": "NEUTRAL", "ayuda": "HELPS YOU"},
        "clip_fallback": "Source",
        "disclaimer": "Made with the help of AI. For information only, not financial advice.",
    },
}

# Colores de la marca
C = {
    "bg": (11, 22, 38),
    "card": (18, 35, 58),
    "line": (42, 62, 90),
    "text": (244, 246, 250),
    "muted": (154, 168, 188),
    "gold": (245, 183, 0),
    "red": (255, 90, 95),
    "green": (61, 220, 132),
    "tag": (200, 16, 46),
}
