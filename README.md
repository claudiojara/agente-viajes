# Agente de Viajes Familiar — Sudamérica

Agente que busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil y
Argentina (Sudamérica) pensadas para una familia con 2 adultos, un niño de 9 y
una niña de 14. Prioriza **Falabella Viajes** y competidores directos.

## Qué hace

- Usa la API de Claude (`claude-opus-4-7`) con **pensamiento adaptativo** y la
  herramienta server-side **web_search** para descubrir ofertas reales.
- Llama a **Firecrawl** (client-side tool) para scrapear cada página candidata y
  extraer precio, fechas, hotel y qué incluye en markdown limpio.
- Pre-calcula **ventanas de fechas candidatas** (salidas jueves/viernes, 4
  días / 3 noches, próximos 2-6 meses) que el modelo usa como menú.
- Restringe la búsqueda a dominios de agencias chilenas (Falabella, Despegar,
  Atrápalo, Turavión, Cocoa, Travel Security) + CVC y portales de reseñas.
- Devuelve un **TOP 3** con destino, hotel, precio total familia de 4 en CLP/USD,
  qué incluye/no incluye, URL real, ventana de fechas elegida y score familiar.
- Persiste el resultado en `./reportes/<timestamp>/` con tres archivos:
  `informe.md`, `top3.json` (parseado desde el bloque ` ```json-top3 ` del
  informe) y `ventanas.json` (las fechas candidatas usadas).

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
export FIRECRAWL_API_KEY="fc-..."   # opcional pero recomendado
```

Sin `FIRECRAWL_API_KEY` el agente sigue corriendo (solo con `web_search`), pero
pierde la capacidad de confirmar precios en la página de la oferta.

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

Al terminar imprime la ruta del reporte:

```
[informe guardado en reportes/20260419-1032/]
```

## Salidas

- `reportes/<timestamp>/informe.md` — informe completo en markdown con tablas,
  justificación por opción y el bloque ` ```json-top3 ` al final.
- `reportes/<timestamp>/top3.json` — TOP 3 estructurado (destino, hotel, precio
  CLP/USD, URL, salida/regreso, incluye, no_incluye, atracciones_familia,
  score_familiar). Listo para post-procesar o enviar a otra herramienta.
- `reportes/<timestamp>/ventanas.json` — ventanas de fechas candidatas que el
  modelo recibió como menú.

## Ajustes

- **Ciudad origen / perfil familiar**: editar `PERFIL_FAMILIA` en
  `agente_viajes.py`.
- **Ventanas de fechas**: editar los argumentos de `ventanas_fechas()`
  (`meses_adelante`, `noches`, `limite`).
- **Dominios permitidos para búsqueda**: editar `allowed_domains` en la lista
  de `tools` (web_search).
- **Profundidad de búsqueda**: subir `max_uses` de `web_search` si quieres más
  iteraciones (cuesta más tokens).
- **Modelo**: bajar a `claude-sonnet-4-6` si quieres abaratar (≈60% del costo).
