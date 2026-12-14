"""Handlers del bot de Telegram."""
from __future__ import annotations

import io
from datetime import date, timedelta

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

import analytics
import db
import gemini_client
from config import CATEGORIAS, CATEGORIAS_EMOJI, ETIQUETAS, SIMBOLO


# ── Textos de ayuda ────────────────────────────────────────────────────────────

_HELP = """
👋 *Asistente de Gastos Personal*

Envíame una foto de tu boleta, factura, ticket o voucher y la registro automáticamente.

*Consultas en lenguaje natural:*
Escríbeme lo que necesitas saber, por ejemplo:
• "¿Cuánto gasté hoy?"
• "Gastos de esta semana"
• "Resumen del mes"
• "¿Cuánto en Alimentación?"
• "Top comercios del mes"

*Comandos:*
/hoy — Resumen de hoy
/semana — Resumen de la semana
/mes — Resumen del mes
/presupuestos — Ver presupuestos activos
/presupuesto [Categoría] [monto] — Fijar presupuesto mensual
  _Ejemplo: /presupuesto Alimentación 800_
/ayuda — Esta ayuda
"""


# ── Comandos básicos ───────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(_HELP, parse_mode=ParseMode.MARKDOWN)


async def cmd_hoy(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    start, end = analytics.rango_hoy()
    texto = analytics.formato_resumen(f"Hoy — {date.today().strftime('%d/%m/%Y')}", start, end)
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_semana(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    start, end = analytics.rango_semana()
    inicio = date.fromisoformat(start).strftime("%d/%m")
    fin = date.fromisoformat(end).strftime("%d/%m")
    texto = analytics.formato_resumen(f"Esta semana ({inicio} – {fin})", start, end)
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_mes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    start, end = analytics.rango_mes()
    mes = date.today().strftime("%B %Y")
    texto = analytics.formato_resumen(f"Mes de {mes}", start, end)
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_presupuestos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    budgets = db.get_budgets()
    if not budgets:
        await update.message.reply_text(
            "No tienes presupuestos configurados.\n"
            "Usa: `/presupuesto Alimentación 800` para crear uno.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    start_mes, end_mes = analytics.rango_mes()
    start_sem, end_sem = analytics.rango_semana()
    lines = ["💼 *Presupuestos activos:*\n"]
    for p in budgets:
        start = start_mes if p["periodo"] == "mensual" else start_sem
        end = end_mes if p["periodo"] == "mensual" else end_sem
        gastado = db.get_total(start, end, p["categoria"])
        pct = (gastado / p["monto"] * 100) if p["monto"] else 0
        estado = "🚨" if pct >= 100 else ("⚠️" if pct >= p["umbral_alerta"] * 100 else "✅")
        emoji = CATEGORIAS_EMOJI.get(p["categoria"], "📦")
        lines.append(
            f"{estado} {emoji} *{p['categoria']}* ({p['periodo']})\n"
            f"   S/ {gastado:,.2f} / S/ {p['monto']:,.2f} ({pct:.0f}%)"
        )

    await update.message.reply_text("\n\n".join(lines), parse_mode=ParseMode.MARKDOWN)


async def cmd_presupuesto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args
    if len(args) < 2:
        await update.message.reply_text(
            "Uso: `/presupuesto Categoría monto`\nEjemplo: `/presupuesto Alimentación 800`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    # Last arg is the amount, everything before is the category
    try:
        monto = float(args[-1])
    except ValueError:
        await update.message.reply_text("❌ El monto debe ser un número. Ej: `/presupuesto Alimentación 800`")
        return

    categoria = " ".join(args[:-1])
    # Find closest matching category
    match = next((c for c in CATEGORIAS if c.lower() == categoria.lower()), None)
    if not match:
        cats_list = "\n".join(f"• {c}" for c in CATEGORIAS)
        await update.message.reply_text(
            f"❌ Categoría no reconocida: *{categoria}*\n\nCategorías disponibles:\n{cats_list}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    db.set_budget(match, "mensual", monto)
    await update.message.reply_text(
        f"✅ Presupuesto configurado:\n{CATEGORIAS_EMOJI.get(match,'📦')} *{match}*: S/ {monto:,.2f} mensual",
        parse_mode=ParseMode.MARKDOWN,
    )


# ── Procesamiento de fotos / documentos ───────────────────────────────────────

async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = await update.message.reply_text("🔍 Analizando comprobante...")

    # Get highest resolution photo
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    buf = io.BytesIO()
    await file.download_to_memory(buf)
    image_bytes = buf.getvalue()

    await _process_image(update, context, image_bytes, msg)


async def on_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    doc = update.message.document
    if not doc.mime_type or not doc.mime_type.startswith("image/"):
        await update.message.reply_text("📎 Solo proceso imágenes (JPG, PNG, WEBP). Para PDFs, envía como foto.")
        return

    msg = await update.message.reply_text("🔍 Analizando comprobante...")
    file = await context.bot.get_file(doc.file_id)
    buf = io.BytesIO()
    await file.download_to_memory(buf)
    image_bytes = buf.getvalue()

    await _process_image(update, context, image_bytes, msg)


async def _process_image(update, context, image_bytes: bytes, status_msg) -> None:
    h = db.image_hash(image_bytes)

    # Duplicate detection
    if db.hash_exists(h):
        await status_msg.edit_text("⚠️ *Este comprobante ya fue registrado anteriormente.*", parse_mode=ParseMode.MARKDOWN)
        return

    # OCR via Gemini
    await status_msg.edit_text("🧠 Extrayendo datos con IA...")
    data = gemini_client.parse_receipt(image_bytes)

    if "error" in data:
        if data["error"] == "no_es_comprobante":
            await status_msg.edit_text("❌ La imagen no parece ser un comprobante de pago.")
        else:
            await status_msg.edit_text(f"❌ Error al procesar la imagen: {data['error']}")
        return

    if not data.get("monto_total"):
        await status_msg.edit_text(
            "❌ No pude leer el monto total. Por favor registra este gasto manualmente:\n"
            "Escribe: `monto Categoría descripción`\nEjemplo: `45.50 Alimentación Almuerzo`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    # Determine category
    categoria_conocida = db.get_merchant_category(data.get("comercio") or "")
    if categoria_conocida:
        categoria = categoria_conocida
    else:
        categoria = gemini_client.suggest_category(
            data.get("comercio"),
            data.get("items", []),
            data.get("tipo_documento"),
        )

    # Build expense dict
    expense = {
        "fecha":            data.get("fecha") or date.today().isoformat(),
        "comercio":         data.get("comercio"),
        "monto":            data["monto_total"],
        "moneda":           data.get("moneda", "PEN"),
        "impuesto":         data.get("impuesto"),
        "metodo_pago":      data.get("metodo_pago"),
        "tipo_documento":   data.get("tipo_documento"),
        "numero_documento": data.get("numero_documento"),
        "categoria":        categoria,
        "etiquetas":        analytics.sugerir_etiquetas({**data, "monto": data["monto_total"], "categoria": categoria}),
        "imagen_hash":      h,
        "datos_raw":        data,
    }

    # Store in user_data while waiting for confirmation
    context.user_data["pending_expense"] = expense
    context.user_data["image_bytes"] = image_bytes

    # Build confirmation message
    confianza = data.get("confianza", 0)
    confianza_icon = "🟢" if confianza >= 0.8 else ("🟡" if confianza >= 0.5 else "🔴")

    sym = SIMBOLO.get(expense["moneda"], "S/")
    fecha_fmt = _fmt_fecha(expense["fecha"])
    etiquetas_str = ", ".join(expense["etiquetas"])
    emoji_cat = CATEGORIAS_EMOJI.get(categoria, "📦")

    texto = (
        f"📋 *Datos extraídos* {confianza_icon}\n\n"
        f"🏪 *Comercio:* {expense['comercio'] or '—'}\n"
        f"📅 *Fecha:* {fecha_fmt}\n"
        f"💰 *Monto:* {sym} {expense['monto']:,.2f}\n"
    )
    if expense.get("impuesto"):
        texto += f"🧮 *IGV:* {sym} {expense['impuesto']:,.2f}\n"
    if expense.get("metodo_pago"):
        texto += f"💳 *Pago:* {expense['metodo_pago'].title()}\n"
    texto += (
        f"{emoji_cat} *Categoría:* {categoria}\n"
        f"🔖 *Etiquetas:* {etiquetas_str}\n"
    )
    if confianza < 0.65:
        texto += "\n⚠️ _Confianza baja — verifica los datos antes de confirmar._"

    keyboard = _confirmation_keyboard()
    await status_msg.edit_text(texto, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)


# ── Texto libre (consultas NL + entrada manual) ────────────────────────────────

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text.strip()

    # Check if it's a manual expense entry: "monto Categoría descripción"
    parts = text.split(None, 2)
    try:
        monto = float(parts[0].replace(",", ".").replace("S/", "").replace("s/", "").strip())
        if monto > 0 and len(parts) >= 2:
            categoria_raw = parts[1]
            match = next((c for c in CATEGORIAS if c.lower() == categoria_raw.lower()), None)
            if match:
                expense = {
                    "fecha": date.today().isoformat(),
                    "comercio": None,
                    "monto": monto,
                    "categoria": match,
                    "descripcion": parts[2] if len(parts) > 2 else None,
                    "etiquetas": ["Personal"],
                }
                context.user_data["pending_expense"] = expense
                sym = SIMBOLO.get("PEN", "S/")
                emoji = CATEGORIAS_EMOJI.get(match, "📦")
                texto = (
                    f"📝 *Entrada manual*\n\n"
                    f"💰 *Monto:* {sym} {monto:,.2f}\n"
                    f"{emoji} *Categoría:* {match}\n"
                )
                if expense.get("descripcion"):
                    texto += f"📌 *Descripción:* {expense['descripcion']}\n"
                await update.message.reply_text(
                    texto, parse_mode=ParseMode.MARKDOWN, reply_markup=_confirmation_keyboard()
                )
                return
    except (ValueError, IndexError):
        pass

    # Natural language query via Gemini
    await update.message.chat.send_action("typing")
    contexto = analytics.contexto_para_gemini(text)
    respuesta = gemini_client.answer_query(text, contexto)
    await update.message.reply_text(respuesta, parse_mode=ParseMode.MARKDOWN)


# ── Callbacks de botones inline ────────────────────────────────────────────────

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "confirm":
        await _do_confirm(query, context)
    elif data == "cancel":
        context.user_data.pop("pending_expense", None)
        context.user_data.pop("image_bytes", None)
        await query.edit_message_text("❌ Gasto cancelado.")
    elif data == "edit_cat":
        await query.edit_message_text(
            "¿Cuál es la categoría correcta?",
            reply_markup=_category_keyboard(),
        )
    elif data.startswith("cat:"):
        cat = data[4:]
        expense = context.user_data.get("pending_expense", {})
        if expense and cat in CATEGORIAS:
            original_cat = expense.get("categoria")
            expense["categoria"] = cat
            expense["etiquetas"] = analytics.sugerir_etiquetas(expense)
            context.user_data["pending_expense"] = expense
            # Save correction if merchant is known
            if expense.get("comercio") and original_cat and original_cat != cat:
                db.save_correction(expense["comercio"], original_cat, cat)
            # Re-show confirmation
            sym = SIMBOLO.get(expense.get("moneda", "PEN"), "S/")
            emoji = CATEGORIAS_EMOJI.get(cat, "📦")
            await query.edit_message_text(
                f"📋 *Confirmación actualizada*\n\n"
                f"🏪 *Comercio:* {expense.get('comercio') or '—'}\n"
                f"💰 *Monto:* {sym} {expense['monto']:,.2f}\n"
                f"{emoji} *Categoría:* {cat}\n"
                f"🔖 *Etiquetas:* {', '.join(expense['etiquetas'])}",
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=_confirmation_keyboard(),
            )


async def _do_confirm(query, context) -> None:
    expense = context.user_data.pop("pending_expense", None)
    context.user_data.pop("image_bytes", None)

    if not expense:
        await query.edit_message_text("❌ No hay gasto pendiente de confirmar.")
        return

    gasto_id = db.save_expense(expense)

    sym = SIMBOLO.get(expense.get("moneda", "PEN"), "S/")
    emoji = CATEGORIAS_EMOJI.get(expense["categoria"], "📦")
    texto = (
        f"✅ *Gasto #{gasto_id} registrado*\n\n"
        f"💰 {sym} {expense['monto']:,.2f} · {emoji} {expense['categoria']}"
    )

    # Budget alerts
    alerta = analytics.alertas_presupuesto(expense["categoria"], expense["monto"])
    if alerta:
        texto += f"\n\n{alerta}"

    # Anomaly warnings
    advertencias = analytics.detectar_anomalias(expense)
    for w in advertencias:
        texto += f"\n{w}"

    await query.edit_message_text(texto, parse_mode=ParseMode.MARKDOWN)


# ── Teclados inline ────────────────────────────────────────────────────────────

def _confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Confirmar", callback_data="confirm"),
            InlineKeyboardButton("✏️ Categoría", callback_data="edit_cat"),
            InlineKeyboardButton("❌ Cancelar",  callback_data="cancel"),
        ]
    ])


def _category_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for i, cat in enumerate(CATEGORIAS):
        emoji = CATEGORIAS_EMOJI.get(cat, "📦")
        row.append(InlineKeyboardButton(f"{emoji} {cat}", callback_data=f"cat:{cat}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


# ── Utilidades ─────────────────────────────────────────────────────────────────

def _fmt_fecha(fecha_iso: str) -> str:
    try:
        d = date.fromisoformat(fecha_iso)
        return d.strftime("%d/%m/%Y")
    except Exception:
        return fecha_iso
