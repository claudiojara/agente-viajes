# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo**
  (`display: summarized`) y `effort: high`, en modo **streaming** para mostrar
  razonamiento y respuesta en vivo.
- Usa la herramienta server-side **web_search** (Anthropic) para descubrir
  ofertas y un tool client-side **firecrawl_scrape** para extraer precio,
  fechas y contenido real de cada URL candidata.
- Aplica **prompt caching** sobre el system prompt y la definición de tools
  (estáticos a lo largo del loop agéntico) — cada iteración posterior lee
  desde cache a ~10% del costo normal.
- Restringe la búsqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrápalo, Turavión, Cocoa, Travel Security) más CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.
- Justifica cada destino con atracciones aptas para el niño de 9 y la niña de 14.
- **Guarda el reporte final** como `propuesta_viajes_YYYYMMDD_HHMMSS.md` en el
  directorio actual.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."   # opcional; sin esto firecrawl_scrape falla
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
