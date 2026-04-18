"""
Agente de Viajes — Sudamérica para familias.

Arquitectura:
- Claude claude-opus-4-7 con pensamiento adaptativo + effort=high.
- Server-side tools de Anthropic: web_search_20260209 y web_fetch_20260209
  (con dynamic filtering) — sin dependencias externas ni API keys adicionales.
- Streaming activado (para outputs largos sin timeouts).
- Prompt caching del system prompt.

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina para una
familia de 2 adultos + niño de 9 + niña de 14, y entrega un TOP 3 con URL
real, precio total familia y ventana concreta de fechas.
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

HOY = datetime.now().strftime("%Y-%m-%d")

SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {HOY}.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `web_fetch` con la URL exacta de la
   oferta para leer precio, fechas, hotel y qué incluye. NO inventes precios:
   si la página no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado. Cada opción DEBE tener:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Qué incluye y qué NO incluye
   - URL real de la oferta (obligatorio)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayuden, sin emojis.
"""

DOMINIOS_PERMITIDOS = [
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
        "allowed_domains": DOMINIOS_PERMITIDOS,
    },
    {
        "type": "web_fetch_20260209",
        "name": "web_fetch",
        "max_uses": 15,
        "allowed_domains": DOMINIOS_PERMITIDOS,
    },
]


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el bucle agéntico con streaming hasta entregar el TOP 3."""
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

    mensajes: list[dict] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    iteracion = 0
    max_iteraciones = 10

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        with cliente.messages.stream(
            model="claude-opus-4-7",
            max_tokens=32000,
            system=[
                {
                    "type": "text",
                    "text": SISTEMA,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=mensajes,
        ) as stream:
            for event in stream:
                if event.type == "content_block_start":
                    bloque = event.content_block
                    if bloque.type == "server_tool_use":
                        consulta = (
                            bloque.input.get("query")
                            or bloque.input.get("url")
                            or bloque.input
                        )
                        print(f"\n[{bloque.name}: {consulta}]")
                elif event.type == "content_block_delta":
                    if event.delta.type == "text_delta":
                        print(event.delta.text, end="", flush=True)

            respuesta = stream.get_final_message()

        print(
            f"\n\n[stop={respuesta.stop_reason} "
            f"in={respuesta.usage.input_tokens} "
            f"out={respuesta.usage.output_tokens} "
            f"cache_read={getattr(respuesta.usage, 'cache_read_input_tokens', 0)}]"
        )

        if respuesta.stop_reason == "end_turn":
            return

        # pause_turn: el loop server-side hit su límite; re-enviar para continuar.
        if respuesta.stop_reason == "pause_turn":
            mensajes.append({"role": "assistant", "content": respuesta.content})
            continue

        print(f"\n[stop_reason inesperado: {respuesta.stop_reason}]")
        return

    print(f"\n[máximo de {max_iteraciones} iteraciones alcanzado]")


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
