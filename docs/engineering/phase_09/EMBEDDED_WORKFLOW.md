# Del diseño de filtro a los códigos de punto fijo

La realización guarda el filtro original, el filtro con coeficientes cuantizados, la salida de palabras exactas y las referencias finitas. Podés comparar esas referencias o usarlas en otro cálculo con el origen, el reloj y las unidades del resultado.

## Ejecutar el ejemplo

1. Creá una secuencia con las muestras `1, -0.5, 0.25, 0`, índice inicial −2, frecuencia de muestreo 2 Hz e instante inicial 0,25 s.
2. En **Resultados → Ejecutar flujo…**, abrí [el flujo del filtro RC](examples/embedded-filter.json) y asigná la secuencia a `original`. El flujo diseña el filtro RC, aplica la bilineal con T = 0,5 s y ejecuta la forma directa I en formato I3Q3 con dos ceros finales.
3. En **Recorrido**, abrí **Códigos y estados de la realización** para revisar los desbordes, las referencias y el ciclo observado con entrada nula. Abrí la comparación para consultar el máximo y el RMS de la diferencia en los mismos instantes.
4. Desde el resultado de códigos, elegí **Exportar resultado…**. La tabla de palabras guarda códigos y patrones. El binario SLQ1 y el encabezado C conservan el ancho de palabra y el orden de bytes. Hexadecimal guarda el vector que selecciones.

Usá `fixed_realize` directamente si ya tenés H(z). Para una H(s) propia, podés iniciar el flujo con `discretize_bilinear` y el período en segundos. El filtro debe ser propio y compatible con una realización causal. La tasa de la secuencia tiene que coincidir con 1/T si ambos relojes están declarados.

## Leer las referencias y los vectores

| Registro | Datos usados |
| --- | --- |
| Referencia original | Entrada, coeficientes y estados solicitados en coma flotante |
| Referencia con valores cuantizados | Entrada, coeficientes y estados iniciales cuantizados, con la recurrencia en coma flotante |
| Salida de punto fijo | Conversión en cada frontera activa, con la regla de redondeo y desborde elegida |

La realización informa por separado la diferencia con cada referencia. Cuando una referencia deja de ser finita, el informe indica cuántas muestras se pudieron comparar y conserva las palabras válidas de la realización. `fixed_signal` puede extraer una referencia completa únicamente si todas sus muestras son finitas. Ambas referencias usan la estructura y el orden de estados de la realización.

Los vectores `input` y `output` empiezan en el índice que guarda el encabezado. `b1` contiene b₀, b₁ y los demás coeficientes del numerador en orden de retardos. `a1` contiene a₁ y los siguientes. El coeficiente a₀ = 1 es implícito. Los índices de los nombres de vector corresponden a la sección de la cascada. En I3Q3, un código con signo se convierte a valor físico multiplicándolo por 2⁻³.

## Repetir y exportar desde Python o la terminal

```python
import json
from pathlib import Path

from signallab_pc import session
from signallab_pc.embedded_exchange import bundle_from_project, export_embedded
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow

project = Project()
key = project.add(Signal([1, -.5, .25, 0], origin=-2, units="n",
                         metadata={"sample_rate_hz": 2, "time_start_s": .25, "amplitude_units": "V"}))
session.save("entrada.slproj", project, session.empty_workspace())
bindings = {"original": key}
Path("entradas.json").write_text(json.dumps(bindings), encoding="utf-8")
path = Path("docs/engineering/phase_09/examples/embedded-filter.json")
definition = WorkflowDefinition(json.loads(path.read_text(encoding="utf-8")))
receipt = run_workflow(project, definition, bindings)
bundle = bundle_from_project(project, receipt.outputs["codes"], byte_order="big")
export_embedded("vectores.bin", bundle)
```

```shell
python -m signallab_pc project workflow --session entrada.slproj --definition docs/engineering/phase_09/examples/embedded-filter.json --bindings entradas.json --output filtro.slproj
python -m signallab_pc embedded --session filtro.slproj --record ID_DE_CODES --byte-order big --output vectores.bin
```

Reemplazá `ID_DE_CODES` por el identificador `outputs.codes` que devuelve el primer comando. Podés reimportar el binario como vector portable sin redondear los códigos.
