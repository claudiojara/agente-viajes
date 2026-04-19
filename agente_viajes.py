"""
Agente de Viajes — Sudamérica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo.
- web_search de Anthropic (descubrimiento de ofertas).
- Firecrawl (scrape estructurado de páginas concretas con precios/fechas).

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4, ventana de fechas concreta y guarda el
informe (markdown + JSON estructurado) en ./reportes/.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import anthropic
import requests

HOY = date.today()

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 niño de 9 años
- 1 niña de 14 años
- Duración objetivo del paquete: ~4 días (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamérica en general como alternativa)
- Intereses: atracciones aptas para adultos Y niños (parques temáticos, playas
  familiares, parques acuáticos, naturaleza accesible, ciudades con actividades
  culturales pero no demasiado "adultas")
- Salida: Chile (Santiago) como ciudad origen por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); también mostrar USD si aparece
"""


def ventanas_fechas(
    desde: date = HOY,
    meses_adelante: int = 6,
    noches: int = 3,
    limite: int = 8,
) -> list[dict[str, str]]:
    """Genera ventanas candidatas de ~4 días (noches+1) en los próximos N meses.

    Favorece salidas jueves/viernes para aprovechar fin de semana largo y
    evita fechas en los próximos 14 días (demasiado cerca para paquetes).
    """
    inicio = desde + timedelta(days=14)
    fin = desde + timedelta(days=30 * meses_adelante)
    ventanas: list[dict[str, str]] = []
    cursor = inicio
    while cursor <= fin and len(ventanas) < limite:
        # Jueves=3, Viernes=4
        if cursor.weekday() in (3, 4):
            salida = cursor
            regreso = cursor + timedelta(days=noches)
            ventanas.append(
                {
                    "salida": salida.isoformat(),
                    "regreso": regreso.isoformat(),
                    "dia_semana_salida": salida.strftime("%A"),
                    "duracion": f"{noches + 1} días / {noches} noches",
                }
            )
            cursor += timedelta(days=14)  # una ventana cada 2 semanas
        else:
            cursor += timedelta(days=1)
    return ventanas


VENTANAS = ventanas_fechas()

SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {HOY.isoformat()}.

{PERFIL_FAMILIA}

Ventanas de fechas candidatas sugeridas (salidas jueves/viernes, 4 días / 3 noches):
{json.dumps(VENTANAS, ensure_ascii=False, indent=2)}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `firecrawl_scrape` con la URL exacta
   de la oferta para obtener precio, fechas y qué incluye en markdown limpio.
   NO inventes precios: si la página no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado. Para CADA opción incluye:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta elegida desde las candidatas de arriba
     (o una equivalente con justificación si la oferta fija su propia fecha)
   - Score familiar 1-10 con 1 línea de fundamento

4. Al FINAL del mensaje, añade un bloque delimitado EXACTAMENTE así:

```json-top3
{{
  "top3": [
    {{
      "destino": "...",
      "pais": "...",
      "hotel": "...",
      "precio_total_clp": 0,
      "precio_total_usd": 0,
      "url": "https://...",
      "salida": "YYYY-MM-DD",
      "regreso": "YYYY-MM-DD",
      "incluye": ["..."],
      "no_incluye": ["..."],
      "atracciones_familia": ["...", "...", "..."],
      "score_familiar": 0
    }}
  ]
}}
```

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayude, sin emojis.
"""

FIRECRAWL_BASE = "https://api.firecrawl.dev/v1"


def firecrawl_scrape(url: str, only_main: bool = True) -> dict[str, Any]:
    """Llama a Firecrawl v1 /scrape y devuelve markdown + metadata.

    Devuelve un dict con las claves: url, markdown, title, status. Si hay error
    devuelve {"error": "..."} en vez de levantar excepción para que el modelo
    pueda reaccionar.
    """
    api_key = os.getenv("FIRECRAWL_API_KEY")
    if not api_key:
        return {"error": "FIRECRAWL_API_KEY no configurada"}

    try:
        resp = requests.post(
            f"{FIRECRAWL_BASE}/scrape",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "url": url,
                "formats": ["markdown"],
                "onlyMainContent": only_main,
                "timeout": 30000,
            },
            timeout=60,
        )
    except requests.RequestException as exc:
        return {"error": f"fallo de red: {exc}"}

    if resp.status_code != 200:
        return {"error": f"HTTP {resp.status_code}: {resp.text[:300]}"}

    data = resp.json().get("data", {})
    markdown = data.get("markdown", "")
    # Trunca markdown gigante para no saturar el contexto (Firecrawl a veces
    # devuelve >50k chars de menús/footer).
    if len(markdown) > 15000:
        markdown = markdown[:15000] + "\n\n[...contenido truncado...]"

    return {
        "url": url,
        "title": data.get("metadata", {}).get("title", ""),
        "markdown": markdown,
        "status": "ok",
    }


TOOLS = [
    {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 10,
        "allowed_domains": [
            "viajes.falabella.com",
            "falabella.com",
            "despegar.com",
            "despegar.cl",
            "atrapalo.cl",
            "turavion.com",
            "cocoa.travel",
            "travelsecurity.cl",
            "cvc.com.br",
            "booking.com",
            "tripadvisor.cl",
            "tripadvisor.com",
        ],
    },
    {
        "name": "firecrawl_scrape",
        "description": (
            "Extrae el contenido principal de una URL como markdown limpio "
            "usando Firecrawl. Úsalo para leer páginas de ofertas concretas "
            "(Falabella Viajes, Despegar, etc.) y sacar precio, fechas, "
            "hotel y qué incluye. Devuelve markdown truncado a 15k chars."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL completa a scrapear (https://...)",
                },
                "only_main": {
                    "type": "boolean",
                    "description": (
                        "Si true (default), omite headers/footer/menus "
                        "y devuelve solo el contenido principal."
                    ),
                    "default": True,
                },
            },
            "required": ["url"],
        },
    },
]


def ejecutar_tool(nombre: str, entrada: dict[str, Any]) -> str:
    """Despacha llamadas a herramientas client-side."""
    if nombre == "firecrawl_scrape":
        resultado = firecrawl_scrape(
            url=entrada["url"],
            only_main=entrada.get("only_main", True),
        )
        return json.dumps(resultado, ensure_ascii=False)
    return json.dumps({"error": f"herramienta desconocida: {nombre}"})


def extraer_top3_json(texto: str) -> dict[str, Any] | None:
    """Extrae el bloque ```json-top3 ... ``` del informe final."""
    m = re.search(r"```json-top3\s*(\{.*?\})\s*```", texto, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def guardar_reporte(texto_md: str, top3: dict[str, Any] | None) -> Path:
    """Persiste el informe en ./reportes/<timestamp>/."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = Path("reportes") / stamp
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "informe.md").write_text(texto_md, encoding="utf-8")
    if top3 is not None:
        (dest / "top3.json").write_text(
            json.dumps(top3, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    (dest / "ventanas.json").write_text(
        json.dumps(VENTANAS, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return dest


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + niño de 9 + niña de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa firecrawl_scrape para leer las "
        "páginas de ofertas concretas y extraer precio real. Elige la ventana "
        "de fechas desde las candidatas sugeridas en el system prompt y "
        "entrega un TOP 3 con URLs reales, precios totales familia de 4 y el "
        "bloque ```json-top3``` al final."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    texto_final: list[str] = []
    iteracion = 0
    max_iteraciones = 15

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        respuesta = cliente.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=SISTEMA,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=mensajes,
        )

        # Imprime lo generado en esta iteración
        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
                texto_final.append(bloque.text)
            elif bloque.type == "tool_use":
                print(
                    f"\n[llamada tool: {bloque.name}({json.dumps(bloque.input, ensure_ascii=False)[:150]})]"
                )
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                print(f"\n[web_search: {consulta}]")

        # Gate de salida
        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]"
            )
            md = "\n\n".join(texto_final)
            top3 = extraer_top3_json(md)
            destino = guardar_reporte(md, top3)
            print(f"[informe guardado en {destino}/]")
            if top3 is None:
                print(
                    "[aviso: no se encontró bloque ```json-top3```; revisa informe.md]"
                )
            return

        # pause_turn: solo re-enviar sin añadir user message
        if respuesta.stop_reason == "pause_turn":
            mensajes.append({"role": "assistant", "content": respuesta.content})
            continue

        # tool_use: ejecutar herramientas client-side y devolver resultados
        if respuesta.stop_reason == "tool_use":
            mensajes.append({"role": "assistant", "content": respuesta.content})
            resultados = []
            for bloque in respuesta.content:
                if bloque.type == "tool_use":
                    output = ejecutar_tool(bloque.name, bloque.input)
                    resultados.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": bloque.id,
                            "content": output,
                        }
                    )
            if resultados:
                mensajes.append({"role": "user", "content": resultados})
            continue

        # stop_reason inesperado
        print(f"\n[stop_reason inesperado: {respuesta.stop_reason}]")
        return

    print(f"\n[máximo de {max_iteraciones} iteraciones alcanzado]")


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    if not os.getenv("FIRECRAWL_API_KEY"):
        print(
            "Aviso: FIRECRAWL_API_KEY no está en el entorno. El agente seguirá "
            "funcionando pero firecrawl_scrape fallará en cada llamada.",
            file=sys.stderr,
        )

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
