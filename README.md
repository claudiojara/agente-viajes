# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (resto de Sudamérica como alternativa) pensadas para una familia con
2 adultos, un niño de 9 y una niña de 14. Prioriza **Falabella Viajes** y
competidores directos chilenos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **adaptive thinking** y dos
  herramientas server-side de Anthropic:
  - `web_search_20260209` — descubre ofertas en dominios chilenos permitidos.
  - `web_fetch_20260209` — lee cada página de oferta para sacar precio,
    fechas, hotel y qué incluye.
- Dominios priorizados: Falabella Viajes, Despegar, Atrápalo, Turavión, Cocoa,
  Travel Security, CVC (Brasil), Booking y TripAdvisor.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en
  CLP/USD, qué incluye, URL real y ventana de fechas concreta en los próximos
  2-6 meses, justificado con atracciones aptas para el niño de 9 y la
  adolescente de 14.
- Transmite la respuesta en streaming y guarda el reporte final en
  `propuesta_viajes.md`.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
```

Solo se necesita `ANTHROPIC_API_KEY`. `web_search` y `web_fetch` corren en la
infraestructura de Anthropic, así que no hay que instalar Firecrawl, Playwright
ni MCPs externos.

## Uso

Prompt por defecto (familia desde Santiago, ~4 días, Brasil/Argentina):

```bash
python agente_viajes.py
```

Consulta personalizada:

```bash
python agente_viajes.py "Busca solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Río, 4 días"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
```

Al terminar verás el TOP 3 en consola y el archivo `propuesta_viajes.md` con
el reporte formateado.

## Ajustes

- **Perfil familiar / ciudad origen**: editar `PERFIL_FAMILIA` en
  `agente_viajes.py`.
- **Dominios permitidos**: editar `allowed_domains` de la tool `web_search` en
  `TOOLS`.
- **Profundidad**: subir `max_uses` de `web_search` (12) o `web_fetch` (15)
  si quieres que explore más URLs; cuesta más tokens.
- **Modelo**: cambiar a `claude-sonnet-4-6` para abaratar (~60% del costo)
  manteniendo adaptive thinking.
