---
name: travel-agent
description: Busca ofertas vigentes de paquetes turísticos familiares (~4 días) a Brasil/Argentina/Sudamérica para 2 adultos + niño de 9 + niña de 14, priorizando Falabella Viajes y competidores. Devuelve TOP 3 con precio real, fechas concretas y URLs.
---

# Agente de Viajes Familiar — Sudamérica

Este skill ejecuta `agente_viajes.py`, un agente que combina Claude
(`claude-opus-4-7`) con `web_search` server-side + `firecrawl_scrape` para
rastrear ofertas reales en Falabella Viajes, Despegar, Atrápalo, Turavión,
Cocoa, Travel Security y CVC.

## Cuándo usarlo

- El usuario pide comparar paquetes turísticos familiares en Sudamérica.
- Se mencionan destinos como Brasil, Argentina, Río, Buzios, Bariloche,
  Cataratas, Beto Carrero, etc.
- Se habla de familia con adultos y niños/adolescentes.

## Pre-requisitos

Variables de entorno:

- `ANTHROPIC_API_KEY` (obligatoria)
- `FIRECRAWL_API_KEY` (recomendada — sin ella el scrape de ofertas falla
  pero el web_search sigue funcionando)

## Cómo invocarlo

Con el prompt por defecto:

```bash
python agente_viajes.py
```

Con una pregunta libre (se pasa completa como primer argumento):

```bash
python agente_viajes.py "Solo Brasil, salida entre julio y agosto, <2.5M CLP"
python agente_viajes.py "Bariloche vs Buenos Aires vs Río, 4 días"
python agente_viajes.py "All-inclusive en playas de Brasil para familia"
```

## Qué devuelve

TOP 3 con:
- Destino + atracciones específicas por edad (9 y 14) y una común.
- Hotel real, precio familia de 4 en CLP y USD, qué incluye/excluye.
- URL real de la oferta y ventana de fechas concreta (~4 días).
- Tabla comparativa + recomendación final.

## Ajustes habituales

- Editar `PERFIL_FAMILIA` en `agente_viajes.py` para cambiar origen/intereses.
- Editar `allowed_domains` de `web_search` para añadir/quitar agencias.
- Subir `max_uses` de `web_search` si se quiere más profundidad (cuesta más).
