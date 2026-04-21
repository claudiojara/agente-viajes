"""
Agente de Viajes - Sudamerica para familias.

Stack:
- Claude Opus 4.7 con pensamiento adaptativo y effort xhigh (sweet spot agentico)
- web_search_20260209 (descubrimiento + dynamic filtering automatico)
- web_fetch_20260209 (lectura de paginas concretas de ofertas, sin Firecrawl)
- Streaming (max_tokens alto para reportes detallados)

Busca paquetes turisticos vigentes de ~4 dias a Brasil/Argentina para una
familia de 2 adultos + nino 9 + nina 14. Prioriza Falabella Viajes.
Guarda el TOP 3 en un archivo Markdown con timestamp.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import anthropic

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 nino de 9 anos
- 1 nina de 14 anos
- Duracion objetivo del paquete: ~4 dias (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamerica en general como alternativa)
- Intereses: atracciones aptas para adultos Y ninos (parques tematicos,
  playas familiares, parques acuaticos, naturaleza accesible, ciudades con
  actividades culturales pero no demasiado "adultas")
- Salida: Chile (Santiago) como ciudad origen por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); tambien mostrar USD si aparece
"""

ALLOWED_DOMAINS = [
    # Agencias chilenas
    "viajes.falabella.com",
    "falabella.com",
    "despegar.cl",
    "despegar.com",
    "atrapalo.cl",
    "turavion.com",
    "cocoa.travel",
    "travelsecurity.cl",
    "latam.com",
    # Brasil
    "cvc.com.br",
    "decolar.com",
    # Reviews / metadata
    "booking.com",
    "tripadvisor.cl",
    "tripadvisor.com",
    "hoteles.com",
]


def construir_sistema() -> str:
    hoy = datetime.now()
    ventana_desde = hoy + timedelta(days=45)   # ~1.5 meses
    ventana_hasta = hoy + timedelta(days=180)  # ~6 meses
    return f"""Eres un agente de viajes experto en Sudamerica que arma propuestas
familiares concretas. Hoy es {hoy.strftime('%Y-%m-%d')}.

{PERFIL_FAMILIA}

Ventana de fechas objetivo: entre {ventana_desde.strftime('%Y-%m-%d')} y
{ventana_hasta.strftime('%Y-%m-%d')}. Propon fechas especificas de ~4 dias
(3 noches) dentro de esa ventana.

Flujo obligatorio:

1. Usa `web_search` para descubrir ofertas vigentes. Empieza por
   viajes.falabella.com y luego despegar.cl, atrapalo.cl, turavion.com,
   cocoa.travel, travelsecurity.cl, cvc.com.br. Varia los terminos de
   busqueda (por destino, por tipo de paquete, por mes).

2. Para CADA candidato prometedor, llama `web_fetch` con la URL exacta de
   la oferta para leer precio, fechas, hotel y que incluye. NO inventes
   datos: si la pagina no muestra precio o fechas claras, dilo.

3. Entrega al final un TOP 3 ranqueado. Para cada opcion incluye:
   - Destino y por que sirve para nino de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones especificas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Que incluye y que NO incluye (vuelos, traslados, comidas)
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 dias
   - Una linea de "riesgo/letra chica" (ej. precio por persona vs total,
     temporada alta, cambio de moneda, etc.)

Prefiere 2 opciones reales a 5 ficticias. Si una oferta esta caducada o
sin precio, dilo en vez de inventar.

Formato de salida: Markdown claro, tablas donde ayuden, sin emojis.
Cierra con una recomendacion de 2-3 lineas sobre cual elegir y por que.
"""


TOOLS = [
    {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 12,
        "allowed_domains": ALLOWED_DOMAINS,
    },
    {
        "type": "web_fetch_20260209",
        "name": "web_fetch",
        "max_uses": 10,
        "allowed_domains": ALLOWED_DOMAINS,
    },
]


PROMPT_DEFAULT = (
    "Busca las mejores ofertas VIGENTES de paquetes turisticos de ~4 dias "
    "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
    "familia de 2 adultos + nino de 9 + nina de 14. Prioriza Falabella "
    "Viajes y competidores directos. Usa web_fetch para verificar precio "
    "real en las paginas de las ofertas. Propon fechas concretas en los "
    "proximos 2-6 meses y entrega un TOP 3 con URLs reales y precios "
    "totales familia de 4."
)


def guardar_reporte(texto: str) -> Path:
    """Guarda el texto final como reporte Markdown con timestamp."""
    carpeta = Path("reportes")
    carpeta.mkdir(exist_ok=True)
    nombre = datetime.now().strftime("viajes_%Y%m%d_%H%M%S.md")
    destino = carpeta / nombre
    destino.write_text(texto, encoding="utf-8")
    return destino


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el agente con streaming hasta entregar el TOP 3."""
    cliente = anthropic.Anthropic()
    sistema = construir_sistema()

    mensajes: list[dict] = [
        {"role": "user", "content": pregunta_usuario or PROMPT_DEFAULT}
    ]

    # Acumulamos todo el texto generado por el modelo en la ejecucion
    texto_final_partes: list[str] = []
    iteracion = 0
    max_iteraciones = 8

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteracion {iteracion}]\n{'=' * 70}")

        with cliente.messages.stream(
            model="claude-opus-4-7",
            max_tokens=32000,
            system=sistema,
            thinking={"type": "adaptive", "display": "summarized"},
            output_config={"effort": "xhigh"},
            tools=TOOLS,
            messages=mensajes,
        ) as stream:
            for event in stream:
                if event.type == "content_block_start":
                    block = event.content_block
                    if block.type == "server_tool_use":
                        if block.name == "web_search":
                            print("\n[web_search...]", flush=True)
                        elif block.name == "web_fetch":
                            print("\n[web_fetch...]", flush=True)
                    elif block.type == "text":
                        print("\n", end="", flush=True)
                elif event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "text_delta":
                        print(delta.text, end="", flush=True)
                        texto_final_partes.append(delta.text)
                    elif delta.type == "input_json_delta":
                        # Argumentos de tool streaming - los ignoramos en consola
                        pass

            respuesta = stream.get_final_message()

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n\n[fin - tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]"
            )
            texto_final = "".join(texto_final_partes)
            if texto_final.strip():
                destino = guardar_reporte(texto_final)
                print(f"[reporte guardado en {destino}]")
            return

        if respuesta.stop_reason == "pause_turn":
            # El server-side loop pauso; re-enviamos para que continue
            mensajes.append({"role": "assistant", "content": respuesta.content})
            continue

        print(f"\n[stop_reason inesperado: {respuesta.stop_reason}]")
        return

    print(f"\n[maximo de {max_iteraciones} iteraciones alcanzado]")


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
