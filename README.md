# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y la
  herramienta server-side **web_search** para descubrir ofertas reales en
  tiempo real.
- Usa **Firecrawl** (`/scrape`) para leer las páginas de ofertas concretas y
  extraer precio, fechas, hotel y qué incluye en markdown limpio.
- Restringe la búsqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrápalo, Turavión, Cocoa, Travel Security) más CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.
- Justifica cada destino con atracciones aptas para el niño de 9 y la niña de 14.
- Soporta salida en **Markdown** (default) o **JSON estructurado** (`--json`).

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."   # https://firecrawl.dev
```

## Uso

Con el prompt por defecto (familia desde Santiago, ~4 días, Brasil/Argentina):

```bash
python agente_viajes.py
```

Con flags estructurados:

```bash
python agente_viajes.py --destino "Brasil" --mes "julio 2026" --presupuesto 2500000
python agente_viajes.py --destino "Bariloche vs Buenos Aires vs Río"
python agente_viajes.py --json --salida top3.json
```

Con una pregunta totalmente libre:

```bash
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil para julio"
```

### Flags disponibles

| Flag                | Uso                                                                 |
| ------------------- | ------------------------------------------------------------------- |
| `--destino`         | Limita el destino (país, ciudad o comparación).                     |
| `--mes`             | Preferencia de mes/fechas de salida.                                |
| `--presupuesto`     | Tope total familia de 4 en CLP (entero, p.ej. `2500000`).           |
| `--json`            | Fuerza salida final como JSON estructurado con campos fijos.        |
| `--salida FILE`     | Guarda el resultado final en un archivo además del log en stderr.   |
| `--modelo`          | Cambia el modelo Claude (default `claude-opus-4-7`).                |
| `--max-iteraciones` | Tope del bucle agéntico (default 15).                               |

### Esquema JSON (cuando se usa `--json`)

```json
{
  "generated_at": "YYYY-MM-DD",
  "family": {"adults": 2, "children": [{"age": 9}, {"age": 14}]},
  "top3": [
    {
      "rank": 1,
      "destination": "Ciudad, País",
      "hotel": "Nombre real",
      "nights": 3,
      "dates_window": "YYYY-MM-DD a YYYY-MM-DD",
      "price_total_clp": 1234567,
      "price_total_usd": 1234,
      "includes": ["..."],
      "excludes": ["..."],
      "kid_friendly_highlights": ["..."],
      "source_url": "https://...",
      "source_site": "viajes.falabella.com",
      "confidence": "alta|media|baja",
      "notes": "..."
    }
  ],
  "caveats": "..."
}
```

## Ajustes

- **Perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos para búsqueda**: editar `allowed_domains` en `TOOLS`.
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` si quieres más
  iteraciones (cuesta más tokens).
- **Modelo**: `--modelo claude-sonnet-4-6` si quieres abaratar (~60% del costo).

## Notas sobre MCP y skills

Este agente usa directamente la API de Anthropic con tools server-side
(`web_search`) y client-side (`firecrawl_scrape`) — no requiere un servidor MCP
aparte. Si quisieras exponerlo a Claude Desktop / Claude Code como MCP, podrías
envolver `buscar_paquetes` en un servidor MCP stdio (paquete
`mcp` de PyPI) y registrar la herramienta `buscar_paquetes_familia`. No se
incluye por defecto para mantener el código simple.
