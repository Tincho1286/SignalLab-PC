# Revisión científica de muestreo y reconstrucción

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
