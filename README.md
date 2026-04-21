# Agente de Viajes Familiar - Sudamerica

Agente que busca ofertas vigentes de paquetes turisticos de ~4 dias a Brasil y
Argentina (Sudamerica) pensadas para una familia con 2 adultos, un nino de 9 y
una nina de 14. Prioriza **Falabella Viajes** y competidores directos.

## Stack

- **Claude Opus 4.7** (`claude-opus-4-7`) con pensamiento adaptativo y
  `effort: "xhigh"` (sweet spot agentico en 4.7).
- **web_search_20260209** server-side para descubrir ofertas, con *dynamic
  filtering* automatico.
- **web_fetch_20260209** server-side para leer paginas concretas de ofertas
  (precio, fechas, que incluye). Reemplaza la dependencia anterior de Firecrawl.
- **Streaming** con `max_tokens=32000` para reportes largos sin timeouts.
- Guarda cada ejecucion como reporte Markdown en `reportes/viajes_YYYYMMDD_HHMMSS.md`.

## Que hace

1. Empieza por `viajes.falabella.com` y recorre despegar.cl, atrapalo.cl,
   turavion.com, cocoa.travel, travelsecurity.cl, cvc.com.br, etc.
2. Para cada candidato prometedor, llama `web_fetch` con la URL real para sacar
   precio, fechas, hotel y que incluye. No inventa precios.
3. Calcula una ventana de fechas concreta entre ~1.5 y 6 meses desde hoy.
4. Devuelve un **TOP 3** con:
   - Destino + 2-3 atracciones especificas para nino de 9 Y adolescente de 14
   - Hotel con nombre real
   - Precio total familia de 4 en CLP y USD
   - Que incluye y que NO incluye
   - URL real
   - Ventana de fechas concreta
   - Riesgo / letra chica

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sk-ant-..."
```

No necesita llaves adicionales: `web_search` y `web_fetch` son herramientas
server-side de Anthropic y se facturan como tokens.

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

Cada corrida imprime el razonamiento en consola y guarda el TOP 3 en
`reportes/viajes_YYYYMMDD_HHMMSS.md`.

## Ajustes rapidos

- **Perfil familiar / ciudad origen**: editar `PERFIL_FAMILIA` en `agente_viajes.py`.
- **Dominios permitidos**: editar `ALLOWED_DOMAINS`.
- **Profundidad de busqueda**: subir `max_uses` de `web_search` y `web_fetch`
  (cuesta mas tokens pero encuentra mas ofertas).
- **Modelo**: cambiar a `claude-sonnet-4-6` si quieres abaratar (~60% del costo);
  recorda quitar `effort: "xhigh"` y usar `effort: "high"` o `"medium"`.
- **Ventana de fechas**: modificar `ventana_desde` / `ventana_hasta` en
  `construir_sistema()`.

## Notas tecnicas

- El bucle agentico usa `client.messages.stream(...)` y maneja `stop_reason`
  `end_turn` (fin) y `pause_turn` (server-side tool loop alcanzo su limite de
  iteraciones internas, reenviamos para que continue).
- `thinking={"type": "adaptive", "display": "summarized"}` para ver el
  razonamiento resumido del modelo (Opus 4.7 omite el texto de thinking por
  defecto desde 4.7).
- El `max_uses` global de las tools limita cuantas veces puede llamarlas el
  modelo en toda la conversacion.
