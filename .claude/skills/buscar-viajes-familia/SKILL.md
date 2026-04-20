---
name: buscar-viajes-familia
description: Busca paquetes turisticos vigentes a Brasil/Argentina (~4 dias) para una familia con 2 adultos, nino de 9 y nina de 14, saliendo desde Santiago. Prioriza Falabella Viajes, Despegar, Atrapalo, Turavion, Travel Security. Usar cuando el usuario pida "ofertas de viaje familiar a Sudamerica", "paquete a Rio/Bariloche/Iguazu/Buenos Aires para la familia", o invoque /buscar-viajes-familia.
---

# Skill: buscar-viajes-familia

Ejecuta el agente Python `agente_viajes.py` que combina Claude (web_search +
web_fetch server-side) con Firecrawl (REST o MCP remoto) para encontrar
ofertas reales de paquetes turisticos.

## Cuando usar

- El usuario pide buscar viajes / paquetes / vacaciones para la familia
- Mencionan Brasil, Argentina, Rio, Bariloche, Buenos Aires, Iguazu, Buzios, etc.
- Quieren comparar agencias (Falabella, Despegar, Atrapalo, Turavion)

## Flujo

1. Confirma o ajusta variables si el usuario lo menciona explicitamente:
   destinos, ventana de fechas, presupuesto, ciudad origen.
2. Verifica que existe `ANTHROPIC_API_KEY` en el entorno. Si no, ofrece
   correr `python agente_viajes.py --demo` (TOP 3 referencial sin APIs).
3. Si existe `FIRECRAWL_API_KEY`, prefiere el modo MCP (`--mcp`) porque
   evade los bloqueos anti-bot de las paginas de agencias.
4. Ejecuta:
   ```bash
   python agente_viajes.py --mcp "<pregunta del usuario o vacio>"
   ```
   o sin `--mcp` si Firecrawl no esta configurado.
5. La salida es markdown directo - reenvialo al usuario tal cual.

## Argumentos opcionales

- `pregunta`: texto libre. Ej: `"Solo Brasil, julio, presupuesto 2.5M CLP"`
- `--demo`: TOP 3 hardcoded, no llama APIs (util si no hay claves).
- `--mcp`: usa Firecrawl como remote MCP server en lugar de REST cliente.

## Edicion del perfil familiar

Si el usuario tiene una familia distinta (otras edades, otra ciudad de origen,
otro presupuesto fijo), edita la constante `PERFIL_FAMILIA` en
`agente_viajes.py` antes de correr.

## Errores comunes

- HTTP 403 desde web_fetch a falabella.com / despegar.cl: es esperado, las
  agencias bloquean bots. Solucion: usar Firecrawl (REST o MCP).
- "FIRECRAWL_API_KEY no configurada": el agente sigue funcionando solo con
  web_search + web_fetch, pero no podra leer paginas que requieran JS.
- max iteraciones alcanzado: subir `max_iteraciones` en el script o reducir
  el alcance del prompt.
