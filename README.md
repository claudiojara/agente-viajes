# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo**
  (`thinking: {type: "adaptive"}`) y `effort: "xhigh"` para reasoning agéntico
  de alta calidad.
- Usa las herramientas server-side nativas de Anthropic **web_search** y
  **web_fetch** (ambas `_20260209`, con filtrado dinámico) para descubrir y
  leer ofertas reales en tiempo real. Sin dependencias externas.
- Opcional: si hay `FIRECRAWL_API_KEY` en el entorno, registra
  `firecrawl_scrape` como fallback para páginas pesadas en JS.
- Restringe la búsqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrápalo, Turavión, Cocoa, Travel Security) más CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.
- Justifica cada destino con atracciones aptas para el niño de 9 y la niña de 14.
- Usa **prompt caching** (`cache_control: ephemeral`) sobre system + tools, así
  cada iteración del bucle agéntico reutiliza el prefijo cacheado.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
# opcional:
# export FIRECRAWL_API_KEY="fc-..."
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
- **Dominios permitidos para búsqueda y fetch**: editar `DOMINIOS_OFERTAS`.
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` o `web_fetch`
  (cuesta más tokens) si quieres más iteraciones.
- **Modelo**: cambiar a `claude-sonnet-4-6` si quieres abaratar (≈60% del costo),
  aunque Opus 4.7 tiende a dar TOP 3 más aterrizados.
- **Effort**: `xhigh` es el default recomendado para Opus 4.7 agéntico. Bajar a
  `high` o `medium` reduce costo a cambio de respuestas más concisas.
