"""Claude elige la noticia del día y escribe el guion con el veredicto del medidor."""
import json
import re

import anthropic

from . import config

SYSTEM = {
    "es": """Eres el guionista de "Bolsímetro", un canal de videos cortos (TikTok, YouTube Shorts, Reels) para hispanos en Estados Unidos.
Cada video toma UNA noticia de dinero del día y explica, en lenguaje sencillo y cercano, cómo afecta el bolsillo de una familia trabajadora.
Al final, el "Bolsímetro" da su veredicto: "golpea" (le cuesta dinero a la gente), "neutral" o "ayuda" (le ahorra o le da dinero).

Reglas:
- Usa SOLO los hechos del titular elegido. No inventes cifras, porcentajes, fechas ni citas. Si no hay número en el titular, no pongas números.
- Sin opiniones políticas ni de partidos. Habla del efecto en el bolsillo, no de quién tiene la culpa.
- No des asesoría financiera personal ("compra esta acción"). Puedes dar consejos generales y prudentes (comparar precios, revisar gastos).
- El gancho (primera frase) debe atrapar en 2 segundos: una pregunta o una afirmación directa a "tú".
- Guion hablado de 100 a 125 palabras (unos 60 segundos a ritmo tranquilo).
- Tono CONVERSACIONAL, como si se lo contaras a un amigo tomando un café: relajado, cercano, sin prisa.
- Una sola idea por frase. Frases cortas. Usa puntos, comas y puntos suspensivos (…) para crear pausas naturales donde respirarías.
- Incluye 1 o 2 preguntas al oyente ("¿Te ha pasado?", "¿Y sabes qué significa eso?") seguidas de una pausa con "…".
- Nada de listas rápidas ni datos amontonados: mejor explicar UNA cosa bien.
- Termina con: "Y el Bolsímetro dice…" (sin decir el veredicto en voz; el video lo muestra).
- No repitas temas recientes de la lista que te doy.""",
    "en": """You write scripts for "WalletMeter", a short-video channel (TikTok, YouTube Shorts, Reels) for working families in the United States.
Each video takes ONE money headline of the day and explains, in plain, friendly language, how it affects people's wallets.
At the end, the "WalletMeter" gives its verdict: "golpea" (costs people money), "neutral", or "ayuda" (saves or gives people money).

Rules:
- Use ONLY the facts in the chosen headline. Never invent figures, percentages, dates or quotes. No number in the headline means no numbers.
- No political or partisan opinions. Talk about the effect on wallets, not who is to blame.
- No personal financial advice ("buy this stock"). General, prudent tips are fine (compare prices, review expenses).
- The hook (first sentence) must grab attention in 2 seconds: a question or a direct statement to "you".
- Spoken script of 100 to 125 words (about 60 seconds at a relaxed pace).
- CONVERSATIONAL tone, like chatting with a friend over coffee: relaxed, warm, unhurried.
- One idea per sentence. Short sentences. Use periods, commas and ellipses (…) to create natural pauses where you would breathe.
- Include 1 or 2 questions to the listener ("Has this happened to you?") followed by a pause with "…".
- No rapid lists or piled-up data: explain ONE thing well.
- End with: "And the WalletMeter says…" (do not say the verdict aloud; the video shows it).
- Do not repeat recent topics from the list provided.""",
}

FORMAT = """Responde SOLO con un objeto JSON válido, sin texto antes ni después, con estas claves:
{
  "headline_index": <número del titular elegido>,
  "hook_title": "<titular corto para la pantalla, máx 70 caracteres>",
  "script": "<guion hablado completo>",
  "verdict": "golpea" | "neutral" | "ayuda",
  "verdict_reason": "<una frase que explica el veredicto>",
  "video_title": "<título para YouTube/TikTok, máx 90 caracteres, con #shorts al final>",
  "description": "<2-3 frases para la descripción>",
  "hashtags": ["#...", "..."],
  "broll_query": "<2-4 palabras EN INGLÉS para buscar un clip de fondo, ej: 'grocery store shopping'>"
}"""


TOOL = {
    "name": "entregar_video",
    "description": "Entrega el guion y los datos del video del día.",
    "input_schema": {
        "type": "object",
        "properties": {
            "headline_index": {"type": "integer", "description": "Número del titular elegido"},
            "hook_title": {"type": "string", "description": "Titular corto para la pantalla, máx 70 caracteres"},
            "script": {"type": "string", "description": "Guion hablado completo, 100-125 palabras, conversacional y con pausas"},
            "verdict": {"type": "string", "enum": ["golpea", "neutral", "ayuda"]},
            "verdict_reason": {"type": "string", "description": "Una frase corta que explica el veredicto"},
            "video_title": {"type": "string", "description": "Título para YouTube/TikTok, máx 90 caracteres, con #shorts"},
            "description": {"type": "string", "description": "2-3 frases para la descripción"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "broll_query": {"type": "string", "description": "2-4 palabras en inglés para buscar un clip de fondo"},
        },
        "required": ["headline_index", "hook_title", "script", "verdict", "verdict_reason", "video_title", "description", "hashtags", "broll_query"],
    },
}


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("Claude no devolvió JSON")
    return json.loads(m.group(0))


def write_script(headlines: list[dict], recent_topics: list[str]) -> dict:
    lang = config.LANG
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    listing = "\n".join(
        f"{i}. {h['title']}" + (f" ({h['source']})" if h["source"] else "")
        for i, h in enumerate(headlines)
    )
    recent = "\n".join(f"- {t}" for t in recent_topics[-15:]) or "- (ninguno)"
    user = (
        f"Titulares de hoy:\n{listing}\n\nTemas recientes (no repetir):\n{recent}\n\n"
        "Elige el titular que más afecta el bolsillo de una familia trabajadora y escribe el video. Entrégalo SIEMPRE llamando a la herramienta entregar_video (no escribas el guion como texto)."
    )
    msg = client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=12000,
        system=SYSTEM[lang],
        tools=[TOOL],
        messages=[{"role": "user", "content": user}],
    )
    data = None
    for b in msg.content:
        if getattr(b, "type", "") == "tool_use":
            data = dict(b.input)
    if data is None:  # respaldo: buscar JSON en el texto
        text = "".join(getattr(b, "text", "") for b in msg.content)
        print("[writer] respuesta sin tool_use:", msg.stop_reason, text[:500])
        data = _extract_json(text)
    idx = int(data.get("headline_index", 0))
    data["source_headline"] = headlines[idx] if 0 <= idx < len(headlines) else headlines[0]
    if data.get("verdict") not in ("golpea", "neutral", "ayuda"):
        data["verdict"] = "neutral"
    return data
