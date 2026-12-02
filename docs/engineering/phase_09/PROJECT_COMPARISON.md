# Inspección del proyecto y comparación reproducible

El comparador de Resultados trabaja con dos señales o dos transferencias guardadas. Las métricas se calculan sobre las coordenadas comunes. Una comparación discreta puede usar los índices `n` o los instantes físicos del reloj. La comparación de transferencias evalúa ambas respuestas en una rejilla angular declarada. La ROC conserva su papel al interpretar cada respuesta. Las diferencias de pesos de Dirac se cuentan por separado.

Las señales deben tener el mismo dominio, eje y significado de las ordenadas. La selección comprueba las unidades de amplitud, la referencia de fase DFT, la normalización y los metadatos que distinguen densidades y series. Dos registros sin unidad de amplitud declarada se comparan en la escala almacenada. Dos sistemas digitales con reloj declarado deben coincidir en período. Si ambos carecen de reloj, la comparación usa rad/muestra. El modo por índices puede operar sobre relojes distintos y deja esa diferencia en el informe. El modo físico intersecta instantes registrados.

## Workbench

En **Resultados → Comparar resultados**, elegí A y B. El selector B ofrece objetos compatibles. La comparación guarda las métricas, la configuración, las huellas y las referencias de ambos registros. El gráfico y la exportación CSV usan la misma traza de coordenadas comunes.

## CLI

```powershell
python -m signallab_pc project inspect --session proyecto.slproj
python -m signallab_pc project compare --session proyecto.slproj --request comparacion.json --output comparado.slproj
python -m signallab_pc project compare --session comparado.slproj --record ID_COMPARACION --output repetido.slproj
```

El comando de inspección devuelve los identificadores y los descriptores científicos sin copiar las muestras al recibo. La solicitud JSON usa el esquema 1 y los identificadores que devuelve la inspección.

```json
{"schema": 1, "left": "ID_A", "right": "ID_B", "alignment": "index"}
```

Para comparar transferencias, se pueden indicar `start`, `stop` y `count` en la misma solicitud. Para las señales, la intersección se toma de los ejes almacenados. La CLI devuelve un recibo JSON con el identificador, la huella de la configuración y las métricas. Ante un error, el diagnóstico va por la salida de error y el proceso termina con código 1. Una solicitud inválida en la línea de comandos se identifica con código 2. La cancelación cooperativa termina con código 130.

## Python

```python
from signallab_pc import session
from signallab_pc.comparison_application import ComparisonRequest, comparison_request, run_comparison, store_comparison

project, workspace = session.load("proyecto.slproj")
request = ComparisonRequest("ID_A", "ID_B")
result = run_comparison(project, request)
key = store_comparison(project, result)
session.save("comparado.slproj", project, workspace)
replayed = run_comparison(project, comparison_request(project, key))
assert replayed.document["metrics"] == result.document["metrics"]
```

La traza del resultado en memoria conserva las ordenadas complejas de A, B y B−A por separado. La versión persistida conserva los resultados escalares y las referencias suficientes para regenerar la traza. Las comparaciones históricas siguen siendo consultables. La reproducción directa se aplica a registros con solicitud y referencias verificables.
