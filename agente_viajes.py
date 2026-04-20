"""
Agente de Viajes — Sudamérica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo y effort "xhigh".
- web_search de Anthropic (descubrimiento de ofertas, dominios restringidos).
- web_fetch de Anthropic (lectura de páginas de ofertas concretas — no
  requiere claves extra; funciona con filtrado dinámico).
- firecrawl_scrape opcional (fallback para páginas con JS pesado; solo se
  registra si FIRECRAWL_API_KEY está presente).

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.
"""

from __future__ import annotations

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

SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `web_fetch` con la URL exacta de la
   oferta para obtener precio, fechas y qué incluye. Si la página es pesada en
   JS y `web_fetch` devuelve poca información útil, y está disponible la
   herramienta `firecrawl_scrape`, úsala como fallback. NO inventes precios:
   si la página no los muestra claramente, dilo.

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

DOMINIOS_OFERTAS = [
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
]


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


def construir_tools() -> list[dict[str, Any]]:
    """Arma la lista de tools. Registra firecrawl solo si hay API key."""
    tools: list[dict[str, Any]] = [
        {
            "type": "web_search_20260209",
            "name": "web_search",
            "max_uses": 10,
            "allowed_domains": DOMINIOS_OFERTAS,
        },
        {
            "type": "web_fetch_20260209",
            "name": "web_fetch",
            "max_uses": 15,
            "allowed_domains": DOMINIOS_OFERTAS,
        },
    ]

    if os.getenv("FIRECRAWL_API_KEY"):
        tools.append(
            {
                "name": "firecrawl_scrape",
                "description": (
                    "Fallback para páginas pesadas en JS: extrae contenido "
                    "principal como markdown usando Firecrawl. Úsalo solo si "
                    "web_fetch devolvió poca información útil para una URL "
                    "concreta de oferta. Devuelve markdown truncado a 15k chars."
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
            }
        )

    return tools


def ejecutar_tool(nombre: str, entrada: dict[str, Any]) -> str:
    """Despacha llamadas a herramientas client-side."""
    if nombre == "firecrawl_scrape":
        resultado = firecrawl_scrape(
            url=entrada["url"],
            only_main=entrada.get("only_main", True),
        )
        return json.dumps(resultado, ensure_ascii=False)
    return json.dumps({"error": f"herramienta desconocida: {nombre}"})


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()
    tools = construir_tools()

    hoy = datetime.now().strftime("%Y-%m-%d")
    prompt_default = (
        f"Fecha de hoy: {hoy}. Busca las mejores ofertas VIGENTES de paquetes "
        "turísticos de ~4 días desde Chile (Santiago) a destinos de Brasil y "
        "Argentina para una familia de 2 adultos + niño de 9 + niña de 14. "
        "Prioriza Falabella Viajes y competidores directos. Usa web_fetch "
        "para leer las páginas de ofertas concretas y extraer precio real. "
        "Propón fechas concretas en los próximos 2-6 meses y entrega un TOP 3 "
        "con URLs reales y precios totales familia de 4."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    iteracion = 0
    max_iteraciones = 15

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        respuesta = cliente.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            # cache_control auto-cachea el último bloque cacheable (system + tools),
            # evitando recomputar el prefijo estable en cada iteración.
            cache_control={"type": "ephemeral"},
            system=SISTEMA,
            thinking={"type": "adaptive", "display": "summarized"},
            output_config={"effort": "xhigh"},
            tools=tools,
            messages=mensajes,
        )

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
            elif bloque.type == "thinking":
                if getattr(bloque, "thinking", ""):
                    print(f"[pensando] {bloque.thinking[:200]}")
            elif bloque.type == "tool_use":
                preview = json.dumps(bloque.input, ensure_ascii=False)[:150]
                print(f"\n[llamada tool: {bloque.name}({preview})]")
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query") or bloque.input.get("url") or bloque.input
                print(f"\n[{bloque.name}: {consulta}]")

        if hasattr(respuesta, "usage"):
            cache_read = getattr(respuesta.usage, "cache_read_input_tokens", 0) or 0
            cache_write = getattr(respuesta.usage, "cache_creation_input_tokens", 0) or 0
            if cache_read or cache_write:
                print(
                    f"[cache: read={cache_read} write={cache_write} "
                    f"in={respuesta.usage.input_tokens} out={respuesta.usage.output_tokens}]"
                )

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]"
            )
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
            "Aviso: FIRECRAWL_API_KEY no está en el entorno. El agente usará "
            "solo web_search + web_fetch (suficiente para la mayoría de casos).",
            file=sys.stderr,
        )

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
