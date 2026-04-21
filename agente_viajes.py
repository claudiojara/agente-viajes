"""
Agente de Viajes - Sudamerica para familias.

Usa Claude (claude-opus-4-7) con:
- pensamiento adaptativo,
- web_search server-side para descubrir ofertas,
- web_fetch server-side para leer paginas concretas.

Busca paquetes turisticos vigentes de ~4 dias a Brasil/Argentina para
familia de 2 adultos + nino 9 + nina 14 y entrega un TOP 3 con URL real,
precio total familia de 4 y ventana de fechas concretas.

Uso:
    export ANTHROPIC_API_KEY=sk-ant-...
    python agente_viajes.py
    python agente_viajes.py "Busca solo Brasil, salida en julio"
"""

from __future__ import annotations

import os
import sys
from datetime import datetime

import anthropic

MODEL = "claude-opus-4-7"

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 nino de 9 anos
- 1 nina de 14 anos
- Duracion objetivo: ~4 dias (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamerica en general como alternativa)
- Intereses: atracciones aptas para adultos Y ninos (parques tematicos, playas
  familiares, parques acuaticos, naturaleza accesible, ciudades con actividades
  culturales pero no demasiado "adultas")
- Salida: Chile (Santiago) por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); tambien mostrar USD
"""

SISTEMA = f"""Eres un agente de viajes experto en Sudamerica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas VIGENTES en sitios de agencias
   chilenas. Prioriza viajes.falabella.com; luego despegar.cl, atrapalo.cl,
   turavion.com, cocoa.travel, travelsecurity.cl. Tambien CVC Brasil si aplica.

2. Para cada candidato prometedor, usa `web_fetch` con la URL exacta de la
   oferta para obtener precio real, fechas, hotel y que incluye. NO inventes
   precios: si la pagina no los muestra claro, dilo explicitamente.

3. Entrega un TOP 3 ranqueado, cada uno con:
   - Destino y por que sirve para nino de 9 y adolescente de 14
     (OBLIGATORIO: 2-3 atracciones especificas aptas para AMBAS edades)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Que incluye y que NO incluye (vuelo, traslados, comidas, seguros)
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 dias en los proximos 2-6 meses

Si una oferta esta caducada o el precio no aparece, DILO explicitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato final: Markdown claro, con tablas donde ayude, sin emojis.
Al final incluye una seccion breve "Consejos para reservar" con 3-5 tips.
"""

TOOLS = [
    {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 15,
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
        "max_uses": 20,
    },
]

PROMPT_DEFAULT = (
    "Busca las mejores ofertas VIGENTES de paquetes turisticos de ~4 dias "
    "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
    "familia de 2 adultos + nino de 9 + nina de 14. Prioriza Falabella "
    "Viajes y competidores directos. Usa web_fetch sobre las URLs concretas "
    "de las ofertas para extraer precio real, hotel y fechas. Propon fechas "
    "concretas en los proximos 2-6 meses y entrega un TOP 3 con URLs "
    "reales y precios totales familia de 4."
)


def buscar_paquetes(pregunta: str | None = None) -> None:
    """Corre el agente usando streaming para evitar timeouts HTTP."""
    cliente = anthropic.Anthropic()
    mensaje_usuario = pregunta or PROMPT_DEFAULT

    print(f"\n{'=' * 70}\nAgente de Viajes — Sudamerica familiar")
    print(f"Modelo: {MODEL}")
    print(f"Consulta: {mensaje_usuario[:120]}...\n{'=' * 70}\n")

    try:
        with cliente.messages.stream(
            model=MODEL,
            max_tokens=32000,
            system=SISTEMA,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=[{"role": "user", "content": mensaje_usuario}],
        ) as stream:
            for event in stream:
                if event.type == "content_block_start":
                    bloque = event.content_block
                    if bloque.type == "server_tool_use":
                        nombre = bloque.name
                        print(f"\n[tool: {nombre}]", flush=True)
                    elif bloque.type == "text":
                        print("\n", end="", flush=True)
                elif event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "text_delta":
                        print(delta.text, end="", flush=True)
                    elif delta.type == "input_json_delta":
                        pass  # args de tools (web_search queries, urls)

            final = stream.get_final_message()

        print(
            f"\n\n{'=' * 70}\n"
            f"[fin — tokens in={final.usage.input_tokens} "
            f"out={final.usage.output_tokens} "
            f"stop={final.stop_reason}]"
        )

    except anthropic.AuthenticationError:
        print("\nError: ANTHROPIC_API_KEY invalida.", file=sys.stderr)
        sys.exit(2)
    except anthropic.RateLimitError as exc:
        print(f"\nError: rate limit. Reintenta en unos segundos. {exc}", file=sys.stderr)
        sys.exit(3)
    except anthropic.APIStatusError as exc:
        print(f"\nError API {exc.status_code}: {exc.message}", file=sys.stderr)
        sys.exit(4)


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
