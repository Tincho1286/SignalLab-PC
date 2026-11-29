# Cuantización de registros

En **Formatos y ejecución → Cuantizar y comparar señales**, cargá una señal real discreta. Elegí los bits enteros y fraccionarios, si la palabra tiene signo, el redondeo y la política de desborde. Si elegís **Variar**, el panel compara perfiles que difieren en una propiedad. Para variar simultáneamente varios campos, definí perfiles explícitos en Python o CLI.

El informe mide el error sobre los valores de referencia antes de cuantizarlos. La fuente es el registro binario64 original multiplicado por la escala racional seleccionada. Los códigos, el sesgo, el error máximo, el error cuadrático medio y la potencia son exactos respecto de esa referencia. La SNR en dB usa el logaritmo de la razón de potencias. La distribución empírica usa el motor de estadística sobre el error normalizado por su extremo, en coma flotante. No se supone una distribución uniforme.

La señal resultante y el error se guardan como señales reutilizables con origen y reloj. El informe guarda los códigos enteros de todas las muestras y el perfil. La vista de amplitud usa coma flotante. Los códigos de palabras de más de 53 bits conservan su precisión en el registro aunque dos valores cercanos puedan coincidir en la gráfica. Cuando el error exacto no entra en el rango de binary64, se conserva el informe y se omite la señal de error. La comparación con IEEE 754 registra desbordes por separado.

```python
from signallab_pc.fixed_quantization import QuantizationSpec, quantify
from signallab_pc.model import Signal
from signallab_pc.precision import Encoding

source = Signal([-0.125, 0.375, 0.625, 1.125], origin=-3)
encoding = Encoding('fixed', 1, 2, 'nearest_even')
saturated, wrapped = quantify(source, [
    QuantizationSpec(encoding, 'saturate'),
    QuantizationSpec(encoding, 'wrap'),
])
assert saturated.codes == (0, 2, 2, 3)
assert saturated.metrics['mean_squared_error_exact'] == '3/64'
assert wrapped.codes == (0, 2, 2, -4)
```

En CLI, armá el documento con `schema: 1`, `operation: "quantize"` y `profiles` con los objetos devueltos por `QuantizationSpec.document()`. Cada perfil se valida antes de procesar la señal.

```shell
python -m signallab_pc fixed --request cuantizar.json --signal entrada.slbin --output resultado.slproj
python -m signallab_pc fixed --request cuantizar.json --session anterior.slproj --record ID --output resultado.slproj
```

La envolvente inicial admite hasta 131.072 muestras por perfil, 32 perfiles, 524.288 conversiones de punto fijo por lote y 256 bits por palabra. La estimación de memoria comparte el presupuesto del proceso. Cada perfil sondea la cancelación cada 512 muestras y antes de producir resultados. Después de medir, el proyecto agrega la entrada y los resultados del lote en una sola transacción. Los valores medidos de memoria, latencia y escritura se registrarán en el expediente de caracterización.
