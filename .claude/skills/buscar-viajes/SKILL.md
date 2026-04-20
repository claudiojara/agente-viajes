---
name: buscar-viajes
description: Busca ofertas vigentes de paquetes turísticos de ~4 días a Brasil/Argentina para una familia de 2 adultos + niño de 9 + niña de 14, priorizando Falabella Viajes, Despegar, Atrápalo y similares. Entrega TOP 3 con URL real, precio total familia de 4, fechas concretas y atracciones para ambos niños.
---

# Buscar viajes familiares — Sudamérica

Este skill ejecuta `agente_viajes.py`, que combina la API de Claude
(`claude-opus-4-7`) con `web_search` de Anthropic y `firecrawl_scrape` para
encontrar paquetes turísticos reales.

## Requisitos
- `ANTHROPIC_API_KEY` exportada en el entorno.
- `FIRECRAWL_API_KEY` exportada en el entorno (si falta, el agente sigue
  funcionando pero no puede leer páginas de ofertas concretas).
- `pip install -r requirements.txt` ejecutado al menos una vez.

## Cómo invocar

Ejecuta desde la raíz del repo el script Python con los flags adecuados según
lo que pida el usuario. No inventes precios ni URLs — si el agente no los
encuentra, dilo explícitamente.

### Ejecución por defecto (Brasil + Argentina, origen Santiago, 4 días)
```bash
python agente_viajes.py
```

### Con destino acotado
```bash
python agente_viajes.py --destino brasil
python agente_viajes.py --destino argentina
```

### Con mes preferido y/o presupuesto (CLP)
```bash
python agente_viajes.py --mes julio --presupuesto 2500000
```

### Con salida JSON estructurada
```bash
python agente_viajes.py --json
```

### Pregunta libre
```bash
python agente_viajes.py "Comparar Bariloche vs Buenos Aires vs Río, 4 días en octubre"
```

## Qué entrega el agente

TOP 3 con, por cada opción:
- Destino y 2-3 atracciones aptas para niño de 9 y adolescente de 14.
- Hotel real.
- Precio total familia de 4 en CLP y USD.
- Qué incluye / qué no incluye.
- URL real (verificada vía firecrawl_scrape).
- Ventana concreta de ~4 días en los próximos 2-6 meses.
- Pros y contras.
