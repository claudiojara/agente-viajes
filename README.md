# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y
  effort `xhigh` (recomendado para flujos agénticos en Opus 4.7).
- Llama a las herramientas server-side **web_search** (con dominios
  whitelisted: Falabella, Despegar, Atrápalo, Turavión, Cocoa, Travel
  Security, CVC, TripAdvisor, Booking) para descubrir ofertas reales.
- Usa **Firecrawl** vía herramienta cliente para leer el contenido completo
  de cada oferta y extraer precio, fechas, hotel y qué incluye.
- Activa **prompt caching** sobre el system prompt, así las iteraciones
  posteriores leen del caché (~10% del costo de input).
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en
  CLP/USD, qué incluye, URL real y ventana de fechas concreta en los
  próximos 2-6 meses, más una sección final de **Recomendación**.
- Guarda la propuesta completa en un archivo markdown con timestamp.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# edita .env con tus llaves
export $(grep -v '^#' .env | xargs)   # o usa python-dotenv en tu shell
```

Variables de entorno:

| Variable             | Requerida | Para qué sirve                                  |
| -------------------- | --------- | ----------------------------------------------- |
| `ANTHROPIC_API_KEY`  | Sí        | Llamadas a Claude.                              |
| `FIRECRAWL_API_KEY`  | No        | Scrape estructurado de páginas de ofertas. Sin esta llave el agente igual corre, pero solo verá fragmentos de `web_search`. |

## Uso

Default (familia desde Santiago, ~4 días, Brasil/Argentina):

```bash
python agente_viajes.py
```

Con filtros:

```bash
python agente_viajes.py --mes "julio 2026" --presupuesto "2.5M CLP"
python agente_viajes.py --destinos "solo Brasil" --duracion 5
python agente_viajes.py --origen "Santiago, Chile" --presupuesto "USD 3000"
```

Pregunta libre (ignora los flags y pasa el texto crudo al modelo):

```bash
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Río, 4 días"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
```

Cambiar el archivo de salida:

```bash
python agente_viajes.py --output mi_propuesta.md
```

## Flags

| Flag             | Default                         | Descripción                                              |
| ---------------- | ------------------------------- | -------------------------------------------------------- |
| `--origen`       | `Santiago, Chile`               | Ciudad de salida.                                        |
| `--destinos`     | `Brasil y Argentina`            | Destinos a explorar.                                     |
| `--duracion`     | `4`                             | Días del paquete.                                        |
| `--mes`          | _(no fijo)_                     | Mes objetivo de salida, e.g. `"julio 2026"`.             |
| `--presupuesto`  | _(no fijo)_                     | Presupuesto total familia de 4.                          |
| `--output`       | `propuesta_viajes_<ts>.md`      | Markdown donde se guarda la propuesta final.             |

## Salida

Mientras corre, imprime las iteraciones en stdout (texto del modelo,
llamadas a `web_search` y `firecrawl_scrape`). Al final imprime el resumen
de tokens (input, output, cache_read, cache_write) y guarda la propuesta
completa en el archivo de `--output`.

## Ajustes

- **Perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos**: editar `allowed_domains` en `TOOLS`.
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` o
  `MAX_ITERACIONES` (cuesta más tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` para abaratar (~60% del costo).
  Si lo haces, considera bajar `effort` a `medium` o `low`.
