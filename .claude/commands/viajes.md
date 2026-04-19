---
description: Busca paquetes turísticos familiares a Brasil/Argentina y devuelve TOP 3 con precio y fechas reales.
argument-hint: "[filtro opcional: destino, mes, presupuesto]"
---

Ejecuta el agente de viajes familiar (`agente_viajes.py`) para buscar ofertas
vigentes de paquetes turísticos de ~4 días a Sudamérica (Brasil/Argentina) para
2 adultos + niño de 9 + niña de 14.

Si el usuario pasó argumentos, úsalos como filtro. Si no, corre con el prompt
por defecto (Brasil/Argentina, próximos 2-6 meses, Falabella + competidores).

```bash
python agente_viajes.py "$ARGUMENTS"
```

Cuando termine, resume al usuario:
- Los 3 destinos ganadores con precio familia de 4.
- Cuál recomiendas y por qué (balance entre presupuesto, atracciones por edad,
  logística de vuelo).
