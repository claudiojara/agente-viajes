"""
Agente de Viajes — Sudamerica para familias.

Usa:
- Claude Opus 4.7 con pensamiento adaptativo + effort high
- web_search_20260209 (busqueda con filtrado dinamico)
- web_fetch_20260209 (lectura de paginas de ofertas)

Busca paquetes turisticos vigentes de ~4 dias a Brasil/Argentina y propone
un TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime

import anthropic

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 nino de 9 anos
- 1 nina de 14 anos
- Duracion objetivo del paquete: ~4 dias (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamerica en general como alternativa)
- Intereses: atracciones aptas para adultos Y ninos (parques tematicos, playas
  familiares, parques acuaticos, naturaleza accesible, ciudades con actividades
  culturales pero no demasiado "adultas")
- Salida: Chile (Santiago) como ciudad origen por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); tambien mostrar USD si aparece
"""

SISTEMA = f"""Eres un agente de viajes experto en Sudamerica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, usa `web_fetch` con la URL exacta de la
   oferta para leer precio, fechas y que incluye. NO inventes precios: si la
   pagina no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por que sirve para nino de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones especificas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Que incluye y que NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 dias en los proximos 2-6 meses

Si una oferta esta caducada o el precio no aparece, DILO explicitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayude, sin emojis.
"""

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
        "type": "web_fetch_20260209",
        "name": "web_fetch",
        "max_uses": 15,
    },
]

PROMPT_DEFAULT = (
    "Busca las mejores ofertas VIGENTES de paquetes turisticos de ~4 dias "
    "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
    "familia de 2 adultos + nino de 9 + nina de 14. Prioriza Falabella "
    "Viajes y competidores directos. Usa web_fetch para leer las paginas "
    "de ofertas concretas y extraer precio real. Propon fechas concretas "
    "en los proximos 2-6 meses y entrega un TOP 3 con URLs reales y "
    "precios totales familia de 4."
)


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    cliente = anthropic.Anthropic()
    pregunta = pregunta_usuario or PROMPT_DEFAULT

    print(f"\n[consulta]\n{pregunta}\n")
    print("=" * 70)

    with cliente.messages.stream(
        model="claude-opus-4-7",
        max_tokens=32000,
        system=SISTEMA,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        tools=TOOLS,
        messages=[{"role": "user", "content": pregunta}],
    ) as stream:
        for event in stream:
            if event.type == "content_block_start":
                block = event.content_block
                if block.type == "server_tool_use":
                    if block.name == "web_search":
                        consulta = block.input.get("query", "")
                        print(f"\n[web_search] {consulta}", flush=True)
                    elif block.name == "web_fetch":
                        url = block.input.get("url", "")
                        print(f"\n[web_fetch] {url}", flush=True)
                elif block.type == "text":
                    print("\n", flush=True)
            elif event.type == "content_block_delta":
                delta = event.delta
                if delta.type == "text_delta":
                    print(delta.text, end="", flush=True)

        final = stream.get_final_message()

    print(
        f"\n\n{'=' * 70}\n"
        f"[fin | stop_reason={final.stop_reason} | "
        f"tokens in={final.usage.input_tokens} out={final.usage.output_tokens}]"
    )


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
