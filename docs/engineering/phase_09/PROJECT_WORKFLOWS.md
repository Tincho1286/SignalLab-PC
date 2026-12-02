# Ejecutar un flujo en un proyecto

La definición contiene entradas con nombre, etapas en orden de ejecución y salidas para consultar. Una etapa puede usar una entrada del proyecto o el resultado de una etapa anterior. Guardar la sesión conserva la definición, las asignaciones, los resultados intermedios y sus relaciones de procedencia. [Ejemplo DFT → DFT inversa → comparación](examples/dft-roundtrip.json)

## En el escritorio

1. Generá una secuencia discreta y abrí **Flujos** en la barra lateral, o elegí **Constructor de flujos…** desde Inicio. Escribí un nombre y abrí el ejemplo con **Abrir JSON…** o agregá las tres operaciones desde **Añadir operación…**.
2. En **Entradas del proyecto**, creá una entrada y asignale la secuencia. En **Etapas**, conectala a la DFT. Usá el espectro en la DFT inversa y compará la señal restaurada con la entrada original.
3. Marcá los resultados principales en **Salidas** y pulsá **Validar**. El plan revisa las conexiones y los datos disponibles antes del cálculo.
4. Pulsá **Ejecutar flujo**. En la barra de estado aparece la etapa activa. Cuando termine, abrí **Recorrido** en Resultados para consultar el espectro, la señal reconstruida y el error. **Usar resultado en…** permite repetir la corrida o editar su definición y sus asignaciones.

**Guardar JSON…** exporta la definición del esquema 1 que aceptan Python y la terminal. Guardá el proyecto para conservar también los registros asignados, los resultados y su procedencia. Los ejemplos de la Biblioteca y las corridas anteriores pueden volver a abrirse en el constructor.

## Desde Python o CLI

```python
import json
from pathlib import Path

from signallab_pc import session
from signallab_pc.model import Signal
from signallab_pc.project import Project
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, validate_workflow

project = Project()
source = project.add(Signal([2+1j, -3j, 4, -1, 2j], origin=-3,
                            metadata={"amplitude_units": "V"}))
document = Path("docs/engineering/phase_09/examples/dft-roundtrip.json")
definition = WorkflowDefinition(json.loads(document.read_text(encoding="utf-8")))
bindings = {"original": source}
preflight = validate_workflow(project, definition, bindings)
print(preflight["steps"])
session.save("entrada.slproj", project, session.empty_workspace())
Path("entradas.json").write_text(json.dumps(bindings), encoding="utf-8")
receipt = run_workflow(project, definition, bindings)
print(project.get(receipt.outputs["error"])["metrics"])
```

```shell
python -m signallab_pc project workflow --session entrada.slproj --definition docs/engineering/phase_09/examples/dft-roundtrip.json --bindings entradas.json --validate-only
python -m signallab_pc project workflow --session entrada.slproj --definition docs/engineering/phase_09/examples/dft-roundtrip.json --bindings entradas.json --output corrida.slproj
python -m signallab_pc project workflow --session corrida.slproj --record ID_DEL_INFORME --output repeticion.slproj
```

La validación previa comprueba las referencias, los tipos y los límites que se pueden decidir con los metadatos del proyecto. Devuelve un JSON con `status` igual a `preflight_validated`, la misma huella `request_sha256` del informe de ejecución, los nombres de las salidas y las etapas. Por etapa estima los bytes de resultados retenidos y entradas decodificadas. El cálculo comprueba además el contenido, los relojes y la memoria de trabajo de los motores según cada operación. Usá `--validate-only` para recibir la validación sin escribir una sesión.

Los comandos con `--output` ejecutan el flujo y devuelven `result_id` con el identificador del informe y `outputs` con los identificadores de las salidas. El error del ejemplo debe quedar cerca de cero por el redondeo numérico. La fase de la DFT está referida a los índices originales `n`.

La CLI emite los recibos en la salida estándar y los diagnósticos en la salida de errores. Devuelve código 0 en caso de éxito, 1 ante un error de validación o ejecución, 2 si los argumentos son inválidos y 130 si la ejecución se cancela.

## Contrato del esquema 1

| Operación | Entradas | Parámetros opcionales | Salida |
| --- | --- | --- | --- |
| `dft` | Una secuencia temporal | `length`, `centered`, `phase_reference` | Espectro en rad/muestra o bins k |
| `idft` | Un registro de bins DFT | `restore_origin` | Secuencia en n |
| `compare` | Dos registros compatibles | `alignment`, `start`, `stop`, `count` | Informe de comparación |
| `design_fir` | Parámetros de diseño | Requeridos `kind`, `taps`, `f1_rad`. Para pasabanda y rechaza banda también `f2_rad`. Opcionales `window`, `beta`, `sample_period_s`. | Transferencia digital y especificación |
| `apply_fir` | Secuencia discreta, seguida de un filtro FIR causal | `mode` con `same`, `full` o `valid` | Secuencia filtrada |
| `measure` | Señal temporal | Usa la ventana almacenada | Energía, potencia promedio y RMS |
| `rf_match` | Parámetros de diseño RF | `design` y solución numerada desde 0 | Red adaptadora evaluada sobre una rejilla en Hz |
| `rf_cascade` | Dos redes de dos puertos | `renormalize_internal` si difieren las referencias conectadas | Red combinada y comprobante |
| `rf_flat_link` | Red de dos puertos verificada | Presupuesto RF, impedancias, ancho de banda plana y tolerancia | Presupuesto de enlace con adaptación |
| `communications_link` | Opcionalmente, un registro de bits | `specification` del experimento | Experimento con señales y métricas |
| `communications_from_rf` | Presupuesto de banda plana y registro opcional de bits | `specification` del experimento | Experimento calibrado con la potencia y el ruido del presupuesto |
| `communications_compare` | Dos experimentos compatibles | Usa sus mediciones guardadas | Comparación pareada de BER, SER y EVM |
| `communications_signal` | Experimento de comunicaciones guardado | `role` de la forma de onda | Señal I/Q existente, con sus muestras y reloj |
| `design_rc` | Parámetros de diseño | `kind`, `resistance_ohm`, `capacitance_f` y, opcionalmente, `stages` | Transferencia analógica RC |
| `discretize_bilinear` | Transferencia analógica propia | `period_s` | Transferencia digital y registro de la sustitución |
| `fixed_realize` | Secuencia temporal y transferencia digital causal | Formatos, estructura, redondeo, desborde y estados iniciales | Códigos exactos y registros vinculados |
| `fixed_signal` | Códigos y estados de la realización | `role` con `output`, `reference` o `storage_reference` | Una señal guardada de la realización |
| `state_from_transfer` | Transferencia con realización causal | `period_s` si H(z) carece de período | Modelo de estados |
| `state_feedback` | Modelo de estados | Solicitud `place` o `lqr` de esquema 1 | Diseño de control con su modelo de lazo cerrado |
| `state_feedback_model` | Diseño de realimentación | Usa la ganancia y las matrices guardadas | Modelo de lazo cerrado |
| `state_simulate` | Modelo y una señal por entrada | Solicitud `simulate` de esquema 1 | Informe y trayectorias de estados, entradas y salidas |
| `state_trajectory` | Informe de trayectorias | `component` desde 0, `family` y `channel` desde 1 | Señal de la simulación |
| `state_actuator_sensitivity` | Diseño de realimentación de un actuador | `omega_rad` en rad/s o rad/muestra, según el modelo | Informe y transferencias con el lazo abierto en el actuador |
| `random_iid` | Parámetros de una ley univariada | Distribución, cantidad, semilla, reloj y unidad de amplitud | Realización IID y ley generadora |
| `stat_fit` | Señal temporal | Familia, componente, estimador y, cuando corresponda, confianza bajo IID | Ajuste univariado |
| `psd` | Señal discreta | Welch, Bartlett o periodograma, ventana, lateralidad y reloj | Densidad espectral por Hz |
| `monte_carlo_fir` | Ajuste normal, FIR, salida con soporte válido y su PSD | Semilla, métrica, cantidad de muestras y réplicas | Campaña condicional a una marginal gaussiana |
| `bootstrap_uncertainty` | Serie discreta real | Semilla, métrica, longitud de bloque, réplicas y confianza | Intervalo percentil y remuestras del estadístico |

Se permiten hasta 24 etapas, con nombres únicos y referencias explícitas a entradas o etapas anteriores. Cada JSON de definición o asignación admite hasta 128 KiB. La comparación en segundos requiere que ambas secuencias declaren frecuencia de muestreo y tiempo inicial. Los parámetros de intervalo y cantidad de puntos de comparación se aplican a los sistemas. [Convenciones de comparación](PROJECT_COMPARISON.md)

En el diseño FIR los cortes se ingresan en rad/muestra. El adaptador convierte a ciclos/muestra para invocar al motor existente y conserva la entrada angular en la definición del flujo. El modo `full` agrega la cola del filtro. Se verifica la compatibilidad de reloj entre la secuencia y el FIR. [Ejemplo con diseño, filtrado y reconstrucción](examples/filter-analysis.json)

El modo `valid` conserva el tramo en que todos los coeficientes se aplican a muestras observadas y ajusta el inicio del eje según el reloj declarado. Un flujo que genera sus propias entradas puede ejecutarse con `--definition` y `--output`. [Estudio de incertidumbre](STATISTICAL_WORKFLOW.md)

El cálculo se prepara en un catálogo privado. La publicación verifica que los registros de origen sigan disponibles y conserva las escrituras independientes que hayan entrado mientras se calculaba. Un error, una cancelación o un presupuesto insuficiente dejan el catálogo previo intacto. Los límites de memoria son estimaciones de trabajo y la cancelación es cooperativa. En CLI, `--max-work-bytes` y `--timeout` fijan esos límites. El guardado de la sesión conserva la escritura atómica del formato de destino.
