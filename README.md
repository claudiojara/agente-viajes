# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y
  `effort="high"`.
- Herramientas server-side de Anthropic: **web_search** (descubre ofertas) y
  **web_fetch** (lee las páginas concretas sin scraping extra).
- **Firecrawl** queda como *fallback opcional* para páginas con JS pesado. Si
  no configuras `FIRECRAWL_API_KEY`, el agente funciona igual usando solo
  `web_fetch`.
- Restringe la búsqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrápalo, Turavión, Cocoa, Travel Security) más CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP y
  USD, qué incluye, URL real y ventana de fechas concreta en los próximos 2-6
  meses.
- Justifica cada destino con atracciones específicas aptas para el niño de 9 y
  la niña de 14.
- Guarda la propuesta final en `propuesta_viaje.md`.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
# opcional — solo si quieres el fallback de scraping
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

El resultado queda también en `propuesta_viaje.md` en el directorio actual.

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos**: editar `ALLOWED_DOMAINS` en `agente_viajes.py`
  (aplica a `web_search` y `web_fetch`).
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` / `web_fetch`
  si quieres más iteraciones (cuesta más tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (≈60% del costo).
- **Effort**: bajar a `"medium"` para respuesta más rápida; subir a `"xhigh"`
  para investigación más profunda (solo Opus 4.7).
