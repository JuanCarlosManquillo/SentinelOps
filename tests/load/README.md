# Pruebas de carga (RNF-05, RNF-06)

Miden los objetivos de rendimiento del diseño:

- **RNF-05:** p95 < 200 ms para un lote de 500 eventos.
- **RNF-06:** 1000 eventos/s sostenidos con un worker.

No corren en CI (necesitan la API levantada y Locust). Son el punto de partida para
una medición real; las cifras **no se publican** hasta respaldarlas con una corrida.

## Cómo ejecutarlas

```powershell
pip install -e ".[load]"
# 1. Levanta la API (en otra terminal):
docker compose up --build

# 2. Crea una clave con scope events:write y expórtala:
$env:SENTINELOPS_LOAD_API_KEY = "<tu-clave>"

# 3. Lanza Locust y abre http://localhost:8089:
locust -f tests/load/locustfile.py --host http://127.0.0.1:8000
```

En la interfaz de Locust se fija el número de usuarios y la tasa de arranque; el
informe muestra la latencia p50/p95 y las peticiones por segundo.
