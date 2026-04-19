"""
Agente de Viajes — Sudamérica para familias.

Usa:
- Claude (claude-opus-4-7) con pensamiento adaptativo y effort "high".
- web_search_20260209: descubre ofertas en dominios de agencias.
- web_fetch_20260209: lee el contenido real de cada URL candidata
  (server-side, sin claves extra además de ANTHROPIC_API_KEY).
- firecrawl_scrape (opcional): fallback client-side si FIRECRAWL_API_KEY
  está presente y una URL resiste al web_fetch server-side.

Salida:
- Imprime en stdout el razonamiento + TOP 3.
- Guarda el informe final en `propuesta_viajes.md`.
"""

from __future__ import annotations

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
- 1 niño de 9 años
- 1 niña de 14 años
- Duración objetivo del paquete: ~4 días (3 noches)
- Destinos prioritarios: Brasil y Argentina (Sudamérica en general como alternativa)
- Intereses: atracciones aptas para adultos Y niños (parques temáticos,
  playas familiares, parques acuáticos, naturaleza accesible, ciudades con
  actividades culturales pero no demasiado "adultas")
- Salida: Chile (Santiago) como ciudad origen por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); mostrar USD si aparece
"""

HOY = datetime.now().strftime("%Y-%m-%d")

SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {HOY}.

{PERFIL_FAMILIA}

Flujo de trabajo que DEBES seguir:

1. Usa `web_search` para descubrir ofertas vigentes en dominios permitidos
   (Falabella Viajes, Despegar, Atrápalo, Turavión, Cocoa, Travel Security,
   CVC Brasil, Booking, TripAdvisor). Prioriza Falabella Viajes cuando haya
   resultado real.

2. Para CADA candidato prometedor usa `web_fetch` (server-side de Anthropic)
   con la URL exacta para leer precio, fechas, hotel y qué incluye. Si el
   web_fetch falla o la página bloquea, intenta `firecrawl_scrape` como
   fallback client-side. NO inventes precios: si la página no los muestra,
   dilo explícitamente.

3. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses,
     considerando temporada escolar chilena y clima del destino

Si una oferta está caducada o el precio no aparece, DILO explícitamente en
vez de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato final: Markdown claro, con una tabla comparativa al final. Sin emojis.
"""

FIRECRAWL_BASE = "https://api.firecrawl.dev/v1"


def firecrawl_scrape(url: str, only_main: bool = True) -> dict[str, Any]:
    """Llama a Firecrawl v1 /scrape y devuelve markdown + metadata.

    Solo se usa como fallback cuando web_fetch no puede leer la página.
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

TOOLS = [
    {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 10,
        "allowed_domains": ALLOWED_DOMAINS,
    },
    {
        "type": "web_fetch_20260209",
        "name": "web_fetch",
        "max_uses": 15,
        "allowed_domains": ALLOWED_DOMAINS,
    },
    {
        "name": "firecrawl_scrape",
        "description": (
            "FALLBACK client-side. Úsalo solo cuando web_fetch falle con "
            "una URL o la página bloquee bots. Extrae markdown limpio de "
            "una URL vía Firecrawl. Devuelve el markdown truncado a 15k "
            "chars. Requiere FIRECRAWL_API_KEY en el entorno."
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


def _texto_final(content: list[Any]) -> str:
    """Concatena bloques text de la última respuesta assistant."""
    return "\n".join(b.text for b in content if getattr(b, "type", None) == "text")


def buscar_paquetes(
    pregunta_usuario: str | None = None,
    ruta_salida: str = "propuesta_viajes.md",
) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + niño de 9 + niña de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa web_fetch para leer las páginas "
        "concretas y extraer precio real. Propón fechas concretas en los "
        "próximos 2-6 meses y entrega un TOP 3 con URLs reales y precios "
        "totales familia de 4 en CLP y USD."
    )

    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": pregunta_usuario or prompt_default}
    ]

    iteracion = 0
    max_iteraciones = 20
    ultima_respuesta: Any = None

    while iteracion < max_iteraciones:
        iteracion += 1
        print(f"\n{'=' * 70}\n[iteración {iteracion}]\n{'=' * 70}")

        # Usamos streaming porque el modelo puede tardar varios minutos
        # con web_search + web_fetch encadenados; streaming evita timeouts HTTP.
        with cliente.messages.stream(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=SISTEMA,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=TOOLS,
            messages=mensajes,
        ) as stream:
            for text in stream.text_stream:
                print(text, end="", flush=True)
            respuesta = stream.get_final_message()

        ultima_respuesta = respuesta
        print()  # salto de línea tras el stream

        # Log de tool calls (el texto ya salió por streaming arriba)
        for bloque in respuesta.content:
            if bloque.type == "tool_use":
                preview = json.dumps(bloque.input, ensure_ascii=False)[:150]
                print(f"[tool: {bloque.name}({preview})]")
            elif bloque.type == "server_tool_use":
                consulta = bloque.input.get("query") or bloque.input.get("url") or bloque.input
                print(f"[server_tool: {bloque.name}({str(consulta)[:150]})]")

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
        print(f"\n[máximo de {max_iteraciones} iteraciones alcanzado]")

    # Guardar el informe final en markdown
    if ultima_respuesta is not None:
        informe = _texto_final(ultima_respuesta.content)
        if informe.strip():
            cabecera = (
                f"# Propuesta de viajes familiares\n\n"
                f"_Generado el {HOY} por agente_viajes.py_\n\n---\n\n"
            )
            with open(ruta_salida, "w", encoding="utf-8") as f:
                f.write(cabecera + informe)
            print(f"\n[informe guardado en {ruta_salida}]")


if __name__ == "__main__":
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Error: falta ANTHROPIC_API_KEY en el entorno.", file=sys.stderr)
        print("  export ANTHROPIC_API_KEY='sk-ant-...'", file=sys.stderr)
        sys.exit(1)

    if not os.getenv("FIRECRAWL_API_KEY"):
        print(
            "Aviso: FIRECRAWL_API_KEY no está en el entorno. El agente usará "
            "solo web_fetch (server-side de Anthropic). Firecrawl queda "
            "desactivado como fallback.",
            file=sys.stderr,
        )

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
