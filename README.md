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

## Uso
- **Automático:** todos los días a las ~6:47 a.m. (hora de Nueva York).
- **Manual:** pestaña Actions → "Video diario" → Run workflow (`es` = Bolsímetro, `en` = WalletMeter).

Contenido hecho con ayuda de IA: activa la etiqueta de "contenido IA" al publicar. Solo informativo, no es asesoría financiera.
