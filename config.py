from pathlib import Path

# ── Base de datos ──────────────────────────────────────────────────────────────
DB_PATH = Path.home() / ".gastos_bot" / "gastos.db"

# ── Categorías de gasto ────────────────────────────────────────────────────────
CATEGORIAS = [
    "Alimentación", "Transporte", "Vivienda", "Salud", "Educación",
    "Servicios", "Entretenimiento", "Compras", "Suscripciones",
    "Impuestos", "Viajes", "Otros",
]

CATEGORIAS_EMOJI = {
    "Alimentación":   "🍽️",
    "Transporte":     "🚗",
    "Vivienda":       "🏠",
    "Salud":          "💊",
    "Educación":      "📚",
    "Servicios":      "💡",
    "Entretenimiento":"🎬",
    "Compras":        "🛍️",
    "Suscripciones":  "🔄",
    "Impuestos":      "🧾",
    "Viajes":         "✈️",
    "Otros":          "📦",
}

# ── Etiquetas secundarias ──────────────────────────────────────────────────────
ETIQUETAS = [
    "Personal", "Familiar", "Trabajo", "Reembolsable", "Recurrente",
    "Extraordinario", "Emergencia", "Inversión", "Ocio",
]

# ── Monedas ────────────────────────────────────────────────────────────────────
MONEDA_DEFAULT = "PEN"
SIMBOLO = {"PEN": "S/", "USD": "$", "EUR": "€"}

# ── Umbrales ───────────────────────────────────────────────────────────────────
UMBRAL_ALERTA_DEFAULT = 0.80      # 80% del presupuesto → alerta
CONFIANZA_MINIMA      = 0.65      # debajo de esto se pide confirmación manual
MONTO_ALTO_FACTOR     = 3.0       # x veces el promedio → anomalía
