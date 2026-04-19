# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo
  (summarized)** y las herramientas **web_search** (server-side, dominios
  restringidos) y **firecrawl_scrape** (client-side) para leer ofertas reales.
- Aplica **prompt caching** al system prompt + tools: la segunda iteración del
  bucle en adelante cuesta ~10% del precio en el prefijo.
- Restringe la búsqueda a agencias chilenas (Falabella, Despegar, Atrápalo,
  Turavión, Cocoa, Travel Security) más CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.
- Justifica cada destino con atracciones aptas para el niño de 9 y la niña de 14.
- Guarda el informe final en `propuesta_YYYYMMDD_HHMM.md`.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."   # https://firecrawl.dev
```

Sin `FIRECRAWL_API_KEY` el agente sigue corriendo, pero cada `firecrawl_scrape`
devuelve error y el TOP 3 quedará con menos precios confirmados.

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

Cada corrida imprime en consola el razonamiento resumido, las tool calls y el
uso de tokens (incluyendo `cache_read` para verificar que el caching funciona),
y al final escribe `propuesta_YYYYMMDD_HHMM.md` con el TOP 3.

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos para búsqueda**: editar `allowed_domains` en `TOOLS`.
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` si quieres más
  consultas (cuesta más tokens).
- **Modelo**: cambiar `claude-opus-4-7` a `claude-sonnet-4-6` si quieres
  abaratar (≈60% del costo, algo menos de razonamiento en casos ambiguos).
- **Iteraciones del bucle**: `max_iteraciones` en `buscar_paquetes` (default 15).
