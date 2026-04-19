"""
Agente de Viajes — Sudamerica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo.
- web_search de Anthropic (descubrimiento de ofertas vigentes).
- web_fetch de Anthropic (lectura server-side, sin API key extra).
- Firecrawl opcional (scrape estructurado cuando la pagina es dificil).

Busca paquetes turisticos vigentes de ~4 dias a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from typing import Any

import anthropic
import requests

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 nino de 9 anos
- 1 nina de 14 anos
- Duracion objetivo del paquete: ~4 dias (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamerica como alternativa)
- Intereses: atracciones para adultos Y ninos. Ejemplos concretos a considerar:
    * Brasil: Beto Carrero World (SC), Beach Park (Fortaleza/Aquiraz),
      Hot Park (Caldas Novas), Rio de Janeiro (Cristo, Pan de Azucar, AquaRio),
      Florianopolis, Gramado (Mini Mundo, Snowland), Foz do Iguacu lado BR.
    * Argentina: Bariloche (Cerro Catedral, chocolaterias, Circuito Chico),
      Mendoza (montana, parques acuaticos), Mar del Plata (Aquarium),
      Puerto Iguazu lado AR, Buenos Aires (Temaiken, Museo de los Ninos).
- Salida: Chile (Santiago) como ciudad origen por defecto.
- Moneda preferida para comparar: CLP (pesos chilenos); tambien USD si aparece.
"""

SISTEMA_TEMPLATE = """Eres un agente de viajes experto en Sudamerica que arma
propuestas familiares concretas. Hoy es {hoy}.

{perfil}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes priorizando
   viajes.falabella.com, despegar.cl, atrapalo.cl, turavion.com, cocha.com,
   cocoa.travel, travelsecurity.cl, viajes.cencosud.cl. Prioriza Falabella
   Viajes cuando haya resultado real, pero no descartes otras agencias.

2. Para CADA candidato prometedor, LEE la pagina real:
   - Primera opcion: usa `web_fetch` (server-side Anthropic) con la URL exacta.
   - Si web_fetch falla o la pagina es JS-heavy y FIRECRAWL esta disponible,
     usa `firecrawl_scrape` como respaldo.
   NO inventes precios: si la pagina no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por que sirve para nino de 9 y adolescente de 14
     (OBLIGATORIO: 2-3 atracciones especificas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Que incluye (vuelos, noches, traslados, tours) y que NO incluye
   - URL real (OBLIGATORIO)
   - Ventana de fechas concreta de ~4 dias en los proximos 2-6 meses
     (evita feriados locales si suben el precio mas de 30%)

Reglas anti-alucinacion:
- Si una oferta esta caducada o el precio no aparece, DILO explicitamente.
- Mejor 2 opciones reales verificadas que 5 ficticias.
- Si no encuentras precio exacto, da un rango y marca como "estimado".

Formato final: Markdown claro, tablas cuando ayuden, sin emojis.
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


ALLOWED_DOMAINS = [
    "viajes.falabella.com",
    "falabella.com",
    "despegar.com",
    "despegar.cl",
    "atrapalo.cl",
    "turavion.com",
    "cocha.com",
    "cocoa.travel",
    "travelsecurity.cl",
    "viajes.cencosud.cl",
    "cvc.com.br",
    "booking.com",
    "tripadvisor.cl",
    "tripadvisor.com",
    "latamairlines.com",
    "skyairline.com",
]


def build_tools(with_firecrawl: bool) -> list[dict[str, Any]]:
    """Arma la lista de tools segun disponibilidad de Firecrawl."""
    tools: list[dict[str, Any]] = [
        {
            "type": "web_search_20260209",
            "name": "web_search",
            "max_uses": 12,
            "allowed_domains": ALLOWED_DOMAINS,
        },
        {
            "type": "web_fetch_20250910",
            "name": "web_fetch",
            "max_uses": 15,
            "allowed_domains": ALLOWED_DOMAINS,
        },
    ]
    if with_firecrawl:
        tools.append(
            {
                "name": "firecrawl_scrape",
                "description": (
                    "Respaldo para leer paginas JS-heavy donde web_fetch "
                    "devuelve contenido vacio. Extrae el contenido principal "
                    "como markdown limpio via Firecrawl. Devuelve markdown "
                    "truncado a 15k chars."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "URL completa (https://...)",
                        },
                        "only_main": {
                            "type": "boolean",
                            "description": (
                                "Si true (default), omite headers/footer/menus."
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


def slug_timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def guardar_markdown(texto: str, carpeta: str = "resultados") -> str:
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, f"paquetes-{slug_timestamp()}.md")
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(texto)
    return ruta


def buscar_paquetes(
    pregunta_usuario: str | None,
    guardar_archivo: bool,
    max_iteraciones: int,
) -> None:
    """Corre el bucle agentico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turisticos de ~4 dias "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + nino de 9 + nina de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa web_fetch (o firecrawl_scrape si "
        "hace falta) para LEER las paginas de ofertas concretas y extraer "
        "precio, hotel y fechas reales. Propon fechas concretas de 4 dias en "
        "los proximos 2-6 meses y entrega un TOP 3 con URLs reales y precios "
        "totales familia de 4."
    )

    sistema = SISTEMA_TEMPLATE.format(
        hoy=datetime.now().strftime("%Y-%m-%d (%A)"),
        perfil=PERFIL_FAMILIA,
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    tools = build_tools(with_firecrawl=bool(os.getenv("FIRECRAWL_API_KEY")))
    bloques_texto_finales: list[str] = []

    iteracion = 0
    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteracion {iteracion}]\n{'=' * 70}")

        respuesta = cliente.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=sistema,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=tools,
            messages=mensajes,
        )

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
                bloques_texto_finales.append(bloque.text)
            elif bloque.type == "tool_use":
                entrada_fmt = json.dumps(bloque.input, ensure_ascii=False)[:150]
                print(f"\n[tool: {bloque.name}({entrada_fmt})]")
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                etiqueta = bloque.name if hasattr(bloque, "name") else "server"
                print(f"\n[{etiqueta}: {consulta}]")

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]"
            )
            break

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
        break
    else:
        print(f"\n[maximo de {max_iteraciones} iteraciones alcanzado]")

    if guardar_archivo and bloques_texto_finales:
        texto = "\n\n".join(bloques_texto_finales)
        ruta = guardar_markdown(limpiar_salida(texto))
        print(f"\n[informe guardado en: {ruta}]")


def limpiar_salida(texto: str) -> str:
    """Quita lineas de debug tipo [web_search: ...] que no queremos en el md."""
    patron = re.compile(r"^\[(tool|web_search|web_fetch|fin|server).*\]$", re.MULTILINE)
    return patron.sub("", texto).strip() + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Agente de viajes familiar para Sudamerica.",
    )
    parser.add_argument(
        "pregunta",
        nargs="*",
        help="Pregunta/filtro opcional. Si se omite, usa el prompt por defecto.",
    )
    parser.add_argument(
        "--guardar",
        action="store_true",
        help="Guarda el informe final en resultados/paquetes-<timestamp>.md",
    )
    parser.add_argument(
        "--max-iter",
        type=int,
        default=15,
        help="Maximo de iteraciones del bucle agentico (default 15).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        return 1

    if not os.getenv("FIRECRAWL_API_KEY"):
        print(
            "Aviso: FIRECRAWL_API_KEY no esta en el entorno. El agente usara "
            "web_fetch como lector principal (sin firecrawl_scrape).",
            file=sys.stderr,
        )

    pregunta = " ".join(args.pregunta) if args.pregunta else None
    buscar_paquetes(
        pregunta_usuario=pregunta,
        guardar_archivo=args.guardar,
        max_iteraciones=args.max_iter,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
