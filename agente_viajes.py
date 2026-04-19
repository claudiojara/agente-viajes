"""
Agente de Viajes — Sudamérica para familias.

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina (y resto de
Sudamérica como alternativa) para una familia de 2 adultos + niño de 9 +
niña de 14, priorizando Falabella Viajes y competidores directos.

Usa:
- Claude (claude-opus-4-7) con adaptive thinking.
- Server-side web_search_20260209 (descubre ofertas).
- Server-side web_fetch_20260209 (lee cada página de oferta completa).
- Streaming, para aguantar respuestas largas.
- Prompt caching del system prompt (ahorra ~90% en reintentos).

Entrega un TOP 3 con URL real, precio familia de 4 y ventana de fechas
concreta, y guarda el reporte final en `propuesta_viajes.md`.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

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
familiares concretas y accionables.

{PERFIL_FAMILIA}

Flujo de trabajo:

1. Usa `web_search` para descubrir ofertas vigentes en agencias chilenas y
   portales con precios reales:
   - viajes.falabella.com (PRIORIDAD)
   - despegar.cl / despegar.com
   - atrapalo.cl
   - turavion.com
   - cocoa.travel
   - travelsecurity.cl
   Combina consultas por destino ("paquete Río de Janeiro familia 4 días"),
   por parque/atracción ("Beto Carrero paquete desde Chile") y por ventana de
   fechas concreta en los próximos 2-6 meses.

2. Para CADA candidato con URL concreta usa `web_fetch` para leer la página y
   extraer: precio total por persona, precio familia de 4, fechas disponibles,
   hotel, qué incluye (vuelo, traslados, tours, desayuno). NO inventes
   precios: si la página no los muestra, dilo explícitamente.

3. Entrega al final un TOP 3 ranqueado. Cada opción DEBE tener:
   - Destino y por qué sirve para un niño de 9 y una adolescente de 14
     (mínimo 2-3 atracciones específicas aptas para ambos)
   - Hotel con nombre real
   - Precio aproximado total familia de 4 en CLP (y USD si aparece)
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses

Si una oferta está caducada, el precio no aparece o el paquete es para menos
personas, DILO en vez de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato final: Markdown claro con encabezados, tablas cuando ayude y sin
emojis. Incluye una sección "Notas y advertencias" con riesgos a considerar
(temporada, clima, documentación, precios dinámicos).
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

OUTPUT_FILE = Path("propuesta_viajes.md")


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Llama al agente y guarda el reporte final en markdown."""
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + niño de 9 + niña de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa web_fetch para leer las páginas "
        "de oferta y extraer precios reales. Propón fechas concretas en los "
        "próximos 2-6 meses y entrega un TOP 3 con URLs reales y precio total "
        "familia de 4."
    )

    pregunta = pregunta_usuario or prompt_default
    fecha_hoy = datetime.now().strftime("%Y-%m-%d")

    # Prompt caching: system estático al frente, fecha volátil en el message.
    system_blocks = [
        {
            "type": "text",
            "text": SISTEMA,
            "cache_control": {"type": "ephemeral"},
        }
    ]

    messages = [
        {
            "role": "user",
            "content": f"Fecha de hoy: {fecha_hoy}.\n\n{pregunta}",
        }
    ]

    texto_completo: list[str] = []

    print("=" * 72)
    print("Agente de viajes — Sudamérica familiar")
    print(f"Fecha: {fecha_hoy}")
    print("=" * 72)
    print()

    with cliente.messages.stream(
        model="claude-opus-4-7",
        max_tokens=32000,
        system=system_blocks,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        tools=TOOLS,
        messages=messages,
    ) as stream:
        for event in stream:
            if event.type == "content_block_start":
                bloque = event.content_block
                if bloque.type == "server_tool_use":
                    nombre = bloque.name
                    print(f"\n[tool: {nombre}]", flush=True)
                elif bloque.type == "thinking":
                    print("\n[thinking...]", flush=True)
            elif event.type == "content_block_delta":
                delta = event.delta
                if delta.type == "text_delta":
                    print(delta.text, end="", flush=True)
                    texto_completo.append(delta.text)

        final = stream.get_final_message()

    print()
    print("=" * 72)
    print(
        f"[fin — tokens in={final.usage.input_tokens} "
        f"out={final.usage.output_tokens} "
        f"cache_read={getattr(final.usage, 'cache_read_input_tokens', 0)}]"
    )
    print("=" * 72)

    OUTPUT_FILE.write_text(
        f"# Propuesta de viaje familiar — {fecha_hoy}\n\n"
        f"Consulta: {pregunta}\n\n"
        f"---\n\n"
        f"{''.join(texto_completo)}\n",
        encoding="utf-8",
    )
    print(f"\nReporte guardado en: {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
