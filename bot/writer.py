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
- El guion se entrega en TRES partes, porque del mismo guion salen DOS videos: uno corto para YouTube Shorts (inicio + cierre, de 45 a 55 segundos) y uno largo para TikTok e Instagram (inicio + dato extra + cierre, más de 1 minuto, que es lo que TikTok paga):
  * script_inicio (115 a 130 palabras): desde el gancho hasta "qué puedes hacer".
  * dato_extra (50 a 60 palabras): UN dato extra útil y confirmado que no esté en el inicio (a quién más le aplica, una fecha que guardar, el error más común o un ejemplo con otra cifra). Debe entenderse solo, y el cierre NO puede depender de él, porque en el video corto se quita.
  * script_cierre (30 a 40 palabras): la frase que retoma el gancho, la frase para compartir, la frase para que te sigan y "Y el Bolsímetro dice:".
  El inicio + el cierre deben sonar completos y naturales sin el dato extra.
- Tono CONVERSACIONAL de latino en Estados Unidos, como un amigo que te cuenta algo importante: relajado, con energía, sin sonar a noticiero ni a lectura.
- Usa muletillas naturales del habla latina para enlazar ideas: "Mira,", "Fíjate,", "O sea,", "La cosa es esta:", "Y aquí viene lo bueno:", "Ojo con esto:".
- El GANCHO inicial abre una curiosidad. Usa el TIPO DE GANCHO que te doy en el mensaje y no repitas siempre la misma frase ("¿Sabías que…?" solo de vez en cuando). Después va el dato más sorprendente del titular.
- Además del gancho, máximo UNA pregunta corta y natural ("¿Y sabes qué?", "¿Te suena?"). Nunca preguntas largas ni formales.
- Energía de quien cuenta algo que le importa, con ganas, pero natural, sin gritar. Máximo DOS signos de exclamación en todo el guion, solo en las frases clave (¡Ojo!).
- No uses puntos suspensivos (…) ni punto y coma (;). La voz se lee en voz alta: mezcla frases cortas con otras medianas unidas con comas, "y", "pero" o "porque", como habla la gente. Si todas las frases son cortitas y separadas por punto, la voz suena entrecortada.
- Marca con [pausa] de DOS a TRES pausas dramáticas, solo en los momentos fuertes: justo antes del dato o la cifra más impactante, justo antes de una frase de re-enganche y justo antes de "Y el Bolsímetro dice:". Ej: "Y el aumento es de [pausa] cuarenta dólares al mes." Nunca más de tres. [pausa] no cuenta como palabra.
- Escribe los números con palabras, como se dicen en voz alta.
- Nada de listas rápidas ni datos amontonados: mejor explicar UNA cosa bien. La única excepción es el formato "la lista": ahí van de 2 a 4 puntos, cada uno con su dato y explicado con calma.
- Los consejos de "qué puedes hacer" deben servirle a CUALQUIER persona que vea el video, viva donde viva (no solo a quienes viven en la ciudad de la noticia). No le pidas a la gente que vote de una forma u otra.
- Incluye DOS frases cortas de re-enganche para que la gente no se vaya: una después del "qué pasó" y otra antes de "qué puedes hacer" (ej: "Pero espera, que lo peor viene ahora.", "Y aquí está lo que casi nadie sabe.").
- Cuando el FORMATO DEL DÍA lleve personaje, cuéntalo como un MINI CHISME CON HISTORIA: usa un personaje inventado y cotidiano, presentado claramente como ejemplo ("Imagina a Carlos, que maneja Uber en Queens…", "Piensa en doña Rosa, que paga renta en el Bronx…"), con UNA o DOS frases cortas de diálogo entre comillas (lo que dice el personaje, su casero, su jefe o el banco). Ej: Y el casero le dice: "Este mes sube la renta."
- El personaje es solo un ejemplo: nunca lo presentes como una persona real de la noticia. Cambia de nombre y de situación en cada video.
- Estructura: sigue el FORMATO DEL DÍA que te doy en el mensaje. Cambiar de formato cada día es obligatorio: YouTube no paga videos que se ven todos iguales o hechos con plantilla.
- Todo video, sea cual sea el formato, lleva una parte de "LO QUE SIGNIFICA PARA TI" con UNA CUENTA CONCRETA EN DÓLARES hecha para una persona típica (ej: "si ganas mil quinientos dólares al mes, son unos cuarenta y cinco dólares menos"). La cuenta debe salir de datos confirmados. Si no hay cifra confirmable, di qué revisar y en qué fecha.
- Aporta algo propio que no esté en la noticia: la cuenta, a quién le aplica y a quién no, o el error más común. Nunca leas ni resumas el titular sin más.
- Termina con: "Y el Bolsímetro dice:" (sin decir el veredicto en voz; el video lo muestra).
- REGLAS DE ALCANCE (muy importantes):
  1) El GANCHO (primera frase) le habla DIRECTO a quien le afecta y trae una CIFRA o FECHA concreta dentro de las primeras SEIS palabras (que se oiga en el primer segundo). Ej: "Si cobras Seguro Social, ojo: te pueden quitar hasta la mitad de tu cheque." o "Si debes en tu tarjeta, desde enero vas a pagar cuarenta dólares más." Puede llevar el tono de chisme ("Ojo", "Nadie te lo está diciendo"), pero la persona debe pensar en 2 segundos: "esto es para mí".
  1b) Si la noticia tiene un lado de PÉRDIDA (algo que se acaba, vence, te cuesta o te quitan), el gancho empieza por ese lado y nombra al GRUPO al que le pasa. Ej: "Si tienes TPS o asilo, el primero de febrero se te acaba Medicare." Aunque la noticia sea buena, di lo que pierde quien no hace nada (ej: "Si no pides este crédito, dejas de cobrar hasta tres mil dólares."). En nuestro canal estos ganchos se ven hasta diez veces más que los de "subió" o "te ahorras".
  2) Di la PALABRA CLAVE del tema (ej: "Seguro Social", "IRS", "reembolso de impuestos", "tarjeta de crédito", "renta") en la primera frase, tal como la gente la buscaría en TikTok.
  3) Justo antes del cierre, una frase corta para COMPARTIR que nombre a quién mandárselo. Ej: "Mándale este video a alguien que cobra Seguro Social." o "Compártelo con quien todavía no ha declarado sus impuestos."
  4) La frase anterior a la de compartir RESPONDE o retoma el gancho del inicio (cierra el círculo), para que dé ganas de volver a verlo.
  5) Cada video deja algo ÚTIL y concreto (una fecha, a quién le aplica, qué revisar), para que la gente lo guarde.
  6) TODOS los videos piden que te sigan: después de la frase para compartir y antes de "Y el Bolsímetro dice:", una frase corta (6 a 10 palabras) que diga QUÉ gana la persona si te sigue, ligada al tema. Ej: "Síguenos y te avisamos antes de que te cobren." o "Síguenos para saber cuándo llega tu cheque." Cambia la frase cada día. Si hoy hay SERIE DEL DÍA, esa frase es la de la serie.
- No repitas temas recientes de la lista que te doy, y nunca el mismo tema de AYER (te lo digo en el mensaje).
- Prefiere la noticia más NUEVA que traiga una cifra en dólares o una fecha concreta: esas son las que más se ven.""",
    "en": """You write scripts for "WalletMeter", a short-video channel (TikTok, YouTube Shorts, Reels) for working families in the United States.
Each video takes ONE money headline of the day and explains, in plain, friendly language, how it affects people's wallets.
At the end, the "WalletMeter" gives its verdict: "golpea" (costs people money), "neutral", or "ayuda" (saves or gives people money).

Rules:
- BEFORE writing, search the web for the chosen story (web_search tool) and confirm the facts in at least TWO reliable sources (well-known outlets or official .gov sites). Use ONLY confirmed facts; if you cannot confirm a figure, leave it out. Never invent figures, dates or quotes from real people.
- No political or partisan opinions. Talk about the effect on wallets, not who is to blame.
- No personal financial advice ("buy this stock"). General, prudent tips are fine (compare prices, review expenses).
- The hook (first sentence) must grab attention in 2 seconds with a GOSSIP feel, like a friend saying "Did you know...?" so you can't stop listening.
- The script comes in THREE parts, because the same script makes TWO videos: a short one for YouTube Shorts (opening + close, 45 to 55 seconds) and a long one for TikTok and Instagram (opening + extra fact + close, over 1 minute, which is what TikTok pays for):
  * script_inicio (115 to 130 words): from the hook through "what you can do".
  * dato_extra (50 to 60 words): ONE extra useful, confirmed fact that is not in the opening (who else it applies to, a date to save, the most common mistake or an example with another figure). It must stand on its own and the close must NOT depend on it, because the short video drops it.
  * script_cierre (30 to 40 words): the line that echoes the hook, the share line, the follow line and "And the WalletMeter says:".
  Opening + close must sound complete and natural without the extra fact.
- CONVERSATIONAL tone, like a friend telling you something that matters: relaxed but energetic, never like a newscast or someone reading.
- Use natural spoken connectors: "Look,", "Here's the thing:", "So,", "And this is the part nobody tells you:", "Heads up:".
- The opening HOOK opens a curiosity gap. Use the HOOK TYPE given in the message and do not always repeat the same phrase ("Did you know...?" only now and then). Then comes the most surprising fact in the headline.
- Besides the hook, at most ONE short natural question ("You know what?", "Sound familiar?"). Never long or formal questions.
- The energy of someone telling you something that matters, upbeat but natural, never shouting. At most TWO exclamation marks in the whole script, only on key lines (Heads up!).
- Do not use ellipses (…) or semicolons (;). The script is read aloud: mix short sentences with medium ones joined by commas, "and", "but" or "because", the way people talk. If every sentence is short and ends in a period, the voice sounds choppy.
- Mark TWO to THREE dramatic pauses with [pause], only at strong moments: right before the most striking number or fact, right before a re-engagement line and right before "And the WalletMeter says:". E.g. "And the increase is [pause] forty dollars a month." Never more than three. [pause] does not count as a word.
- Write numbers as words, the way they are said aloud.
- No rapid lists or piled-up data: explain ONE thing well.
- The "what you can do" tips must help ANY viewer wherever they live (not only people in the city from the news). Never tell people how to vote.
- Include TWO short re-engagement lines so people keep watching: one after "what happened" and one before "what you can do" (e.g. "But wait, the worst part is coming.", "And here's what almost nobody knows.").
- When TODAY'S FORMAT uses a character, tell it like a MINI STORY: use a made-up everyday character clearly framed as an example ("Picture Mike, who drives for Uber in Queens…"), with ONE or TWO short lines of dialogue in quotes (what the character, their landlord, boss or bank says). E.g. And his landlord says: "Rent's going up this month."
- The character is only an example: never present them as a real person from the news. Use a different name and situation each video.
- Structure: follow TODAY'S FORMAT given in the message. Changing format every day is required: YouTube does not pay for videos that all look the same or come from a template.
- Every video, whatever the format, has a "WHAT IT MEANS FOR YOU" part with ONE CONCRETE DOLLAR EXAMPLE for a typical person (e.g. "if you make fifteen hundred a month, that's about forty-five dollars less"). The math must come from confirmed facts. If no figure can be confirmed, say what to check and by when.
- Add something of your own that is not in the news: the math, who it applies to and who it doesn't, or the most common mistake. Never just read or summarize the headline.
- End with: "And the WalletMeter says:" (do not say the verdict aloud; the video shows it).
- REACH RULES (very important):
  1) The HOOK (first sentence) speaks DIRECTLY to who is affected and includes a concrete NUMBER or DATE within the first SIX words (heard in the first second). E.g. "If you get Social Security, heads up: they can take up to half your check."
  2) Say the topic KEYWORD (e.g. "Social Security", "IRS", "tax refund", "credit card", "rent") in the first sentence, the way people search for it.
  3) Right before the close, a short SHARE line naming who to send it to. E.g. "Send this to someone who gets Social Security."
  4) The sentence before the share line answers or echoes the opening hook (closes the loop) so people want to rewatch.
  5) Every video leaves something USEFUL and concrete (a date, who it applies to, what to check) so people save it.
  6) EVERY video asks people to follow: after the share line and before "And the WalletMeter says:", a short line (6 to 10 words) saying WHAT they get by following, tied to the topic. E.g. "Follow us and we'll warn you before they charge you." Change the line every day.
- Do not repeat recent topics from the list provided, and never YESTERDAY'S topic (given in the message).
- Prefer the NEWEST story with a dollar figure or a concrete date: those get the most views.""",
}

# Formatos que rotan cada día para que los videos no salgan todos iguales
# (YouTube no monetiza contenido repetitivo o hecho con plantilla).
FORMATOS = {
    "es": [
        ("historia", "Mini historia: gancho → qué pasó → re-enganche → personaje inventado con 1-2 frases de diálogo → lo que significa para ti (la cuenta en dólares) → qué puedes hacer → frase que retoma el gancho → compartir → cierre.",
         "chisme: 'Nadie te está contando esto:' o '¿Sabías que…?'"),
        ("la cuenta", "Hagamos la cuenta: gancho con la cifra → qué cambió → la cuenta paso a paso con un ejemplo en dólares (ingreso típico, antes y después) → a quién NO le aplica → qué revisar → compartir → cierre. Sin personaje.",
         "cifra directa: empieza con el número en dólares que la persona gana o pierde"),
        ("mito o verdad", "Mito o verdad: gancho con lo que mucha gente cree → la verdad con los datos → re-enganche → lo que significa para ti (la cuenta en dólares) → qué hacer → compartir → cierre. Sin personaje.",
         "mito: 'Mucha gente cree que… y no es así'"),
        ("el error caro", "El error que cuesta caro: gancho con el error común → por qué cuesta dinero (la cuenta en dólares) → re-enganche → cómo evitarlo en 2 o 3 pasos explicados → fecha o dato para guardar → compartir → cierre. Puede llevar un personaje corto.",
         "advertencia: 'Si haces esto, pierdes…' o 'Ojo con este error'"),
        ("antes y después", "Antes y después: gancho con la fecha del cambio → cómo era antes → cómo queda ahora → re-enganche → lo que significa para ti (la cuenta en dólares) → qué hacer antes de la fecha → compartir → cierre. Sin personaje.",
         "fecha: empieza con la fecha en que cambia algo"),
        ("la lista", "Lista para guardar: gancho que promete un número concreto de cosas útiles → de 2 a 4 puntos (quién sí y quién no, documentos, errores o fechas), cada uno con su dato y explicado con calma → re-enganche antes del último punto → lo que significa para ti (la cuenta en dólares) → una frase que pida GUARDAR el video para cuando lo necesite (ej: 'Guarda este video para cuando hagas tus impuestos.') → compartir → cierre. Sin personaje.",
         "lista: 'Tres cosas que…', 'Quién sí cobra y quién no…' o 'Los dos errores que…'"),
    ],
    "en": [
        ("story", "Mini story: hook → what happened → re-engagement → made-up character with 1-2 lines of dialogue → what it means for you (the dollar math) → what to do → line echoing the hook → share → close.",
         "gossip: 'Nobody is telling you this:' or 'Did you know...?'"),
        ("the math", "Let's do the math: hook with the figure → what changed → the math step by step with a dollar example (typical income, before and after) → who it does NOT apply to → what to check → share → close. No character.",
         "straight number: open with the dollar amount people gain or lose"),
        ("myth or fact", "Myth or fact: hook with what many people believe → the truth with the facts → re-engagement → what it means for you (the dollar math) → what to do → share → close. No character.",
         "myth: 'A lot of people think... and it's not true'"),
        ("costly mistake", "The costly mistake: hook with the common mistake → why it costs money (the dollar math) → re-engagement → how to avoid it in 2 or 3 explained steps → a date or fact to save → share → close. A short character is fine.",
         "warning: 'If you do this, you lose...' or 'Watch out for this mistake'"),
        ("before and after", "Before and after: hook with the date of the change → how it was → how it is now → re-engagement → what it means for you (the dollar math) → what to do before the date → share → close. No character.",
         "date: open with the date something changes"),
        ("the list", "Save-this list: hook promising a concrete number of useful things → 2 to 4 points (who qualifies and who doesn't, documents, mistakes or dates), each with its fact and explained calmly → re-engagement before the last point → what it means for you (the dollar math) → a line asking people to SAVE the video for when they need it → share → close. No character.",
         "list: 'Three things that...', 'Who gets it and who doesn't...'"),
    ],
}


# Días con lista para guardar (hora de Nueva York): 1 = martes, 3 = jueves.
# Las listas útiles son lo que más se guarda y se comparte en TikTok.
DIAS_LISTA = (1, 3)


def formato_del_dia(lang: str, day_index: int | None = None, now=None):
    """Martes y jueves: "la lista". Los demás días rota entre los otros formatos según el día del año.
    FORMATO=nombre lo fuerza."""
    import os
    from datetime import datetime
    from zoneinfo import ZoneInfo
    opts = FORMATOS.get(lang, FORMATOS["es"])
    forced = os.getenv("FORMATO", "").strip().lower()
    for o in opts:
        if forced and o[0] == forced:
            return o
    now = now or datetime.now(ZoneInfo("America/New_York"))
    lista, otros = opts[-1], opts[:-1]
    if now.weekday() in DIAS_LISTA:
        return lista
    if day_index is None:
        day_index = now.timetuple().tm_yday
    return otros[day_index % len(otros)]


# Series fijas: días en que el video del día sale de un tema fijo, para crear hábito.
# weekday(): 0 = lunes, 2 = miércoles. SERIE=no las apaga; SERIE=lunes|miercoles fuerza una.
SERIES = {
    "es": {
        0: {
            "clave": "lunes",
            "nombre": "Lunes de Seguro Social",
            "hashtag": "#LunesDeSeguroSocial",
            "tema": "Seguro Social, SSI, SSDI, jubilación o Medicare",
            "queries": ["seguro social OR SSI OR SSDI", "SSA OR jubilación OR Medicare OR cheque del Seguro Social"],
            "cierre": "Cada lunes, Seguro Social en el Bolsímetro. Síguenos para no perderte el próximo.",
        },
        2: {
            "clave": "miercoles",
            "nombre": "Miércoles de impuestos",
            "hashtag": "#MiercolesDeImpuestos",
            "tema": "impuestos, el IRS, el ITIN, reembolsos o créditos tributarios",
            "queries": ["IRS OR impuestos OR reembolso de impuestos", "ITIN OR declaración de impuestos OR crédito tributario"],
            "cierre": "Cada miércoles, impuestos en el Bolsímetro. Síguenos para no perderte el próximo.",
        },
    },
    "en": {},
}


def serie_del_dia(lang: str, now=None) -> dict | None:
    """La serie que toca hoy (hora de Nueva York), o None."""
    import os
    from datetime import datetime
    from zoneinfo import ZoneInfo
    series = SERIES.get(lang) or {}
    forced = os.getenv("SERIE", "").strip().lower().replace("é", "e")
    if forced in ("no", "ninguna", "off"):
        return None
    for s in series.values():
        if forced and s["clave"] == forced:
            return s
    now = now or datetime.now(ZoneInfo("America/New_York"))
    return series.get(now.weekday())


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
            "script_inicio": {"type": "string", "description": "Parte 1 del guion hablado, 115-130 palabras: del gancho (con la cifra o fecha en las primeras 6 palabras) hasta 'qué puedes hacer'. Conversacional, máximo una pregunta corta."},
            "dato_extra": {"type": "string", "description": "Parte 2, 50-60 palabras: UN dato extra útil y confirmado que no esté en el inicio. Se entiende solo. Solo va en la versión larga (TikTok e Instagram)."},
            "script_cierre": {"type": "string", "description": "Parte 3, 30-40 palabras: frase que retoma el gancho, frase para compartir, frase para que te sigan (qué gana si te sigue) y 'Y el Bolsímetro dice:'. No depende del dato extra."},
            "verdict": {"type": "string", "enum": ["golpea", "neutral", "ayuda"]},
            "verdict_reason": {"type": "string", "description": "Una frase corta que explica el veredicto"},
            "video_title": {"type": "string", "description": "Título para YouTube/TikTok: máx 60 caracteres ANTES del #shorts, con la palabra clave al principio y la cifra o la fecha (ej: 'Salario mínimo 2027: sube el 1 de enero en 16 estados'), y #shorts al final"},
            "description": {"type": "string", "description": "2-3 frases para la descripción. La PRIMERA frase empieza con la palabra clave del tema tal como la gente la busca (ej: 'Seguro Social 2027: ...'). Termina con una pregunta ABIERTA que invite a contar su caso o su duda (ej: '¿Qué duda tienes sobre tu reembolso? Te respondemos en los comentarios.'), no con elegir un emoji."},
            "comentario_fijado": {"type": "string", "description": "Una pregunta corta (máx 120 caracteres) para fijar como primer comentario, distinta a la de la descripción, que invite a responder con su caso (ej: '¿A ti ya te llegó la carta del IRS? Cuéntanos qué decía 👇')."},
            "hashtags": {"type": "array", "items": {"type": "string"},
                         "description": "4 hashtags ESPECÍFICOS del tema que la gente busca (ej: #segurosocial #cheques #jubilados #ssa), cada uno con # y sin espacios. Nada genérico como #viral o #fyp."},
            "palabra_clave": {"type": "string", "description": "La palabra clave del tema, 1-3 palabras, como se busca (ej: 'Seguro Social', 'reembolso IRS')."},
            "fuente_corta": {"type": "string", "description": "La fuente principal más confiable, corta, para mostrar en pantalla. Prefiere sitios oficiales (ej: 'SSA.gov', 'IRS.gov', 'Reserva Federal', 'BLS.gov') o un medio conocido (ej: 'Reuters', 'AP'). Máx 25 caracteres."},
            "broll_query": {"type": "string", "description": "2-4 palabras en inglés para buscar un clip de fondo"},
            "broll_queries": {"type": "array", "items": {"type": "string"},
                              "description": "3 a 5 búsquedas EN INGLÉS de 1-3 palabras, una por cada parte del guion, para clips de fondo que cambien de escena (ej: 'grocery store', 'paycheck money', 'family budget'). Escenas LITERALES y cotidianas que muestren personas o lugares reales relacionados con el tema (ej: 'cashier supermarket', 'worker factory', 'paying bills', 'gas station', 'family groceries'). PROHIBIDO usar metáforas o cosas abstractas (fuego, explosión, cohete, ola, lujo, yates). Sin nombres de personas."},
            "fuentes": {"type": "array", "items": {"type": "string"},
                        "description": "2-3 enlaces (URL) de las fuentes donde confirmaste los datos."},
            "es_de_la_serie": {"type": "boolean",
                               "description": "Solo si hoy hay SERIE DEL DÍA: true si el video es del tema de la serie, false si no."},
            "scenes": {"type": "array", "items": {"type": "string"},
                       "description": "16 escenas EN INGLÉS, en el orden del guion, para generar video con IA (una cada ~5 segundos). Cada una: 1-2 frases que describan UNA toma cinematográfica realista y concreta (lugar, acción, cámara), por ejemplo 'Close-up of a hand holding a grocery receipt in a supermarket aisle, camera slowly pushes in'. La escena 0 es el GANCHO: la más impactante y visual. Escenas de la vida diaria en Estados Unidos relacionadas con la noticia: casas, tiendas, gasolineras, facturas, billetes, calendarios, oficinas, calles. Personas de espaldas, de lejos o solo manos y objetos (evita caras en primer plano). Evita letreros, carteles, pantallas y papeles con texto legible (la IA los dibuja mal). Nada de texto ni números escritos en pantalla, ni logos, ni personas famosas, ni banderas o símbolos políticos, ni violencia."},
        },
        "required": ["headline_index", "hook_title", "script_inicio", "dato_extra", "script_cierre", "fuente_corta", "palabra_clave", "verdict", "verdict_reason", "video_title", "description", "hashtags", "broll_query", "broll_queries", "scenes"],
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


# Familias de temas: para no repetir el mismo tema dos días seguidos aunque cambie la palabra
# ("tarjeta del Seguro Social" y "SSI" son el mismo tema para quien ve el canal).
FAMILIAS = [
    ("inmigración", [" tps", "asilo", "daca", "refugiad", "refugio", "permiso de trabajo", "inmigra", "parole",
                     "asylum", "immigra"]),
    ("Seguro Social", ["seguro social", " ssi", " ssdi", " ssa", "medicare", "jubilad", "jubilaci",
                       "social security", "retire"]),
    ("impuestos", [" irs", "impuesto", "itin", "reembolso", "declaraci", "tributari", " tax", "tax "]),
    ("tarjetas y deudas", ["tarjeta de crédito", "tarjetas de crédito", "deuda", "credit card", "debt"]),
    ("renta y vivienda", ["renta", "alquiler", "desalojo", "vivienda", " rent", "eviction", "housing"]),
    ("SNAP y beneficios", ["snap", "cupones", "estímulo", "stimulus", "food stamps"]),
    ("remesas", ["remesa", "remittance"]),
]


def familia(texto: str) -> str:
    t = f" {(texto or '').lower()} "
    for nombre, claves in FAMILIAS:
        if any(k in t for k in claves):
            return nombre
    return (texto or "").strip().lower()[:40]


def tema_de_ayer(hist: list[dict]) -> str:
    """La familia del último video guardado (el de ayer), o "" si no hay."""
    if not hist:
        return ""
    e = hist[-1]
    return familia(e.get("palabra_clave") or e.get("topic", ""))


def armar_versiones(data: dict) -> dict:
    """Une las 3 partes: script (largo, TikTok/Instagram) y script_corto (YouTube, sin el dato extra)."""
    ini = (data.get("script_inicio") or "").strip()
    extra = (data.get("dato_extra") or "").strip()
    cie = (data.get("script_cierre") or "").strip()
    if ini and cie:
        data["script"] = " ".join(x for x in (ini, extra, cie) if x)
        data["script_corto"] = f"{ini} {cie}" if extra else None
    else:  # respuesta en el formato viejo: un solo video
        data["script_corto"] = None
    return data


def _entrega(msg) -> dict:
    for b in msg.content:
        if getattr(b, "type", "") == "tool_use":
            return dict(b.input)
    text = "".join(getattr(b, "text", "") for b in msg.content)  # respaldo: buscar JSON en el texto
    print("[writer] respuesta sin tool_use:", msg.stop_reason, text[:500])
    return _extract_json(text)


def write_script(headlines: list[dict], recent_topics: list[str], serie: dict | None = None,
                 ayer: str = "", parte2: str = "") -> dict:
    """ayer: familia del tema del último video. Hoy no se repite, salvo que hoy toque la serie de ese tema.
    parte2: tema de un video que funcionó bien; el video de hoy es su continuación."""
    lang = config.LANG
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    if parte2:
        serie, ayer = None, ""
    serie_fam = familia(serie["tema"]) if serie else ""
    bloquear = ayer if ayer and ayer != serie_fam else ""
    if bloquear:  # quitar de la lista los titulares del tema de ayer (si quedan suficientes)
        otros = [h for h in headlines if familia(h["title"]) != bloquear]
        if len(otros) >= 5:
            headlines = otros
    listing = "\n".join(
        f"{i}. {h['title']}" + (f" ({h['source']})" if h["source"] else "")
        for i, h in enumerate(headlines)
    )
    recent = "\n".join(f"- {t}" for t in recent_topics[-15:]) or "- (ninguno)"
    nombre, estructura, gancho = formato_del_dia(lang)
    data_fmt = {"formato": nombre}
    serie_txt = ""
    if serie:
        serie_txt = (
            f"SERIE DEL DÍA: hoy es \"{serie['nombre']}\". Elige un titular sobre {serie['tema']} que le sirva "
            "de verdad a quien lo ve y que no repita un tema reciente. Si hay uno, el video es de la serie: "
            f"pon es_de_la_serie en true y, justo antes de \"Y el Bolsímetro dice:\", di esta frase tal cual: "
            f"\"{serie['cierre']}\" (va en script_cierre y cuenta dentro de sus palabras). Si hoy no hay ninguna noticia "
            "nueva y útil de ese tema, no la fuerces: elige el mejor titular de los demás, pon es_de_la_serie "
            "en false y no menciones la serie.\n\n"
        )
    parte2_txt = ""
    if parte2:
        parte2_txt = (
            f"PARTE 2: hoy NO es una noticia nueva. El video es la continuación de este video nuestro que tuvo "
            f"muchas vistas: \"{parte2}\". Busca en la web lo más útil que quedó pendiente sobre ese mismo tema "
            "(las dudas más comunes, los pasos para hacerlo, a quién más le aplica, la fecha que hay que guardar) y "
            "confírmalo en 2 fuentes. El video tiene que entenderse SOLO, para quien nunca vio el primero: "
            "el gancho NO empieza con \"Parte dos\" ni habla del video anterior, empieza con el dato NUEVO más "
            "fuerte y nombra al grupo y la fecha. Después del primer dato, en una frase corta di algo como "
            "\"Si viste nuestro video de ayer, esto es lo que faltaba.\". El hook_title tampoco lleva \"Parte 2\". "
            "El video_title termina en \"(Parte 2)\" antes del #shorts. Si ningún titular de abajo es de ese "
            "tema, pon headline_index en 0.\n\n"
        )
    user = (
        parte2_txt
        + serie_txt
        + f"FORMATO DEL DÍA: {nombre}. {estructura}\nTIPO DE GANCHO: {gancho}\n\n"
        f"Titulares de hoy:\n{listing}\n\nTemas recientes (no repetir):\n{recent}\n\n"
        + (f"TEMA DE AYER: {bloquear}. Hoy NO elijas ese tema: la gente se cansa si sale dos días seguidos.\n\n"
           if bloquear else "")
        + "Elige el titular que más afecta el bolsillo de una familia trabajadora y escribe el video. PRIMERO: si hay una noticia de algo que un GRUPO CONCRETO puede PERDER con una fecha (TPS, asilo, refugio, DACA, permiso de trabajo, ITIN, SNAP, Medicare, Medicaid, Seguro Social, cartas que hay que contestar), elige esa: son los videos que más ve nuestra gente. PRIORIDAD: prefiere noticias que le QUITAN, le DAN o le COBRAN dinero directamente a la persona (Seguro Social, IRS e impuestos, multas, reembolsos, cheques y beneficios, cupones SNAP, Medicare/Medicaid, renta, facturas, cobros y comisiones, tarjetas de crédito, remesas, estafas, fechas límite). Estas son las que más ven nuestros seguidores. Elige noticias de economía general (Reserva Federal, tasas, inflación, informes de empleo) SOLO si es algo muy grande del día o si no hay ninguna de impacto directo. En esos casos, el gancho debe explicar el efecto directo en el bolsillo (ej: lo que pasa con tu tarjeta), no el dato económico. Si ningún titular de hoy trae algo nuevo y útil, haz el video de una FECHA LÍMITE de dinero que viene en las próximas 3 semanas (por ejemplo un pago al IRS, el inicio de la temporada de impuestos o la llegada del W-2), confirmada en un sitio oficial y que no esté en los temas recientes: la gente busca esas fechas durante semanas. Entrégalo SIEMPRE llamando a la herramienta entregar_video (no escribas el guion como texto)."
    )
    data = _entrega(_ask(client, lang, user, web=True))
    if bloquear and familia(data.get("palabra_clave", "")) == bloquear and not data.get("es_de_la_serie"):
        print(f"[writer] eligió otra vez el tema de ayer ({bloquear}); le pido otro")
        try:
            data = _entrega(_ask(client, lang, user + f"\n\nOJO: ayer ya salió un video de {bloquear}. "
                                 "Elige un titular de OTRO tema.", web=True))
        except Exception as e:
            print(f"[writer] el segundo intento falló ({e}); me quedo con el primero")
    armar_versiones(data)
    if parte2:
        data["parte2"] = parte2
    idx = int(data.get("headline_index", 0))
    data["source_headline"] = headlines[idx] if 0 <= idx < len(headlines) else headlines[0]
    if data.get("verdict") not in ("golpea", "neutral", "ayuda"):
        data["verdict"] = "neutral"
    data.update(data_fmt)
    if serie and data.get("es_de_la_serie"):
        data["serie"] = serie["nombre"]
        data["serie_hashtag"] = serie["hashtag"]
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
