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
cp .env.example .env        # rellenar con tus claves reales
set -a && source .env && set +a
```

Necesitas:
- `ANTHROPIC_API_KEY` — https://console.anthropic.com
- `FIRECRAWL_API_KEY` — https://www.firecrawl.dev (plan free alcanza). Firecrawl
  sortea los `403` anti-bot que devuelven Falabella, Despegar y Atrápalo ante
  un `requests.get` crudo.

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

Guardando la respuesta final en un archivo:

```bash
python agente_viajes.py --guardar resultados/top3.md
```

## Ejemplo de salida

En `resultados/propuesta_familia_2026-04.md` hay un TOP 3 generado a partir de
búsqueda web real (Río de Janeiro, Búzios, Bariloche) con fechas concretas y
URLs de Falabella / Cocha / Atrápalo.

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos para búsqueda**: editar `allowed_domains` en la lista de
  `tools` (web_search).
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` (cuesta más
  tokens) si quieres más iteraciones.
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (≈60% del costo).
