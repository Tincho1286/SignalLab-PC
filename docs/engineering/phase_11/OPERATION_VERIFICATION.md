# Fase 11 · Verificación por operación

La identidad de una fila es la ruta de catálogo y, cuando corresponde, la guía o el selector con su opción. Las filas de formulario describen lo observado al abrir la ruta, activar una guía o cambiar un selector. Las pruebas de cálculo, errores y reutilización se registran aquí por separado. Algunas filas describen la misma operación desde dos controles y algunos selectores sólo cambian su presentación. La inspección de un selector individual no cubre sus combinaciones con otros.

[Matriz de configuraciones observadas](evidence/operation-inventory.json) · [Trazabilidad por ruta y variante](evidence/operation-traceability.json) · [Inventario y verificaciones de la hoja CAS](CAS_VERIFICATION.md) · [Auditoría y línea base](AUDIT_AND_BASELINE.md)

La captura reproducible del commit `6939d49` incluye 125 formularios iniciales, 199 guías y 571 selecciones individuales. Registra los campos visibles y, para los formularios iniciales, sus valores, los campos avanzados identificados y el tiempo de primera apertura. Para reproducirla, ejecutá `python -B -X utf8 tools/audit_workbench_ux.py --output work/workbench.json --operations work/operations.json`. Se usó Qt fuera de pantalla en Windows a 1280 × 850, con CPython 3.14.10 y un hilo de BLAS.

En esa pasada, el inicio llevó 4,18 s, la mediana de primera apertura fue de 364 ms y el pico de memoria al recorrer el catálogo fue de 1,60 GiB. Los tiempos más altos correspondieron al análisis temporal de sistemas, al enlace digital y al generador de señales, con 1,03 s, 750 ms y 740 ms respectivamente. Son observaciones de una pasada y sirven para seleccionar los próximos perfiles. La comparación con la línea base requiere repeticiones controladas y mediciones de reapertura y cálculo propias de cada operación.

## Muestreo, diezmado y cuantización

| Ruta y operación | Contraste independiente y salida verificada | Error y recuperación | Evidencia |
| --- | --- | --- | --- |
| `sampling/0` · Muestrear expresión | `1+2*t`, Fs de 8 muestras/s, primer instante −1/4 s y 5 muestras. Evaluación directa en la rejilla da `[0.5, 0.75, 1, 1.25, 1.5]`. El resultado almacenado conserva Fs y el primer instante. | Fs negativa marca la entrada sin crear resultados. Al corregirla, el cálculo se acepta y el aviso desaparece. | `test_sampling_and_nyquist_validate_the_same_physical_rate_and_recover` |
| `sampling/1` · Nyquist y aliasing | Un tono de 6 Hz con Fs de 8 muestras/s tiene representante firmado de −2 Hz y −π/2 rad/muestra. Se publican los valores y se habilitan las dos vistas de alias. | Fs negativa se rechaza en el campo. Una tasa válida permite calcular desde el mismo formulario. | El mismo recorrido de escritorio y `test_alias_is_half_open_at_nyquist` para los bordes del intervalo. |
| `sampling/2` · Diezmar por M | Para entrada `[2, 7, 0, 4]`, Fs de 8 muestras/s y primer instante −1/4 s, M=2 y fase 1 seleccionan `[7, 4]`, con Fs de 4 muestras/s y primer instante −1/8 s. El informe usa M. | Con M=2, una fase de 2 abre las opciones avanzadas y marca la fase. La corrección permite ejecutar sobre el mismo registro. | `test_decimation_phase_is_optional_and_ignored_when_interpolating` |
| `sampling/2` · Expandir e interpolar | El motor se compara contra nudos, ceros o valores intermedios según el método. En el escritorio, con L=2 la interpolación lineal de la entrada anterior da `[2, 4.5, 7, 3.5, 0, 2, 4]`, origen −4, Fs de 16 muestras/s y primer instante −1/4 s. | El modo de interpolación conserva el borrador de fase para futuros diezmados y lo excluye de su propio cálculo. | El mismo recorrido de escritorio y `test_interpolation_values_and_physical_clock_by_method` para expansión, lineal, ZOH y SINC. Las vistas y entregas de expansión, ZOH y SINC requieren comprobación individual. |
| `sampling/4` · Redondeo y nivel inferior | Con dos bits y rango −1.5 a 1.5 se contrastan los niveles, el error `xq−x` y `10 log10(E_x/E_e)` calculado sobre las filas solicitadas. Las dos salidas tienen registros y acciones diferenciados, el mismo eje y unidades V. | Una última fila fuera del registro vuelve a abrir las opciones avanzadas y conserva el resultado aceptado. Después de corregirla, se puede cambiar a nivel inferior y medir sólo el intervalo elegido. | `test_quantizer_keeps_both_outputs_on_their_clock_and_reveals_invalid_snr_rows`, más `test_quantization_levels_residual_and_selected_snr` y `test_rounding_distinguishes_values_on_both_sides_of_a_midpoint`. |

Cuantización almacenaba el error mediante el mismo método que vinculaba el resultado principal a las acciones. Después de mostrar la secuencia cuantizada, esa segunda llamada reemplazaba el dato asociado a las acciones. Ahora la entrega conserva el resultado principal y el error como salidas del mismo cálculo. La prueba del escritorio fallaba al buscar las dos salidas en el resultado. También se retiraron de las dos salidas las descripciones de la señal original que ya no representan los valores, incluidas fórmulas almacenadas. El reloj, el eje y la unidad de amplitud se copian por separado y los registros quedan vinculados a su entrada.

La fase del diezmado queda en Opciones avanzadas. El informe de diezmado usaba L para una reducción que el formulario identificaba como M. La fórmula y sus condiciones usan ahora M. En cuantización, las filas de SNR y la alineación de cero también son ajustes avanzados. El intervalo predeterminado abarca el registro completo, mientras que los errores de rango y de filas se detectan antes del cálculo de niveles. La Biblioteca describe los dos métodos, el efecto de alinear cero y la interpretación del error firmado.

Las pruebas se ejecutan con `python -m unittest test_workbench_help_catalog test_math_gate_02c test_workbench_error_recovery test_math_sampling_fourier test_workbench_filter_studies`, con `PYTHONPATH=tests`, `QT_QPA_PLATFORM=offscreen` y un hilo de BLAS, en el entorno fijado de Windows. El grupo dio 61 aprobadas en `6939d49`. Los casos de escritorio usan el botón principal, la entrega de resultados, el proyecto y los estados de los campos. Una prueba posterior verifica que el informe conserva la precisión de extremos cercanos del cuantizador. Se mantiene pendiente la ejecución acumulativa sobre Windows y Linux y la revisión de rendimiento y reuso para cada modo.

[Recorridos de escritorio](../../../tests/test_workbench_error_recovery.py) · [Oráculos matemáticos](../../../tests/test_math_sampling_fourier.py)

## Generador, respuesta temporal y enlace digital

| Operación | Cálculo y recorrido observado | Evidencia |
| --- | --- | --- |
| `basic/generate` · Fórmula discreta | Resultado y eje de `cos(pi*n/3)` desde −2. La detección se activa al repetir y una fórmula nueva invalida el período anterior. El campo manual se conserva al ocultar la opción para la misma fórmula. | Perfil de navegación y `test_generator_detects_period_only_when_repetition_needs_it`. |
| `systems/9` · Escalón continuo | La salida de `1/(s+1)` coincide con `1−exp(−t)` en 33 puntos de 0 a 1 s. Se abre la figura de salida desde el resultado. | Perfil de navegación, más recorridos de entrega y cambio de tamaño en el grupo de sistemas. |
| `communications/link` · Transmisión y recepción | Se recuperan 160 bits sin error en ausencia de ruido. El informe medido se conserva en el proyecto. La prueba de escritorio contrasta señales y métricas con Python, cambia de figura y exporta una constelación. | Perfil de navegación y `test_workbench_link_matches_python_and_has_reopenable_figures`. |

[Cambios y perfiles reproducibles](NAVIGATION_PERFORMANCE.md)

## Ejecución inicial de las rutas de escritorio

Se activó la acción principal real de cada una de 123 rutas con un proyecto nuevo y los datos iniciales del formulario. El banco aísla la configuración y recuperación por caso. No selecciona dispositivos físicos, destinos de archivos ni acepta diálogos que requieran una decisión del operador. El SHA base es `373001b1033278bda046c624c62e743dea3cbe28`, con código limpio, CPython 3.14.10 y Qt offscreen en Windows.

| Resultado inicial | Rutas |
| --- | ---: |
| Entrega de registros sin alertas (101 cálculos y la carga de una señal en el editor) | 102 |
| Datos aún necesarios, advertencias o rechazo de entrada | 20 |
| Error interno | 1 |
| Total | 123 |

Las [10 rutas de muestreo](evidence/calculations-sampling-before.json) y las [113 restantes](evidence/calculations-other-before.json) incluyen ruta, caso, tiempos, mensajes y los registros efectivamente almacenados (clase, operación, cantidad de padres y características de la señal o sistema). En las 102 entregas se registraron 329 elementos; no se encontraron referencias de origen inexistentes. La entrega de un registro no certifica por sí sola su exactitud matemática ni las operaciones alternativas. Quedan fuera de este perfil los dos accesos que requieren una fuente física o preparada, y deben probarse con fuentes virtuales, registradas o instrumentos habilitados.

Se probaron además las 19 formas de los [ejemplos precargables de Biblioteca](evidence/calculations-examples-after.json): todas entregaron registros. Entre ellas hubo una EDO de segundo orden, ajuste de matriz, Poisson, Z inversa con ROC interior, CIC, ADC/DAC, filtros de precisión, enlace QPSK, RF y estimación. El perfil conserva su propia huella de cambios; no equivale a una matriz integral ni a una evaluación independiente de cada variante de operación.

Los comandos reproducibles son `python tools/audit_workbench_calculations.py --area sampling --output work/phase11/calculations-sampling-before.json`, el mismo comando con las áreas `signals`, `systems`, `filters`, `spectra`, `transforms`, `numerical`, `random`, `communications`, `rf` y `experimental` para el segundo perfil, y `--examples` para las formas de Biblioteca. La opción `--route clave/variante` permite verificar una herramienta específica.

### Validación y transformaciones

El error interno se originaba al evaluar un coeficiente vacío de una tabla: la gramática recibía una cadena sin expresión y lanzaba `SyntaxError`, que escapaba al tratamiento de errores de datos. Una expresión a medio escribir podía producir un error equivalente en el analizador léxico. Se corrigió la frontera compartida de normalización y constantes, la identificación de campos en formularios anidados y los mensajes con el valor ingresado. Las matrices identifican la fila; la tabla de interpolación muestra el error en el formulario y elimina la marca al corregir sus celdas. Las excepciones de memoria y de tiempo no se presentan como errores de sintaxis.

| Recorrido | Oráculo y recuperación | Evidencia |
| --- | --- | --- |
| Interpolación lineal | La tabla incompleta y la expresión `2^(` no crean registros. Corregidas las filas a (0,1) y (2,5), la fórmula exportable da 1,3,5 en x=0,1,2. | `test_interpolation_missing_and_incomplete_cells_recover_with_the_same_table` |
| Desplazamiento discreto | Se conservan las muestras [2,3,−1], originalmente en n=−2…0, al desplazar 4 índices. La expresión almacenada vale cero fuera de n=2…4. Una entrada parcial no interrumpe la escritura; al calcular se identifica el campo y el dato inválido. | `test_scalar_drafts_do_not_mark_fields_and_the_completed_shift_exports_its_formula` |
| Transformación afín continua | A=1+i, a=−2 y t₀=1/2. Se invierte el registro, se modifica el paso de 1/2 a 1/4 y se aplica el factor complejo. Los errores de amplitud y de escala cero señalan campos diferentes. | `test_affine_form_marks_the_active_parameter_and_names_the_nested_fields` |
| Ajuste periódico | Para 2 cos(πn/2)+1/2, se publica la fórmula de todo el eje, no la extensión por ceros de cuatro muestras. Se contrasta sobre índices fuera del registro. | `test_periodic_transform_reuses_the_global_formula_not_a_zero_extended_record` |
| Presupuestos de cálculo | La validación escalar conserva MemoryError y TimeoutError, sin atribuirlos a los datos ingresados. | `test_scalar_validation_does_not_reclassify_resource_exhaustion` |

En las transformaciones discretas con soporte finito, incluida la reflexión y las partes par e impar, se presenta la fórmula del registro y se vincula cada resultado de longitud admisible a su propia expresión. Los modelos globales conservan su dominio. Los informes continuos usan t; no se afirma extensión por ceros en transformaciones de registros continuos que no extrapolan. Se evita producir dos informes consecutivos en la entrega de una transformación.

La [repetición de las siete rutas afectadas](evidence/calculations-targeted-after.json) dio seis entregas y un rechazo de entrada esperado sin alertas internas. En Windows pasaron 84 pruebas dirigidas (`test_workbench_error_recovery`, `test_computed_formulas`, `test_workbench_formula_entry`, `test_frontend_workspace`, `test_math_algebra_workflows`, `test_workbench_help_catalog`) y dos casos adicionales de fórmula periódica y presupuestos. El control estático pasó en 633 archivos. La matriz Windows/Linux permanece pendiente hasta completar las demás operaciones de la fase.

## Ejemplos de entradas completas y recuperación de cálculos

Se incorporaron doce ejemplos precargables a la Biblioteca con una finalidad, los parámetros del caso, las condiciones de validez y un resultado verificable. No se guardan registros ni se calcula al cargar el ejemplo. La acción principal se ejecuta sólo después de que el usuario revisa los datos. En la auditoría de Windows, las doce formas de once rutas entregaron registros sin alertas: [evidencia de ejecución](evidence/calculations-guided-new.json). Se registró el SHA `e235715164891ac30e9971a4d70da63a7f99fc73` y la huella del parche durante la ejecución.

| Ruta | Caso y oráculo independiente |
| --- | --- |
| `course_tools/bandpass_sampling` | ΩL=80, ΩH=100 rad/s; cinco intervalos. La tasa 52 pertenece al interior de la cuarta zona, 50<Ωs<160/3, y habilita reutilizar la tasa. |
| `course_tools/lines` | Los coeficientes de 1+cos(πt) dan pesos π/2, 2π, π/2 y potencia 3/2 por Parseval. |
| `frequency_filter/0` | Pasabajos ideal con corte π/2. Se sustituye cada índice −4…4 en la fórmula exportada y se compara con sin(πn/2)/(πn) y el límite 1/2; la cuadratura se contrasta por separado. |
| `transform_numeric/0` | Evaluar 1/(s+1) en 0 y 1+j produce 1 y (2−j)/5 dentro de la ROC. |
| `transform_numeric/laplace` | Invertir 1/(s+2) para t=1/4,1/2,3/4,1 coincide con exp(−2t). |
| `numerical_interpolation/0` | La expresión de los nodos (0,1),(2,5) es 1+2x limitada al intervalo y se evalúa en tres puntos. |
| `numerical_methods/roots` | Brent para x²−2 en [0,2]. Se verifica la raíz positiva y su residuo al sustituirla. |
| `numerical_optimization/0` | La función (x−1/3)² tiene candidato factible y mínimo en 1/3. |
| `estimation/wiener` · Correlaciones | Ecuación normal diagonal 2I·h=[1,0], h=[1/2,0], MSE=1/2. |
| `estimation/wiener` · Registros | d=2x, un coeficiente y una muestra de validación reservada. Ganancia 2 y ambos errores cuadráticos nulos dentro del redondeo. |
| `estimation/kalman` | Estado constante, observaciones 2 y 2, varianzas inicial y de medición 1. Las medias corregidas son 1,4/3 y las varianzas 1/2,1/3. |
| `communications/measure` | Las etiquetas TX [0,1,2,3] y RX [0,1,3,3] producen BER=1/8 y SER=1/4. Un vector I/Q cambiado de −1 a −j da EVM RMS=1/√2. Se comprueban los cuatro registros de origen. |

El requisito de calcular no se acredita sólo por el registro: `test_guided_examples` ejecuta todos los 31 ejemplos y comprueba cada oráculo mediante la interfaz, además de que cargar un ejemplo no crea resultados. El conjunto original de rutas ejecutadas con campos iniciales y ejemplos cubre 120 de las 123 rutas no dependientes de instrumentos; una corresponde a cargar el editor de muestras. Quedan tres rutas que requieren preparar un destino o modelos (campañas estadísticas, barridos digitales y cascada multitasa). También quedan por calificar casos alternativos de operación y los accesos a instrumentos; las ejecuciones iniciales no acreditan la matriz integral de las 895 configuraciones observadas.

### Defectos corregidos durante estos recorridos

- Las matrices de Kalman tienen nombres accesibles, instrucciones por dimensión y validación en el campo. La navegación del diagnóstico abre las pestañas exteriores e interiores pertinentes cuando el campo está en una pestaña no visible. Se comprueba el caso R vacío, apertura de su pestaña y cálculo corregido con la misma tabla.
- En el filtro definido en frecuencia, aplicar una señal ya no sustituye un filtrado fallido por la sola H algebraica. El análisis de H por separado conserva la posibilidad de entregar una solución simbólica sin su vista numérica. Se ignora el paso de tiempo continuo cuando el dominio es discreto. El informe usa la salida temporal y no el espectro de entrada para la sección temporal. Los registros guardan las dependencias H→h, (x, rejilla de H)→X, (H,X)→Y y (Y,x)→y. Se verifica una rejilla de cuatro frecuencias independientes insuficiente para cinco muestras, sin registros persistidos, seguida de un cálculo con H=1 correctamente alineado.
- Hilbert, convolución por bloques y STFT capturan las entradas y las registran al aceptar el cálculo, no al leer el formulario. Hilbert rechaza muestras complejas sin persistir entradas nuevas; al corregirlas se recuperan los tres resultados con el origen registrado.
- BER/SER identifica las etiquetas inválidas, su posición y el rango permitido. El orden manual sólo es relevante si se introducen etiquetas manuales. La medición conserva los registros TX y RX y, cuando se pide EVM, las referencias I/Q. Reutilizar ambas listas del proyecto no depende de un valor inactivo de M ni duplica las entradas.

En Windows aprobaron los cinco casos del primer grupo (incluido el recorrido de los 31 ejemplos y tres recuperaciones específicas), y después 21 casos de recuperación de BER/SER, escritorio de estimación, calidad y figuras de comunicaciones, reutilización del filtro y Biblioteca. El control estático aprobó en 633 archivos. La matriz acumulativa de Windows/Linux sigue pendiente.

## Rutas que requieren preparar un modelo, señal o destino

Se añadieron tres ejemplos completos y se facilitaron sus recorridos sin exigir un cálculo previo en otra herramienta. Las campañas conservan la elección explícita de su carpeta; cargar un ejemplo no crea archivos ni resultados. El banco utiliza una carpeta temporal propia para evaluar esa persistencia. Los tres ejemplos entregaron los registros, sin alertas, y abrieron una figura con ejes desde la acción principal de Resultados. [Evidencia de ejecución y tiempos](evidence/calculations-prepared.json): base `3ccac13dadb8e0c9dc2dbeb170b6aeac6918abb6` y huella del parche registrada en el archivo.

| Ruta | Preparación y comprobación matemática independiente |
| --- | --- |
| `multirate_cascade/0` | Definir modelos discretos y entradas locales, o reutilizarlos desde Resultados. Los relojes T=0,1 s y T=0,05 s proponen L/M=2/1. Para [1,2,3], un retardo seguido de retención y ganancia 2 entrega [0,1,2] y [0,0,2,2,4], con Fs=20 Hz en la segunda etapa. Se contrastan muestras, procedencia, unidades y recuperación del proyecto. |
| `statistical_experiment/campaign` | Bernoulli con p=0 y p=1, cuatro réplicas de ocho muestras. Cada réplica tiene medias 0 y 1. El parámetro barrido reemplaza su campo individual y se verifica el archivo reabierto. |
| `communications/sweep` | QPSK sin ruido, N=2² y 2³ símbolos. BER y SER son cero y EVM RMS es nulo dentro del redondeo. Se verifican los resultados almacenados y la definición del barrido al reabrir. |

La unión de los recorridos iniciales y guiados ya comprende 123 de 123 rutas que no requieren instrumentos (122 cálculos y una carga en el editor). La auditoría todavía no acredita todas las combinaciones de sus selectores, ni los dos accesos a instrumentos. Los 34 ejemplos tienen oráculos en `test_guided_examples`.

### Defectos de interacción y recuperación

- Se comparte una sola gramática de listas de constantes reales, complejas y enteras entre formularios y motores sin Qt. Los barridos aceptan expresiones exactas, con errores que identifican la posición del valor incorrecto. Las condiciones de confianza, intervalo y longitud se vinculan a los campos activos. Un barrido inválido no genera su carpeta. La campaña no valida valores individuales sustituidos por un eje ni un mínimo de réplicas inactivo.
- La cascada deduce la relación física de relojes si L y M están vacíos; ambos deben estar presentes si se especifica manualmente. El formulario local verifica dimensión y reloj sin registrar modelos o señales hasta aceptar la simulación. La trayectoria se ofrece en el CAS y en destinos compatibles. Se comprueba la recuperación después de factores parciales e incompatibles, así como el origen físico de una entrada que empieza en n=−2.
- La búsqueda de la etiqueta de un campo sin nombre ascendía fuera del formulario y consultaba layouts privados de pestañas y pilas de Qt. Ese recorrido invalidaba las referencias Python a acciones de la barra de navegación de una figura, aun cuando las acciones C++ seguían existiendo. Por ello, corregir los datos podía completar el cálculo pero fallar al presentar su gráfico. La búsqueda queda acotada a layouts públicos del formulario y sus contenedores; se verifica la validez de las acciones, la ausencia de diagnóstico interno y la apertura de la trayectoria después de recuperar un cálculo inválido.
- El filtro de eventos de las superficies consultaba atributos del resultado para eventos ajenos a la geometría, incluso durante la destrucción. Se limita a eventos de layout y al cuerpo de entrada o resultado registrado.

Reproducción: `python tools/audit_workbench_calculations.py --examples --isolated-destinations --open-figure --route multirate_cascade/0 --route statistical_experiment/campaign --route communications/sweep --output work/phase11/calculations-prepared.json`. Se aprobaron los tres recorridos de recuperación y 40 pruebas dirigidas de ejemplos, cascadas, campañas, barridos, Biblioteca y figuras, además del control estático en 633 archivos. Tras corregir el filtro de eventos se repitieron 25 pruebas de recuperación y escritorio sin la excepción observada. No se lanzó la matriz oficial.

## Cálculo de variantes declaradas de señales, sistemas, filtros, muestreo y transformadas

El banco admite `--guides` y `--guide` para seleccionar las condiciones de una guía en los controles reales de su herramienta. Verifica que el contexto activo sea precisamente esa operación antes de ejecutar Calcular. Los estudios dependientes de un resultado previo no se sustituyen por el cálculo de la herramienta anfitriona. La [primera pasada de 60 guías](evidence/guide-execution-core-before.json) registró 45 entregas, 3 estudios que necesitan preparar un resultado, 11 rechazos y un cálculo que excedió 45 s. Esta pasada no constituye 60 comprobaciones algebraicas independientes.

| Pendiente de la primera pasada | Observación y siguiente verificación |
| --- | --- |
| Lugar de raíces, sensibilidad y barrido de parámetro | Preparar H válida, abrir el estudio de lazo y calcular específicamente su resultado. |
| Bessel por tolerancias | El conjunto inicial no se alcanza dentro del intervalo de órdenes buscado; verificar una especificación alcanzable y que las limitaciones se informen correctamente. |
| Filtros definidos en frecuencia (4 modos) | Requieren definición de H y, al aplicar, una entrada compatible. Preparar los casos sin sustituirlos por los valores de otro modo. |
| CIC por bloques | Los factores iniciales corresponden a cambio racional, no al CIC entero. Revisar la adaptación del formulario al modo. |
| Reconstrucción DAC | La señal inicial contiene valores que no son códigos enteros. Preparar un registro válido y revisar la entrada inicial al seleccionar DAC. |
| Transformadas racionales numéricas (4 modos) | Exigen H(s) o X(z) explícita; preparar una función y un dominio válidos. |
| Butterworth por invarianza al impulso | Defecto de rendimiento corregido en la misma iteración: [repetición con figura](evidence/guide-impulse-after.json). |

La ejecución se reproduce con `python tools/audit_workbench_calculations.py --guides --area signals --area systems --area filters --area sampling --area transforms --output work/phase11/guide-execution-core.json`. Para la repetición: `--guides --route course_tools/iir --guide iir-impulse --open-figure`. La referencia de ambas pasadas es `cb09cff6a6416602b51e88d9f448f1c9c153dbf2` con sus respectivas huellas de parche.

### Rendimiento y precisión de la búsqueda de extremos IIR

Con los valores iniciales (ωp=0,3π, ωs=0,4π, δp=0,05, δs=0,01, T=1 s), la invarianza del prototipo Butterworth de orden 19 producía miles de candidatos de extremo en una banda de paso casi plana. El criterio de redondeo dependía únicamente de |H|, sin tener en cuenta la pérdida de precisión al evaluar polinomios de coeficientes expandidos. En una inspección aislada se contaron 2015 mínimos y 2016 máximos aparentes en la rejilla de paso, con una variación máxima del orden de 10⁻¹⁰ cerca de la meseta unitaria.

La detección de candidatos tiene ahora en cuenta la resolución numérica local estimada del cociente de polinomios. Conserva todos los valores de la rejilla, incluidas las muestras de borde y las vecindades de polos, y refina los cambios que se distinguen del redondeo. El informe indica las variaciones no refinadas. No cambia los coeficientes, las tolerancias ni los criterios para aceptar el diseño; tampoco presenta el refinamiento como certificación global.

En Windows el perfil anterior no completó el cálculo en 45 s. Tras el cambio, el mismo formulario entregó dos sistemas y su informe en **194,65 ms**, con apertura de la figura de tres ejes en 497,09 ms. Son observaciones de una ejecución local, no percentiles ni una calificación multiplataforma. La prueba de regresión limita los refinamientos innecesarios y contrasta cada extremo informado contra una evaluación independiente de 65 dígitos de la transferencia almacenada; también verifica que un resonador físico de radio 0,997 conserve su pico analítico. Aprobaron 26 pruebas dirigidas de extremos, filtros y perfiles.

### Recuperación de CIC, DAC y transformadas racionales

- El CIC abre con L/M = 1/2 y fase cero. Conserva sus factores, fase y frecuencia de salida independientemente del FIR. Si se elige una frecuencia de salida y se deja el campo vacío, se usa Fs/2. El formulario explica el intervalo de fase, marca el dato que produce una razón no entera y conserva las entradas mientras se corrige.
- El DAC mantiene un borrador de códigos propio y usa el tiempo inicial registrado o n₀/Fs cuando el campo está vacío. El informe de errores identifica el primer código inválido y el rango de la resolución seleccionada. El ejemplo verificable carga [0, 1, 2, 3] desde el ADC, reconstruye [0.5, 1.5, 2.5, 3.5] V y comprueba el vínculo con el registro original.
- La evaluación racional marca la fórmula, listas de coordenadas o selector de ROC según el error. En Laplace con un solo punto se prescinde del último tiempo. Para Z se exige elegir la ROC y se comprueba el intervalo de índices. Los resultados inversos con muestreo uniforme y válido se pueden reutilizar desde el menú común y enviar al CAS.
- Al recuperar una sesión anterior en modo DAC o CIC se trasladan los datos activos del formulario anterior. La regresión comprueba que sobrevivan una referencia de códigos, su reloj, la expresión de los factores y el borrador de fase.

Los dos formularios problemáticos entregaron registros con los valores iniciales y abrieron sus figuras. Las pruebas contrastaron [1/8, 7/8] en la respuesta transitoria del CIC normalizado de tres etapas y el nivel y reloj de la retención de orden cero del DAC. En la inversión racional se contrastaron pares de Laplace y Z de primer orden, incluidas ROC exterior e interior. [Ejecución de CIC y DAC](evidence/guide-cic-dac-after.json) · [Ejemplos de transformadas racionales](evidence/guide-transform-numeric-after.json)

### Captura y osciloscopio con fuentes simuladas

Se comprobaron las dos rutas excluidas del barrido de entradas iniciales. El osciloscopio simulado entregó seis muestras en voltios a 4 kHz desde −1,25 ms. La figura conservó esos instantes, el envío a DFT mantuvo el reloj y una lectura rechazada conservó el resultado anterior. El receptor SDR virtual publicó un registro y abrió su figura desde la acción común de Resultados. La cancelación de una recepción continua conservó los registros existentes y descartó el archivo SigMF en curso. La evidencia corresponde a `test_instrument_desktop` y a los recorridos `test_virtual_record_and_figure_from_the_standard_results_header` y `test_cancel_reception_discards_an_open_sigmf_transaction`. La comprobación con dispositivos físicos queda pendiente.

En Windows aprobaron 45 pruebas de CAS, Biblioteca, formularios y sesiones, además del control estático sobre 633 archivos Python. Otra ejecución aprobó las cuatro pruebas con fuentes simuladas y la reapertura de las raíces del CAS. La matriz oficial queda pendiente.

### Segunda pasada de recorridos y Fourier algebraica

Se conservó la [ejecución de 137 variantes de espectros, métodos numéricos, aleatorias, comunicaciones, RF y experimentación](evidence/guide-execution-other-before.json) sobre el SHA limpio `174cc1f77a11bfc350835252f875894c5bc50532` en Windows. Entregaron registros 67 variantes y 70 solicitaron completar datos; estas últimas no se cuentan como cálculos matemáticos verificados. La próxima pasada debe proporcionar sus entradas requeridas y contrastar sus salidas.

La serie discreta solo exponía la FFT normalizada de un período. Ahora el método algebraico predeterminado calcula y publica a[k] para k entero. Combina tonos que representan un mismo armónico discreto, usa los índices globales en la fase y admite coeficientes de una fórmula sin valores numéricos asignados. Las secuencias de un período arbitrario se resuelven como combinación finita explícita de exponenciales. La FFT sigue disponible como método numérico independiente.

En DTFT, la expansión de un período completo era innecesaria para sumas de sinusoides. Se reconocen los términos exponenciales antes de desplegar el período y se suman las frecuencias equivalentes módulo 2π. Para el caso `sin(pi*n/16+pi/6)+cos(16*pi*n/3+pi/3)+cos(32*pi*n/3+pi/4)` el espectro bilateral tiene cuatro líneas independientes en ±π/16 y ±2π/3; los coeficientes de la serie de N=96 se comparan para todos los índices con una proyección numérica independiente. Se mantiene la distinción entre soporte bilateral y semieje (límite de Abel y valor principal). Los métodos algebraicos disponibles abren por defecto en Fourier, convolución, correlación y medidas energéticas, sin alterar las rutas explícitas ni las variantes numéricas. La comprobación del paquete ahora importa explícitamente `_pylong`, dependencia dinámica de CPython, fuerza una operación de enteros grandes y ejecuta la DTFT de este caso en el trabajador simbólico. La comprobación del artefacto congelado queda para el candidato de distribución.

### Visualización SDR y bloque espectral de Flujos

En la vista en vivo, sustituir las matrices de los artistas generaba una nueva revisión de figura y el cursor perdía sus puntos fijados. La actualización de trazas del mismo gráfico conserva ahora sus identidades, cursores A/B y gesto de arrastre; mantiene las abscisas y refresca las ordenadas con los nuevos datos. En planos I/Q conserva las coordenadas del punto fijado. La constelación utiliza límites simétricos en I y Q y reajusta el rango cuando cambia la amplitud, respetando el zoom manual. La regresión verifica que sobrevivan el punto y su propio marcador al modificar las muestras.

Se incorporó el bloque «Filtrar en frecuencia por ventanas», disponible en la ejecución finita y continua del motor compartido de Flujos. Toma una secuencia temporal y una H digital guardada en el proyecto; evalúa una definición de filtro en los bins de la FFT o interpola la respuesta compleja muestreada en un ciclo completo. Calcula FFT, producto complejo e IFFT con ventanas de N muestras, conserva el reloj, retiene la ventana incompleta en vivo y reinicia el búfer ante una discontinuidad. Las ventanas son independientes (convolución circular): no se presenta como filtro LTI causal de estado continuo. La guía distingue esta operación del FIR/IIR por bloques con memoria. Los oráculos locales comprueban un desplazamiento circular de fase lineal y el rechazo de un tono externo a la banda ideal, tanto con un registro finito como con bloques de recepción de tamaños distintos.

### Recorridos preparados de todas las variantes pendientes

Se incorporó `--prepared-guides` al banco de escritorio. Selecciona la configuración real descrita por la guía y carga su ejemplo específico, o prepara entradas reutilizables con unidades y condiciones válidas si la operación las necesita. No confunde los registros preparados antes de pulsar Calcular con registros entregados por la operación. Los destinos de campañas se crean en un directorio temporal aislado; no se toca hardware físico.

| Grupo | Observación en Windows | Evidencia |
| --- | --- | --- |
| Métodos numéricos | 47/47 entregas; matrices, EDO, derivadas, integrales, raíces, EDP, interpolación y optimización. | [Resultados por método](evidence/guide-execution-numerical-prepared.json) |
| Espectros, estimación, comunicaciones y RF | 24/24 entregas pendientes recuperadas, incluidas síntesis, Lomb, pilotos, redes verificadas y campañas. | [Resultados con entradas preparadas](evidence/guide-execution-other-prepared.json) |
| Lazo de control, Bessel y respuesta definida en frecuencia | 8/8 entregas. Los estudios se calculan después de analizar el sistema; Bessel usa una especificación alcanzable. Se preparan los cuatro modos de H y entradas temporales compatibles. | [Resultados por variante](evidence/guide-execution-core-prepared.json) |

Estas repeticiones, junto con las recuperaciones de CIC, DAC, transformadas racionales y el perfil IIR anteriores, acreditan la entrega por lo menos una vez de las 197 variantes no dependientes de un instrumento físico que componen los dos barridos. Las otras dos rutas se verificaron con instrumentos simulados. Los resultados se obtuvieron en diversas revisiones trazables de develop; no equivalen a la aprobación de una matriz sobre un mismo candidato. Los registros muestran qué figuras se abrieron y qué acciones carecen de figura por la naturaleza de sus resultados. La exactitud se contrasta por separado con los oráculos y pruebas de los motores compartidos. La ejecución acumulativa y los artefactos empaquetados de ambas plataformas aún requieren la calificación final.

La ampliación de los contrastes Fourier descubrió dos causas adicionales, no específicas de una fórmula. Primero, al simplificar productos, el formateador trataba como factor a una delta de Kronecker localizada dentro de una suma; podía eliminar muestras no nulas del resultado visible aunque el contenido codificado fuera correcto. Ahora solo aplica la identidad del impulso a factores multiplicativos reales. Segundo, la inversión de valores principales con desplazamiento entero representaba el signo mediante una división que podía quedar indeterminada en el punto de desplazamiento. La diferencia de escalones enteros evita ese 0/0. Los oráculos comparan semiejes de soporte distintos, incluyendo el primer o último índice, y verifican la expresión visible frente al resultado original. La detección de períodos también admite amplitudes y fases independientes de la variable, pero no inventa un período para una frecuencia desconocida. En la máscara espectral numérica se escala la interpolación compleja para evitar desbordamientos internos entre muestras finitas de signos opuestos.

## Consolidación de las fichas de operación

El [índice consolidado](evidence/operation-traceability.json) enlaza las 125 rutas, 199 guías y 571 observaciones de selectores con la fila de formulario, sus entregas reales y sus intentos anteriores. La repetición de las [cuatro variantes racionales](evidence/guide-transform-rerun.json) incluye la inversa en la ruta de evaluación general, no sólo los accesos dedicados. Se obtuvieron 197 entregas de guía y dos recorridos con instrumentos simulados; no queda ninguna guía sin evidencia de ejecución correspondiente. Los selectores se identifican como observados, no como combinaciones certificadas. El índice conserva las huellas de cada fuente y se reproduce mediante `python tools/audit_phase11_traceability.py --output work/traceability.json`. La exactitud, errores y recuperación se contrastan con los oráculos de este informe, las suites de motores y la [matriz de validación](../VALIDATION_MATRIX.md). La aprobación integral sobre el candidato limpio de ambas plataformas sigue siendo un criterio independiente.

## Revisión posterior a 2.9.0: período e inicio automáticos en series

Se distingue detectar un período de elegir el origen de integración o suma. Frente a una fórmula periódica completa se utiliza un período demostrable y el inicio predeterminado es cero; un inicio manual sigue permitido. Si se borra un período manual, la siguiente ejecución recupera el automático. La inferencia de constantes usa un ciclo unitario (para tiempo continuo, 1 s por convención, sin afirmar un período fundamental único); en una lista discreta la cantidad de muestras determina el período y los registros importados conservan su origen. Si no se puede demostrar la periodicidad, se exige un período explícito que defina el tramo a repetir.

Los oráculos prueban las frecuencias conmensurables de una suma de tonos, constantes, una lista, entradas sin período inferible y el cálculo algebraico y numérico desde el formulario con ambos campos vacíos. Aprobaron ocho comprobaciones dirigidas de motores, interfaz, intercambio y ayuda en Windows. El ajuste pertenece al desarrollo posterior a la etiqueta v2.9.0 y aún no es una publicación calificada.

## Revisión posterior a 2.9.0: análisis bilateral como valor inicial

La apertura de las herramientas algebraicas ahora usa la transformada Z y DTFT de −oo a oo, Laplace bilateral, convolución y correlación bilaterales y energía/potencia de una expresión en todo el eje. Fourier continua ya integraba toda la recta. Los ejemplos iniciales de Z, Laplace y convolución incorporan escalones explícitos para que el soporte sea parte de su fórmula y no una truncación implícita. Se conservan los selectores de soporte unilateral, causal, finito o periódico, las ROC de las inversas y los valores históricos guardados. No cambian los contratos de comandos CAS y solicitudes antiguas que tenían otra interpretación por defecto; las plantillas bilaterales figuran primero. La DTFT inversa integra un ciclo de 2π, las series un período y la DFT un registro completo: las ventanas de visualización no limitan las expresiones algebraicas.

Cuatro recorridos directos verificaron que un impulso de posición −2 conserve su aporte en Laplace, Z, Fourier y DTFT; también se probaron la restricción explícita a soporte no negativo, la energía de un decaimiento bilateral, la convolución de dos impulsos negativos y la correlación de dos intervalos desplazados. Al verificar la alternativa periódica se detectó una integral genérica lenta para dos cosenos: el motor tardaba aproximadamente 22 s en integrar el producto. Se añadió ortogonalidad para sumas finitas de exponenciales con frecuencias probadamente armónicas del período elegido: sólo sobreviven las frecuencias comunes, con el conjugado de la segunda señal y su fase de retardo. El cálculo completo de los dos cosenos tardó 0,33 s en el entorno local y devolvió cos(2πτ)/2. Los contrastes comprueban también frecuencias distintas, pesos complejos y períodos múltiplos, sin sustituir la integral genérica cuando esa descomposición no está demostrada. Las verificaciones dirigidas de interfaz, CAS, oráculos y Biblioteca aprobaron tras la corrección. No se atribuyen estos cambios a la versión 2.9.0 publicada.

## Revisión posterior a 2.9.1: informe como primera vista del cálculo

La entrega del cálculo en el escritorio selecciona el informe científico recién actualizado, incluso si antes estaba abierta una gráfica, una tabla o una vista de datos. La selección recorre las pestañas de resultados anidadas y respeta la visibilidad y disponibilidad de cada informe; no abre informes históricos ni sustituye el informe principal por el desarrollo. Las consultas de gráficos ya calculados, la navegación entre vistas y la monitorización en vivo no fuerzan este cambio. La generación de muestras al solicitar explícitamente un gráfico algebraico conserva la vista solicitada.

Las pruebas dirigidas verifican recálculo DFT desde Valores, generación aleatoria, respuesta de frecuencia MIMO, informes anidados y la apertura explícita de un gráfico DTFT. El inventario previo de 125 rutas contiene una pestaña de informe científico o equivalente en todas salvo Álgebra lineal numérica, cuyo informe no utiliza pestañas. La modificación es transversal a la frontera de entrega de resultados, no una alteración del motor científico ni de la persistencia de proyectos.
