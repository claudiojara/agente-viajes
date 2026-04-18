"""
Agente de Viajes — Sudamérica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo y prompt caching.
- web_search de Anthropic (descubrimiento de ofertas en dominios permitidos).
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

PERFIL_FAMILIA_DEFAULT = {
    "adultos": 2,
    "ninos": [
        {"edad": 9, "genero": "niño"},
        {"edad": 14, "genero": "niña"},
    ],
    "duracion_dias": 4,
    "origen": "Santiago, Chile",
    "destinos_prioritarios": ["Brasil", "Argentina"],
    "destinos_alternativos": ["Perú", "Uruguay", "Colombia"],
    "intereses": [
        "parques temáticos",
        "playas familiares",
        "parques acuáticos",
        "naturaleza accesible",
        "ciudades con actividades culturales aptas para niños",
    ],
    "moneda_comparacion": "CLP",
    "mostrar_tambien": "USD",
    "ventana_meses": "próximos 2-6 meses",
}


def render_perfil(perfil: dict[str, Any]) -> str:
    ninos_txt = ", ".join(
        f"{n['genero']} de {n['edad']} años" for n in perfil["ninos"]
    )
    return f"""
Perfil del grupo:
- {perfil['adultos']} adultos
- {ninos_txt}
- Duración objetivo del paquete: ~{perfil['duracion_dias']} días ({perfil['duracion_dias'] - 1} noches)
- Destinos prioritarios: {', '.join(perfil['destinos_prioritarios'])}
- Destinos alternativos: {', '.join(perfil['destinos_alternativos'])}
- Intereses: {', '.join(perfil['intereses'])}
- Salida: {perfil['origen']}
- Moneda preferida para comparar: {perfil['moneda_comparacion']} (mostrar también {perfil['mostrar_tambien']})
- Ventana de fechas aceptable: {perfil['ventana_meses']}
"""


def construir_sistema(perfil: dict[str, Any]) -> str:
    return f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.
{render_perfil(perfil)}
Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `firecrawl_scrape` con la URL exacta
   de la oferta para obtener precio, fechas y qué incluye en markdown limpio.
   NO inventes precios: si la página no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para el niño y la adolescente
     (obligatorio: 2-3 atracciones específicas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia en {perfil['moneda_comparacion']} y {perfil['mostrar_tambien']}
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~{perfil['duracion_dias']} días en los {perfil['ventana_meses']}

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayude, sin emojis.
"""


FIRECRAWL_BASE = "https://api.firecrawl.dev/v1"


def firecrawl_scrape(url: str, only_main: bool = True) -> dict[str, Any]:
    """Llama a Firecrawl v1 /scrape y devuelve markdown + metadata."""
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
    },
]


def ejecutar_tool(nombre: str, entrada: dict[str, Any]) -> str:
    if nombre == "firecrawl_scrape":
        resultado = firecrawl_scrape(
            url=entrada["url"],
            only_main=entrada.get("only_main", True),
        )
        return json.dumps(resultado, ensure_ascii=False)
    return json.dumps({"error": f"herramienta desconocida: {nombre}"})


def cargar_perfil(ruta: str | None) -> dict[str, Any]:
    if not ruta:
        return PERFIL_FAMILIA_DEFAULT
    texto = Path(ruta).read_text(encoding="utf-8")
    data = json.loads(texto)
    merged = {**PERFIL_FAMILIA_DEFAULT, **data}
    return merged


def buscar_paquetes(
    pregunta_usuario: str | None,
    perfil: dict[str, Any],
    salida_md: str | None,
    max_iteraciones: int,
) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()
    sistema = construir_sistema(perfil)

    prompt_default = (
        f"Busca las mejores ofertas VIGENTES de paquetes turísticos de "
        f"~{perfil['duracion_dias']} días desde {perfil['origen']} a destinos de "
        f"{' y '.join(perfil['destinos_prioritarios'])} para una familia de "
        f"{perfil['adultos']} adultos + "
        + " + ".join(f"{n['genero']} de {n['edad']}" for n in perfil["ninos"])
        + ". Prioriza Falabella Viajes y competidores directos. Usa "
        "firecrawl_scrape para leer las páginas de ofertas concretas y extraer "
        "precio real. Propón fechas concretas en los "
        f"{perfil['ventana_meses']} y entrega un TOP 3 con URLs reales y "
        "precios totales familia."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    sistema_cached = [
        {
            "type": "text",
            "text": sistema,
            "cache_control": {"type": "ephemeral"},
        }
    ]

    texto_total: list[str] = []
    iteracion = 0

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        respuesta = cliente.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=sistema_cached,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=mensajes,
        )

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
                texto_total.append(bloque.text)
            elif bloque.type == "tool_use":
                print(
                    f"\n[llamada tool: {bloque.name}("
                    f"{json.dumps(bloque.input, ensure_ascii=False)[:150]})]"
                )
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                print(f"\n[web_search: {consulta}]")

        if respuesta.stop_reason == "end_turn":
            uso = respuesta.usage
            print(
                f"\n[fin — tokens in={uso.input_tokens} out={uso.output_tokens}"
                f" cache_read={getattr(uso, 'cache_read_input_tokens', 0)}"
                f" cache_create={getattr(uso, 'cache_creation_input_tokens', 0)}]"
            )
            if salida_md:
                Path(salida_md).write_text(
                    "\n\n".join(texto_total), encoding="utf-8"
                )
                print(f"[propuesta guardada en {salida_md}]")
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Agente de viajes familiar para Sudamérica"
    )
    parser.add_argument(
        "pregunta",
        nargs="*",
        help="Pregunta/instrucción libre para el agente (opcional)",
    )
    parser.add_argument(
        "--perfil",
        help="Ruta a JSON con perfil familiar (sobreescribe defaults)",
    )
    parser.add_argument(
        "--salida",
        help="Ruta de archivo markdown donde guardar la propuesta final",
    )
    parser.add_argument(
        "--max-iter",
        type=int,
        default=15,
        help="Máximo de iteraciones del loop agéntico (default 15)",
    )
    args = parser.parse_args()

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

    perfil = cargar_perfil(args.perfil)
    pregunta = " ".join(args.pregunta) if args.pregunta else None
    buscar_paquetes(
        pregunta_usuario=pregunta,
        perfil=perfil,
        salida_md=args.salida,
        max_iteraciones=args.max_iter,
    )


if __name__ == "__main__":
    main()
