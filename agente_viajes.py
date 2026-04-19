"""
Agente de Viajes — Sudamérica para familias.

Combina:
- Claude (claude-opus-4-7) con pensamiento adaptativo.
- web_search de Anthropic (descubrimiento de ofertas).
- web_fetch server-side de Anthropic (lectura directa de páginas, sin API key extra).
- Firecrawl opcional (scrape estructurado cuando web_fetch no basta).

Busca paquetes turísticos vigentes de ~4 días a Brasil/Argentina y propone un
TOP 3 con URL real, precio familia de 4 y ventana de fechas concretas.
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
- Intereses: atracciones aptas para adultos Y niños (parques temáticos, playas
  familiares, parques acuáticos, naturaleza accesible, ciudades con actividades
  culturales pero no demasiado "adultas")
- Salida: Chile (Santiago) como ciudad origen por defecto
- Moneda preferida para comparar: CLP (pesos chilenos); también mostrar USD si aparece
"""

URLS_SEMILLA = """
URLs semilla (úsalas como punto de partida con `web_fetch`; cada listing tiene
ofertas vigentes de paquetes desde Santiago a Brasil/Argentina):

Viajes Falabella (prioridad):
- https://www.viajesfalabella.cl/paquetes/rio/paquetes-a-rio+de+janeiro
- https://www.viajesfalabella.cl/ofertas-viajes/rio-de-janeiro
- https://www.viajesfalabella.cl/ofertas-viajes/brasil
- https://www.viajesfalabella.cl/ofertas-viajes/argentina
- https://www.viajesfalabella.cl/paquetes/bue/paquetes-a-buenos+aires
- https://www.viajesfalabella.cl/paquetes/brc/paquetes-a-san+carlos+de+bariloche
- https://www.viajesfalabella.cl/paquetes/pais/ar/paquetes-a-argentina
- https://www.viajesfalabella.cl/ofertas-viajes/sudamerica
- https://www.viajesfalabella.cl/travel-sale

Cocha:
- https://www.cocha.com/paquetes/regiones/paquetes-a-brasil
- https://www.cocha.com/paquetes/rio
- https://www.cocha.com/paquetes/buzios
- https://www.cocha.com/paquetes/florianopolis
- https://www.cocha.com/paquetes/foz-de-iguazu
- https://www.cocha.com/paquetes/buenos-aires
- https://www.cocha.com/paquetes/bariloche

Travel Security:
- https://www.travelsecurity.cl/paquetes
- https://www.travelsecurity.cl/viajes-en-familia
"""

SISTEMA = f"""Eres un agente de viajes experto en Sudamérica que arma propuestas
familiares concretas. Hoy es {datetime.now().strftime('%Y-%m-%d')}.

{PERFIL_FAMILIA}

{URLS_SEMILLA}

Flujo de trabajo que DEBES seguir:

1. Empieza llamando `web_fetch` sobre 3-5 URLs semilla (mezcla Brasil y
   Argentina, prioriza Falabella + Cocha) para ver listados con precios CLP
   reales y URLs de ofertas individuales.

2. Para refinar o ampliar, usa `web_search` (dominios pre-aprobados) con
   queries específicas: "Río paquete familia 4 días", "Bariloche nieve julio",
   "Buenos Aires 3 noches 4 personas", etc.

3. Para CADA candidato prometedor, llama `web_fetch` (o `firecrawl_scrape` si
   está disponible) sobre la URL exacta de la oferta para extraer precio,
   fechas, hotel y qué incluye. NO inventes precios: si la página no los
   muestra claramente, dilo.

4. Entrega finalmente un TOP 3 ranqueado, cada uno con:
   - Destino y por qué sirve para niño de 9 y adolescente de 14
     (obligatorio: 2-3 atracciones específicas aptas para ambos)
   - Hotel o alojamiento con nombre real
   - Precio aproximado total familia de 4 en CLP y USD
   - Qué incluye y qué NO incluye
   - URL real (obligatorio)
   - Ventana de fechas concreta de ~4 días en los próximos 2-6 meses

Si una oferta está caducada o el precio no aparece, DILO explícitamente en vez
de inventar. Mejor 2 opciones reales que 5 ficticias.

Formato: Markdown claro, tablas donde ayude, sin emojis.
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


DOMINIOS_AGENCIAS = [
    "viajesfalabella.cl",
    "viajes.falabella.com",
    "falabella.com",
    "cocha.com",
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
        "allowed_domains": DOMINIOS_AGENCIAS,
    },
    {
        "type": "web_fetch_20250910",
        "name": "web_fetch",
        "max_uses": 15,
        "allowed_domains": DOMINIOS_AGENCIAS,
        "max_content_tokens": 20000,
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


def buscar_paquetes(pregunta_usuario: str | None = None) -> None:
    """Corre el bucle agéntico hasta que Claude entrega el TOP 3."""
    cliente = anthropic.Anthropic()

    prompt_default = (
        "Busca las mejores ofertas VIGENTES de paquetes turísticos de ~4 días "
        "desde Chile (Santiago) a destinos de Brasil y Argentina para una "
        "familia de 2 adultos + niño de 9 + niña de 14. Prioriza Falabella "
        "Viajes y competidores directos. Usa firecrawl_scrape para leer las "
        "páginas de ofertas concretas y extraer precio real. Propón fechas "
        "concretas en los próximos 2-6 meses y entrega un TOP 3 con URLs "
        "reales y precios totales familia de 4."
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
            system=SISTEMA,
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
                etiqueta = bloque.input.get("query") or bloque.input.get("url") or bloque.input
                print(f"\n[{bloque.name}: {etiqueta}]")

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

    pregunta = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    buscar_paquetes(pregunta)
