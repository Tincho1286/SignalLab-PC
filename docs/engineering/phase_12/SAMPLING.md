# Revisión científica de muestreo y reconstrucción

## Espectros con tiempos de adquisición explícitos

### Índices, tiempos y transformación inversa

La DFT de una lista de N muestras sigue definida por sus índices aunque esas muestras se hayan adquirido a intervalos desiguales. En ese caso el eje en rad/muestra describe la secuencia por índice. No se puede convertir a Hz mediante una única frecuencia de muestreo. Para identificar una componente física de observaciones reales, usá Lomb–Scargle con sus instantes efectivos.

La selección de un tramo, el enventanado y la DFT con truncamiento conservan la parte correspondiente del vector de tiempos. Si se agregan ceros, la inversa mantiene la advertencia de muestreo irregular y omite el vector porque no existen instantes medidos para esos ceros. La suma comprueba los tiempos de los índices comunes antes de combinar los registros. En presencia de huecos sin tiempos conocidos se evita completar el reloj por interpolación implícita.

La DFT y la serie discreta guardan una huella de los coeficientes cuando la entrada es real. La inversa usa esa evidencia para retirar el residuo imaginario de redondeo solo si coinciden los coeficientes y se mantiene el orden de los índices. Una edición compleja o un cambio de origen de los bins invalida esa recuperación. Las sesiones anteriores sin huella conservan la interpretación compleja.

`tests/test_observation_clock.py` contrasta los coeficientes con la suma directa de exponenciales, comprueba la recuperación de 3 Hz después de la inversa y verifica la conservación de una componente imaginaria de 10⁻²⁴. También cubre relojes nominales con jitter, tramos, máscaras, tiempos incompatibles y relleno.

### Reutilización del registro del ADC

Cuando el ADC recibe tiempos explícitos o simula jitter, las muestras, los códigos y el error conservan los instantes efectivos en segundos en `observation_times_s`. La recuantización conserva esos tiempos. Para Lomb–Scargle dejá vacío el campo de tiempos, omití `--times` y `--times-file` en la CLI o usá `lomb_periodogram(source, low=1, high=5, points=81)` en Python. Si el registro es antiguo y carece de estos datos, proporcioná los tiempos efectivos del informe original. Se rechazan tiempos manuales que contradigan los guardados.

### Validación en Flujos

El plan de ejecución conserva la marca de muestreo irregular sin copiar el vector de tiempos en cada descripción de bloque. Esto permite detectar antes de procesar las muestras que una PSD en Hz, una comparación sobre un reloj uniforme o un FIR con período físico declarado son incompatibles con el registro. La validación de coincidencia entre instantes individuales se realiza al operar sobre las muestras.

Un FIR sin período declarado opera por índices. El modo `same` conserva los instantes. Con `valid`, si el filtro tiene L coeficientes, se descartan los primeros L−1 instantes junto con las muestras correspondientes. En `full` se agregan L−1 muestras sintéticas. Cuando hay una cola, se omite el vector de tiempos y se conserva la marca de muestreo irregular. El mismo criterio se aplica a la cola del filtro de punto fijo.

La prueba `tests/test_workflow_observation_clock.py` compara validación y ejecución en siete recorridos hacia la PSD. Verifica que el proyecto permanece intacto al rechazar una cadena y contrasta una cadena válida de ganancia, máscara espectral y FIR con una convolución directa.

Indicar una frecuencia nominal no corrige los intervalos desiguales entre muestras. Si el registro está marcado con `irregular_time_grid`, la PSD convencional y avanzada, los espectros cruzados y la STFT requieren interpolar primero sobre una rejilla uniforme. Para buscar componentes periódicas en observaciones reales se puede usar Lomb–Scargle con los tiempos de adquisición originales.

La prueba `test_nominal_rate_cannot_override_explicit_times_for_uniform_estimators` usa 64 observaciones de un coseno de 3 Hz con una desviación temporal sinusoidal de 15 ms. Verifica el rechazo de seis rutas incompatibles, incluidos ambos órdenes del espectro cruzado. Lomb–Scargle encuentra el máximo a 3 Hz con potencia normalizada unitaria.

La regresión con media flotante requiere dos componentes independientes después de retirar la media. Con tiempos enteros en segundos, a 1 Hz todas las muestras tienen la misma fase y a 0,5 Hz solo hay dos fases opuestas. En ambos casos la herramienta informa que la regresión es degenerada. Ajustá el intervalo o la rejilla de frecuencias para excluir esos puntos. La prueba `test_lomb_rejects_frequencies_indistinguishable_from_constant_or_single_axis` comprueba ambos casos y recupera una componente de 1 Hz con tiempos irregulares.

## Interpolación y sincronización de modelos

En `a8c7ac3` la interpolación de [10³⁰⁰, −2·10³⁰⁰] con tres subdivisiones producía 7,435·10²⁸³ en el primer cruce, mientras que el inspector calculaba cero. En un ADC ideal sin apertura, la interpolación entre −10³⁰⁸ y 10³⁰⁸ podía fallar incluso en el punto medio. El cálculo compartido usa las dos distancias a los extremos y recupera con aritmética racional las cancelaciones sensibles y los productos fuera de rango. Para amplitudes cercanas de igual signo se interpola desde el extremo más próximo. El algoritmo conserva el residuo distinto de cero en el vecino representable de un cruce.

La conversión entre etapas evalúa directamente las posiciones kM/L hasta el último instante disponible. No genera la rejilla de interpolación completa para descartar después M−1 posiciones. Tanto la retención como la interpolación lineal advierten sobre alias al reducir la tasa. La fase inicial de cada reloj se comprueba antes de copiar las muestras y se verifica otra vez en el registro de trabajo.

Los datos de un ADC con instantes explícitos conservan su marca al volver a cuantizarlos. Las operaciones de reconstrucción y cambio de tasa uniforme y las simulaciones de estados solicitan una rejilla uniforme. Esa restricción también se comprueba en la planificación de un flujo con un registro del proyecto. No se infiere una tasa regular a partir de la cantidad de muestras.

Pasaron 144 pruebas dirigidas en Windows, incluida la comparación con un cálculo independiente de las dos componentes de señales complejas. Los cuatro archivos medidos en este lote cubrieron 576 líneas y 202 ramas. Esta medición no corresponde a la cobertura global.

```text
python -B -X utf8 -m coverage run --branch --source=signallab_pc -m unittest test_linear_clock_contracts test_continuous test_sample_coordinates test_multirate_simulation test_phase08_admission test_state_simulation test_state_application test_project_state_workflow test_reconstruction_studies test_rational_resampling test_math_sampling_fourier test_rf_network test_converter_models test_phase07_boundaries
python -B -X utf8 -m coverage report -m signallab_pc/interpolation_kernels.py signallab_pc/multirate_simulation.py signallab_pc/state_grid.py signallab_pc/rf_network.py
```

## Potencia en banda y armónicos de convertidores

En la revisión `d8a5d67`, con 88 muestras a 48 kHz y OSR 4, el estudio de sobremuestreo sumaba 22 componentes en vez de 23. Para x[n] = 0,0002 cos(πn/4) devolvía 9,99998 × 10⁻⁹ en lugar de 1,65911 × 10⁻⁸. El error aparecía al comparar las frecuencias redondeadas de los extremos con el ancho de banda. La selección bilateral ahora usa 2 OSR |k| ≤ N y cuenta Nyquist una sola vez. La prueba reconstruye la potencia con una suma directa de exponenciales y una ventana de Hann simétrica.

En la FFT de convertidores, con 90 muestras a 48 kHz, el segundo armónico de 8 kHz podía quedar fuera de un límite inclusivo de 16 kHz. El producto del paso redondeado por 30 daba 16000,000000000002 Hz. Ahora se calcula la posición de los límites y el plegado a partir del reloj y la longitud de la FFT. Las pruebas incluyen ambos extremos, la frecuencia representable inmediatamente exterior, la última componente de una FFT impar y la distorsión conocida de −20 dB.

La integración escala la densidad y el ancho del intervalo antes de reconstruir la potencia. Se contrasta con el error cuadrático constante de un modulador bipolar, con error exactamente nulo y con una potencia positiva inferior al rango de representación. El ancho de banda equivalente de ruido también evita productos intermedios fuera de rango.

En Windows aprobaron 53 pruebas dirigidas. La medición local de los dos módulos cubrió 283 líneas ejecutables y 92 ramas. Esta medición no califica el resto del programa ni acredita Linux.

```text
python -B -X utf8 -m coverage run --branch --source=signallab_pc -m unittest test_converter_band_limits test_converter_models test_math_sampling_fourier test_phase07_boundaries
python -B -X utf8 -m coverage report -m signallab_pc/oversampling.py signallab_pc/converter_spectrum.py
```

## Reconstrucción sobre la rejilla

En la revisión de partida `13006f6`, el inspector recuperaba la posición desde el tiempo absoluto con una operación distinta de la que construía la figura. Con inicio 0,3 s, tasa de 7 muestras/s y cinco subdivisiones por período, en uno de los saltos de ZOH la figura y la expresión exportada mostraban la tercera muestra y el inspector devolvía la segunda.

Los tres recorridos usan los bordes representables de la rejilla. Cada intervalo de retención incluye su extremo izquierdo. La prueba comprueba el valor anterior, el valor en el salto y el posterior usando los tiempos representables consecutivos. También comprueba que ZOH, lineal y SINC recuperen las muestras originales en los nudos. Se conserva el índice del registro en la tabla y el reloj en segundos.

## Conversión de señales complejas

El interpolador SINC aplicaba una FFT compleja después de escalar las dos componentes juntas. Una entrada con I del orden de 10²⁹⁰ y Q del orden de 10⁻²⁰⁰ generaba residuos en Q mayores que su señal física. En la conversión racional, el escalado previo a la convolución anulaba Q. Ambas operaciones aplican ahora sus núcleos reales a I y Q por separado, cada una con su propio escalado. En los casos de prueba se recuperaron las dos componentes al compararlas con la suma SINC finita y con los coeficientes directos del FIR centrado.

En remuestreo, si una sola componente abarca un rango que impide escalar sin perder muestras, el cálculo lo informa. El estudio SINC puede recurrir a la suma directa compensada. Los valores finitos del resultado siguen limitados por la precisión de float64.

Con un β de Kaiser elevado, la evaluación directa de la función de Bessel podía desbordar antes de normalizar la ventana. Los convertidores centrado y causal conservan su diseño habitual cuando es representable y utilizan el generador de Kaiser escalado en el resto de los casos. Para β=800, ambos coinciden con los coeficientes calculados mediante la serie de potencias de I₀ en aritmética decimal de 55 cifras.

## Interpolación en el rango subnormal

La interpolación lineal compartida entre remuestreo y reconstrucción recupera la combinación exacta de dos muestras cuando los productos redondeados por separado alterarían el resultado. La prueba usa múltiplos de la menor unidad positiva de float64. El promedio de tres y siete unidades es cinco, aunque las mitades calculadas por separado sumen seis. Si la tabla de aportes no puede representar un producto individual, lo indica y conserva la suma calculada.

## Costo observado en Windows

Medianas de 11 repeticiones por revisión, ejecutadas en orden alternado sobre el mismo registro I/Q de 65.536 muestras normales. Se midió el cálculo con salida materializada en memoria. La tabla sirve para comparar estas tres operaciones en este equipo.

| Operación | Partida `13006f6` | Revisión |
| --- | ---: | ---: |
| Interpolación lineal ×3 | 10,45 ms | 11,55 ms |
| Interpolación SINC ×3 | 62,69 ms | 82,21 ms |
| Conversión racional 147/160 | 3,03 ms | 3,22 ms |

Con este registro, la diferencia máxima entre revisiones fue 2,85·10⁻¹⁵ en SINC. Las otras dos operaciones entregaron los mismos valores. SINC requiere dos convoluciones reales para evitar que el ruido numérico de una componente contamine la otra.

## Reproducir las pruebas

Desde la raíz del repositorio, con el entorno de Python fijado por el proyecto.

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -B -X utf8 -m unittest test_reconstruction_studies test_math_sampling_fourier test_rational_resampling test_sample_coordinates test_guided_examples test_multirate_stream test_phase12_coverage_gate test_phase12_quality_gate
```

Las pruebas focalizadas aportan evidencia de WP02, WP04, WP08 y WP10. La validación integral y la medición de las seis coberturas requieren el mismo candidato limpio en Windows y Linux.
