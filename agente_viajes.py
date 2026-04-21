"""
Agente de Viajes — Sudamérica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo y effort xhigh.
- web_search de Anthropic (descubrimiento de ofertas, server-side).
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
from pathlib import Path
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

# SISTEMA es estático — sin fecha ni datos volátiles — para no romper el
# prompt caching. La fecha se inyecta como mensaje de usuario al inicio.
SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas.

{PERFIL_FAMILIA}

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

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayude, sin emojis. Termina con una
sección "## Recomendación final" que elija una opción ganadora y justifique.
"""

FIRECRAWL_BASE = "https://api.firecrawl.dev/v1"

MAX_ITERACIONES = 20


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
        "max_uses": 12,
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


def construir_prompt_inicial(args: argparse.Namespace) -> str:
    """Arma el primer mensaje de usuario combinando fecha + filtros del CLI."""
    hoy = datetime.now().strftime("%Y-%m-%d")
    partes = [
        f"Hoy es {hoy}.",
        f"Busca las mejores ofertas VIGENTES de paquetes turísticos de "
        f"~{args.duracion} días desde {args.origen} a destinos de "
        f"{args.destinos} para una familia de 2 adultos + niño de 9 + "
        f"niña de 14. Prioriza Falabella Viajes y competidores directos.",
    ]
    if args.mes:
        partes.append(f"Enfoca la búsqueda en salidas durante {args.mes}.")
    else:
        partes.append("Propón fechas concretas en los próximos 2-6 meses.")
    if args.presupuesto:
        partes.append(
            f"Presupuesto objetivo total familia de 4: hasta {args.presupuesto}."
        )
    partes.append(
        "Usa firecrawl_scrape para leer las páginas de ofertas concretas y "
        "extraer precio real. Entrega un TOP 3 con URLs reales y precios "
        "totales familia de 4."
    )
    return " ".join(partes)


def buscar_paquetes(prompt_inicial: str) -> str:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3.

    Devuelve el markdown final concatenado de todas las salidas de texto.
    """
    cliente = anthropic.Anthropic()

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": prompt_inicial}
    ]

    texto_final: list[str] = []
    tokens_in = tokens_out = cache_read = cache_write = 0

    for iteracion in range(1, MAX_ITERACIONES + 1):
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        respuesta = cliente.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            # cache_control en el system prompt: como SISTEMA es estático,
            # las iteraciones siguientes leen del caché (~10% del costo).
            system=[
                {
                    "type": "text",
                    "text": SISTEMA,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            thinking={"type": "adaptive"},
            output_config={"effort": "xhigh"},
            tools=TOOLS,
            messages=mensajes,
        )

        # Acumular uso para el resumen final
        u = respuesta.usage
        tokens_in += u.input_tokens
        tokens_out += u.output_tokens
        cache_read += getattr(u, "cache_read_input_tokens", 0) or 0
        cache_write += getattr(u, "cache_creation_input_tokens", 0) or 0

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
                texto_final.append(bloque.text)
            elif bloque.type == "tool_use":
                preview = json.dumps(bloque.input, ensure_ascii=False)[:150]
                print(f"\n[tool: {bloque.name}({preview})]")
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                print(f"\n[web_search: {consulta}]")

        if respuesta.stop_reason == "end_turn":
            break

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

        print(f"\n[stop_reason inesperado: {respuesta.stop_reason}]")
        break
    else:
        print(f"\n[máximo de {MAX_ITERACIONES} iteraciones alcanzado]")

    print(
        f"\n[uso total — input: {tokens_in:,}  output: {tokens_out:,}  "
        f"cache_read: {cache_read:,}  cache_write: {cache_write:,}]"
    )
    return "\n\n".join(texto_final)


def guardar_propuesta(markdown: str, ruta: Path, args: argparse.Namespace) -> None:
    """Persiste la propuesta final con un encabezado de contexto."""
    encabezado = (
        f"# Propuesta de viajes familiar\n\n"
        f"_Generado: {datetime.now().strftime('%Y-%m-%d %H:%M')}_\n\n"
        f"- Origen: {args.origen}\n"
        f"- Destinos buscados: {args.destinos}\n"
        f"- Duración: {args.duracion} días\n"
        + (f"- Mes objetivo: {args.mes}\n" if args.mes else "")
        + (f"- Presupuesto: {args.presupuesto}\n" if args.presupuesto else "")
        + "\n---\n\n"
    )
    ruta.write_text(encabezado + markdown, encoding="utf-8")
    print(f"\n[propuesta guardada en {ruta}]")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Agente de viajes familiar para Sudamérica."
    )
    p.add_argument(
        "pregunta",
        nargs="*",
        help="Pregunta libre opcional. Si la pasas, se ignoran los flags de filtro.",
    )
    p.add_argument(
        "--origen",
        default="Santiago, Chile",
        help="Ciudad de origen (default: Santiago, Chile).",
    )
    p.add_argument(
        "--destinos",
        default="Brasil y Argentina",
        help="Destinos a buscar (default: Brasil y Argentina).",
    )
    p.add_argument(
        "--duracion",
        type=int,
        default=4,
        help="Duración del paquete en días (default: 4).",
    )
    p.add_argument(
        "--mes",
        help="Mes objetivo para la salida, e.g. 'julio 2026'.",
    )
    p.add_argument(
        "--presupuesto",
        help="Presupuesto total familia de 4, e.g. '2.5M CLP' o 'USD 3000'.",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=Path(f"propuesta_viajes_{datetime.now().strftime('%Y%m%d_%H%M')}.md"),
        help="Archivo markdown donde guardar la propuesta final.",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()

    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    if not os.getenv("FIRECRAWL_API_KEY"):
        print(
            "Aviso: FIRECRAWL_API_KEY no está en el entorno. El agente seguirá "
            "funcionando pero firecrawl_scrape fallará en cada llamada y solo "
            "tendrá web_search como fuente.",
            file=sys.stderr,
        )

    if args.pregunta:
        prompt_inicial = " ".join(args.pregunta)
    else:
        prompt_inicial = construir_prompt_inicial(args)

    markdown = buscar_paquetes(prompt_inicial)

    if markdown.strip():
        guardar_propuesta(markdown, args.output, args)


if __name__ == "__main__":
    main()
