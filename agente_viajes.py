"""
Agente de Viajes — Sudamérica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo.
- web_search de Anthropic (descubrimiento de ofertas reales).
- Firecrawl (scrape estructurado de páginas de ofertas con precios/fechas).

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina y propone un
TOP 3 con URL real, precio total familia de 4, ventana de fechas concreta y
atracciones verificadas para un niño de 9 y una niña de 14.

Uso:
    python agente_viajes.py                        # prompt por defecto
    python agente_viajes.py "pregunta libre"       # prompt custom
    python agente_viajes.py --json                 # salida JSON estructurada
    python agente_viajes.py --mes julio --presupuesto 2500000
    python agente_viajes.py --destino brasil --origen "Santiago"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from typing import Any

import anthropic
import requests

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 niño de 9 años
- 1 niña de 14 años
- Duración objetivo del paquete: ~4 días (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamérica en general como alternativa)
- Salida: Chile (Santiago) como ciudad origen por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); también mostrar USD si aparece
"""

# Atracciones verificadas aptas para niño de 9 Y adolescente de 14.
# El modelo las usa como ancla para no inventar datos y priorizar destinos
# realmente family-friendly.
CATALOGO_ATRACCIONES = """
Atracciones reales aptas para familia con niño de 9 y adolescente de 14:

BRASIL:
- Rio de Janeiro: Cristo Redentor, Pan de Azúcar, AquaRio (acuario), Parque Lage, playas Copacabana/Ipanema.
- Foz do Iguaçu: Cataratas lado brasileño, Parque das Aves, Itaipu iluminada.
- Florianópolis / Balneário Camboriú: playas familiares, Beto Carrero World (mayor parque temático LATAM) a 2h.
- Sao Paulo: Parque da Mônica, Aquário de São Paulo, Catavento Cultural, Zoológico.
- Salvador de Bahía: Pelourinho, Projeto Tamar (tortugas), Praia do Forte.
- Natal / Porto de Galinhas: buggies en dunas, playas de piscinas naturales.

ARGENTINA:
- Bariloche: Cerro Catedral (ski/nieve según temporada), Cerro Campanario, Circuito Chico, chocolaterías, Isla Victoria.
- Buenos Aires: Parque de la Costa, Temaikén (bioparque), Museo de los Niños Abasto, La Boca, Tigre.
- Mendoza: Parque Aconcagua, rafting familiar Potrerillos, termas Cacheuta.
- Iguazú (lado argentino): Cataratas, Tren Ecológico, Isla San Martín, Selva Misionera.
- Ushuaia: Tren del Fin del Mundo, Canal de Beagle (pingüinos), Glaciar Martial.
- Córdoba / Villa Carlos Paz: Aerosilla, parques temáticos, sierras.

URUGUAY / ALTERNATIVAS:
- Punta del Este / Colonia: playas, Casapueblo, barrio histórico.
"""


def _rango_fechas_sugerido() -> str:
    """Genera 3 ventanas concretas de 4 días en los próximos 2–6 meses."""
    hoy = datetime.now()
    ventanas = []
    for meses in (2, 4, 6):
        inicio = hoy + timedelta(days=30 * meses)
        fin = inicio + timedelta(days=3)
        ventanas.append(
            f"{inicio.strftime('%d-%b-%Y')} a {fin.strftime('%d-%b-%Y')}"
        )
    return "Ejemplos de ventanas de 4 días a considerar: " + "; ".join(ventanas)


def construir_sistema(perfil: str, extras: str = "") -> str:
    return f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{perfil}

{CATALOGO_ATRACCIONES}

{_rango_fechas_sugerido()}

{extras}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas VIGENTES en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl,
   cvc.com.br. Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `firecrawl_scrape` con la URL exacta
   de la oferta para obtener precio, fechas y qué incluye en markdown limpio.
   NO inventes precios: si la página no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambos del catálogo)
   - Hotel o alojamiento con nombre real
   - Precio aproximado TOTAL familia de 4 en CLP y USD
   - Qué incluye (vuelo, hotel, traslados, desayuno) y qué NO incluye
   - URL real (obligatorio, verificada vía firecrawl_scrape)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses
   - Pros y contras (1 frase cada uno)

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayude, sin emojis.
"""


FIRECRAWL_BASE = "https://api.firecrawl.dev/v1"


def firecrawl_scrape(url: str, only_main: bool = True) -> dict[str, Any]:
    """Llama a Firecrawl v1 /scrape y devuelve markdown + metadata.

    Devuelve dict con: url, markdown, title, status. Si hay error devuelve
    {"error": "..."} para que el modelo pueda reaccionar.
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
    # Trunca markdown gigante para no saturar el contexto.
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
    """Despacha llamadas a herramientas client-side."""
    if nombre == "firecrawl_scrape":
        resultado = firecrawl_scrape(
            url=entrada["url"],
            only_main=entrada.get("only_main", True),
        )
        return json.dumps(resultado, ensure_ascii=False)
    return json.dumps({"error": f"herramienta desconocida: {nombre}"})


def construir_prompt_usuario(args: argparse.Namespace) -> str:
    """Construye el prompt inicial a partir de los argumentos CLI."""
    if args.pregunta:
        return " ".join(args.pregunta)

    partes = [
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días",
        f"desde {args.origen} a destinos de",
    ]
    if args.destino == "brasil":
        partes.append("Brasil")
    elif args.destino == "argentina":
        partes.append("Argentina")
    else:
        partes.append("Brasil y Argentina")

    partes.append(
        "para una familia de 2 adultos + niño de 9 + niña de 14. "
        "Prioriza Falabella Viajes y competidores directos. "
        "Usa firecrawl_scrape para leer las páginas de ofertas concretas "
        "y extraer precio real."
    )

    if args.mes:
        partes.append(f"Preferencia de salida: mes de {args.mes}.")
    else:
        partes.append("Propón fechas concretas en los próximos 2-6 meses.")

    if args.presupuesto:
        partes.append(
            f"Presupuesto tope familia de 4: {args.presupuesto:,} CLP. "
            "Descarta opciones que claramente superen ese tope."
        )

    if args.json:
        partes.append(
            "Al final del análisis en markdown, agrega un bloque ```json con "
            "una lista `top3` de objetos {rank, destino, hotel, precio_clp, "
            "precio_usd, fechas, url, incluye, no_incluye, atracciones, "
            "pros, contras}."
        )

    partes.append("Entrega un TOP 3 con URLs reales y precios totales familia de 4.")
    return " ".join(partes)


def buscar_paquetes(args: argparse.Namespace) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()

    sistema = construir_sistema(PERFIL_FAMILIA)
    prompt = construir_prompt_usuario(args)

    mensajes: list[dict[str, Any]] = [{"role": "user", "content": prompt}]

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

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
            elif bloque.type == "tool_use":
                print(
                    f"\n[llamada tool: {bloque.name}"
                    f"({json.dumps(bloque.input, ensure_ascii=False)[:150]})]"
                )
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                print(f"\n[web_search: {consulta}]")

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]"
            )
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


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Agente de viajes familiar — Sudamérica (Brasil/Argentina)."
    )
    parser.add_argument(
        "pregunta",
        nargs="*",
        help="Pregunta libre opcional (ignora otros flags si se entrega).",
    )
    parser.add_argument(
        "--destino",
        choices=["brasil", "argentina", "ambos"],
        default="ambos",
        help="País prioritario (default: ambos).",
    )
    parser.add_argument(
        "--origen",
        default="Chile (Santiago)",
        help="Ciudad origen (default: Chile Santiago).",
    )
    parser.add_argument(
        "--mes",
        help="Mes preferido de salida (ej: julio, octubre).",
    )
    parser.add_argument(
        "--presupuesto",
        type=int,
        help="Presupuesto tope familia de 4 en CLP (ej: 2500000).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Pide a Claude que agregue bloque JSON estructurado con el TOP 3.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args(sys.argv[1:])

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

    buscar_paquetes(args)
