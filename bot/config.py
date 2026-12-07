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
UPLOADPOST_USER = os.getenv("UPLOADPOST_USER", "bolsimetro").strip()  # nombre del perfil en Upload-Post

# Gancho en alta calidad (Kling) para la primera escena: "si" o "no"
HOOK_HD = os.getenv("HOOK_HD", "no").strip().lower() in ("si", "sí", "yes", "true", "1")

# Velocidad de tu voz en ElevenLabs: 0.7 (lento) a 1.2 (rápido). 1.0 = normal.
VOICE_SPEED = float(os.getenv("VOICE_SPEED", "1.02"))
# Energía de la voz: estabilidad baja = más emoción y variación; style alto = más expresiva
VOICE_STABILITY = float(os.getenv("VOICE_STABILITY", "0.30"))
VOICE_STYLE = float(os.getenv("VOICE_STYLE", "0.65"))

CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

# Voz de prueba gratuita mientras no haya voz clonada
EDGE_VOICE = {"es": "es-US-AlonsoNeural", "en": "en-US-AndrewNeural"}

BRAND = {
    "es": {
        "name": "Bolsímetro",
        "tag": "HOY",
        "meter_title": "EL BOLSÍMETRO DICE",
        "measuring": "MIDIENDO…",
        "cta": "Síguenos para la medición de mañana",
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
