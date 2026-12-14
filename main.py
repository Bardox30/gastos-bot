"""Punto de entrada del bot de Telegram para gestión de gastos."""
import logging
import os

from dotenv import load_dotenv
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

import db
from handlers import (
    cmd_mes,
    cmd_presupuesto,
    cmd_presupuestos,
    cmd_semana,
    cmd_start,
    cmd_hoy,
    on_callback,
    on_document,
    on_photo,
    on_text,
)

load_dotenv()

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)


def main() -> None:
    token = os.getenv("TELEGRAM_TOKEN")
    if not token:
        raise RuntimeError("Falta TELEGRAM_TOKEN en el archivo .env")

    db.init_db()

    app = Application.builder().token(token).build()

    # Comandos
    app.add_handler(CommandHandler(["start", "ayuda", "help"], cmd_start))
    app.add_handler(CommandHandler("hoy",         cmd_hoy))
    app.add_handler(CommandHandler("semana",       cmd_semana))
    app.add_handler(CommandHandler("mes",          cmd_mes))
    app.add_handler(CommandHandler("presupuestos", cmd_presupuestos))
    app.add_handler(CommandHandler("presupuesto",  cmd_presupuesto))

    # Fotos y documentos
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.Document.IMAGE, on_document))

    # Texto libre (consultas NL + entrada manual)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    # Botones inline
    app.add_handler(CallbackQueryHandler(on_callback))

    print("✅ Bot iniciado. Esperando mensajes...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
