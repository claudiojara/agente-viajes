# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo**.
- Descubre ofertas con **web_search** server-side restringido a dominios de
  agencias chilenas (Falabella, Despegar, Atrápalo, Turavión, Cocha, Cocoa,
  Travel Security, Cencosud) más CVC y portales de reseñas.
- Lee las páginas reales con **web_fetch** server-side (no requiere API key
  extra). Usa **firecrawl_scrape** solo como respaldo si está configurado.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP y
  USD, qué incluye, URL real y ventana de fechas concreta en los próximos 2-6
  meses.
- Justifica cada destino con 2-3 atracciones específicas para un niño de 9 y
  una adolescente de 14 (Beto Carrero, Beach Park, Bariloche, Iguazú, etc.).

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
# Opcional (solo si quieres respaldo para páginas JS-heavy):
export FIRECRAWL_API_KEY="fc-..."
```

## Uso

Prompt por defecto (familia desde Santiago, ~4 días, Brasil/Argentina):

```bash
python agente_viajes.py
```

Preguntas personalizadas:

```bash
python agente_viajes.py "Solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Rio, 4 dias"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
```

Guardar el informe final como Markdown en `resultados/`:

```bash
python agente_viajes.py --guardar
python agente_viajes.py --guardar "Foz do Iguacu con parque tematico"
```

Ajustar el máximo de iteraciones del bucle agéntico:

```bash
python agente_viajes.py --max-iter 20
```

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en
  `agente_viajes.py`.
- **Dominios permitidos**: editar `ALLOWED_DOMAINS`.
- **Profundidad**: subir `max_uses` de `web_search` / `web_fetch` en
  `build_tools()` si quieres más iteraciones (cuesta más tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (≈60% del costo).

## Cómo elige las fuentes

1. `web_search` (Anthropic) → descubre URLs de ofertas vigentes en dominios
   permitidos.
2. `web_fetch` (Anthropic) → lee cada página candidata server-side.
3. `firecrawl_scrape` (opcional) → respaldo solo si `FIRECRAWL_API_KEY` está
   seteada y una página JS-heavy devolvió vacío con `web_fetch`.

Si no hay precio visible, el agente lo declara abiertamente en vez de
inventarlo.
