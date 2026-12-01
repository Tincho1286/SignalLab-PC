# De RF a un enlace digital

Un flujo puede conectar una red, calcular cómo entrega potencia a la carga, formar el presupuesto de enlace y simular la recepción digital. El proyecto guarda cada etapa con sus entradas. En **Resultados → Ejecutar flujo…** podés elegir una de las definiciones de ejemplo y asignar una red guardada. **Recorrido** muestra la adaptación, el presupuesto, la conversión a banda base, las señales y la calidad medida.

## Comparar un enlace con su referencia

[La comparación BPSK](../../../signallab_pc/assets/library/workflows/communications-comparison.json) ejecuta dos enlaces con la misma carga útil de 32 bits. El primero usa un canal ideal. El segundo aplica una rotación de π rad sin cambiar el reloj. El informe compara BER, SER y EVM y conserva ambos experimentos. Elegí **Repetir flujo…** para recuperar la definición y las entradas desde el propio proyecto.

Una etapa `communications_link` recibe una especificación de enlace y, opcionalmente, un registro de bits del proyecto. Si usás tus propios bits, la cantidad del registro debe coincidir con `bit_count`. Con una entrada vacía, la semilla reproduce los bits. La comparación requiere las mismas palabras transmitidas, constelación, pulso, reloj, configuración del receptor y ventana evaluada. Si el sincronismo se estima con pilotos, ambas corridas usan los mismos pilotos.

Los experimentos guardados sin recepción válida conservan su diagnóstico y las formas de onda disponibles. Podés recuperar la señal transmitida mediante `communications_signal` con el rol `tx`. Para comparar BER, SER y EVM, elegí dos experimentos con recepción válida.

## Simular desde una red RF

1. Importá [la red de dos puertos de ejemplo](../../../signallab_pc/assets/library/workflows/rf-attenuator.s2p) en el laboratorio de RF y guardala en el proyecto.
2. En **Resultados → Ejecutar flujo…**, elegí [la definición RF → BPSK](../../../signallab_pc/assets/library/workflows/rf-digital-link.json) y asigná la red a `network`.
3. Abrí el recorrido. El primer presupuesto conecta la carga al atenuador. Después se incorpora un adaptador de cuarto de onda y se vuelve a calcular el presupuesto con la red combinada. La simulación usa el presupuesto adaptado.

La cascada exige la misma frecuencia en Hz en cada posición de ambas redes. Si las rejillas difieren, interpolá explícitamente dentro de la banda común antes de volver a asignarlas al flujo.

| Campo | Qué representa |
| --- | --- |
| `source_ohm` | Resistencia real de la fuente en Ω. Debe coincidir con la referencia del puerto 1. |
| `load_ohm` | Par de resistencia y reactancia en Ω del puerto 2. |
| `link.carrier_hz` | Portadora RF alrededor de la cual se comprueba la aproximación de banda plana. |
| `flat_bandwidth_hz` | Ancho total de la banda que debe cubrir la red, centrada en la portadora. |
| `max_relative_variation` | Máxima desviación de la transmisión compleja respecto del valor central, dividida por el módulo central. Por ejemplo, 0.01 admite 1 %. |
| `link.bandwidth_hz` | Ancho equivalente de ruido del presupuesto. Sirve para calcular la potencia de ruido integrada. |
| `specification.symbol_rate_hz` | Símbolos transmitidos por segundo. La tasa bruta en bit/s es esta frecuencia por `log2(M)`. |

El cálculo exige una red pasiva y una rejilla que cubra la banda, con separación entre muestras de hasta la mitad del ancho declarado. Verifica el comportamiento sobre las muestras y en los límites interpolados de forma cartesiana. El modelo supone una carga fija, propagación plana y ruido blanco referido a la entrada del receptor. En banda base, el receptor coherente compensa la fase constante. El pulso RRC debe satisfacer `Rs (1 + α) ≤ ancho RF comprobado`. Se utiliza el ancho del pulso ideal, con la aproximación que introduce truncarlo a un FIR.

La conversión usa `Eb/N0 (dB) = Pr (dBm) − N0 (dBm/Hz) − 10 log10(Rb)`. `Pr` y `N0` están referidos a la entrada del receptor. `Rb` es la tasa bruta del mapeo, que incluye todos los bits por símbolo. Las muestras I/Q se mantienen en la escala de la constelación. La atenuación de RF entra una sola vez, a través del cociente de señal y ruido. Las simulaciones a partir del presupuesto llevan `eb_n0_db: null` y usan el ruido que calcula el flujo.

## Python y terminal

Desde la raíz del repositorio, importá la red y guardá un proyecto. El comando RF devuelve `product_id`. Escribí ese valor en `entradas.json` como `{"network": "ID_DE_LA_RED"}`.

```shell
python -m signallab_pc rf --request docs/engineering/phase_09/examples/rf-network-analysis.json --network signallab_pc/assets/library/workflows/rf-attenuator.s2p --output rf.slproj
python -m signallab_pc project workflow --session rf.slproj --definition signallab_pc/assets/library/workflows/rf-digital-link.json --bindings entradas.json --output enlace.slproj
```

Para la comparación BPSK, usá la otra definición con un archivo de asignaciones que contenga `{}`. Ambos recorridos se pueden repetir con `project workflow --record ID_DEL_INFORME` a partir de la sesión de salida.

```python
import json
from pathlib import Path

from signallab_pc import session
from signallab_pc.communications_storage import load_experiment
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow

project, workspace = session.load("rf.slproj")
path = Path("signallab_pc/assets/library/workflows/rf-digital-link.json")
definition = WorkflowDefinition(json.loads(path.read_text(encoding="utf-8")))
bindings = json.loads(Path("entradas.json").read_text(encoding="utf-8"))
receipt = run_workflow(project, definition, bindings)
experiment = load_experiment(project, receipt.outputs["digital"])
print(experiment.report["metrics"])
session.save("enlace.slproj", project, workspace)
```
