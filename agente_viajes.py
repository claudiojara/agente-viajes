"""
Agente de Viajes — Sudamérica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo.
- web_search de Anthropic (descubrimiento de ofertas).
- Firecrawl (scrape estructurado de páginas concretas con precios/fechas).

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from typing import Any

import anthropic
import requests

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


def construir_sistema(presupuesto_max_clp: int | None, salida_json: bool) -> str:
    hoy = datetime.now().strftime("%Y-%m-%d")
    restriccion_presupuesto = (
        f"\nPresupuesto MÁXIMO total familia de 4: CLP {presupuesto_max_clp:,}. "
        "Descarta ofertas que superen claramente ese tope."
        if presupuesto_max_clp
        else ""
    )

    instruccion_formato = (
        """
Formato de salida FINAL (obligatorio): un único bloque ```json ... ``` con el
siguiente esquema y nada más de prosa después:
{
  "generated_at": "YYYY-MM-DD",
  "family": {"adults": 2, "children": [{"age": 9}, {"age": 14}]},
  "top3": [
    {
      "rank": 1,
      "destination": "Ciudad, País",
      "hotel": "Nombre real del hotel",
      "nights": 3,
      "dates_window": "YYYY-MM-DD a YYYY-MM-DD",
      "price_total_clp": 1234567,
      "price_total_usd": 1234,
      "includes": ["vuelos", "hotel", "traslados", "..."],
      "excludes": ["..."],
      "kid_friendly_highlights": ["atracción 1", "atracción 2"],
      "source_url": "https://...",
      "source_site": "viajes.falabella.com",
      "confidence": "alta|media|baja",
      "notes": "cualquier caveat relevante"
    }
  ],
  "caveats": "texto libre con riesgos/limitaciones"
}
"""
        if salida_json
        else """
Formato: Markdown claro, tablas donde ayude, sin emojis.
"""
    )

    return f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {hoy}.

{PERFIL_FAMILIA}{restriccion_presupuesto}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `firecrawl_scrape` con la URL exacta
   de la oferta para obtener precio, fechas y qué incluye en markdown limpio.
   NO inventes precios: si la página no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses

Si una oferta está caducada o el precio no aparece, DILO explícitamente (campo
"confidence": "baja") en vez de inventar. Mejor 2 opciones reales que 5
ficticias.
{instruccion_formato}"""


FIRECRAWL_BASE = "https://api.firecrawl.dev/v1"


def firecrawl_scrape(url: str, only_main: bool = True) -> dict[str, Any]:
    """Llama a Firecrawl v1 /scrape y devuelve markdown + metadata."""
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


def construir_prompt_usuario(args: argparse.Namespace) -> str:
    if args.pregunta:
        return args.pregunta

    partes = [
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Chile (Santiago) para una familia de 2 adultos + niño de 9 + "
        "niña de 14. Prioriza Falabella Viajes y competidores directos. Usa "
        "firecrawl_scrape para leer páginas concretas y extraer precio real. "
        "Propón fechas concretas en los próximos 2-6 meses."
    ]
    if args.destino:
        partes.append(f"Destino: {args.destino}.")
    else:
        partes.append("Destinos: Brasil y Argentina prioritarios.")
    if args.mes:
        partes.append(f"Preferencia de salida: {args.mes}.")
    if args.presupuesto:
        partes.append(
            f"Presupuesto máximo total familia de 4: CLP {args.presupuesto:,}."
        )
    partes.append("Entrega un TOP 3 con URLs reales.")
    return " ".join(partes)


def buscar_paquetes(args: argparse.Namespace) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()

    sistema = construir_sistema(args.presupuesto, args.json)
    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": construir_prompt_usuario(args)}
    ]

    salida_final: list[str] = []
    iteracion = 0
    max_iteraciones = args.max_iteraciones

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}",
              file=sys.stderr)

        respuesta = cliente.messages.create(
            model=args.modelo,
            max_tokens=16000,
            system=sistema,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=mensajes,
        )

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text, file=sys.stderr)
                salida_final.append(bloque.text)
            elif bloque.type == "tool_use":
                print(
                    f"\n[llamada tool: {bloque.name}({json.dumps(bloque.input, ensure_ascii=False)[:150]})]",
                    file=sys.stderr,
                )
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                print(f"\n[web_search: {consulta}]", file=sys.stderr)

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]",
                file=sys.stderr,
            )
            texto_final = "\n".join(salida_final)
            if args.salida:
                with open(args.salida, "w", encoding="utf-8") as fh:
                    fh.write(texto_final)
                print(f"[resultado guardado en {args.salida}]", file=sys.stderr)
            else:
                print(texto_final)
            return

        if respuesta.stop_reason == "pause_turn":
            mensajes.append({"role": "assistant", "content": respuesta.content})
            continue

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

        print(f"\n[stop_reason inesperado: {respuesta.stop_reason}]",
              file=sys.stderr)
        return

    print(f"\n[máximo de {max_iteraciones} iteraciones alcanzado]",
          file=sys.stderr)


def parsear_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Agente de viajes familiar para Sudamérica. Busca ofertas "
            "vigentes en Falabella y competidores con web_search + Firecrawl."
        )
    )
    parser.add_argument(
        "pregunta",
        nargs="?",
        default=None,
        help="Pregunta libre. Si se omite, se arma desde los flags.",
    )
    parser.add_argument(
        "--destino",
        help="Restringe el destino, p.ej. 'Brasil', 'Bariloche', 'Río de Janeiro'.",
    )
    parser.add_argument(
        "--mes",
        help="Preferencia de mes/fecha de salida, p.ej. 'julio 2026' o 'vacaciones de invierno'.",
    )
    parser.add_argument(
        "--presupuesto",
        type=int,
        help="Tope máximo total familia de 4 en CLP, p.ej. 2500000.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Pide al modelo que devuelva el TOP 3 como JSON estructurado.",
    )
    parser.add_argument(
        "--salida",
        help="Ruta de archivo donde guardar el resultado final (además del log).",
    )
    parser.add_argument(
        "--modelo",
        default="claude-opus-4-7",
        help="Modelo Claude a usar (default: claude-opus-4-7).",
    )
    parser.add_argument(
        "--max-iteraciones",
        type=int,
        default=15,
        dest="max_iteraciones",
        help="Tope de iteraciones del bucle agéntico (default: 15).",
    )
    return parser.parse_args()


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

    args = parsear_args()
    buscar_paquetes(args)
