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
- ANTES de escribir, busca la noticia elegida en la web (herramienta web_search) y confirma los datos en al menos DOS fuentes confiables (medios conocidos o sitios oficiales .gov). Usa SOLO datos confirmados; si una cifra no la puedes confirmar, no la digas. Nunca inventes cifras, fechas ni citas de personas reales.
- Sin opiniones políticas ni de partidos. Habla del efecto en el bolsillo, no de quién tiene la culpa.
- No des asesoría financiera personal ("compra esta acción"). Puedes dar consejos generales y prudentes (comparar precios, revisar gastos).
- El gancho (primera frase) debe atrapar en 2 segundos, con tono de CHISME: como cuando un amigo te dice "¿Sabías que…?" y no puedes dejar de escuchar.
- Guion hablado de 180 a 200 palabras (el video DEBE pasar de 1 minuto para que TikTok lo monetice).
- Tono CONVERSACIONAL de latino en Estados Unidos, como un amigo que te cuenta algo importante: relajado, con energía, sin sonar a noticiero ni a lectura.
- Usa muletillas naturales del habla latina para enlazar ideas: "Mira,", "Fíjate,", "O sea,", "La cosa es esta:", "Y aquí viene lo bueno:", "Ojo con esto:".
- El GANCHO inicial debe abrir una curiosidad tipo chisme: "¿Sabías que…?", "Nadie te está contando esto:", "Te tengo un chisme de dinero que te va a molestar:", seguido del dato más sorprendente del titular.
- Además del gancho, máximo UNA pregunta corta y natural ("¿Y sabes qué?", "¿Te suena?"). Nunca preguntas largas ni formales.
- Energía ALTA, como quien cuenta algo urgente y emocionante, nunca calmado ni de relajación. Puedes usar signos de exclamación en frases clave (¡Ojo!, ¡Y eso no es todo!).
- No uses puntos suspensivos (…) ni punto y coma (;). Crea las pausas con puntos y comas. Frases cortas, una idea por frase.
- Escribe los números con palabras, como se dicen en voz alta.
- Nada de listas rápidas ni datos amontonados: mejor explicar UNA cosa bien.
- Los consejos de "qué puedes hacer" deben servirle a CUALQUIER persona que vea el video, viva donde viva (no solo a quienes viven en la ciudad de la noticia). No le pidas a la gente que vote de una forma u otra.
- Incluye DOS frases cortas de re-enganche para que la gente no se vaya: una después del "qué pasó" y otra antes de "qué puedes hacer" (ej: "Pero espera, que lo peor viene ahora.", "Y aquí está lo que casi nadie sabe.").
- Cuéntalo como un MINI CHISME CON HISTORIA: en el "por qué te importa", usa un personaje inventado y cotidiano, presentado claramente como ejemplo ("Imagina a Carlos, que maneja Uber en Queens…", "Piensa en doña Rosa, que paga renta en el Bronx…"), con UNA o DOS frases cortas de diálogo entre comillas (lo que dice el personaje, su casero, su jefe o el banco). Ej: Y el casero le dice: "Este mes sube la renta."
- El personaje es solo un ejemplo: nunca lo presentes como una persona real de la noticia. Cambia de nombre y de situación en cada video.
- Estructura: gancho (1 frase) → qué pasó (2-3 frases) → re-enganche → la mini historia del personaje que muestra cómo le pega en la vida real (3-4 frases con diálogo) → re-enganche → qué puedes hacer (2-3 frases) → frase que retoma el gancho → frase para compartir → cierre.
- Termina con: "Y el Bolsímetro dice:" (sin decir el veredicto en voz; el video lo muestra).
- REGLAS DE ALCANCE (muy importantes):
  1) El GANCHO (primera frase) le habla DIRECTO a quien le afecta y trae una CIFRA o FECHA concreta. Ej: "Si cobras Seguro Social, ojo: te pueden quitar hasta la mitad de tu cheque." o "Si debes en tu tarjeta, desde enero vas a pagar cuarenta dólares más." Puede llevar el tono de chisme ("Ojo", "Nadie te lo está diciendo"), pero la persona debe pensar en 2 segundos: "esto es para mí".
  2) Di la PALABRA CLAVE del tema (ej: "Seguro Social", "IRS", "reembolso de impuestos", "tarjeta de crédito", "renta") en la primera frase, tal como la gente la buscaría en TikTok.
  3) Justo antes del cierre, una frase corta para COMPARTIR que nombre a quién mandárselo. Ej: "Mándale este video a alguien que cobra Seguro Social." o "Compártelo con quien todavía no ha declarado sus impuestos."
  4) La frase anterior a la de compartir RESPONDE o retoma el gancho del inicio (cierra el círculo), para que dé ganas de volver a verlo.
  5) Cada video deja algo ÚTIL y concreto (una fecha, a quién le aplica, qué revisar), para que la gente lo guarde.
- No repitas temas recientes de la lista que te doy.""",
    "en": """You write scripts for "WalletMeter", a short-video channel (TikTok, YouTube Shorts, Reels) for working families in the United States.
Each video takes ONE money headline of the day and explains, in plain, friendly language, how it affects people's wallets.
At the end, the "WalletMeter" gives its verdict: "golpea" (costs people money), "neutral", or "ayuda" (saves or gives people money).

Rules:
- BEFORE writing, search the web for the chosen story (web_search tool) and confirm the facts in at least TWO reliable sources (well-known outlets or official .gov sites). Use ONLY confirmed facts; if you cannot confirm a figure, leave it out. Never invent figures, dates or quotes from real people.
- No political or partisan opinions. Talk about the effect on wallets, not who is to blame.
- No personal financial advice ("buy this stock"). General, prudent tips are fine (compare prices, review expenses).
- The hook (first sentence) must grab attention in 2 seconds with a GOSSIP feel, like a friend saying "Did you know...?" so you can't stop listening.
- Spoken script of 180 to 200 words (the video MUST run over 1 minute to be monetized on TikTok).
- CONVERSATIONAL tone, like a friend telling you something that matters: relaxed but energetic, never like a newscast or someone reading.
- Use natural spoken connectors: "Look,", "Here's the thing:", "So,", "And this is the part nobody tells you:", "Heads up:".
- The opening HOOK must open a gossip-style curiosity gap: "Did you know...?", "Nobody is telling you this:", "I've got some money tea that's gonna make you mad:", followed by the most surprising fact in the headline.
- Besides the hook, at most ONE short natural question ("You know what?", "Sound familiar?"). Never long or formal questions.
- HIGH energy, like telling someone something urgent and exciting, never calm or soothing. Exclamation marks are fine on key lines (Heads up!, And that's not all!).
- Do not use ellipses (…) or semicolons (;). Create pauses with periods and commas. Short sentences, one idea each.
- Write numbers as words, the way they are said aloud.
- No rapid lists or piled-up data: explain ONE thing well.
- The "what you can do" tips must help ANY viewer wherever they live (not only people in the city from the news). Never tell people how to vote.
- Include TWO short re-engagement lines so people keep watching: one after "what happened" and one before "what you can do" (e.g. "But wait, the worst part is coming.", "And here's what almost nobody knows.").
- Tell it like a MINI STORY: in the "why it matters" part, use a made-up everyday character clearly framed as an example ("Picture Mike, who drives for Uber in Queens…"), with ONE or TWO short lines of dialogue in quotes (what the character, their landlord, boss or bank says). E.g. And his landlord says: "Rent's going up this month."
- The character is only an example: never present them as a real person from the news. Use a different name and situation each video.
- Structure: hook (1 sentence) → what happened (2-3 sentences) → re-engagement line → the character's mini story showing the real-life hit (3-4 sentences with dialogue) → re-engagement line → what you can do (2-3 sentences) → line that echoes the hook → share line → close.
- End with: "And the WalletMeter says:" (do not say the verdict aloud; the video shows it).
- REACH RULES (very important):
  1) The HOOK (first sentence) speaks DIRECTLY to who is affected and includes a concrete NUMBER or DATE. E.g. "If you get Social Security, heads up: they can take up to half your check."
  2) Say the topic KEYWORD (e.g. "Social Security", "IRS", "tax refund", "credit card", "rent") in the first sentence, the way people search for it.
  3) Right before the close, a short SHARE line naming who to send it to. E.g. "Send this to someone who gets Social Security."
  4) The sentence before the share line answers or echoes the opening hook (closes the loop) so people want to rewatch.
  5) Every video leaves something USEFUL and concrete (a date, who it applies to, what to check) so people save it.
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
            "script": {"type": "string", "description": "Guion hablado completo, 180-200 palabras, conversacional, gancho impactante, máximo una pregunta corta"},
            "verdict": {"type": "string", "enum": ["golpea", "neutral", "ayuda"]},
            "verdict_reason": {"type": "string", "description": "Una frase corta que explica el veredicto"},
            "video_title": {"type": "string", "description": "Título para YouTube/TikTok, máx 90 caracteres, con #shorts"},
            "description": {"type": "string", "description": "2-3 frases para la descripción. La PRIMERA frase empieza con la palabra clave del tema tal como la gente la busca (ej: 'Seguro Social 2027: ...'). Termina invitando a comentar con una pregunta corta (ej: '¿A ti te golpea o te ayuda? Comenta 🔴 o 🟢')."},
            "hashtags": {"type": "array", "items": {"type": "string"},
                         "description": "4 hashtags ESPECÍFICOS del tema que la gente busca (ej: #segurosocial #cheques #jubilados #ssa), cada uno con # y sin espacios. Nada genérico como #viral o #fyp."},
            "palabra_clave": {"type": "string", "description": "La palabra clave del tema, 1-3 palabras, como se busca (ej: 'Seguro Social', 'reembolso IRS')."},
            "fuente_corta": {"type": "string", "description": "La fuente principal más confiable, corta, para mostrar en pantalla. Prefiere sitios oficiales (ej: 'SSA.gov', 'IRS.gov', 'Reserva Federal', 'BLS.gov') o un medio conocido (ej: 'Reuters', 'AP'). Máx 25 caracteres."},
            "broll_query": {"type": "string", "description": "2-4 palabras en inglés para buscar un clip de fondo"},
            "broll_queries": {"type": "array", "items": {"type": "string"},
                              "description": "3 a 5 búsquedas EN INGLÉS de 1-3 palabras, una por cada parte del guion, para clips de fondo que cambien de escena (ej: 'grocery store', 'paycheck money', 'family budget'). Escenas LITERALES y cotidianas que muestren personas o lugares reales relacionados con el tema (ej: 'cashier supermarket', 'worker factory', 'paying bills', 'gas station', 'family groceries'). PROHIBIDO usar metáforas o cosas abstractas (fuego, explosión, cohete, ola, lujo, yates). Sin nombres de personas."},
            "fuentes": {"type": "array", "items": {"type": "string"},
                        "description": "2-3 enlaces (URL) de las fuentes donde confirmaste los datos."},
            "scenes": {"type": "array", "items": {"type": "string"},
                       "description": "16 escenas EN INGLÉS, en el orden del guion, para generar video con IA (una cada ~5 segundos). Cada una: 1-2 frases que describan UNA toma cinematográfica realista y concreta (lugar, acción, cámara), por ejemplo 'Close-up of a hand holding a grocery receipt in a supermarket aisle, camera slowly pushes in'. La escena 0 es el GANCHO: la más impactante y visual. Escenas de la vida diaria en Estados Unidos relacionadas con la noticia: casas, tiendas, gasolineras, facturas, billetes, calendarios, oficinas, calles. Personas de espaldas, de lejos o solo manos y objetos (evita caras en primer plano). Evita letreros, carteles, pantallas y papeles con texto legible (la IA los dibuja mal). Nada de texto ni números escritos en pantalla, ni logos, ni personas famosas, ni banderas o símbolos políticos, ni violencia."},
        },
        "required": ["headline_index", "hook_title", "script", "fuente_corta", "palabra_clave", "verdict", "verdict_reason", "video_title", "description", "hashtags", "broll_query", "broll_queries", "scenes"],
    },
}


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("Claude no devolvió JSON")
    return json.loads(m.group(0))


WEB_SEARCH = {"type": "web_search_20250305", "name": "web_search", "max_uses": 4}


def _ask(client, lang, user, web=True):
    """Pide el guion. Con web=True Claude puede buscar en internet para confirmar los datos;
    si la búsqueda falla, vuelve a intentar sin ella."""
    messages = [{"role": "user", "content": user + (
        "\n\nPrimero confirma la noticia elegida con la búsqueda web (2 fuentes) y luego entrega el video."
        if web else "\n\nUsa solo los hechos del titular.")}]
    tools = [WEB_SEARCH, TOOL] if web else [TOOL]
    try:
        msg = None
        for _ in range(4):  # las búsquedas largas pueden pausar el turno: continuar
            msg = client.messages.create(model=config.CLAUDE_MODEL, max_tokens=12000,
                                         system=SYSTEM[lang], tools=tools, messages=messages)
            if msg.stop_reason != "pause_turn":
                break
            messages.append({"role": "assistant", "content": msg.content})
        if web and not any(getattr(b, "type", "") == "tool_use" for b in msg.content):
            raise RuntimeError(f"sin entrega (stop={msg.stop_reason})")
        return msg
    except Exception as e:
        if not web:
            raise
        print(f"[writer] búsqueda web falló ({e}); escribo solo con el titular")
        return _ask(client, lang, user, web=False)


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
        "Elige el titular que más afecta el bolsillo de una familia trabajadora y escribe el video. PRIORIDAD: prefiere noticias que le QUITAN, le DAN o le COBRAN dinero directamente a la persona (Seguro Social, IRS e impuestos, multas, reembolsos, cheques y beneficios, cupones SNAP, Medicare/Medicaid, renta, facturas, cobros y comisiones, tarjetas de crédito, remesas, estafas, fechas límite). Estas son las que más ven nuestros seguidores. Elige noticias de economía general (Reserva Federal, tasas, inflación, informes de empleo) SOLO si es algo muy grande del día o si no hay ninguna de impacto directo. En esos casos, el gancho debe explicar el efecto directo en el bolsillo (ej: lo que pasa con tu tarjeta), no el dato económico. Entrégalo SIEMPRE llamando a la herramienta entregar_video (no escribas el guion como texto)."
    )
    msg = _ask(client, lang, user, web=True)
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


def pick_clips(script: dict, cands: list[dict], want: int = 5) -> list[dict]:
    """Claude mira las miniaturas y elige solo los clips que de verdad encajan con la noticia."""
    if not cands:
        return []
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    content = [{"type": "text", "text": (
        "Estoy armando un video corto sobre esta noticia de dinero:\n"
        f"Titular: {script.get('hook_title','')}\n"
        f"Guion: {script.get('script','')[:900]}\n\n"
        f"Abajo hay {len(cands)} miniaturas de clips de video numeradas desde 0. "
        f"Elige hasta {want} que muestren algo CLARAMENTE relacionado con el tema "
        "(personas, lugares u objetos de la vida diaria que tengan que ver con la noticia). "
        "Descarta animales, paisajes sin relación, imágenes borrosas, vacías, grises o abstractas, "
        "lujo y cualquier cosa que confunda. Si ninguna sirve, no elijas ninguna. "
        "Responde SOLO con los números separados por comas en el orden en que deben aparecer, o NINGUNA.")}]
    for i, c in enumerate(cands):
        content.append({"type": "text", "text": f"Clip {i} (etiquetas: {c.get('tags','')[:80]})"})
        content.append({"type": "image", "source": {"type": "url", "url": c["thumb"]}})
    try:
        msg = client.messages.create(model=config.CLAUDE_MODEL, max_tokens=2000,
                                     messages=[{"role": "user", "content": content}])
        text = "".join(getattr(b, "text", "") for b in msg.content)
    except Exception as e:
        print(f"[clips] Claude no pudo revisar las miniaturas: {e}")
        return []
    picked = []
    for n in re.findall(r"\d+", text):
        k = int(n)
        if 0 <= k < len(cands) and cands[k] not in picked:
            picked.append(cands[k])
    print(f"[clips] Claude eligió {len(picked)} de {len(cands)}: {text.strip()[:80]}")
    return picked[:want]
