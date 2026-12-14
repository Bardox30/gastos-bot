"""Reportes, resúmenes, alertas de presupuesto y detección de anomalías."""
from __future__ import annotations

from datetime import date, timedelta

import db
from config import CATEGORIAS_EMOJI, MONTO_ALTO_FACTOR, SIMBOLO


# ── Rangos de fechas ───────────────────────────────────────────────────────────

def rango_hoy() -> tuple[str, str]:
    hoy = date.today().isoformat()
    return hoy, hoy


def rango_semana() -> tuple[str, str]:
    hoy = date.today()
    inicio = hoy - timedelta(days=hoy.weekday())
    return inicio.isoformat(), hoy.isoformat()


def rango_mes() -> tuple[str, str]:
    hoy = date.today()
    return hoy.replace(day=1).isoformat(), hoy.isoformat()


def rango_anio() -> tuple[str, str]:
    hoy = date.today()
    return hoy.replace(month=1, day=1).isoformat(), hoy.isoformat()


# ── Formateo de reportes ───────────────────────────────────────────────────────

def formato_resumen(titulo: str, start: str, end: str) -> str:
    total = db.get_total(start, end)
    cats = db.get_category_totals(start, end)
    merchants = db.get_top_merchants(start, end, n=3)
    n_gastos = db.get_expense_count(start, end)

    if not cats:
        return f"📊 *{titulo}*\n\nNo hay gastos registrados en este período."

    sym = "S/"
    lines = [
        f"📊 *{titulo}*",
        f"💰 Total: {sym} {total:,.2f}  |  {n_gastos} gasto{'s' if n_gastos != 1 else ''}",
        "",
        "*Distribución por categoría:*",
    ]

    for cat, data in cats.items():
        pct = (data["total"] / total * 100) if total else 0
        emoji = CATEGORIAS_EMOJI.get(cat, "📦")
        filled = round(pct / 10)
        bar = "█" * filled + "░" * (10 - filled)
        lines.append(f"{emoji} {cat}: {sym} {data['total']:,.2f} ({pct:.0f}%)")

    if merchants:
        lines.append("")
        lines.append("*Top comercios:*")
        for i, m in enumerate(merchants, 1):
            nombre = m["comercio"] or "Desconocido"
            lines.append(f"{i}. {nombre} — {sym} {m['total']:,.2f} ({m['visitas']} visita{'s' if m['visitas']!=1 else ''})")

    return "\n".join(lines)


def formato_gastos_lista(expenses: list[dict], titulo: str) -> str:
    if not expenses:
        return f"No hay gastos en {titulo}."

    sym = "S/"
    lines = [f"📋 *{titulo}* ({len(expenses)} registros)\n"]
    for g in expenses[:20]:  # máx 20 en el mensaje
        emoji = CATEGORIAS_EMOJI.get(g["categoria"], "📦")
        nombre = g["comercio"] or "Sin comercio"
        fecha = g["fecha"][5:]  # MM-DD
        lines.append(f"{emoji} {fecha} · *{nombre}* · {sym} {g['monto']:,.2f}")

    if len(expenses) > 20:
        lines.append(f"\n_...y {len(expenses)-20} más_")

    total = sum(g["monto"] for g in expenses)
    lines.append(f"\n💰 *Total: {sym} {total:,.2f}*")
    return "\n".join(lines)


def contexto_para_gemini(mensaje: str) -> str:
    """Construye un resumen de datos relevantes para enviar a Gemini como contexto."""
    hoy = date.today()
    start_mes, end_mes = rango_mes()
    start_sem, end_sem = rango_semana()

    total_mes = db.get_total(start_mes, end_mes)
    total_sem = db.get_total(start_sem, end_sem)
    total_hoy = db.get_total(*rango_hoy())
    cats_mes = db.get_category_totals(start_mes, end_mes)
    top_com = db.get_top_merchants(start_mes, end_mes, n=5)
    presupuestos = db.get_budgets()

    ctx_parts = [
        f"Fecha actual: {hoy.strftime('%d/%m/%Y')} ({hoy.strftime('%A')})",
        f"Gasto de hoy: S/ {total_hoy:,.2f}",
        f"Gasto de esta semana: S/ {total_sem:,.2f}",
        f"Gasto del mes ({hoy.strftime('%B')}): S/ {total_mes:,.2f}",
        "",
        "Gastos por categoría este mes:",
    ]
    for cat, data in cats_mes.items():
        pct = (data["total"] / total_mes * 100) if total_mes else 0
        ctx_parts.append(f"  - {cat}: S/ {data['total']:,.2f} ({pct:.0f}%, {data['n']} gastos)")

    if top_com:
        ctx_parts.append("\nComercio más frecuentes este mes:")
        for m in top_com:
            ctx_parts.append(f"  - {m['comercio']}: S/ {m['total']:,.2f} ({m['visitas']} visitas)")

    if presupuestos:
        ctx_parts.append("\nPresupuestos configurados:")
        for p in presupuestos:
            gastado = db.get_total(start_mes if p["periodo"] == "mensual" else start_sem,
                                   end_mes, p["categoria"])
            pct = (gastado / p["monto"] * 100) if p["monto"] else 0
            ctx_parts.append(
                f"  - {p['categoria']} ({p['periodo']}): "
                f"S/ {gastado:,.2f} / S/ {p['monto']:,.2f} ({pct:.0f}%)"
            )

    return "\n".join(ctx_parts)


# ── Alertas de presupuesto ─────────────────────────────────────────────────────

def alertas_presupuesto(categoria: str, monto_nuevo: float) -> str | None:
    """Retorna mensaje de alerta si se supera un umbral de presupuesto."""
    presupuestos = db.get_budgets()
    mensajes: list[str] = []

    for p in presupuestos:
        if p["categoria"] != categoria:
            continue

        if p["periodo"] == "mensual":
            start, end = rango_mes()
        elif p["periodo"] == "semanal":
            start, end = rango_semana()
        elif p["periodo"] == "diario":
            start, end = rango_hoy()
        else:
            continue

        gastado = db.get_total(start, end, categoria) + monto_nuevo
        pct = gastado / p["monto"] if p["monto"] else 0

        if pct >= 1.0:
            mensajes.append(
                f"🚨 *Presupuesto de {categoria} SUPERADO*\n"
                f"Límite: S/ {p['monto']:,.2f} | Gastado: S/ {gastado:,.2f} ({pct*100:.0f}%)"
            )
        elif pct >= p["umbral_alerta"]:
            restante = p["monto"] - gastado
            mensajes.append(
                f"⚠️ *{categoria} al {pct*100:.0f}% del presupuesto {p['periodo']}*\n"
                f"Restante: S/ {restante:,.2f} de S/ {p['monto']:,.2f}"
            )

    return "\n\n".join(mensajes) if mensajes else None


# ── Detección de anomalías ─────────────────────────────────────────────────────

def detectar_anomalias(expense: dict) -> list[str]:
    advertencias: list[str] = []

    # Duplicado
    if expense.get("imagen_hash") and db.hash_exists(expense["imagen_hash"]):
        advertencias.append("⚠️ *Este comprobante ya fue registrado anteriormente.*")

    # Monto inusualmente alto
    avg, n = db.get_category_avg_30d(expense["categoria"])
    if n >= 5 and avg > 0 and expense["monto"] > avg * MONTO_ALTO_FACTOR:
        advertencias.append(
            f"💡 Monto alto para {expense['categoria']} "
            f"(promedio 30d: S/ {avg:,.2f})"
        )

    return advertencias


# ── Etiquetas automáticas ──────────────────────────────────────────────────────

def sugerir_etiquetas(expense: dict) -> list[str]:
    etiquetas: list[str] = ["Personal"]

    tipo = (expense.get("tipo_documento") or "").lower()
    if tipo == "factura":
        etiquetas = ["Trabajo"]

    monto = expense.get("monto", 0)
    if monto > 500:
        if "Extraordinario" not in etiquetas:
            etiquetas.append("Extraordinario")

    # Detectar si el comercio es frecuente (recurrente)
    comercio = expense.get("comercio")
    if comercio:
        with db._conn() as c:
            row = c.execute("SELECT veces FROM comercios WHERE nombre=?", (comercio,)).fetchone()
            if row and row[0] >= 3:
                etiquetas.append("Recurrente")

    return list(dict.fromkeys(etiquetas))  # deduplicate preserving order
