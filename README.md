# Agente de Viajes Familiar — Sudamerica

Agente que busca ofertas vigentes de paquetes turisticos de ~4 dias a Brasil y
Argentina (Sudamerica) pensadas para una familia con 2 adultos, un nino de 9 y
una nina de 14. Prioriza **Falabella Viajes** y competidores directos.

## Que hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y
  `effort: high`.
- Herramientas server-side de Anthropic:
  - `web_search_20260209` con filtrado dinamico, restringido a agencias
    chilenas (Falabella, Despegar, Atrapalo, Turavion, Cocoa, Travel Security)
    mas CVC y portales de resenas.
  - `web_fetch_20260209` para leer el contenido de paginas de ofertas
    concretas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en
  CLP/USD, que incluye, URL real y ventana de fechas concreta en los proximos
  2-6 meses.
- Justifica cada destino con atracciones aptas para el nino de 9 y la nina de 14.

No requiere APIs externas adicionales mas alla de `ANTHROPIC_API_KEY`. Toda la
busqueda y lectura web corre server-side en Anthropic.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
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

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en
  `agente_viajes.py`.
- **Dominios permitidos para busqueda**: editar `allowed_domains` en la lista
  de `TOOLS` (`web_search`).
- **Profundidad de busqueda**: subir `max_uses` de `web_search` / `web_fetch`
  si quieres que el agente explore mas ofertas (cuesta mas tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (~60% del costo).
