# Bolsímetro / WalletMeter — bot de videos

Cada mañana el bot:
1. Busca las noticias de dinero del día (Google News).
2. Claude elige la que más afecta el bolsillo y escribe el guion, con el veredicto del medidor: 🔴 te golpea · 🟡 neutral · 🟢 te ayuda.
3. Genera la voz: tu voz clonada (ElevenLabs) o, mientras tanto, una voz de prueba gratis.
4. Arma el video vertical 1080×1920 con la plantilla y los subtítulos.
5. Te lo manda a Telegram, junto con el título, la descripción y los hashtags listos para copiar.

## Secrets de GitHub (Settings → Secrets and variables → Actions)

| Secret | Obligatorio | Dónde sale |
|---|---|---|
| `ANTHROPIC_API_KEY` | ✅ | Claude Console → Claves |
| `TELEGRAM_BOT_TOKEN` | ✅ | @BotFather (bot @bolsimetro_studio_bot) |
| `TELEGRAM_CHAT_ID` | ✅ | Corre el workflow "Obtener mi Chat ID de Telegram" |
| `ELEVENLABS_API_KEY` | Después | ElevenLabs → Profile → API Keys |
| `ELEVENLABS_VOICE_ID` | Después | ElevenLabs → Voices → tu voz → ID |
| `PEXELS_API_KEY` | Opcional | pexels.com/api (clips de fondo gratis) |
| `YOUTUBE_API_KEY` | Para el informe semanal | Google Cloud → YouTube Data API v3 (gratis, pasos abajo) |

## Uso
- **Automático:** todos los días a las ~6:47 a.m. (hora de Nueva York).
- **Manual:** pestaña Actions → "Video diario" → Run workflow (`es` = Bolsímetro, `en` = WalletMeter).

Contenido hecho con ayuda de IA: activa la etiqueta de "contenido IA" al publicar. Solo informativo, no es asesoría financiera.

## Cambios para crecer y monetizar (diciembre 2026)
- **Formatos que rotan:** cada día el guion usa un formato distinto (historia, la cuenta, mito o verdad, el error caro, antes y después) y un tipo de gancho distinto. Todos llevan "lo que significa para ti" con una cuenta en dólares. YouTube no paga videos que se ven todos iguales. Para forzar uno: variable `FORMATO` (ej. `la cuenta`).
- **Aviso de 1 minuto:** si el video sale de menos de 61 segundos, Telegram te avisa (TikTok solo paga videos de más de 1 minuto).
- **Video largo de los viernes** (`python -m bot.semanal`, workflow "Video semanal"): resumen horizontal de 7 a 9 minutos con los temas de la semana, capítulos, miniatura y clips de stock (sin escenas de IA, así no gasta en Replicate). Llega a Telegram con una vista previa y botones; si tocas Publicar, va **solo a YouTube**. Los videos largos suman las horas vistas que pide YouTube para pagar; los Shorts no.
- Gasta voz de ElevenLabs: unos 7,500 caracteres por video largo.

## Voz con ritmo de video viral (diciembre 2026)
- Ya no se agregan silencios después de cada frase (eso hacía que la voz se sintiera cortada). `VOICE_PAUSE` los vuelve a poner si algún día los quieres.
- Las pausas largas se acortan a 0.22 s como máximo y la voz arranca en el segundo 0 (`VOICE_MAX_GAP`). En el video largo de los viernes, 0.35 s.
- Voz un poco más rápida (`VOICE_SPEED` 1.05) y más pareja (`VOICE_STABILITY` 0.45, `VOICE_STYLE` 0.35, `VOICE_SIMILARITY` 0.80).
- Procesado tipo locución (quita retumbe, suaviza las "s", empareja el volumen, da presencia) y volumen final a -14 LUFS, el estándar de las redes.
- La música baja cuando hablas y ya no sube en cada pausita.
- Los guiones piden frases que fluyan (no todas cortitas) y máximo dos exclamaciones; el guion viene en tres partes (inicio, dato extra y cierre).

## Voz más natural: respiro, pausas y tono (diciembre 2026)
- Al terminar cada frase la voz respira 0.36 s (`VOICE_SENTENCE_GAP`); antes todas las pausas se recortaban a 0.22 s y la voz saltaba de frase en frase sin aire. Dentro de la frase sigue el ritmo rápido (0.22 s). En el video largo, 0.5 s.
- El guion marca 2 o 3 pausas dramáticas con `[pausa]` (antes de la cifra fuerte, del re-enganche y del veredicto). Esas pausas (0.5 s, `VOICE_PAUSE_MARK`) no se recortan y no salen en los subtítulos.
- Video largo: cada parte se genera sabiendo lo que se dijo antes y después, así el tono no se reinicia en cada capítulo.
- Modelo de voz: **Eleven v4** por defecto (más expresivo, elegido en la muestra del 21 dic; no tiene control de velocidad). Si v4 falla, el bot usa v2 solo y te avisa. Para volver a v2: `VOICE_MODEL=eleven_multilingual_v2`.
- **Muestra para comparar** (workflow "Muestra de voz"): manda a Telegram 3 audios del mismo texto (antes, nuevo v2, nuevo v4). Gasta unos 750 caracteres.

## Series fijas (lunes y miércoles)

- **Lunes de Seguro Social** y **Miércoles de impuestos**: esos días el bot busca primero noticias de ese tema y, si hay una útil, el video es de la serie. Dice la frase de la serie antes del veredicto, suma el hashtag de la serie y una línea en la descripción.
- Si ese día no hay una noticia nueva y útil del tema, no la fuerza: hace el video normal y te avisa en Telegram.
- El día se cuenta en hora de Nueva York. Para apagar las series, pon la variable `SERIE=no`; para forzar una, `SERIE=lunes` o `SERIE=miercoles`.

## Dos versiones de cada video (desde el 21 dic)
- Del mismo guion y la misma voz salen dos videos: el **largo** (inicio + dato extra + cierre, más de 1 minuto) va a **TikTok e Instagram**, porque TikTok solo paga videos de más de 1 minuto; el **corto** (sin el dato extra, unos 45-55 segundos) va a **YouTube Shorts**.
- La voz se pide una sola vez: el corto es el mismo audio con el dato extra recortado, así que no gasta más caracteres de ElevenLabs.
- Si un día no se puede separar el dato extra, el bot avisa por Telegram y el mismo video va a las 3 redes, como antes.
- El bot no repite el tema de ayer (ej: Seguro Social dos días seguidos), salvo el lunes y el miércoles de las series.

## Informe semanal de vistas (lunes 8 a.m.)
- Cada lunes a las 8 a.m. de Nueva York el workflow **Informe semanal de vistas** te manda a Telegram: suscriptores de hoy y cuántos subieron, los Shorts de los últimos 7 días del mejor al peor (🟢 ganador = más que el promedio, 🔴 flojo = menos de la mitad), el video largo, los videos viejos que más vistas sumaron y el avance hacia las metas del 18 de enero.
- Solo lee números públicos de YouTube. TikTok e Instagram se siguen revisando a mano.
- Guarda los números en `data/vistas_youtube.json` para comparar con la semana siguiente.
- Probar sin internet: `python -m bot.informe --prueba`.

### Sacar la clave de YouTube (una sola vez, en la computadora)
1. Abre console.cloud.google.com con tu cuenta de Google.
2. Arriba, toca **Select a project** → **New project** → ponle de nombre `bolsimetro` → **Create**. Si Google te pide aceptar sus términos, eso lo haces tú.
3. En el buscador de arriba escribe `YouTube Data API v3`, ábrela y toca **Enable**.
4. Menú de la izquierda: **APIs & Services** → **Credentials** → **Create credentials** → **API key**. Copia la clave.
5. Toca **Edit API key** (o el nombre de la clave) → en **API restrictions** elige **Restrict key** → marca **YouTube Data API v3** → **Save**.
6. En GitHub, en este repositorio: **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Name: `YOUTUBE_API_KEY`, Secret: pega la clave → **Add secret**.
7. Para probarlo ya: **Actions** → **Informe semanal de vistas** → **Run workflow**. El informe llega a tu Telegram en un minuto.
- Es gratis: usa unas 10 unidades de las 10,000 diarias que da Google.

## Más seguidores y más compartidos (desde el 26 dic)
Cambios sacados de revisar los videos que más gustan en TikTok y YouTube con nuestros mismos temas.
- **Pedir que te sigan en todos los videos:** el cierre dice qué gana la persona si te sigue, y al final sale el botón "SÍGUENOS @bolsimetro".
- **Título fijo arriba:** después del titular grande, el título del video queda arriba todo el tiempo.
- **Listas para guardar (martes y jueves):** formato "la lista" (quién sí y quién no, 3 errores, etc.) que pide guardar el video.
- **Pregunta abierta y comentario para fijar:** la descripción termina con una pregunta para que la gente cuente su caso, y en Telegram llega un comentario listo para fijar.
- **Parte 2:** después de publicar llega el botón "➕ Hacer parte 2". También se puede pedir desde Actions → Video diario → Run workflow, escribiendo el tema en el campo "parte2". Cuesta lo mismo que un video diario.
- **Fechas que vienen:** si no hay noticia útil, el video puede ser de una fecha límite de las próximas 3 semanas.
- **Semana de prueba:** hasta el 1 de enero de 2027 la versión larga también va a YouTube. Para volver antes a la corta, crea la variable `YT_LARGO_HASTA` con el valor `no`.
