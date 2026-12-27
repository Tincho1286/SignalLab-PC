# Comprobación de la instrumentación de ramas

Se detectó una discrepancia al revisar el informe de Windows de `16fb45e`. Las diez pruebas de `test_symbolic_dispatch_contracts` pasaban, incluidas las que exigen un error para datos inválidos. Sin embargo, el trazador predeterminado no registraba varias salidas excepcionales en líneas con una guarda y un `raise`.

## Contraste sobre el mismo código

En Windows con CPython 3.14.10 y coverage 7.17.5 se ejecutaron esas diez pruebas por separado bajo cada trazador. En los tres casos se identificaron las mismas 584 líneas ejecutables y 328 ramas posibles de `symbolic.py`. Se comprobaron los arcos de salida de las líneas 131, 138, 275, 276 y 500 del archivo de esa revisión.

| Trazador | Pruebas aprobadas | Salidas excepcionales registradas de las cinco comprobadas |
| --- | ---: | ---: |
| SysMonitor | 10 | 0 |
| CTracer | 10 | 5 |
| PyTracer | 10 | 5 |

El control adicional ejecuta dos solicitudes independientes de análisis de sistemas. Con dominio analógico la ganancia debe ser 2 y solo debe recorrerse la continuación normal de la guarda. Con un dominio desconocido se exige el rechazo por dominio y solo debe observarse su salida excepcional. SysMonitor informó la continuación normal en ambos casos. CTracer y PyTracer distinguieron correctamente ambos recorridos.

## Reproducción

Desde la raíz del proyecto, en PowerShell, con el entorno de pruebas activo, ejecutá lo siguiente.

```powershell
foreach ($core in 'sysmon','pytrace','ctrace') {
    $env:COVERAGE_CORE = $core
    python -B -X utf8 tools/check_branch_tracing.py
}
Remove-Item Env:COVERAGE_CORE
```

La línea base usa CTracer y ejecuta el control antes de la suite integral. Una discrepancia impide aceptar la medición. Las observaciones de calibración se mantienen en memoria y no se combinan con los resultados. El inventario, las exclusiones, los umbrales y la medición independiente de funciones permanecen iguales.

Los informes anteriores conservan sus cifras originales. No se puede sumar el número de salidas pendientes al total cubierto ni deducir la mejora global a partir de estos cinco casos. La comparación para la RC1 exige mediciones integrales nuevas y concordantes de Windows y Linux sobre un mismo candidato.

## Diagnóstico local para RC2

Sobre `e2553be`, las pruebas dirigidas en Windows con CTracer alcanzaron **53 ramas que figuraban pendientes en RC1**. La comparación usa los pares de líneas de origen y destino del archivo `coverage.json` del candidato `5f0b404`. Cuando cambió un archivo, se compararon solamente los extremos que conservan su texto en la nueva revisión. Los arcos de código nuevo se medirán con el inventario de RC2.

| Componente | Ramas pendientes en RC1 | Ramas de ese conjunto ejercitadas | Pruebas aprobadas |
| --- | ---: | ---: | ---: |
| `periodic_fourier.py` | 43 | 13 | 7 |
| `fourier_bands.py` | 27 | 8 | 7 |
| `numerical_application.py` | 44 | 32 | 40 |

En Fourier, la comprobación de una sola muestra en el centro de cada tramo omitía rampas que cruzan cero allí. El motor ahora contrasta la expresión y busca valores interiores que acrediten actividad. También verifica los polos de cada tramo antes de intentar una transformada genérica. La prueba distingue los extremos y el interior de un período de un polo situado fuera de él. Las líneas coincidentes del tren de pulsos y el coseno se verificaron por su amplitud compleja y por los valores medios en los saltos.

La aplicación numérica ahora valida las dimensiones del sistema antes de compilar las fórmulas. Las solicitudes de campos e interpolación informan los datos faltantes. Se comprobó la solución de Poisson en una malla rectangular con el campo exacto x² + y² y se recuperó el resultado desde un proyecto. Newton y L-BFGS-B se contrastaron con los mínimos libre y restringido de una misma función cuadrática.

Para reproducir los lotes desde la raíz del repositorio en PowerShell, con el entorno de pruebas instalado:

```powershell
$env:PYTHONPATH = 'tools;tests;.'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:COVERAGE_CORE = 'ctrace'
$periodic = @('mixed_periodic_components_add_coincident_lines_and_preserve_jump_limits',
    'causal_ramp_is_not_a_zero_tail_and_shifted_cycle_preserves_phase',
    'periodic_poles_are_rejected_before_the_generic_transform',
    'bilateral_laplace_of_multiple_continuous_cycles',
    'gated_periodic_transforms_respect_the_actual_support',
    'fourier_of_a_window_and_a_periodic_tail',
    'unilateral_laplace_of_shifted_pulse_uses_a_complete_cycle') |
    ForEach-Object { "test_symbolic_fourier.SymbolicFourierTests.test_$_" }
python -B -X utf8 -m coverage run --branch --data-file=.coverage.periodic --include=signallab_pc/periodic_fourier.py -m unittest $periodic
python -B -X utf8 -m coverage run --branch --data-file=.coverage.bands --include=signallab_pc/fourier_bands.py -m unittest test_fourier_gain_bands
python -B -X utf8 -m coverage run --branch --data-file=.coverage.numerical --include=signallab_pc/numerical_application.py -m unittest test_numerical_pde test_numerical_optimization test_numerical_roots test_numerical_interpolation test_numerical_calculus
```

Estos resultados identifican rutas verificadas en los tres componentes. La cobertura global de RC2 requiere una medición integral en cada plataforma con el mismo SHA.
