# Fase 12 · Series de Fourier y referencia de fase

## Regresión de la cuadratura adaptativa en RC1

El cambio de coordenadas de 0d32eba desplazó dos bordes próximos al centro del período hasta las inmediaciones de 0,5. Restar los extremos redondeados introducía un error relativo de 5,57 × 10⁻⁸ en la banda definida por `cos(2*pi*t)>0.999999999999999999`. La prueba falló en Windows y Linux en la ejecución 51880776264.

La cuadratura ahora identifica los tramos activos antes de convertirlos a doble precisión. Calcula el ancho exacto de cada tramo, integra en su coordenada local y aplica su fracción del período y la fase global. La prueba original volvió a pasar en Windows. Se añadió una comparación con la fórmula cerrada de un pulso de 10⁻¹² s a partir de 0,25 s y de 10¹³ + 0,25 s. Pasaron las 51 pruebas dirigidas y el nuevo caso de regresión.

```powershell
python -B -X utf8 -m unittest test_symbolic_fourier test_fourier_series_paths.ContinuousSeriesPhase test_numeric_transform_paths.NumericalFourierTests test_phase11_fourier_spectral
```

## Análisis y reconstrucción

Con una constante unitaria, T = 1 s, 64 celdas y K = 12, desplazar el inicio a 10¹³ s introducía armónicos de hasta 0,00921. La síntesis de un solo armónico en ese instante generaba una parte imaginaria de −0,00539 en lugar de cero. La causa era el redondeo del argumento de la exponencial antes de reducirlo a un período.

Para N celdas de punto medio, el coeficiente de índice k es

\[
c_k=\frac{\operatorname{DFT}(x)_{k\bmod N}}{N}
\exp\left[-2\pi i k\left(\frac{t_0\bmod T}{T}+\frac1{2N}\right)\right].
\]

La FFT conserva la cuadratura de punto medio. Se reduce el origen antes de calcular la fase y se escala la entrada para evitar desbordamientos intermedios. La parte regular requiere N ≥ 2K+1 para distinguir todos los índices solicitados. Con N = K = 8 se obtenía −1 en ambos extremos para una constante. La validación impide ese solapamiento. La resolución de la forma de onda puede requerir más celdas.

Los impulsos se suman por área y fase en el intervalo [t₀, t₀+T). El modo Automático usa la cuadratura adaptativa cuando vence el plazo algebraico. La sustitución t = t₀+Tu lleva la integral a [0,1] y conserva la referencia global. La síntesis reduce el tiempo módulo T y aplica el primer índice entero por separado. También conserva las unidades de amplitud registradas.

## Medición local en Windows

En el entorno de desarrollo, con un hilo de BLAS, se midieron siete ejecuciones de cada método después de una ejecución de calentamiento. La señal fue `1+cos(pi*t)-sin(2*pi*t)`, con T = 2 s, t₀ = −0,25 s, 4096 celdas y K = 200. Incluye el muestreo de la expresión y la obtención de los 401 coeficientes.

| Método | Mediana |
| --- | ---: |
| Suma directa por bloques | 66,404 ms |
| FFT con corrección de fase | 1,029 ms |

La diferencia máxima entre métodos fue 3,84 × 10⁻¹⁵. La medida corresponde a ese tamaño y equipo. Las pruebas incluyen referencias analíticas para una rampa desplazada, impulsos, índices superiores a 2⁵³, cancelación y recuperación de registros en el escritorio.

## Verificación

Se aprobaron 69 pruebas dirigidas en Windows y el control estático de 703 archivos. La comparación con el diagnóstico 4316496 identificó seis ramas y doce líneas antes pendientes en `fourier` y `fourier_panel`. Es una medición local de rutas, separada del cálculo global de cobertura.

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$env:COVERAGE_CORE='ctrace'
python -B -X utf8 -m coverage run --branch --source=signallab_pc --data-file=../phase12-fourier-d31b -m unittest test_fourier_series_paths test_math_sampling_fourier test_math_gate_02c test_phase11_fourier_spectral test_workbench_fourier_variants.FourierVariantContracts.test_automatic_series_falls_back_and_marks_the_project_signal test_workbench_fourier_variants.FourierVariantContracts.test_series_defaults_and_manual_override_for_both_methods test_workbench_fourier_variants.FourierVariantContracts.test_series_register_contains_every_coefficient_alongside_the_report
python -B -X utf8 tools/check_static.py
```

## Potencia espectral y componente continua

Con Fs = 4 Hz, ventana rectangular y las muestras [B, B+2, B−2, B], retirar la media debe dar [0, 2, −2, 0]. La PSD bilateral centrada es [1, 0,5, 0, 0,5] en unidades de amplitud al cuadrado por Hz. Su integral es 2. Para B = 10¹⁶, la división por el máximo antes del centrado daba 2,46519 y la fórmula exportada daba 2.

El estimador y la fórmula ahora usan el mismo centrado con escala binaria. Se resta primero una muestra de referencia y luego la media de las diferencias. Así se conservan las fluctuaciones representables incluso cuando la suma de las muestras excede el rango de doble precisión. Para ventana rectangular con media retirada, el bin de continua es cero por definición.

En el espectro cruzado se corrige cada bloque antes de aplicar la ventana. Para una alternancia de amplitud ±1 sobre un nivel de continua de 10¹⁶ y una Hann simétrica de cuatro muestras, la potencia de continua era 0,5 en vez de cero. La prueba usa dos registros de signo opuesto y comprueba las dos densidades, el producto cruzado y la cantidad de bloques.

Se aprobaron 63 pruebas dirigidas en Windows. Se verificaron el cambio de estimador, la pérdida de resolución de una densidad fuera de rango, la coherencia indefinida, la actualización del gráfico y la recuperación tras entradas inválidas. Frente al diagnóstico 4316496 se observaron 15 ramas y 17 líneas antes pendientes en `fourier_panel` y `statistical_spectra`. La comparación parcial no sustituye la medición completa.

```powershell
python -B -X utf8 -m coverage run --branch --source=signallab_pc --data-file=../phase12-psd-0d32 -m unittest test_computed_formulas test_math_dsp_application test_math_gate_02c test_math_core_robustness test_statistical_spectra test_psd_workspace_paths
```
