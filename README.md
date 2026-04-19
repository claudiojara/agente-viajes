# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y las
  herramientas server-side **web_search** y **web_fetch** para leer ofertas
  reales en tiempo real.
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
- **Dominios permitidos para búsqueda**: editar `allowed_domains` en la lista de
  `tools` (web_search).
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` (cuesta más
  tokens) si quieres más iteraciones.
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (≈60% del costo).

## Integración con Claude Code

El repo incluye:

- `.claude/skills/travel-agent/SKILL.md` — skill invocable que documenta cómo
  y cuándo correr el agente.
- `.claude/commands/viajes.md` — slash command `/viajes [filtro]` que dispara
  la búsqueda desde Claude Code.
- `.mcp.json.example` — plantilla para habilitar Firecrawl MCP y Playwright MCP
  (útil cuando Falabella bloquea scraping estático). Cópialo a `.mcp.json`:

```bash
cp .mcp.json.example .mcp.json
export FIRECRAWL_API_KEY="fc-..."
```

Con Firecrawl MCP activo, Claude Code puede leer páginas de ofertas sin que
`agente_viajes.py` llame a la API HTTP — útil para exploración interactiva.
