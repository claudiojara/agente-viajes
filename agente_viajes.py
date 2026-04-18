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

import argparse
import json
import os
import sys
from datetime import datetime
from typing import Any

import anthropic
import requests

PERFIL_FAMILIA_DEFAULT = {
    "adultos": 2,
    "ninos": [{"edad": 9, "genero": "niño"}, {"edad": 14, "genero": "niña"}],
    "origen": "Santiago de Chile",
    "duracion_dias": 4,
    "destinos": ["Brasil", "Argentina"],
    "presupuesto_clp": None,
    "moneda": "CLP",
}


def render_perfil(cfg: dict[str, Any]) -> str:
    ninos = ", ".join(f"{n['genero']} de {n['edad']}" for n in cfg["ninos"])
    presupuesto = (
        f"- Presupuesto total familia aprox: {cfg['presupuesto_clp']:,} CLP"
        if cfg.get("presupuesto_clp")
        else "- Sin presupuesto fijado; optimizar relación precio/valor"
    )
    return f"""
Perfil del grupo:
- {cfg['adultos']} adultos
- Niños: {ninos}
- Duración objetivo del paquete: ~{cfg['duracion_dias']} días ({cfg['duracion_dias'] - 1} noches)
- Destinos prioritarios: {', '.join(cfg['destinos'])}
- Intereses: atracciones aptas para adultos Y niños (parques temáticos, playas
  familiares, parques acuáticos, naturaleza accesible, ciudades con actividades
  culturales pero no demasiado "adultas")
- Salida: {cfg['origen']} como ciudad origen
- Moneda preferida: {cfg['moneda']}
{presupuesto}
"""

def construir_sistema(cfg: dict[str, Any], salida_json: bool) -> str:
    formato = (
        "Formato final: responde con un objeto JSON válido que cumpla este "
        "esquema:\n"
        '{"top": [{"rank": int, "destino": str, "pais": str, '
        '"hotel": str, "fechas_sugeridas": "YYYY-MM-DD a YYYY-MM-DD", '
        '"noches": int, "precio_total_familia_clp": int|null, '
        '"precio_total_familia_usd": int|null, "incluye": [str], '
        '"no_incluye": [str], "atracciones_familiares": [str], "url": str, '
        '"fuente": str, "notas": str}]}\n'
        "No incluyas texto fuera del JSON."
        if salida_json
        else "Formato: Markdown claro, tablas donde ayude, sin emojis."
    )
    return f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{render_perfil(cfg)}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl y
   cocha.com. Prioriza Falabella Viajes y Cocha cuando haya resultado real.

2. Para CADA candidato prometedor, llama `firecrawl_scrape` con la URL exacta
   de la oferta para obtener precio, fechas y qué incluye en markdown limpio.
   NO inventes precios: si la página no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para el perfil de niños del grupo
     (obligatorio: 2-3 atracciones específicas aptas para todas las edades)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia en CLP y USD
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta en los próximos 2-6 meses

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

{formato}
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
            "viajesfalabella.cl",
            "falabella.com",
            "despegar.com",
            "despegar.cl",
            "atrapalo.cl",
            "turavion.com",
            "cocoa.travel",
            "travelsecurity.cl",
            "cocha.com",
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
    """Despacha llamadas a herramientas client-side."""
    if nombre == "firecrawl_scrape":
        resultado = firecrawl_scrape(
            url=entrada["url"],
            only_main=entrada.get("only_main", True),
        )
        return json.dumps(resultado, ensure_ascii=False)
    return json.dumps({"error": f"herramienta desconocida: {nombre}"})


def buscar_paquetes(
    pregunta_usuario: str | None = None,
    cfg: dict[str, Any] | None = None,
    salida_json: bool = False,
) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cfg = cfg or PERFIL_FAMILIA_DEFAULT
    cliente = anthropic.Anthropic()
    sistema = construir_sistema(cfg, salida_json)

    integrantes = cfg["adultos"] + len(cfg["ninos"])
    prompt_default = (
        f"Busca las mejores ofertas VIGENTES de paquetes turísticos de "
        f"~{cfg['duracion_dias']} días desde {cfg['origen']} a destinos de "
        f"{' y '.join(cfg['destinos'])} para una familia de {integrantes} "
        f"personas ({cfg['adultos']} adultos + "
        f"{', '.join(n['genero'] + ' de ' + str(n['edad']) for n in cfg['ninos'])}). "
        "Prioriza Falabella Viajes, Cocha y Despegar. Usa firecrawl_scrape "
        "para leer las páginas de ofertas concretas y extraer precio real. "
        "Propón fechas concretas en los próximos 2-6 meses y entrega un TOP 3 "
        "con URLs reales y precios totales familia."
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
            system=sistema,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=mensajes,
        )

        # Imprime lo generado en esta iteración
        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
            elif bloque.type == "tool_use":
                print(
                    f"\n[llamada tool: {bloque.name}({json.dumps(bloque.input, ensure_ascii=False)[:150]})]"
                )
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                print(f"\n[web_search: {consulta}]")

        # Gate de salida
        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]"
            )
            return

        # pause_turn: solo re-enviar sin añadir user message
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

        # stop_reason inesperado
        print(f"\n[stop_reason inesperado: {respuesta.stop_reason}]")
        return

    print(f"\n[máximo de {max_iteraciones} iteraciones alcanzado]")


def parsear_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Agente de viajes familiar para Sudamérica (Brasil/Argentina).",
    )
    parser.add_argument(
        "pregunta",
        nargs="*",
        help="Pregunta libre para el agente (opcional).",
    )
    parser.add_argument("--origen", default=PERFIL_FAMILIA_DEFAULT["origen"])
    parser.add_argument(
        "--duracion",
        type=int,
        default=PERFIL_FAMILIA_DEFAULT["duracion_dias"],
        help="Días del paquete (default 4).",
    )
    parser.add_argument(
        "--adultos", type=int, default=PERFIL_FAMILIA_DEFAULT["adultos"]
    )
    parser.add_argument(
        "--ninos",
        default="9,14",
        help="Edades de los niños separadas por coma. Default: 9,14",
    )
    parser.add_argument(
        "--presupuesto",
        type=int,
        default=None,
        help="Presupuesto total familia en CLP (opcional).",
    )
    parser.add_argument(
        "--destinos",
        default="Brasil,Argentina",
        help="Destinos prioritarios separados por coma.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emitir salida final como JSON estructurado.",
    )
    return parser.parse_args(argv)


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

    args = parsear_args(sys.argv[1:])
    edades = [int(e.strip()) for e in args.ninos.split(",") if e.strip()]
    cfg = {
        "adultos": args.adultos,
        "ninos": [{"edad": e, "genero": "niño/a"} for e in edades],
        "origen": args.origen,
        "duracion_dias": args.duracion,
        "destinos": [d.strip() for d in args.destinos.split(",") if d.strip()],
        "presupuesto_clp": args.presupuesto,
        "moneda": "CLP",
    }
    pregunta = " ".join(args.pregunta) if args.pregunta else None
    buscar_paquetes(pregunta, cfg=cfg, salida_json=args.json)
