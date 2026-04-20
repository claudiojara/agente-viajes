# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y las
  herramientas server-side **web_search** y **web_fetch** para leer ofertas
  reales en tiempo real.
- Usa **Firecrawl** para evadir bloqueos anti-bot (Falabella/Despegar devuelven
  403 a fetchers genéricos). Soporta dos modos:
  - **REST cliente** (default): el script llama Firecrawl vía HTTP.
  - **MCP remoto** (`--mcp`): Anthropic se conecta al MCP server de Firecrawl
    y expone sus tools al modelo automáticamente.
- Restringe la búsqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrápalo, Turavión, Cocoa, Travel Security) más CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.
- Justifica cada destino con atracciones aptas para el niño de 9 y la niña de 14.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."   # opcional pero MUY recomendado
```

## Uso

### Corrida normal (necesita ANTHROPIC_API_KEY)

```bash
python agente_viajes.py
python agente_viajes.py "Solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Río, 4 días"
```

### Modo MCP (preferido si tienes Firecrawl)

```bash
python agente_viajes.py --mcp
```

Anthropic abre la conexión SSE al MCP server de Firecrawl
(`https://mcp.firecrawl.dev/<key>/v2/sse`) y expone sus tools al modelo sin que
el cliente intervenga en cada llamada.

### Modo demo (sin APIs)

```bash
python agente_viajes.py --demo
```

Imprime un TOP 3 referencial curado (Río de Janeiro, Bariloche, Iguazú) con
atracciones específicas para edades 9 y 14, hoteles sugeridos, ventanas de
fechas y rangos de precio. Útil para revisar el formato de salida o cuando no
tienes claves API a mano. Los precios son referenciales — valida en las URLs
antes de reservar.

### Como skill de Claude Code

El repo incluye `.claude/skills/buscar-viajes-familia/SKILL.md`. Si abres este
proyecto con Claude Code, basta con escribir:

```
/buscar-viajes-familia
```

y Claude Code invocará el agente con la configuración correcta.

## Guía rápida: qué destino para edades 9 y 14

| Destino           | Por qué funciona para AMBAS edades                          | Mejor ventana 2026 |
|-------------------|-------------------------------------------------------------|--------------------|
| Río de Janeiro    | AquaRio + teleférico Pan de Azúcar + Cristo Redentor        | mayo / septiembre  |
| Bariloche         | Ski escuela infantil + chocolaterías + Circuito Chico       | julio (ventana 1)  |
| Iguazú (AR)       | Cataratas + Gran Aventura (bote) + Parque de Aves           | sept / octubre     |
| Buenos Aires      | La Boca + Tigre (catamarán) + Temaikèn (zoológico moderno)  | abril / mayo       |
| Búzios            | Playas calmas + paseo schooner + buggy ride                 | abril / noviembre  |

Evitar para esta familia: cruceros largos (>5 días), all-inclusive solo-adultos
en Punta Cana, ciudades sin actividades infantiles tipo Lima centro.

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos para búsqueda**: editar `allowed_domains` en
  `construir_tools()`.
- **Profundidad de búsqueda**: subir `max_uses` de `web_search`/`web_fetch`
  (cuesta más tokens) si quieres más iteraciones.
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (~60% del costo).
- **Tools de Firecrawl en modo MCP**: por defecto se permiten `firecrawl_scrape`
  y `firecrawl_search`. Editar `allowed_tools` en `construir_mcp_servers()`.

## Por qué Firecrawl (y no solo web_fetch)

Las páginas de agencias chilenas (`viajes.falabella.com`, `despegar.cl`,
`atrapalo.cl`, `turavion.com`, `travelsecurity.cl`) responden HTTP 403 a
fetchers genéricos. Solo un servicio con rotación de IP / renderizado JS /
bypass anti-bot puede leerlas con fiabilidad. Firecrawl hace exactamente eso.
Si no tienes Firecrawl, el agente igual corre — pero puede quedarse sin
precios concretos y caer en aproximaciones.
