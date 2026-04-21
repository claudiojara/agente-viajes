"""
Agente de Viajes — Sudamerica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo y effort=high.
- web_search de Anthropic (descubrimiento de ofertas, domain-restricted).
- Firecrawl (scrape estructurado de paginas concretas).
    * Por defecto se usa como herramienta cliente (HTTP a api.firecrawl.dev).
    * Alternativamente como MCP remoto nativo (env AGENTE_USE_MCP=1).
- Prompt caching en el system prompt para abaratar iteraciones.
- Guardado del TOP 3 final en un reporte markdown.

Busca paquetes turisticos vigentes de ~4 dias a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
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


def construir_sistema(hoy: date) -> str:
    """Construye el system prompt. Se calcula una sola vez al iniciar la corrida
    para mantener el prefijo estable y habilitar el cache."""
    desde = hoy + timedelta(days=45)
    hasta = hoy + timedelta(days=180)
    return f"""Eres un agente de viajes experto en Sudamerica que arma propuestas
familiares concretas. Hoy es {hoy.isoformat()}.

{PERFIL_FAMILIA}

Ventana de salida aceptable: entre {desde.isoformat()} y {hasta.isoformat()}
(aprox 1.5 a 6 meses desde hoy).

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en viajes.falabella.com,
   despegar.cl, atrapalo.cl, turavion.com, cocoa.travel, travelsecurity.cl.
   Prioriza Falabella Viajes cuando haya resultado real.

2. Para CADA candidato prometedor, llama `firecrawl_scrape` con la URL exacta
   de la oferta para obtener precio, fechas y que incluye en markdown limpio.
   NO inventes precios: si la pagina no los muestra claramente, dilo.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por que sirve para nino de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones especificas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Que incluye y que NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 dias dentro de la ventana aceptable

Si una oferta esta caducada o el precio no aparece, DILO explicitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato final: Markdown claro, tablas donde ayude, sin emojis. Al final
incluye un bloque ```json con la estructura:
{{"top": [
    {{"destino": "...", "pais": "...", "hotel": "...",
      "precio_clp_total": 0, "precio_usd_total": 0,
      "incluye": "...", "no_incluye": "...",
      "url": "https://...", "fechas": "YYYY-MM-DD a YYYY-MM-DD",
      "atracciones_familia": ["...", "..."]}}
]}}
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


def construir_tools() -> list[dict[str, Any]]:
    return [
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
                "usando Firecrawl. Usalo para leer paginas de ofertas concretas "
                "(Falabella Viajes, Despegar, etc.) y sacar precio, fechas, "
                "hotel y que incluye. Devuelve markdown truncado a 15k chars."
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


def extraer_texto_final(contenido: list[Any]) -> str:
    partes = []
    for bloque in contenido:
        if getattr(bloque, "type", None) == "text":
            partes.append(bloque.text)
    return "\n".join(partes).strip()


def guardar_reporte(texto: str, hoy: date) -> Path:
    salida = Path(f"reporte_viajes_{hoy.isoformat()}.md")
    salida.write_text(texto, encoding="utf-8")
    return salida


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el bucle agentico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()
    hoy = date.today()
    sistema_texto = construir_sistema(hoy)

    # System como bloque con cache_control para reutilizar el prefijo en cada
    # iteracion del loop agentico.
    sistema_bloques = [
        {
            "type": "text",
            "text": sistema_texto,
            "cache_control": {"type": "ephemeral"},
        }
    ]

    tools = construir_tools()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turisticos de ~4 dias "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + nino de 9 + nina de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa firecrawl_scrape para leer las "
        "paginas de ofertas concretas y extraer precio real. Propon fechas "
        "concretas dentro de la ventana indicada y entrega un TOP 3 con URLs "
        "reales y precios totales familia de 4."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    iteracion = 0
    max_iteraciones = 15
    ultima_respuesta = None

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteracion {iteracion}]\n{'=' * 70}")

        respuesta = cliente.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=sistema_bloques,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=tools,
            messages=mensajes,
        )
        ultima_respuesta = respuesta

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
            elif bloque.type == "tool_use":
                entrada_str = json.dumps(bloque.input, ensure_ascii=False)[:150]
                print(f"\n[tool: {bloque.name}({entrada_str})]")
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query", bloque.input)
                print(f"\n[web_search: {consulta}]")

        uso = respuesta.usage
        print(
            f"\n[tokens in={uso.input_tokens} out={uso.output_tokens} "
            f"cache_read={getattr(uso, 'cache_read_input_tokens', 0)} "
            f"cache_write={getattr(uso, 'cache_creation_input_tokens', 0)}]"
        )

        if respuesta.stop_reason == "end_turn":
            texto_final = extraer_texto_final(respuesta.content)
            if texto_final:
                ruta = guardar_reporte(texto_final, hoy)
                print(f"\n[reporte guardado en {ruta}]")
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
    if ultima_respuesta is not None:
        texto_final = extraer_texto_final(ultima_respuesta.content)
        if texto_final:
            ruta = guardar_reporte(texto_final, hoy)
            print(f"[reporte parcial guardado en {ruta}]")


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    if not os.getenv("FIRECRAWL_API_KEY"):
        print(
            "Aviso: FIRECRAWL_API_KEY no esta en el entorno. El agente seguira "
            "funcionando pero firecrawl_scrape fallara en cada llamada.",
            file=sys.stderr,
        )

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
