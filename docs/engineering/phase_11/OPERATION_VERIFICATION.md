# Fase 11 · Verificación por operación

La identidad de una fila es la ruta de catálogo y, cuando corresponde, la guía o el selector con su opción. Las filas de formulario describen lo observado al abrir la ruta, activar una guía o cambiar un selector. Las pruebas de cálculo, errores y reutilización se registran aquí por separado. Algunas filas describen la misma operación desde dos controles y algunos selectores sólo cambian su presentación. La inspección de un selector individual no cubre sus combinaciones con otros.

[Matriz de configuraciones observadas](evidence/operation-inventory.json) · [Inventario y verificaciones de la hoja CAS](CAS_VERIFICATION.md) · [Auditoría y línea base](AUDIT_AND_BASELINE.md)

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
