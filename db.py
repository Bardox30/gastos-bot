"""Todas las operaciones sobre la base de datos SQLite."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, timedelta

from config import DB_PATH


# ── Conexión ───────────────────────────────────────────────────────────────────

def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init_db() -> None:
    with _conn() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS gastos (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha            TEXT    NOT NULL,
                comercio         TEXT,
                monto            REAL    NOT NULL,
                moneda           TEXT    DEFAULT 'PEN',
                impuesto         REAL,
                metodo_pago      TEXT,
                categoria        TEXT    NOT NULL,
                etiquetas        TEXT    DEFAULT '[]',
                descripcion      TEXT,
                tipo_documento   TEXT,
                numero_documento TEXT,
                imagen_hash      TEXT,
                datos_raw        TEXT,
                created_at       TEXT    DEFAULT (datetime('now','localtime'))
            );

            CREATE TABLE IF NOT EXISTS comercios (
                nombre             TEXT PRIMARY KEY,
                categoria_frecuente TEXT,
                veces              INTEGER DEFAULT 1,
                ultima_fecha       TEXT,
                etiquetas_freq     TEXT DEFAULT '[]'
            );

            CREATE TABLE IF NOT EXISTS correcciones (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                comercio          TEXT,
                categoria_original TEXT,
                categoria_correcta TEXT,
                created_at        TEXT DEFAULT (datetime('now','localtime'))
            );

            CREATE TABLE IF NOT EXISTS presupuestos (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                categoria     TEXT NOT NULL,
                periodo       TEXT NOT NULL DEFAULT 'mensual',
                monto         REAL NOT NULL,
                umbral_alerta REAL DEFAULT 0.8,
                activo        INTEGER DEFAULT 1,
                UNIQUE(categoria, periodo)
            );

            CREATE INDEX IF NOT EXISTS idx_g_fecha     ON gastos(fecha);
            CREATE INDEX IF NOT EXISTS idx_g_categoria ON gastos(categoria);
            CREATE INDEX IF NOT EXISTS idx_g_comercio  ON gastos(comercio);
            CREATE INDEX IF NOT EXISTS idx_g_hash      ON gastos(imagen_hash);
        """)


# ── Helpers ────────────────────────────────────────────────────────────────────

def image_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_exists(h: str) -> bool:
    with _conn() as c:
        row = c.execute("SELECT id FROM gastos WHERE imagen_hash = ?", (h,)).fetchone()
        return row is not None


# ── Gastos ─────────────────────────────────────────────────────────────────────

def save_expense(data: dict) -> int:
    with _conn() as c:
        cur = c.execute(
            """INSERT INTO gastos
               (fecha, comercio, monto, moneda, impuesto, metodo_pago,
                categoria, etiquetas, descripcion, tipo_documento,
                numero_documento, imagen_hash, datos_raw)
               VALUES (:fecha,:comercio,:monto,:moneda,:impuesto,:metodo_pago,
                       :categoria,:etiquetas,:descripcion,:tipo_documento,
                       :numero_documento,:imagen_hash,:datos_raw)""",
            {
                "fecha":            data.get("fecha", date.today().isoformat()),
                "comercio":         data.get("comercio"),
                "monto":            data["monto"],
                "moneda":           data.get("moneda", "PEN"),
                "impuesto":         data.get("impuesto"),
                "metodo_pago":      data.get("metodo_pago"),
                "categoria":        data["categoria"],
                "etiquetas":        json.dumps(data.get("etiquetas", ["Personal"]), ensure_ascii=False),
                "descripcion":      data.get("descripcion"),
                "tipo_documento":   data.get("tipo_documento"),
                "numero_documento": data.get("numero_documento"),
                "imagen_hash":      data.get("imagen_hash"),
                "datos_raw":        json.dumps(data.get("datos_raw", {}), ensure_ascii=False),
            },
        )
    _update_merchant(data.get("comercio"), data["categoria"], data.get("etiquetas", []))
    return cur.lastrowid


def get_expenses(
    start: str,
    end: str,
    categoria: str | None = None,
    comercio: str | None = None,
    etiqueta: str | None = None,
) -> list[dict]:
    sql = "SELECT * FROM gastos WHERE fecha BETWEEN ? AND ?"
    params: list = [start, end]
    if categoria:
        sql += " AND categoria = ?"
        params.append(categoria)
    if comercio:
        sql += " AND LOWER(comercio) LIKE ?"
        params.append(f"%{comercio.lower()}%")
    if etiqueta:
        sql += f" AND etiquetas LIKE ?"
        params.append(f'%"{etiqueta}"%')
    sql += " ORDER BY fecha DESC, created_at DESC"
    with _conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def get_total(start: str, end: str, categoria: str | None = None) -> float:
    sql = "SELECT COALESCE(SUM(monto),0) FROM gastos WHERE fecha BETWEEN ? AND ?"
    params: list = [start, end]
    if categoria:
        sql += " AND categoria = ?"
        params.append(categoria)
    with _conn() as c:
        return c.execute(sql, params).fetchone()[0]


def get_category_totals(start: str, end: str) -> dict[str, dict]:
    with _conn() as c:
        rows = c.execute(
            """SELECT categoria, SUM(monto) AS total, COUNT(*) AS n
               FROM gastos WHERE fecha BETWEEN ? AND ?
               GROUP BY categoria ORDER BY total DESC""",
            (start, end),
        ).fetchall()
    return {r["categoria"]: {"total": r["total"], "n": r["n"]} for r in rows}


def get_top_merchants(start: str, end: str, n: int = 5) -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            """SELECT comercio, SUM(monto) AS total, COUNT(*) AS visitas
               FROM gastos WHERE fecha BETWEEN ? AND ? AND comercio IS NOT NULL
               GROUP BY comercio ORDER BY total DESC LIMIT ?""",
            (start, end, n),
        ).fetchall()
    return [dict(r) for r in rows]


def get_expense_count(start: str, end: str, categoria: str | None = None) -> int:
    sql = "SELECT COUNT(*) FROM gastos WHERE fecha BETWEEN ? AND ?"
    params: list = [start, end]
    if categoria:
        sql += " AND categoria = ?"
        params.append(categoria)
    with _conn() as c:
        return c.execute(sql, params).fetchone()[0]


def get_category_avg_30d(categoria: str) -> tuple[float, int]:
    """Returns (average_amount, count) for the last 30 days."""
    today = date.today()
    start = (today - timedelta(days=30)).isoformat()
    end = today.isoformat()
    with _conn() as c:
        row = c.execute(
            "SELECT COALESCE(AVG(monto),0), COUNT(*) FROM gastos WHERE fecha BETWEEN ? AND ? AND categoria = ?",
            (start, end, categoria),
        ).fetchone()
    return row[0], row[1]


# ── Aprendizaje de comercios ───────────────────────────────────────────────────

def _update_merchant(nombre: str | None, categoria: str, etiquetas: list) -> None:
    if not nombre:
        return
    with _conn() as c:
        existing = c.execute("SELECT * FROM comercios WHERE nombre = ?", (nombre,)).fetchone()
        if existing:
            c.execute(
                "UPDATE comercios SET veces=veces+1, ultima_fecha=?, categoria_frecuente=? WHERE nombre=?",
                (date.today().isoformat(), categoria, nombre),
            )
        else:
            c.execute(
                "INSERT INTO comercios (nombre, categoria_frecuente, ultima_fecha, etiquetas_freq) VALUES (?,?,?,?)",
                (nombre, categoria, date.today().isoformat(), json.dumps(etiquetas, ensure_ascii=False)),
            )


def get_merchant_category(nombre: str) -> str | None:
    with _conn() as c:
        # User corrections take priority
        row = c.execute(
            "SELECT categoria_correcta FROM correcciones WHERE comercio=? ORDER BY created_at DESC LIMIT 1",
            (nombre,),
        ).fetchone()
        if row:
            return row[0]
        row = c.execute(
            "SELECT categoria_frecuente FROM comercios WHERE nombre=?", (nombre,)
        ).fetchone()
        return row[0] if row else None


def save_correction(comercio: str, cat_original: str, cat_correcta: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO correcciones (comercio, categoria_original, categoria_correcta) VALUES (?,?,?)",
            (comercio, cat_original, cat_correcta),
        )
        c.execute(
            """INSERT INTO comercios (nombre, categoria_frecuente, ultima_fecha)
               VALUES (?,?,?)
               ON CONFLICT(nombre) DO UPDATE SET categoria_frecuente=excluded.categoria_frecuente""",
            (comercio, cat_correcta, date.today().isoformat()),
        )


# ── Presupuestos ───────────────────────────────────────────────────────────────

def set_budget(categoria: str, periodo: str, monto: float, umbral: float = 0.8) -> None:
    with _conn() as c:
        c.execute(
            """INSERT INTO presupuestos (categoria, periodo, monto, umbral_alerta)
               VALUES (?,?,?,?)
               ON CONFLICT(categoria, periodo) DO UPDATE SET monto=excluded.monto, umbral_alerta=excluded.umbral_alerta""",
            (categoria, periodo, monto, umbral),
        )


def delete_budget(categoria: str, periodo: str) -> bool:
    with _conn() as c:
        n = c.execute(
            "DELETE FROM presupuestos WHERE categoria=? AND periodo=?", (categoria, periodo)
        ).rowcount
    return n > 0


def get_budgets() -> list[dict]:
    with _conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM presupuestos WHERE activo=1").fetchall()]
