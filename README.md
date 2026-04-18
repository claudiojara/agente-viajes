# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y
  **prompt caching** para abaratar iteraciones.
- Usa la herramienta server-side **web_search** (dominios de agencias chilenas:
  Falabella, Despegar, Atrápalo, Turavión, Cocoa, Travel Security + CVC y
  portales de reseñas).
- Usa **Firecrawl** (API externa) como herramienta client-side para scrapear
  páginas concretas de ofertas y leer precio, fechas y qué incluye.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.
- Justifica cada destino con atracciones específicas aptas para el niño de 9
  y la niña de 14.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."      # opcional pero recomendado
```

## Uso

Con el prompt y perfil por defecto:

```bash
python agente_viajes.py
```

Con una pregunta personalizada:

```bash
python agente_viajes.py "Busca solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Río, 4 días"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
```

Con perfil familiar desde archivo JSON y guardado de la propuesta:

```bash
python agente_viajes.py \
  --perfil perfil_familia.json \
  --salida propuesta.md
```

Opciones CLI:

| Flag | Descripción |
|------|-------------|
| `--perfil RUTA` | JSON con `adultos`, `ninos`, `duracion_dias`, `origen`, etc. |
| `--salida RUTA` | Guarda el texto final del agente en un `.md` |
| `--max-iter N` | Máximo de iteraciones del loop agéntico (default 15) |

## Perfil familiar

Se define en `perfil_familia.json` (o el que pases con `--perfil`). Los campos
se fusionan con los defaults de `PERFIL_FAMILIA_DEFAULT` en `agente_viajes.py`,
así que puedes sobreescribir solo lo que quieras.

Campos reconocidos:

- `adultos` (int)
- `ninos` (lista de `{edad, genero}`)
- `duracion_dias` (int)
- `origen` (string, ciudad de salida)
- `destinos_prioritarios` / `destinos_alternativos` (listas)
- `intereses` (lista libre)
- `moneda_comparacion`, `mostrar_tambien`
- `ventana_meses`

## Cómo extenderlo

- **Más dominios**: edita `allowed_domains` en la lista `TOOLS`.
- **Más profundidad**: sube `max_uses` del `web_search` (más tokens).
- **Modelo más barato**: cambia `claude-opus-4-7` por `claude-sonnet-4-6` en
  `buscar_paquetes` (≈60% del costo).
- **Otras herramientas client-side**: añade entradas a `TOOLS` y maneja el
  despacho en `ejecutar_tool`.
