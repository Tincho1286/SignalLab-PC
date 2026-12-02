# Guardar y repetir un proyecto de RF, comunicaciones y Fourier

El mismo proyecto conserva la red RF, el presupuesto, el experimento digital, las formas de onda I/Q y su análisis de Fourier. El flujo de análisis toma la señal por su función dentro del experimento. A partir de esa referencia abre la serie de muestras original, con la misma huella y el mismo reloj.

## Desde Resultados

1. En **Resultados → Guía y ejemplos de flujos**, abrí **De una red RF a BPSK** y elegí el atenuador Touchstone de la guía. También podés usar una red compatible que ya tengas en el proyecto. [Preparación del proyecto de RF](RF_COMMUNICATIONS.md#simular-desde-una-red-rf)
2. Con el experimento guardado, abrí **Espectro de un enlace I/Q** y elegí el informe del experimento como entrada `experiment`. La etapa selecciona la forma de onda I/Q después del ruido, calcula la DFT centrada, reconstruye el registro y compara sus muestras por reloj físico. [Definición para Python o CLI](../../../signallab_pc/assets/library/workflows/link-fourier.json)
3. Guardá el proyecto como SLPROJ, cerralo y volvé a abrirlo. En **Resultados**, buscá el informe del flujo y elegí **Usar resultado en… → Repetir flujo…**. El selector completa el experimento anterior. El informe regenerado conserva los enlaces a la red y al presupuesto que produjo el ruido.

La comparación usa los bins completos y espera una diferencia residual de redondeo. El eje de la DFT está en rad/muestra y su fase se refiere a los índices originales. La inversa conserva la escala y el reloj de la señal I/Q, incluidas la tasa de símbolos, las muestras por símbolo y la frecuencia central cuando ya está registrada. La portadora del presupuesto RF queda asociada al cálculo de RF y su calibración.

## Variantes

`communications_signal` admite las siguientes señales cuando existen en el experimento.

| `role` | Registro |
| --- | --- |
| `symbols` | Símbolos modulados |
| `upsampled` | Tren de símbolos antes de conformar el pulso |
| `tx` | Forma de onda transmitida |
| `channel_output` | Salida de la cadena de canal seleccionada |
| `awgn` | Salida del ruido blanco añadido por el enlace |
| `matched` | Forma de onda a la salida del filtro adaptado |
| `observed` | Símbolos observados si la recepción produjo decisiones |
| `pilot` | Piloto usado para estimar sincronismo |

La etapa se puede encadenar a una nueva corrida dentro de la misma definición. Si el experimento no produjo la señal solicitada, el flujo se detiene y conserva el catálogo previo.

## Reproducir desde Python o CLI

Para reutilizar un proyecto con el experimento dentro, escribí `{"experiment": "ID_DEL_EXPERIMENTO"}` en `entradas-fourier.json`. Usá el valor `outputs.digital` emitido al ejecutar el flujo de RF.

```shell
python -m signallab_pc project workflow --session enlace.slproj --definition signallab_pc/assets/library/workflows/link-fourier.json --bindings entradas-fourier.json --output estudio.slproj
python -m signallab_pc project workflow --session estudio.slproj --record ID_DEL_INFORME --output estudio-repetido.slproj
```

En Python, cargá `enlace.slproj` con `session.load` y pasá la definición y las mismas asignaciones a `run_workflow`. El recibo da acceso al espectro, la reconstrucción y la comparación por sus identificadores.
