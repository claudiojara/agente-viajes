"""
Agente de Viajes — Sudamérica para familias.

Flujo:
- Claude Opus 4.7 con pensamiento adaptativo + effort xhigh (recomendado para
  uso agéntico).
- Herramientas server-side de Anthropic:
    * web_search_20260209 — descubre ofertas en dominios permitidos.
    * web_fetch_20260209  — lee las páginas concretas para extraer precio,
      fechas y hotel. Ambas incluyen dynamic filtering.
- Streaming para outputs largos y para evitar timeouts HTTP.

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina (y otros
destinos de Sudamérica como alternativa) y propone un TOP 3 con URL real,
precio familia de 4 y ventana de fechas concretas en los próximos 2-6 meses.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from typing import Any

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

1. Usa `web_search` para descubrir ofertas vigentes. Prioriza Falabella Viajes
   (viajes.falabella.com) y competidores chilenos: despegar.cl, atrapalo.cl,
   turavion.com, cocoa.travel, travelsecurity.cl. CVC (cvc.com.br) sirve como
   referencia brasileña.

2. Para CADA candidato prometedor, llama `web_fetch` con la URL exacta de la
   oferta para obtener precio, fechas y qué incluye. NO inventes precios: si
   la página no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambas edades)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayude, sin emojis.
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

TOOLS: list[dict[str, Any]] = [
    {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 10,
        "allowed_domains": DOMINIOS_PERMITIDOS,
    },
    {
        "type": "web_fetch_20260209",
        "name": "web_fetch",
        "max_uses": 10,
        "allowed_domains": DOMINIOS_PERMITIDOS,
    },
]


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el agente en streaming hasta que entrega el TOP 3."""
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

    print("=" * 70)
    print("Agente de Viajes — Sudamérica para familias")
    print(f"Fecha: {datetime.now().strftime('%Y-%m-%d')}")
    print("=" * 70)
    print()

    with cliente.messages.stream(
        model="claude-opus-4-7",
        max_tokens=32000,
        system=SISTEMA,
        thinking={"type": "adaptive", "display": "summarized"},
        output_config={"effort": "xhigh"},
        tools=TOOLS,
        messages=[{"role": "user", "content": pregunta_usuario or prompt_default}],
    ) as stream:
        in_thinking = False
        for event in stream:
            if event.type == "content_block_start":
                bloque = event.content_block
                if bloque.type == "thinking":
                    print("\n[pensando...]", flush=True)
                    in_thinking = True
                elif bloque.type == "server_tool_use":
                    nombre = bloque.name
                    entrada = getattr(bloque, "input", {}) or {}
                    consulta = entrada.get("query") or entrada.get("url") or entrada
                    print(f"\n[{nombre}: {consulta}]", flush=True)
                    in_thinking = False
                elif bloque.type == "text":
                    in_thinking = False

            elif event.type == "content_block_delta":
                delta = event.delta
                if delta.type == "thinking_delta":
                    print(delta.thinking, end="", flush=True)
                elif delta.type == "text_delta":
                    if in_thinking:
                        print()
                        in_thinking = False
                    print(delta.text, end="", flush=True)

            elif event.type == "content_block_stop":
                in_thinking = False

        final = stream.get_final_message()

    print("\n")
    print("=" * 70)
    print(
        f"[fin — stop_reason={final.stop_reason} "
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
