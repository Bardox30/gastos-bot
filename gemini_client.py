"""Cliente Gemini para OCR de boletas y consultas en lenguaje natural."""
from __future__ import annotations

import io
import json
import os
import re

import PIL.Image
import google.generativeai as genai

from config import CATEGORIAS

genai.configure(api_key=os.getenv("GEMINI_API_KEY", ""))
_model = genai.GenerativeModel("gemini-2.0-flash")

# ── Prompts ────────────────────────────────────────────────────────────────────

_RECEIPT_PROMPT = """
Analiza esta imagen de comprobante de pago (boleta, factura, ticket, voucher o recibo).
Extrae los datos y responde ÚNICAMENTE con un objeto JSON con esta estructura exacta:

{
  "fecha": "YYYY-MM-DD",
  "comercio": "nombre del establecimiento tal como aparece en el documento",
  "monto_total": 45.50,
  "moneda": "PEN",
  "impuesto": 7.26,
  "metodo_pago": "efectivo|tarjeta|yape|plin|transferencia|otro|null",
  "tipo_documento": "boleta|factura|ticket|voucher|recibo|otro",
  "numero_documento": "B001-00123 o null",
  "items": [{"descripcion": "Producto X", "precio": 10.00}],
  "confianza": 0.95,
  "notas": "observación relevante o null"
}

Reglas:
- Si no puedes leer un campo con certeza, usa null (no inventes datos).
- La moneda por defecto es PEN (soles peruanos) si no se especifica.
- El monto_total debe ser el total final pagado (incluido impuesto si aplica).
- La confianza es entre 0 y 1 (qué tan seguro estás de la extracción).
- Si la imagen NO es un comprobante de pago, responde: {"error": "no_es_comprobante"}
- Responde SOLO el JSON, sin texto adicional ni bloques de código.
"""

_CATEGORY_PROMPT = """
Clasifica este gasto en UNA de las siguientes categorías.
Comercio: {comercio}
Ítems: {items}
Tipo de documento: {tipo}

Categorías disponibles: {categorias}

Responde ÚNICAMENTE con el nombre exacto de la categoría (sin explicación, sin puntuación).
"""

_QUERY_PROMPT = """
Eres un asistente financiero personal que habla español. El usuario lleva sus gastos en soles peruanos (S/).
Responde de forma concisa, amigable y útil. No uses términos técnicos innecesarios.

Datos financieros del usuario para responder su consulta:
{contexto}

Consulta del usuario: {mensaje}

Responde directamente a la consulta usando los datos proporcionados.
Si los datos no son suficientes para responder, dilo con amabilidad.
"""


# ── Funciones públicas ─────────────────────────────────────────────────────────

def parse_receipt(image_bytes: bytes) -> dict:
    """Extrae datos estructurados de la imagen de una boleta."""
    try:
        img = PIL.Image.open(io.BytesIO(image_bytes))
        response = _model.generate_content([_RECEIPT_PROMPT, img])
        return _extract_json(response.text)
    except Exception as exc:
        return {"error": str(exc)}


def suggest_category(comercio: str | None, items: list, tipo: str | None = None) -> str:
    """Sugiere la categoría más apropiada para un gasto."""
    try:
        items_str = ", ".join(i.get("descripcion", "") for i in items[:5]) if items else "sin detalle"
        prompt = _CATEGORY_PROMPT.format(
            comercio=comercio or "desconocido",
            items=items_str,
            tipo=tipo or "comprobante",
            categorias=", ".join(CATEGORIAS),
        )
        response = _model.generate_content(prompt)
        cat = response.text.strip().strip(".")
        return cat if cat in CATEGORIAS else "Otros"
    except Exception:
        return "Otros"


def answer_query(mensaje: str, contexto: str) -> str:
    """Responde una consulta de lenguaje natural usando datos del usuario."""
    try:
        prompt = _QUERY_PROMPT.format(contexto=contexto, mensaje=mensaje)
        response = _model.generate_content(prompt)
        return response.text.strip()
    except Exception as exc:
        return f"No pude procesar tu consulta: {exc}"


# ── Helpers ────────────────────────────────────────────────────────────────────

def _extract_json(text: str) -> dict:
    """Extrae JSON de la respuesta de Gemini (maneja bloques markdown)."""
    # Quitar bloques ```json ... ```
    text = re.sub(r"```(?:json)?\s*", "", text).replace("```", "")

    # Buscar el objeto JSON
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"No se encontró JSON en la respuesta: {text[:200]}")
    return json.loads(match.group(0))
