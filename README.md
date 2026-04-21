# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y
  `effort: "xhigh"` (recomendado para uso agéntico en Opus 4.7).
- Herramientas server-side de Anthropic — no requiere API keys adicionales:
  - `web_search_20260209` descubre ofertas en dominios permitidos.
  - `web_fetch_20260209` lee las páginas concretas para extraer precio, fechas
    y hotel. Ambas incluyen dynamic filtering.
- Streaming para outputs largos y para evitar timeouts HTTP.
- Restringe la búsqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrápalo, Turavión, Cocoa, Travel Security) más CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.
- Justifica cada destino con atracciones aptas para el niño de 9 y la niña de 14.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
```

Solo necesitas `ANTHROPIC_API_KEY`. Las herramientas de web search y web fetch
corren server-side en Anthropic — no requieren cuentas ni keys extra.

## Uso

Con el prompt por defecto (familia desde Santiago, ~4 días, Brasil/Argentina):

```bash
python agente_viajes.py
```

Con una pregunta personalizada:

```bash
python agente_viajes.py "Busca solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Río, 4 días"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
```

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos**: editar `DOMINIOS_PERMITIDOS` (se aplica a `web_search`
  y `web_fetch` por consistencia).
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` y `web_fetch`
  (cuesta más tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar; en ese caso también
  baja `effort` a `medium` o `high` (Sonnet 4.6 no soporta `xhigh` ni `max`).
- **Effort**: `xhigh` es el recomendado en Opus 4.7 para agentic; baja a `high`
  si quieres menos tokens, sube a `max` solo cuando la calidad importe más que
  el costo.
