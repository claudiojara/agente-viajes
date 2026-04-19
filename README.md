# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y
  **effort=high**.
- Descubre ofertas con **web_search** (server-side de Anthropic) restringido a
  dominios de agencias (Falabella, Despegar, Atrápalo, Turavión, Cocoa, Travel
  Security, CVC, Booking, TripAdvisor).
- Lee el contenido real de cada URL candidata con **web_fetch** (server-side,
  sin claves extra). Si web_fetch falla o una página bloquea bots, usa
  **Firecrawl** como fallback client-side (opcional).
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en
  CLP/USD, qué incluye, URL real y ventana de fechas concreta en los próximos
  2-6 meses.
- Justifica cada destino con atracciones aptas para el niño de 9 y la niña de
  14.
- **Streaming** para evitar timeouts en runs largos.
- Guarda el informe final en `propuesta_viajes.md`.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
# Opcional (fallback cuando web_fetch no puede leer una URL):
export FIRECRAWL_API_KEY="fc-..."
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

El informe final queda en `propuesta_viajes.md` junto al stdout.

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en
  `agente_viajes.py`.
- **Dominios permitidos**: editar `ALLOWED_DOMAINS` (afecta tanto a
  `web_search` como a `web_fetch`).
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` / `web_fetch`
  si quieres más iteraciones (cuesta más tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (≈60% del
  costo).
