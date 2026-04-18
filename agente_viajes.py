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

FECHA_HOY = datetime.now().strftime("%Y-%m-%d")

SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {FECHA_HOY}.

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
        "cache_control": {"type": "ephemeral"},
    },
]

SISTEMA_BLOCKS = [
    {
        "type": "text",
        "text": SISTEMA,
        "cache_control": {"type": "ephemeral"},
    }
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


def guardar_reporte(texto: str) -> Path:
    """Guarda el markdown final en disco con timestamp. Devuelve la ruta."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta = Path(f"propuesta_viajes_{ts}.md")
    encabezado = (
        f"# Propuesta de viaje familiar — Sudamérica\n\n"
        f"_Generado {datetime.now().strftime('%Y-%m-%d %H:%M')} por `agente_viajes.py`_\n\n"
        f"---\n\n"
    )
    ruta.write_text(encabezado + texto, encoding="utf-8")
    return ruta


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3.

    Usa streaming (`messages.stream`) para mostrar texto y pensamiento en vivo,
    prompt caching sobre system+tools para abaratar las iteraciones del loop,
    y guarda el reporte final en un archivo markdown con timestamp.
    """
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + niño de 9 + niña de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa firecrawl_scrape para leer las "
        "páginas de ofertas concretas y extraer precio real. Propón fechas "
        "concretas en los próximos 2-6 meses y entrega un TOP 3 con URLs "
        "reales y precios totales familia de 4."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    iteracion = 0
    max_iteraciones = 15
    cache_reads_totales = 0
    cache_writes_totales = 0

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        with cliente.messages.stream(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=SISTEMA_BLOCKS,
            thinking={"type": "adaptive", "display": "summarized"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=mensajes,
        ) as stream:
            tipo_actual: str | None = None
            for event in stream:
                if event.type == "content_block_start":
                    bloque = event.content_block
                    tipo_actual = bloque.type
                    if bloque.type == "thinking":
                        print("\n\n[pensando] ", end="", flush=True)
                    elif bloque.type == "text":
                        print("\n\n[respuesta] ", end="", flush=True)
                    elif bloque.type == "tool_use":
                        print(f"\n\n[tool_use: {bloque.name}] ", end="", flush=True)
                    elif bloque.type == "server_tool_use":
                        print(f"\n\n[server_tool: {bloque.name}] ", end="", flush=True)
                elif event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "thinking_delta":
                        print(delta.thinking, end="", flush=True)
                    elif delta.type == "text_delta":
                        print(delta.text, end="", flush=True)
                    elif delta.type == "input_json_delta" and tipo_actual == "server_tool_use":
                        print(delta.partial_json, end="", flush=True)
                elif event.type == "content_block_stop":
                    tipo_actual = None

            respuesta = stream.get_final_message()

        uso = respuesta.usage
        cache_reads_totales += uso.cache_read_input_tokens or 0
        cache_writes_totales += uso.cache_creation_input_tokens or 0
        print(
            f"\n\n[uso — in={uso.input_tokens} out={uso.output_tokens} "
            f"cache_read={uso.cache_read_input_tokens or 0} "
            f"cache_write={uso.cache_creation_input_tokens or 0}]"
        )

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — cache_reads_totales={cache_reads_totales} "
                f"cache_writes_totales={cache_writes_totales}]"
            )
            texto_final = "\n\n".join(
                b.text for b in respuesta.content if b.type == "text"
            )
            if texto_final.strip():
                ruta = guardar_reporte(texto_final)
                print(f"[reporte guardado en {ruta.resolve()}]")
            return

        # pause_turn: el server_tool pausó; re-enviar sin añadir user message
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
