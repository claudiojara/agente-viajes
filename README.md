# Agente de Viajes Familiar — Sudamerica

Agente que busca ofertas vigentes de paquetes turisticos de ~4 dias a Brasil y
Argentina (Sudamerica) pensadas para una familia con 2 adultos, un nino de 9 y
una nina de 14. Prioriza **Falabella Viajes** y competidores directos.

## Que hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** +
  **effort=high** y las herramientas **web_search** y **firecrawl_scrape**
  para leer ofertas reales en tiempo real.
- Restringe la busqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrapalo, Turavion, Cocoa, Travel Security) mas CVC y portales de resenas.
- **Prompt caching** en el system prompt: baja el costo ~90% en las iteraciones
  siguientes del mismo run.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  que incluye, URL real y ventana de fechas concreta.
- Adjunta un bloque JSON estructurado al final del reporte para consumo
  programatico.
- **Guarda el reporte final** en `reporte_viajes_YYYY-MM-DD.md`.
- La ventana de fechas aceptable se calcula automaticamente: entre 45 y 180
  dias desde hoy.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."   # opcional pero recomendado
```

## Uso

Con el prompt por defecto (familia desde Santiago, ~4 dias, Brasil/Argentina):

```bash
python agente_viajes.py
```

Con una pregunta personalizada:

```bash
python agente_viajes.py "Busca solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Rio, 4 dias"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
```

El resultado se imprime en consola y se guarda en
`reporte_viajes_YYYY-MM-DD.md` en el directorio actual.

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos**: editar `allowed_domains` en `construir_tools()`.
- **Ventana de fechas**: editar `desde`/`hasta` en `construir_sistema()`.
- **Profundidad de busqueda**: subir `max_uses` de `web_search`.
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (~60% del costo).
