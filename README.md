# Agente de Viajes Familiar — Sudamerica

Agente que busca ofertas vigentes de paquetes turisticos de ~4 dias a Brasil y
Argentina pensadas para una familia con 2 adultos, un nino de 9 y una nina de
14. Prioriza **Falabella Viajes** y competidores directos chilenos.

## Que hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y
  las herramientas server-side **web_search** y **web_fetch** para descubrir y
  leer ofertas reales en tiempo real.
- Restringe la busqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrapalo, Turavion, Cocoa, Travel Security) mas CVC Brasil y portales de
  reseñas (TripAdvisor, Booking).
- Devuelve un **TOP 3** con destino, hotel real, precio total familia de 4 en
  CLP/USD, que incluye, URL real y ventana de fechas concreta en los proximos
  2-6 meses.
- Justifica cada destino con atracciones aptas para el nino de 9 y la nina de
  14 simultaneamente.
- Usa streaming para manejar outputs largos (hasta 32K tokens) sin timeouts.

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
```

Solo requiere `ANTHROPIC_API_KEY`. No necesita claves de Firecrawl, Google
Search ni ningun otro servicio: todo pasa por las herramientas server-side de
Anthropic.

## Uso

Con el prompt por defecto (familia desde Santiago, ~4 dias, Brasil/Argentina):

```bash
python agente_viajes.py
```

Con preguntas personalizadas:

```bash
python agente_viajes.py "Busca solo Brasil, salida en julio, presupuesto 2.5M CLP"
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Rio, 4 dias"
python agente_viajes.py "Solo paquetes all-inclusive a playas de Brasil"
python agente_viajes.py "Paquetes a Buzios o Florianopolis desde Santiago"
```

## Ajustes

- **Perfil familiar / ciudad origen**: editar `PERFIL_FAMILIA` en
  `agente_viajes.py`.
- **Dominios permitidos para busqueda**: editar `allowed_domains` en la
  definicion de `web_search` dentro de `TOOLS`.
- **Profundidad de busqueda**: subir `max_uses` de `web_search` y `web_fetch`
  para mas iteraciones (cuesta mas tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (~60% del costo).
  Recordar: solo Opus 4.7/4.6 tienen `effort: "max"`.
- **Esfuerzo de razonamiento**: ajustar `output_config.effort` (`low` /
  `medium` / `high` / `max`). `high` por defecto es buen balance.
