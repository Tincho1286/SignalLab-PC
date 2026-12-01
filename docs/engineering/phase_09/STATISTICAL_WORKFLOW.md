# Del proceso aleatorio a la incertidumbre

[El flujo de ejemplo](../../../signallab_pc/assets/library/workflows/statistical-filter-study.json) genera 512 observaciones gaussianas independientes, estima la distribución de entrada, aplica un FIR y calcula la densidad espectral de potencia. Después simula la distribución marginal a la salida del filtro y remuestrea el registro filtrado por bloques. Las semillas, el reloj, las unidades y las relaciones entre etapas quedan en el proyecto.

## Ejecutar el estudio

1. En **Resultados → Guía y ejemplos de flujos**, abrí **Filtrado e incertidumbre** y ejecutá el ejemplo. La definición genera sus propias entradas.
2. En **Recorrido**, consultá el ajuste normal, la señal filtrada y la PSD en V²/Hz. La primera muestra del tramo que utiliza únicamente datos observados queda en n = −1 y t = 0,0625 s.
3. Abrí los informes de Monte Carlo y bootstrap. El primero presenta el intervalo condicional al modelo. El segundo guarda el intervalo percentil y las réplicas de la trayectoria que observaste.

## Qué representa cada medida

Si x es ruido gaussiano IID con media μ y varianza σ², la salida del FIR en régimen tiene media μ·Σb[k] y varianza σ²·Σb[k]². La opción **valid** conserva las muestras cuya convolución usa únicamente entradas del registro. Así se excluyen el arranque desde reposo y los efectos de completar la salida con ceros. La integral de la PSD conserva el significado del estimador elegido. En el ejemplo, el periodograma rectangular con remoción de media integra a la varianza empírica con divisor N.

| Etapa | Qué se estima |
| --- | --- |
| Ajuste normal | Media y desviación de la entrada IID observada |
| Monte Carlo | Media o varianza de la marginal de salida, a partir de la distribución ajustada y los coeficientes guardados |
| Bootstrap por bloques | Incertidumbre de la medida sobre el registro filtrado y dependiente |

Cada muestra de Monte Carlo equivale a tomar la salida en régimen de una realización independiente del proceso ajustado. Su intervalo cuantifica el error de simulación condicional. El bootstrap usa bloques móviles para conservar parte de la dependencia temporal. Requiere un proceso estacionario de dependencia débil y suficientes observaciones para estimar la variación entre bloques. El ejemplo usa bloques de 12 muestras para un FIR de tres coeficientes.

Para repetir Monte Carlo con resultados guardados, elegí el ajuste de la entrada real, el FIR que se aplicó en modo `valid`, su señal de salida y la PSD calculada sobre esa salida. La validación previa comprueba esas relaciones incluso si dos corridas generaron muestras iguales. Un FIR de coeficientes nulos tiene una masa puntual en cero. En ese caso los momentos de salida y la potencia medida son cero.

Las campañas integradas guardan las réplicas completas dentro del proyecto. La ejecución se confirma junto con el resto del flujo. Para continuar campañas largas que usan archivos de control, se conserva el recorrido de incorporación y reanudación. [Campañas persistentes](PROJECT_CAMPAIGNS.md)

## Python y CLI

```shell
python -m signallab_pc project workflow --definition signallab_pc/assets/library/workflows/statistical-filter-study.json --output estudio.slproj
python -m signallab_pc project workflow --session estudio.slproj --record ID_DEL_INFORME --output repeticion.slproj
```

```python
import json
from pathlib import Path

from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow

path = Path("signallab_pc/assets/library/workflows/statistical-filter-study.json")
definition = WorkflowDefinition(json.loads(path.read_text(encoding="utf-8")))
project = Project()
receipt = run_workflow(project, definition, {})
print(project.get(receipt.outputs["simulated"])["summaries"])
print(project.get(receipt.outputs["uncertainty"])["interval"])
```
