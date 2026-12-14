# GastosBot (Joel)

Contexto para retomar este proyecto con Claude Code. Léelo al inicio de cada sesión.

## Reglas de trabajo con Joel

- Responder siempre en español, con explicaciones breves y un ejemplo concreto por opción.
- Pedir permiso antes de cualquier cambio o edición. Actualizar `CHANGELOG.md` al
  terminar cada cambio.
- No afirmar que algo funciona sin ejecutarlo (con el bot real en Telegram).
- Repositorio PÚBLICO: `TELEGRAM_TOKEN` y `GEMINI_API_KEY` solo en `.env`, nunca en
  código, documentación ni notas.

## Estado (14/12/2026)

- Código completo (jun. 2026), sin pruebas automatizadas. NO funcional de punta a punta:
  la API key de Gemini es de un proyecto de Google sin facturación (cuota 0).
- Decisión de Joel: IA 100 % local con Ollama, no APIs de pago.
- `google-generativeai` está descontinuada; no vale la pena actualizarla si se migra.
- Python 3.14 con venv en `.venv/`; base de datos en `~/.gastos_bot/gastos.db`.

## Migración pendiente: Gemini → Ollama

1. Instalar Ollama (requiere sudo: Joel lo corre en su terminal) y `ollama serve`.
2. Modelos: `ollama pull moondream` (visión, ~1.7 GB, mínimo 8 GB de RAM; alternativa
   `llava:7b`, ~4 GB) y `ollama pull llama3.2:3b` para consultas de texto.
3. Reescribir `gemini_client.py` (renombrarlo, p. ej. `ia_client.py`) con llamadas HTTP
   a `http://localhost:11434/api/generate` (imagen en base64 + prompt), conservando
   las mismas funciones públicas para no tocar `handlers.py`.
4. Quitar `google-generativeai` de `requirements.txt` y `GEMINI_API_KEY` de `.env.example`.
5. Agregar pruebas: al menos `db.py` y `analytics.py` (no dependen de Telegram ni de IA).
