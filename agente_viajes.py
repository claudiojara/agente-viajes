"""
Agente de Viajes — Sudamérica para familias (2 adultos + niño 9 + niña 14).

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo y effort="high".
- web_search server-side (Anthropic) para descubrir ofertas vigentes.
- web_fetch server-side (Anthropic) para leer páginas completas sin costo extra.
- Firecrawl (opcional) para scrape estructurado cuando web_fetch no alcanza.

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import anthropic
import requests

PERFIL_FAMILIA = """
Perfil del grupo:
- 2 adultos
- 1 niño de 9 años
- 1 niña de 14 años (adolescente)
- Duración objetivo del paquete: ~4 días (3 noches), flexible 3-5 días
- Destinos prioritarios: Brasil y Argentina (Sudamérica en general como alternativa)
- Intereses compatibles con AMBOS niños:
  * Parques temáticos y acuáticos (Beto Carrero, Hot Park, Aldeia das Aguas)
  * Playas familiares con oleaje tranquilo (Camboriú, Florianópolis, Búzios)
  * Naturaleza accesible con caminatas cortas (Cataratas Iguazú/Foz, Bariloche)
  * Ciudades con mix cultural + entretenimiento (Buenos Aires con Tigre, Temaiken)
  * Evitar: destinos con actividades solo para adultos, nightlife como driver
- Ciudad origen por defecto: Santiago de Chile
- Moneda preferida para comparar: CLP (pesos chilenos); mostrar USD también si aparece
- Ventanas de fecha preferidas (vacaciones escolares Chile):
  * Vacaciones de invierno: 1a quincena de julio
  * Fin de semana largo / feriados puente
  * Vacaciones de verano: enero-febrero (temporada alta, precios altos)
  * Recomendable shoulder season: mayo-junio o septiembre-octubre (mejor precio)
"""

SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes. Dominios objetivo:
   viajes.falabella.com, despegar.cl, atrapalo.cl, turavion.com, cocoa.travel,
   travelsecurity.cl, cvc.com.br. Prioriza Falabella Viajes cuando haya resultado real.
   Ejemplos de queries útiles:
   - "paquete Camboriú 4 dias familia Falabella"
   - "ofertas Buenos Aires todo incluido niños 2026"
   - "Foz de Iguazu paquete desde Santiago 4 dias"

2. Para CADA candidato prometedor, usa `web_fetch` con la URL exacta para leer
   el detalle (precio total, fechas, qué incluye, hotel). Si web_fetch falla o
   devuelve contenido bloqueado/JS, usa `firecrawl_scrape` como fallback.

3. NO inventes precios. Si una página no muestra precio claro o la oferta está
   caducada, DILO y descarta el candidato.

4. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Qué incluye (vuelos, traslados, noches, comidas, tours) y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses
   - Nota de atención: restricciones de edad, menaje del hotel (cuna/cama extra),
     si el adolescente paga como adulto, etc.

Formato final: Markdown claro con una tabla comparativa + secciones por destino.
Sin emojis. Responde en español.
"""

FIRECRAWL_BASE = "https://api.firecrawl.dev/v1"
OUTPUT_FILE = Path("propuesta_viaje.md")


def firecrawl_scrape(url: str, only_main: bool = True) -> dict[str, Any]:
    """Llama a Firecrawl v1 /scrape y devuelve markdown + metadata.

    Devuelve un dict con claves: url, markdown, title, status. Si hay error
    devuelve {"error": "..."} en vez de levantar excepción.
    """
    api_key = os.getenv("FIRECRAWL_API_KEY")
    if not api_key:
        return {"error": "FIRECRAWL_API_KEY no configurada — usa web_fetch en su lugar"}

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
    "cocoa.travel",
    "travelsecurity.cl",
    "cvc.com.br",
    "booking.com",
    "tripadvisor.cl",
    "tripadvisor.com",
]


def build_tools() -> list[dict[str, Any]]:
    """Arma la lista de tools. Firecrawl solo se incluye si hay API key."""
    tools: list[dict[str, Any]] = [
        {
            "type": "web_search_20260209",
            "name": "web_search",
            "max_uses": 12,
            "allowed_domains": ALLOWED_DOMAINS,
        },
        {
            "type": "web_fetch_20260209",
            "name": "web_fetch",
            "max_uses": 20,
            "allowed_domains": ALLOWED_DOMAINS,
        },
    ]

    if os.getenv("FIRECRAWL_API_KEY"):
        tools.append(
            {
                "name": "firecrawl_scrape",
                "description": (
                    "Fallback para web_fetch cuando una página usa JS pesado o "
                    "bloquea fetch simple. Devuelve markdown limpio (15k chars max). "
                    "Úsalo solo si web_fetch falló o devolvió contenido vacío."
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
                            "description": "Omitir headers/footer/menus (default true).",
                            "default": True,
                        },
                    },
                    "required": ["url"],
                },
            }
        )

    return tools


def ejecutar_tool(nombre: str, entrada: dict[str, Any]) -> str:
    """Despacha llamadas a herramientas client-side (solo firecrawl por ahora)."""
    if nombre == "firecrawl_scrape":
        resultado = firecrawl_scrape(
            url=entrada["url"],
            only_main=entrada.get("only_main", True),
        )
        return json.dumps(resultado, ensure_ascii=False)
    return json.dumps({"error": f"herramienta desconocida: {nombre}"})


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()
    tools = build_tools()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Santiago de Chile a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + niño de 9 + niña de 14. Prioriza Falabella "
        "Viajes y competidores directos. Para cada candidato, usa web_fetch "
        "(o firecrawl_scrape si falla) sobre la URL real de la oferta para "
        "extraer precio total familia de 4, fechas exactas y qué incluye. "
        "Propón ventanas concretas de ~4 días en los próximos 2-6 meses, "
        "evitando temporada alta si no es necesaria. Entrega un TOP 3 ranqueado."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    respuesta_final_texto: list[str] = []
    iteracion = 0
    max_iteraciones = 20

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        respuesta = cliente.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=SISTEMA,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=tools,
            messages=mensajes,
        )

        for bloque in respuesta.content:
            if bloque.type == "text":
                print(bloque.text)
                respuesta_final_texto.append(bloque.text)
            elif bloque.type == "tool_use":
                resumen = json.dumps(bloque.input, ensure_ascii=False)[:150]
                print(f"\n[tool client: {bloque.name}({resumen})]")
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query") or bloque.input.get("url") or bloque.input
                print(f"\n[tool server: {bloque.name} -> {consulta}]")

        if respuesta.stop_reason == "end_turn":
            print(
                f"\n[fin — tokens in={respuesta.usage.input_tokens} "
                f"out={respuesta.usage.output_tokens}]"
            )
            _guardar_salida(respuesta_final_texto)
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
        _guardar_salida(respuesta_final_texto)
        return

    print(f"\n[máximo de {max_iteraciones} iteraciones alcanzado]")
    _guardar_salida(respuesta_final_texto)


def _guardar_salida(bloques: list[str]) -> None:
    """Guarda el texto final del agente en un archivo markdown."""
    if not bloques:
        return
    contenido = "\n\n".join(bloques).strip()
    OUTPUT_FILE.write_text(contenido, encoding="utf-8")
    print(f"\n[propuesta guardada en {OUTPUT_FILE.resolve()}]")


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    if not os.getenv("FIRECRAWL_API_KEY"):
        print(
            "Info: FIRECRAWL_API_KEY no configurada. El agente usará solo "
            "web_fetch server-side (sin costo extra, suficiente para la mayoría "
            "de páginas de agencias).",
            file=sys.stderr,
        )

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
