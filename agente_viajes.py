"""
Agente de Viajes — Sudamérica para familias.

Usa Claude (claude-opus-4-7) con:
- Pensamiento adaptativo y thinking resumido (visibilidad del razonamiento).
- web_search_20260209 (server-side, descubre ofertas con dynamic filtering).
- web_fetch_20260209 (server-side, lee páginas de ofertas concretas).
- Streaming para evitar timeouts en respuestas largas.

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.

Requisitos: solo ANTHROPIC_API_KEY (sin dependencias externas de scraping).
"""

from __future__ import annotations

import os
import sys
from datetime import datetime

import anthropic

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
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `web_fetch` con la URL exacta de la
   oferta para leer precio, fechas, hotel y qué incluye. NO inventes precios:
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

ALLOWED_DOMAINS = [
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

TOOLS = [
    {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 10,
        "allowed_domains": ALLOWED_DOMAINS,
    },
    {
        "type": "web_fetch_20260209",
        "name": "web_fetch",
        "max_uses": 15,
        "allowed_domains": ALLOWED_DOMAINS,
    },
]


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Llama a Claude con herramientas server-side y streamea la respuesta."""
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + niño de 9 + niña de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa web_fetch para leer las páginas "
        "de ofertas concretas y extraer precio real. Propón fechas concretas "
        "en los próximos 2-6 meses y entrega un TOP 3 con URLs reales y "
        "precios totales familia de 4."
    )

    mensajes = [{"role": "user", "content": pregunta_usuario or prompt_default}]

    with cliente.messages.stream(
        model="claude-opus-4-7",
        max_tokens=32000,
        system=SISTEMA,
        thinking={"type": "adaptive", "display": "summarized"},
        output_config={"effort": "xhigh"},
        tools=TOOLS,
        messages=mensajes,
    ) as stream:
        thinking_abierto = False
        texto_abierto = False
        for event in stream:
            if event.type == "content_block_start":
                bloque = event.content_block
                if bloque.type == "thinking":
                    print("\n\n[pensando...]", flush=True)
                    thinking_abierto = True
                    texto_abierto = False
                elif bloque.type == "text":
                    if thinking_abierto:
                        print()
                    print("\n[respuesta]", flush=True)
                    texto_abierto = True
                    thinking_abierto = False
                elif bloque.type == "server_tool_use":
                    nombre = getattr(bloque, "name", "tool")
                    print(f"\n\n[{nombre}: ejecutando...]", flush=True)
                    thinking_abierto = False
                    texto_abierto = False
                elif bloque.type in (
                    "web_search_tool_result",
                    "web_fetch_tool_result",
                ):
                    print(" ok", flush=True)
            elif event.type == "content_block_delta":
                delta = event.delta
                if delta.type == "thinking_delta":
                    print(delta.thinking, end="", flush=True)
                elif delta.type == "text_delta":
                    print(delta.text, end="", flush=True)
                elif delta.type == "input_json_delta":
                    pass

        final = stream.get_final_message()
        print(
            f"\n\n[fin — stop_reason={final.stop_reason} "
            f"tokens in={final.usage.input_tokens} "
            f"out={final.usage.output_tokens}]"
        )


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
