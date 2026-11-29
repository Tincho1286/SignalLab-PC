# ADC, DAC y medidas de conversión

## Características y reloj

El ADC usa una escala nominal uniforme. Para B bits hay 2 elevado a B códigos y la LSB vale (Vmax−Vmin) dividido por esa cantidad. El código de una muestra se decide comparándola con todas las transiciones interiores. En una transición se toma el código del intervalo que comienza allí. Las entradas por debajo y por encima de los extremos efectivos conservan el primer o último código disponible. El ADC devuelve tanto las palabras como los valores equivalentes en el centro de los intervalos nominales.

El modelo de hardware aplica la ganancia y el offset a los extremos y a las transiciones. Los desvíos interiores se expresan en LSB nominales. DNL compara el ancho de cada código con la LSB entre extremos e INL compara las transiciones con la recta entre extremos. Un código cuyo ancho es cero aparece como faltante. Los pasos DAC se miden sobre los niveles de salida, así que la lista de DNL tiene un elemento menos que la cantidad de niveles.

Para una onda continua almacenada, el ADC interpola linealmente. Con apertura activa se integra el segmento alrededor del instante real de adquisición y se divide por su ancho. El jitter gaussiano mueve el instante y el ruido gaussiano modifica el voltaje. Ambos usan la semilla del modelo. Se guardan el reloj nominal y los tiempos efectivos. Una lista irregular conserva los tiempos en el informe y no asigna una Fs uniforme a los códigos. Para el DAC, la reconstrucción ZOH reutiliza cada nivel hasta el próximo punto en el intervalo medido. También se puede estudiar interpolación lineal o sinc.

## Ejemplo E. Conversión de ida y vuelta

```python
from signallab_pc.converters import ADCModel, ADCRequest, ConverterScale, DACModel, DACRequest, sample_adc, hold_dac
from signallab_pc.model import Signal

scale = ConverterScale(2, 0., 4.)
input_signal = Signal([.7, 1.7, 2.7, 3.7], metadata={'sample_rate_hz': 16, 'time_start_s': .2})
adc = sample_adc(input_signal, ADCRequest(ADCModel(scale)))
dac = hold_dac(adc.codes, DACRequest(DACModel(scale), factor=2))
assert adc.codes.values.real.tolist() == [0, 1, 2, 3]
assert dac.waveform.values.real.tolist() == [.5, .5, 1.5, 1.5, 2.5, 2.5, 3.5]
```

La FFT usa una PSD unilateral integrada por bins, con la potencia normalizada por la energía de la ventana. Se duplica la potencia positiva excepto en DC y Nyquist para N par. El ancho equivalente de ruido en bins es N·Σ(w²)/(Σw)². La medida separa el tono, los armónicos plegados y el residual dentro de la banda elegida. Los armónicos superpuestos con el tono o DC impiden identificarlos por separado. La relación SFDR compara el pico del tono y el mayor bin espurio. La potencia de las tablas se escala internamente cuando hace falta. Con un tono coherente próximo a escala completa y banda completa de Nyquist, ENOB se estima con (SINAD−1,76)/6,02.

## Ejemplo F. Sobremuestreo y sigma-delta

El cuantizador con dither ofrece una variable uniforme de ancho una LSB o la suma de dos uniformes independientes de ese ancho. En modo sustractivo, resta a la salida la misma perturbación introducida. Se guarda el código antes de esa resta. Con sigma-delta de primer orden, el integrador de referencia entrega la salida no lineal a dos niveles. El modelo linealizado corresponde a STF igual a 1 y NTF igual a 1−z⁻¹. La banda observada es ±Fs/(2·OSR) e incluye DC. El espectro de error, la potencia medida y la decimación se registran por separado.

```python
from signallab_pc.oversampling import OversamplingRequest, study_oversampling
from signallab_pc.model import Signal

x = Signal([.25] * 512, metadata={'sample_rate_hz': 8192})
study = study_oversampling(x, OversamplingRequest('sigma_delta', osr=8, decimate=True))
assert set(study.output.values.real) == {-1, 1}
assert study.output.values.real.mean() == .25
assert study.decimated.metadata['sample_rate_hz'] == 1024
```

En CLI usá una solicitud con `schema: 1`, `operation` igual a `adc`, `dac`, `metrics` u `oversampling`, y el contenido de `request.document()` como `request`.

```shell
python -m signallab_pc dsp converter --request estudio.json --signal entrada.json --output resultado.slproj
```
