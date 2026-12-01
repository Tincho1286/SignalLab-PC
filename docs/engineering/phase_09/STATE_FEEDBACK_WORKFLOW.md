# Realimentación de estados y sensibilidad

El flujo conserva la planta, su realización, el diseño del controlador, las simulaciones y la sensibilidad en un solo proyecto. El estudio toma la ganancia del diseño guardado. Podés consultar las señales temporales, recuperar el modelo de lazo cerrado o reutilizar las transferencias de sensibilidad en el análisis de frecuencia.

## Ejecutar el ejemplo

1. Guardá la transferencia continua `H(s) = 1/(s + 1)` y un escalón unitario con nueve puntos desde 0,5 s hasta 2,5 s, separados por 0,25 s.
2. En **Resultados → Ejecutar flujo…**, elegí [la definición del ejemplo](examples/state-feedback.json). Asigná la transferencia a `plant` y el escalón a `command`.
3. Abrí **Recorrido** para consultar el polo objetivo, la salida en lazo abierto y la salida realimentada. La comparación usa las muestras en los mismos instantes. El informe de sensibilidad identifica el actuador y las unidades de frecuencia.

La simulación de ejemplo parte de estados nulos y usa retención de orden cero. La entrada de lazo cerrado es el comando al actuador v en u = v − Kx. Para una planta discreta, trabajá con las muestras del mismo reloj que H(z). Si la transferencia carece de período físico, indicá T en segundos al construir su realización.

En MIMO, cada entrada ocupa un canal y todas deben compartir eje. En continuo, usá el mismo inicio y paso en segundos. En discreto, usá el mismo primer índice y, si declarás el reloj, una tasa compatible con T y el mismo tiempo físico inicial. La validación previa comprueba esos datos para las señales guardadas. Si una etapa anterior genera la señal y su eje depende del cálculo, el motor comprueba el eje al simular.

## Interpretar el estudio

El lazo abierto visto desde el actuador es L(q) = K(qI − A)⁻¹B, con q = s en continuo o q = z en discreto. Esta ruta admite un actuador. Los modelos con varias entradas conservan la simulación MIMO y el diseño compatible con su motor.

| Resultado | Qué mide |
| --- | --- |
| S = 1/(1 + L) | Cuánto llega del comando v a la acción u del actuador |
| T = L/(1 + L) | Cuánto llega del comando v al retorno Kx |
| Comparación temporal | Diferencias entre las salidas de planta y de lazo cerrado con el mismo comando |

La salida de planta sigue y = Cx + Du. Su seguimiento depende de C y D, además de los estados. Los máximos en frecuencia corresponden a las frecuencias evaluadas. El informe separa la sensibilidad de los canales y la verificación de polos del diseño. El modelo de estados no declara por sí solo unidades de amplitud para sus salidas. Las trayectorias de entrada conservan las unidades registradas en sus señales.

## Python, CLI y reproducción

```python
import json
from pathlib import Path

from signallab_pc import session
from signallab_pc.filters import Transfer
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow

project = Project()
plant = project.add(Transfer([1], [1, 1], "analog", roc={"mode": "right"}))
command = project.add(Signal([1] * 9, origin=.5, step=.25, units="s", domain="continuous"))
bindings = {"plant": plant, "command": command}
session.save("entrada.slproj", project, session.empty_workspace())
Path("entradas.json").write_text(json.dumps(bindings), encoding="utf-8")
path = Path("docs/engineering/phase_09/examples/state-feedback.json")
definition = WorkflowDefinition(json.loads(path.read_text(encoding="utf-8")))
receipt = run_workflow(project, definition, bindings)
print(project.get(receipt.outputs["difference"])["metrics"])
```

```shell
python -m signallab_pc project workflow --session entrada.slproj --definition docs/engineering/phase_09/examples/state-feedback.json --bindings entradas.json --output control.slproj
```

Para repetir la corrida desde `control.slproj`, usá `--record` con el identificador del informe original. Al repetir desde **Resultados**, podés conservar las entradas o elegir otros registros compatibles.
