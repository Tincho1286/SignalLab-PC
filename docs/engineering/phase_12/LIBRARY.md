# Biblioteca interna · Auditoría de campos y ejemplos

## Cambio de tasa

Se revisaron las 11 variantes de cambio de tasa en `operations/embedded-dsp.json`. Las guías distinguen el FIR centrado, los bloques causales, los coeficientes del proyecto, el CIC con o sin compensación y la cadena multietapa. La guía de decimación por dos aclara que cada par de unos produce una sola salida normalizada. Las de interpolación distinguen la fase de inserción y el retardo propio del filtro.

Se repitieron en Qt sin pantalla física los ejemplos de cambio de tasa, la navegación compacta y la comprobación del catálogo de campos y referencias. Las tres pruebas aprobaron.

## Relevamiento inicial

Este registro documenta el primer relevamiento de WP10 posterior a la Fase 11. Se compararon dos árboles limpios en Windows mediante Qt offscreen. El recorrido abre cada herramienta, selecciona sus variantes configuradas y compara los controles visibles con el catálogo de ayudas. Los totales cuentan apariciones de los controles en estos recorridos. Un control puede aparecer en varias variantes.

| Comprobación | Línea base `c7d79ea` | Revisión `8cc7e10` |
| --- | ---: | ---: |
| Rutas de cálculo | 125 | 125 |
| Guías de variantes | 585 | 585 |
| Apariciones de campos observadas | 11.967 | 11.967 |
| Campos sin tooltip | 34 | 0 |
| Campos sin ayuda enfocada por F1 | 34 | 0 |
| Apariciones sin coincidencia exacta del rótulo | 7.233 | 7.208 |
| Ejemplos del catálogo | 656 | 660 |
| Enlaces internos a artículos relacionados sin destino | 0 | 0 |
| Comandos y alias CAS con formulario de argumentos | 181 | 181 |
| Bloques de Flujos inventariados | 48 | 48 |
| Apariciones de parámetros de Flujos sin ayuda | 0 de 746 | 0 de 746 |

Las 34 apariciones iniciales sin tooltip ni ayuda enfocada por F1 correspondían a 13 controles. Se documentaron el radio, las frecuencias y los puntos del contorno de Z directa, la parte real, las frecuencias y los puntos de Laplace directa, la rejilla temporal de Laplace inversa y los dos campos de integración numérica de la EDO.

Las guías revisadas distinguen el soporte de la entrada de la rejilla donde se evalúa la salida. Explican la elección de un contorno y la diferencia entre evaluar sobre una línea y determinar la región de convergencia completa. Para Laplace inversa aclaran qué semieje temporal corresponde a cada ROC y cuándo se requiere la inversa algebraica. La ayuda de **Método de cálculo** lee las mismas definiciones que el selector del formulario.

Se agregaron cuatro ejemplos que se cargan desde la Biblioteca. Una prueba abre cada formulario, verifica los campos y comprueba el eje, las unidades y los valores del resultado contra una expresión independiente.

| Ejemplo | Referencia |
| --- | --- |
| Directa Z sobre un círculo de radio 2 | Para las muestras 1 y 2 en n=0 y n=1, la suma es 1+2/z. Sobre el círculo, los valores en 0, π/2 y π son 2, 1−j y 0. |
| Directa Laplace sobre σ=1 | Al integrar exp(−t)u(t) con la ponderación se obtiene 1/(2+jΩ). |
| Inversa Laplace con ROC izquierda | La integral de −exp(t)u(−t) devuelve 1/(s−1) para Re(s)<1. |
| EDO de primer orden | El factor integrante de y′+y=exp(−t) con estado inicial nulo da y(t)=t·exp(−t). |

## Reproducción

Ejecutá los comandos desde la raíz del repositorio con el entorno fijado por el proyecto y el árbol limpio.

```console
python -B -X utf8 tools/audit_workbench_ux.py --output work/phase12-library/after/forms.json --operations work/phase12-library/after/operations.json
python -B -X utf8 tools/audit_library.py --forms work/phase12-library/after/forms.json --output work/phase12-library/after/cross-reference.json
```

Las pruebas de `test_library_reference_examples`, `test_guided_examples` y `test_time_frequency_library` pasaron en Windows con PySide6 offscreen, 23 en total. [Huellas e inventarios resumidos](evidence/library-audit.json)

## Mapeo de frecuencia y conversión de filtros

Se revisaron las seis combinaciones de método y magnitud de Mapeo de frecuencia, las cuatro conversiones racionales y las dos conversiones de respuestas ideales. Cada guía y su ejemplo ejecutable distinguen los datos de entrada, las unidades, el resultado esperado y la forma de comprobarlo. La rama entera aparece en el informe solo cuando interviene en el cálculo. Para las respuestas ideales se distingue el efecto de la densidad de la rejilla del de la longitud y la ventana del FIR.

La revisión detectó dos problemas de escala resueltos en `a0dc02f`. La inversa por invarianza confundía radios menores que 10⁻¹² con cero y las tolerancias absolutas de las fracciones simples podían unir polos distintos. Las pruebas comparan la respuesta con la transformada de una exponencial amortiguada multiplicada por un coseno para ambas ramas. También comprueban que cambiar el período de 0,25 s a 100 000 s conserva dos modos distinguibles al reescalar la frecuencia.

En Windows con Qt fuera de pantalla aprobaron 215 pruebas del primer comando y 21 del segundo. La prueba de escritorio abre los ejemplos desde la Biblioteca y calcula con los valores del formulario. Las comprobaciones de esta tanda son parciales respecto de WP10.

```text
python -m unittest test_workbench_help_catalog.HelpCatalogContracts.test_filter_conversion_phase_and_window_examples test_library_reference_examples test_impulse_mapping test_transfer_contracts test_transfer_multiplicity test_band_extrema_report test_math_study_workflows test_math_preventive test_math_reliability test_analog_scaling test_filters test_math_lti_workflows test_noncausal_design test_filter_profiles test_desktop_session.DesktopSessionTests.test_analog_bilinear_conversion_preserves_clock_and_dc_gain_in_results
python -m unittest test_guided_examples test_time_frequency_library
```

## Ajuste y reconstrucción de fase

Se revisaron seis guías y sus ejemplos ejecutables. Se distingue el sistema ajustado del complemento que se conecta en cascada, la ganancia lineal de su representación en dB y la referencia necesaria para reconstruir el módulo desde la fase. Los ejemplos de reconstrucción especifican los 65 puntos de entrada y los valores de las opciones del formulario.

La revisión encontró un fallo de precisión corregido en `d23ac90`. Para ocho secciones idénticas con numerador 0,001 y denominador 1−0,999z⁻¹, expandir los polinomios antes del ajuste daba una ganancia prácticamente nula en continua. El cálculo y el informe ahora conservan las secciones. También se reducen factores comunes exactos antes de clasificar polos o reflejar ceros.

Se evaluaron 8193 frecuencias equiespaciadas entre 0 y π después de serializar y restaurar los sistemas. La referencia independiente fue (0,001/(1−0,999exp(−jω)))⁸ para el factor mínimo y su módulo al cuadrado para la cascada lineal. Los errores absolutos máximos fueron 1,31×10⁻¹⁶ y 7,01×10⁻¹³ respectivamente en Windows. Estas cifras corresponden a ese ejemplo.

El lote de 102 pruebas incluyó avances, retardos, ceros exteriores, cancelaciones exactas, persistencia y los informes de secciones. Se usó Qt fuera de pantalla.

```text
python -m unittest test_phase_sections test_transfer_multiplicity test_phase_compensation test_phase_reconstruction test_transfer_contracts test_filter_profiles test_noncausal_design test_filters test_math_lti_workflows test_math_study_workflows test_workbench_system_surfaces
```

Tras actualizar el texto se aprobaron otras 28 pruebas de la Biblioteca, incluida la carga y ejecución desde el escritorio de los seis ejemplos.

```text
python -m unittest test_workbench_help_catalog.HelpCatalogContracts.test_filter_conversion_phase_and_window_examples test_library_reference_examples test_guided_examples test_time_frequency_library
```

## Normalización, muestreo pasabanda y ventanas FIR

Se completó la primera revisión editorial de las 25 guías de `filter-analysis-and-conversion.json`. Este último grupo abarca dos dominios de normalización, una guía de muestreo pasabanda con cuatro ejemplos y cuatro combinaciones de entrada y ventana para FIR. La comprobación final de figuras y referencias queda dentro de la auditoría de WP10.

En `3868185` se corrigieron tres discrepancias observables.

- Al normalizar (1−4z⁻¹+3z⁻²)/(1−z⁻¹) a módulo 0,2 en continua, redondear antes de cancelar producía un polo espurio en z=1. Ahora se obtiene −0,2 en ese punto. Se comprueba la respuesta compleja lograda y, si es necesario, se usa una etapa de ganancia separada en sistemas compatibles.
- El cociente 0,04/(0,04−0,03) redondeaba por debajo de 4. Se perdía el contacto en Ωs=0,02 rad/s. Ahora se evalúa la última zona candidata con la misma tolerancia de los bordes y se exporta un único punto cuando el intervalo es degenerado. Ese punto no habilita el envío de la tasa a Muestreo.
- Para una ventana propia, el cálculo desde H(ω) utiliza el soporte de los pesos tanto al invertir como al multiplicar. El ensayo contrasta H(ω)=2+3exp(jω) con los coeficientes [1.5, 2, 0] después del retardo.

En Windows aprobaron 86 pruebas con Qt fuera de pantalla. En un barrido local adicional se compararon 3200 consultas contra cotas racionales. Se tomaron bordes inferiores enteros de 1 a 40, anchos de 1 a 8 y escalas 1, 0,01, π, 10⁶ y 10⁻⁶. Para cada banda se consultaron la primera zona a una unidad por encima del límite inferior y el centro de la última zona finita, incluido el caso de contacto. Cuando solo existía una zona se repitió la primera consulta. No se observaron discrepancias.

```text
python -m unittest test_filter_reference_cases test_math_study_workflows test_window_convolution_analysis test_filters test_filter_profiles test_transfer_contracts test_live_workflow test_desktop_session.DesktopSessionTests.test_bandpass_clock_handoff_and_csv_agree_with_nonoverlap_bounds
```

Tras los cambios de contenido aprobaron las 28 pruebas del lote de Biblioteca descrito en el apartado anterior.

## Alcance pendiente

Quedan pendientes la revisión editorial individual de las demás guías y comandos CAS, la correspondencia entre cada figura y el formulario vigente, la verificación de referencias externas y la evaluación del candidato final en ambas plataformas. Las diferencias entre rótulos exactos se conservan en el inventario para revisar alias y nombres contextuales aunque F1 resuelva su parámetro. La auditoría automatizada aporta evidencia estructural para WP10. Su aprobación requiere la revisión de contenido y las comprobaciones sobre el candidato de 3.0.0.
