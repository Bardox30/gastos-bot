# GastosBot

Bot de Telegram para registrar gastos personales a partir de fotos de boletas y
facturas: lee el comprobante con IA, propone categoría y etiquetas, y lleva
presupuestos, reportes y alertas en SQLite.

> **En desarrollo.** La lectura de boletas usa hoy la API de Gemini, que quedó sin
> cuota en el proyecto de Google usado. El siguiente paso es migrarla a un modelo de
> visión local con [Ollama](https://ollama.com) (moondream). El registro manual,
> los reportes y los presupuestos no dependen de la IA.

## Funciones

- **Foto de boleta → registro**: fecha, comercio, monto, IGV y método de pago, con
  botones para confirmar o corregir. Si la confianza es baja (< 65 %), pide confirmación.
- **Duplicados**: detecta la misma imagen por SHA-256.
- **Aprende**: recuerda comercios frecuentes y las correcciones de categoría.
- **Etiquetas automáticas**: tipo de documento, monto alto, comercio recurrente.
- **Entrada manual**: `45.50 Alimentación Almuerzo`.
- **Consultas en lenguaje natural** por texto.
- **Reportes** con distribución por categoría y comercios principales.
- **Presupuestos** mensuales por categoría con alerta al 80 %.
- **Anomalías**: avisa si un gasto supera 3 veces el promedio de 30 días de su categoría.

12 categorías (Alimentación, Transporte, Vivienda, Salud, Educación, Servicios,
Entretenimiento, Compras, Suscripciones, Impuestos, Viajes, Otros) y 9 etiquetas.
Moneda por defecto: soles (PEN).

## Comandos

| Comando | Qué hace |
|---|---|
| `/start`, `/ayuda` | Ayuda |
| `/hoy`, `/semana`, `/mes` | Resumen del período |
| `/presupuestos` | Estado de los presupuestos |
| `/presupuesto Alimentación 800` | Fija un presupuesto mensual |

## Instalación

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # TELEGRAM_TOKEN (de @BotFather) y GEMINI_API_KEY
.venv/bin/python main.py
```

La base de datos se crea en `~/.gastos_bot/gastos.db`.

## Estructura

| Archivo | Responsabilidad |
|---|---|
| `main.py` | Arranque y registro de comandos y mensajes |
| `handlers.py` | Lógica de Telegram: fotos, texto, botones |
| `gemini_client.py` | Cliente de IA para leer boletas y responder consultas |
| `analytics.py` | Reportes, alertas de presupuesto, anomalías y etiquetas |
| `db.py` | SQLite: gastos, comercios, correcciones y presupuestos |
| `config.py` | Categorías, etiquetas y umbrales |

## Licencia

[MIT](LICENSE)
