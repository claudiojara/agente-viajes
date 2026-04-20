# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos
(Despegar, Atrápalo, Turavión, Cocoa, Travel Security, CVC).

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y las
  herramientas server-side **web_search** y el cliente **Firecrawl** para leer
  ofertas reales en tiempo real.
- Restringe la búsqueda a dominios de agencias chilenas y brasileñas
  confiables más portales de reseñas.
- Lleva un **catálogo de atracciones verificadas** aptas para 9 y 14 años
  (Beto Carrero, Parque da Mônica, AquaRio, Temaikén, Parque de la Costa,
  Cataratas, Bariloche, etc.) que usa como ancla para no inventar datos.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye, URL real y ventana de fechas concreta en los próximos 2-6 meses.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."   # opcional, recomendado
```

## Uso

Ejecución por defecto (Brasil + Argentina, origen Santiago, 4 días):

```bash
python agente_viajes.py
```

Con flags específicos:

```bash
python agente_viajes.py --destino brasil --mes julio --presupuesto 2500000
python agente_viajes.py --destino argentina --origen "Chile (Santiago)"
python agente_viajes.py --json          # agrega bloque JSON con el TOP 3
```

Con pregunta libre:

```bash
python agente_viajes.py "Busca solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Río, 4 días"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
```

## Flags disponibles

| Flag | Descripción |
|------|-------------|
| `--destino {brasil,argentina,ambos}` | País prioritario (default: ambos). |
| `--origen "..."` | Ciudad origen (default: `Chile (Santiago)`). |
| `--mes julio` | Mes preferido de salida. |
| `--presupuesto 2500000` | Tope en CLP familia de 4. |
| `--json` | Pide bloque JSON estructurado al final. |
| `pregunta libre` | Ignora los demás flags. |

## Skill de Claude Code

`.claude/skills/buscar-viajes/SKILL.md` expone el agente como skill
invocable desde Claude Code (`/buscar-viajes`) dentro del proyecto.

## Ajustes

- **Perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Catálogo de atracciones**: editar `CATALOGO_ATRACCIONES`.
- **Dominios permitidos**: editar `allowed_domains` en la lista `TOOLS`.
- **Profundidad de búsqueda**: subir `max_uses` de `web_search`.
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (~60% del costo).
