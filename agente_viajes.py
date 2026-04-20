"""
Agente de Viajes - Sudamerica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo.
- web_search server-side de Anthropic (descubrimiento de ofertas).
- web_fetch server-side de Anthropic (fallback de lectura de URLs).
- Firecrawl: opcionalmente como remote MCP server (preferido) o como
  herramienta cliente via REST (fallback).

Busca paquetes turisticos vigentes de ~4 dias a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.

Uso:
    python agente_viajes.py                    # corrida normal (necesita API keys)
    python agente_viajes.py "pregunta libre"   # pregunta personalizada
    python agente_viajes.py --demo             # imprime TOP 3 hardcoded sin APIs
    python agente_viajes.py --mcp              # usa Firecrawl como remote MCP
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

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 nino de 9 anos
- 1 nina de 14 anos
- Duracion objetivo del paquete: ~4 dias (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamerica en general como alternativa)
- Intereses: atracciones aptas para adultos Y ninos (parques tematicos, playas
  familiares, parques acuaticos, naturaleza accesible, ciudades con actividades
  culturales pero no demasiado "adultas")
- Salida: Chile (Santiago) como ciudad origen por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); tambien mostrar USD si aparece
"""

SISTEMA = f"""Eres un agente de viajes experto en Sudamerica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, intenta leer la URL exacta de la oferta:
   - Si tienes `firecrawl_scrape` (cliente o MCP), usalo - evade bloqueos.
   - Si no, usa `web_fetch` server-side como fallback.
   NO inventes precios: si la pagina no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por que sirve para nino de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones especificas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Que incluye y que NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 dias en los proximos 2-6 meses

Si una oferta esta caducada o el precio no aparece, DILO explicitamente en vez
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


def construir_tools(usar_firecrawl_cliente: bool) -> list[dict[str, Any]]:
    """Arma la lista de tools para la llamada a Claude.

    web_search y web_fetch son server-side (los ejecuta Anthropic).
    firecrawl_scrape solo se incluye en modo cliente (cuando NO se usa MCP).
    """
    tools: list[dict[str, Any]] = [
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
            "type": "web_fetch_20250910",
            "name": "web_fetch",
            "max_uses": 10,
        },
    ]

    if usar_firecrawl_cliente:
        tools.append(
            {
                "name": "firecrawl_scrape",
                "description": (
                    "Extrae el contenido principal de una URL como markdown limpio "
                    "usando Firecrawl. Usalo para leer paginas de ofertas concretas "
                    "(Falabella Viajes, Despegar, etc.) cuando web_fetch falle por "
                    "bloqueo de bot. Devuelve markdown truncado a 15k chars."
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


def construir_mcp_servers() -> list[dict[str, Any]]:
    """Configura Firecrawl como remote MCP server (preferido sobre REST).

    Requiere FIRECRAWL_API_KEY. Anthropic se conecta al MCP server de
    Firecrawl y expone sus tools al modelo automaticamente.
    """
    api_key = os.getenv("FIRECRAWL_API_KEY")
    if not api_key:
        return []
    return [
        {
            "type": "url",
            "url": f"https://mcp.firecrawl.dev/{api_key}/v2/sse",
            "name": "firecrawl",
            "tool_configuration": {
                "enabled": True,
                "allowed_tools": ["firecrawl_scrape", "firecrawl_search"],
            },
        }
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


def buscar_paquetes(pregunta_usuario: str | None = None, usar_mcp: bool = False) -> None:
    """Corre el bucle agentico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turisticos de ~4 dias "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + nino de 9 + nina de 14. Prioriza Falabella "
        "Viajes y competidores directos. Lee las paginas de ofertas con "
        "firecrawl o web_fetch para extraer precio real. Propon fechas "
        "concretas en los proximos 2-6 meses y entrega un TOP 3 con URLs "
        "reales y precios totales familia de 4."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    # Modo MCP: Firecrawl se conecta como remote MCP y NO incluimos firecrawl_scrape cliente
    mcp_servers = construir_mcp_servers() if usar_mcp else []
    tools = construir_tools(usar_firecrawl_cliente=not usar_mcp)

    iteracion = 0
    max_iteraciones = 15

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteracion {iteracion}]\n{'=' * 70}")

        kwargs: dict[str, Any] = dict(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=SISTEMA,
            thinking={"type": "adaptive"},
            tools=tools,
            messages=mensajes,
        )
        if mcp_servers:
            kwargs["mcp_servers"] = mcp_servers
            kwargs["betas"] = ["mcp-client-2025-04-04"]

        if mcp_servers:
            respuesta = cliente.beta.messages.create(**kwargs)
        else:
            respuesta = cliente.messages.create(**kwargs)

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
            elif bloque.type == "tool_use":
                print(
                    f"\n[tool: {bloque.name}({json.dumps(bloque.input, ensure_ascii=False)[:150]})]"
                )
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query") or bloque.input.get("url") or bloque.input
                print(f"\n[server tool {bloque.name}: {consulta}]")
            elif bloque.type == "mcp_tool_use":
                print(
                    f"\n[mcp:{bloque.server_name}.{bloque.name}({json.dumps(bloque.input, ensure_ascii=False)[:150]})]"
                )

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin - tokens in={respuesta.usage.input_tokens} "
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

    print(f"\n[maximo de {max_iteraciones} iteraciones alcanzado]")


def imprimir_demo() -> None:
    """Imprime un TOP 3 ilustrativo (sin llamar APIs).

    Pensado para revisar el formato de salida del agente y como guia
    curada de destinos sudamericanos para una familia con nino de 9
    y adolescente de 14. Los precios son referenciales y deben validarse
    en las URLs antes de reservar.
    """
    salida = """
# Agente de Viajes Familiar - TOP 3 (modo demo, referencial)

Familia: 2 adultos + nino 9 + nina 14. Origen Santiago. ~4 dias.
ATENCION: precios referenciales. Validar en cada URL antes de reservar.

## 1. Rio de Janeiro, Brasil - playa + cultura urbana

- Atracciones aptas para 9 y 14:
  - Pan de Azucar en teleferico (Bondinho)
  - AquaRio (acuario marino mas grande de Sudamerica, en el centro)
  - Cristo Redentor en tren del Corcovado
- Alojamiento sugerido: Windsor Excelsior Copacabana (frente al mar, family rooms)
- Ventana sugerida: lunes a jueves, segunda quincena de mayo 2026 (baja temporada,
  clima 25 C, mar tranquilo)
- Precio referencial familia 4: CLP 3.200.000 - 3.800.000 (USD 3.400 - 4.000)
- Incluye: vuelo SCL-GIG-SCL, 3 noches con desayuno, traslados aeropuerto-hotel
- NO incluye: tours, comidas (excepto desayuno), seguro de viaje
- Buscar en: https://viajes.falabella.com  |  https://www.despegar.cl/paquetes
- Tip: pedir habitacion con vista al mar; los chicos van a desayunar mirando Copacabana.

## 2. Bariloche, Argentina - nieve + lago (si viajan en jul-ago)

- Atracciones aptas para 9 y 14:
  - Cerro Catedral: ski escuela infantil + pistas intermedias para los grandes
  - Circuito Chico en auto (Llao Llao, Bahia Lopez) - paradas cortas, no agotan
  - Fabrica de chocolate Rapa Nui en el centro (cata + visita guiada)
- Alojamiento sugerido: Cacique Inacayal Lake Hotel (lago Nahuel Huapi, piscina)
- Ventana sugerida: martes a viernes, primera semana de julio 2026 (apertura
  temporada de nieve, evita el peak de vacaciones de invierno chileno del 14-jul)
- Precio referencial familia 4: CLP 2.400.000 - 3.000.000 (USD 2.500 - 3.150)
- Incluye: vuelo SCL-BRC-SCL, 3 noches con desayuno, traslados
- NO incluye: ticket Catedral (~USD 75/dia adulto, USD 50 nino), arriendo de equipo
- Buscar en: https://www.atrapalo.cl/vuelo+hotel/a-san-carlos-de-bariloche_d53112.html

## 3. Iguazu (lado argentino, Puerto Iguazu) - naturaleza espectacular

- Atracciones aptas para 9 y 14:
  - Cataratas del Iguazu, circuito Garganta del Diablo (pasarela accesible)
  - Gran Aventura: bote bajo las cataratas (mojarse esta GARANTIZADO, ambos
    chicos lo van a amar)
  - Parque de Aves (a metros del parque, a los chicos les encanta)
- Alojamiento sugerido: Loi Suites Iguazu (en plena selva, piscinas, kid-friendly)
- Ventana sugerida: martes a viernes, segunda semana de septiembre 2026
  (post temporada baja, sin lluvias fuertes, clima 26 C)
- Precio referencial familia 4: CLP 2.800.000 - 3.400.000 (USD 2.950 - 3.580)
- Incluye: vuelo SCL-IGR (con escala en EZE), 3 noches con desayuno, traslados
- NO incluye: entrada parque (USD 35 adulto, USD 25 menor), Gran Aventura
- Buscar en: https://www.despegar.cl  |  https://www.travelsecurity.cl/paquetes

---
Para una corrida REAL (precios y URLs en vivo), exporta ANTHROPIC_API_KEY
y FIRECRAWL_API_KEY y vuelve a correr sin --demo. O usa --mcp para que
Firecrawl se conecte como remote MCP server.
"""
    print(salida)


def main() -> None:
    parser = argparse.ArgumentParser(description="Agente de viajes familiar Sudamerica")
    parser.add_argument(
        "pregunta",
        nargs="*",
        help="Pregunta libre. Si se omite, usa el prompt por defecto.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Imprime un TOP 3 referencial sin llamar a ninguna API.",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Usa Firecrawl como remote MCP server (preferido sobre REST cliente).",
    )
    args = parser.parse_args()

    if args.demo:
        imprimir_demo()
        return

    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        print("Sugerencia: prueba 'python agente_viajes.py --demo'", file=sys.stderr)
        sys.exit(1)

    if not os.getenv("FIRECRAWL_API_KEY"):
        print(
            "Aviso: FIRECRAWL_API_KEY no esta en el entorno. El agente seguira "
            "funcionando con web_fetch server-side como fallback, pero algunos "
            "sitios (Falabella, Despegar) bloquean bots y solo Firecrawl los lee.",
            file=sys.stderr,
        )

    pregunta = " ".join(args.pregunta) if args.pregunta else None
    buscar_paquetes(pregunta, usar_mcp=args.mcp)


if __name__ == "__main__":
    main()
