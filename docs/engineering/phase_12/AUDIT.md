# Auditoría complementaria de la Fase 12

## Importación MATLAB y recorrido DTMF

En `956141c`, al interpretar un archivo con `Fs=48000` y sin vector temporal como señal continua, la ventana proponía un paso de 0,01 s. El origen del error era el valor genérico del selector de dominio. Ahora se propone el inverso de la frecuencia detectada, se conserva la edición manual y el intervalo importado registra el reloj y el inicio físico. Una solicitud que proporciona un reloj incompatible con su eje en segundos se rechaza.

Se verificó en Windows el archivo original de referencia con el selector Qt fuera de pantalla. El lector aislado reconoció x de 543 743 × 2 y t de 1 × 543 743, con inicio cero y reloj de 48 kHz. La máxima diferencia del eje respecto de n/48 000 fue inferior a 2 × 10⁻¹⁵ s. Se compararon todas las muestras con las columnas leídas en ambos dominios. La prueba incluyó DFT, STFT, comparación, intercambio SLBIN y recuperación SLPROJ. El error absoluto máximo de reconstrucción de cada canal fue inferior a 2 × 10⁻¹⁶. El archivo original y sus datos permanecen fuera del repositorio.

La [práctica de canales](CHANNELS.md) usa un archivo sintético independiente. Ejecutá `python tools/profile_matlab_channels.py --exercise` desde la raíz para verificar ambos ejes, picos, retardo, amplitud, exportación y reconstrucción. La opción `--figure ejemplo.png` genera la ilustración en una ruta nueva. El modo sin opciones conserva el ensayo de tiempos original.

## Comparación de canales y rango numérico

En `d0f99fb`, la comparación de dos registros relacionados por una ganancia de −0,5 fallaba al recuperar las unidades físicas antes de calcular las relaciones. Se usaron 65 536 muestras normales de NumPy con semilla 23 a 48 kHz. Al multiplicar las entradas por $2^{-700}$ se informaba covarianza cero y se perdía la ganancia. Con $2^{700}$ se interrumpía el cálculo. La corrección conserva la correlación normalizada y calcula los cocientes de Welch antes de recuperar las escalas. En ambos extremos se obtuvo −0,5 y retardo cero. Los valores de covarianza no representables se muestran como N/D.

La curva de correlación física y la normalizada utilizan una única correlación por FFT. Las pruebas contrastan cada retardo con sumas de productos conjugados sobre el solapamiento. Para Welch se compararon 85 ventanas Hann de longitud 15 y salto 6 contra una matriz de DFT explícita, tras cancelar y repetir la operación. El último lote aporta su número real de ventanas al promedio.

Prueba exploratoria de rendimiento local en Windows con un hilo de OpenBLAS, dos vectores normales independientes de 543 743 muestras a 48 kHz, generados consecutivamente con `np.random.default_rng(124)`. Cuatro llamadas a `cross_spectra(x,y,segment=256)` sobre las mismas entradas, 4246 ventanas. Antes se midieron 216,5, 210,6, 209,5 y 210,6 ms. Después se midieron 90,6, 83,6, 83,1 y 83,4 ms. El ensayo usa registros sintéticos y mide únicamente el motor, sin archivo ni interfaz.

Pasaron 54 pruebas locales con `python -m unittest test_channel_analysis test_stochastic_covariance test_statistical_spectra test_probability_desktop test_channels test_channel_edits`. La validación integral sobre un candidato común sigue pendiente.

## Integridad de muestras y cancelación en Resultados

En la revisión de `865ba19`, un proyecto JSON con `[[], [1], [true,false]]` producía las muestras 0, 1 y 1. El constructor de complejos de Python admitía cero o un argumento y convertía booleanos en números. Ahora cada muestra, coeficiente de proyecto y entrada de una matriz de estado requiere dos componentes numéricas finitas. La lectura conserva el signo de los ceros. Un sistema de transferencia en formato 3 sin período identifica el campo obligatorio que falta.

Resultados prepara el catálogo y determina la compatibilidad en segundo plano. La selección y la incorporación al proyecto se realizan en la interfaz tras completar la validación. La conversión consulta la cancelación cada 8192 pares. La decodificación nativa de JSON puede tardar en devolver el control. La estimación de memoria de la conversión no limita el tamaño total del proceso.

Medición exploratoria en Windows con CPython y `tracemalloc` activo solo alrededor de `signal_from_document`, con 200 000 pares `[[.25,-.5]] * 200000` ya cargados. Al eliminar la lista intermedia de complejos, el pico medido bajó de 11 224 096 a 6 626 258 bytes. El tiempo con instrumentación pasó de 0,259 a 0,370 s. Esta medición excluye la lectura de disco y el análisis del texto. No mide el rendimiento de una sesión completa.

La prueba `test_channel_sample_integrity` comprueba datos dañados, presupuesto insuficiente, cancelación entre bloques y recuperación. También interrumpe la búsqueda de candidatos en el hilo de lectura, verifica que no se incorporó ningún resultado y reintenta desde el selector.

## Alcance multicanal del catálogo

**f088c8e.** Las medidas por lote conservan la convención de cada dominio. El registro [0, 1] tiene energía discreta 1 y energía continua 1/3 con interpolación lineal entre 0 y 1 s. Para la señal analítica, Hilbert y envolvente se comprobaron dos cosenos de 7 y 11 ciclos en 128 muestras, amplitudes 1 y 3, con sus correspondientes senos y exponenciales complejas. También se comprobó que una segunda entrada compleja interrumpe el lote sin publicar la primera.

La [matriz de compatibilidad](CHANNEL_COMPATIBILITY.md) clasifica las 125 variantes de las 68 entradas visibles. La comprobación automática coteja la lista con el catálogo y detecta omisiones y duplicaciones. No certifica por sí sola la operación de cada menú. Pasaron 30 pruebas en 10,450 s en Windows con Qt fuera de pantalla mediante `python -B -X utf8 -m unittest test_channel_compatibility test_channels test_table_channels test_channel_analysis test_figure_representations`.

## CSV y TSV multicanal

**fbb07d6.** El importador externo solo aceptaba una pareja de columnas y exigía índices enteros para toda señal discreta. El nuevo recorrido interpreta tiempos en s, ms o µs, comprueba la uniformidad del intervalo y conserva el reloj junto con los índices. Las parejas real e imaginaria, unidades y nombres se eligen por canal. Las columnas compartidas por error se rechazan. Se valida el conjunto antes de incorporarlo al proyecto. Los CSV nativos conservan su recorrido de lectura.

En la primera regresión falló una de 59 pruebas. El detector había interpretado la cabecera W como una amplitud y descartado el eje angular. Tras corregir la detección y ampliar las pruebas pasaron 88 en 24,058 s en Windows con Qt fuera de pantalla. El comando fue `python -B -X utf8 -m unittest test_table_channels test_workbench_signal_import test_csv_definitions test_health_exchange test_audit_numeric_clocks test_sample_file test_matlab_channels test_channels test_channel_analysis`.

La prueba local de volumen generó 543 743 filas TSV con t = i/48000, amplitud i módulo 768 y salida compleja −i + j(i+1), donde i es el número de fila desde cero. La lectura completa y preparación del proyecto tardó 3,356 s. El intervalo [12 900, 234 567) tardó 0,843 s. Ambos canales recuperaron 48 kHz y el recorte comenzó en 0,26875 s con igualdad exacta en índices y valores. La medición incluye una única ejecución por intervalo y excluye escritura y renderizado. Para llegar al inicio de un intervalo, el lector recorre las filas previas sin retener sus valores.

La [guía de importación](CHANNELS.md#importar-una-tabla-de-mediciones) detalla el recorrido. La detección de encabezados es orientativa y se debe revisar al abrir una tabla ambigua.

## Audio, matrices y transferencia de informes

**1bc85a5.** Los informes de comparación usaban identificadores literales como claves de un diccionario. Al incorporar el informe a un proyecto nuevo cambiaban los identificadores de las señales y quedaban referencias al proyecto anterior. El informe ahora usa las referencias estructuradas que reconoce el sistema de proyectos. La prueba de regresión comprueba el remapeo de X y de dos salidas tras guardar y recuperar el documento.

**85a8261.** El selector permite [importar WAV y matrices NPY](CHANNELS.md#importar-audio-y-matrices). El lector comprueba formato y dimensiones antes de reservar memoria, inspecciona el intervalo por bloques y verifica si cambió el archivo. Se ensayaron PCM de 8 a 32 bits, flotantes, endianidad, órdenes C y Fortran, vectores fila y columna, intervalos, entradas inválidas, cancelación, presupuesto y proyecto desde Qt. Una matriz de 100 000 columnas requirió leer 16 bytes de muestras para recuperar una columna de dos elementos float64.

En Windows con Qt fuera de pantalla pasaron 71 pruebas en 38,418 s al combinar `test_sample_file test_math_numpy_exchange test_workbench_signal_import test_channel_analysis test_channels test_matlab_channels test_stft_storage test_stft_profiles test_workbench_results`. Tras unificar la estimación de memoria, pasaron 28 en 28,414 s con `python -B -X utf8 -m unittest test_sample_file test_math_core_cli test_workbench_signal_import test_math_numpy_exchange`. Ambos conjuntos se solapan.

Una ejecución local de lectura y preparación de proyecto con datos int16 pseudoaleatorios (semilla 10, 1 000 000 × 2, 48 kHz) tomó 0,971 s para WAV y 0,039 s para NPY. Se comprobó igualdad exacta de ambos canales y Fs. El WAV se abrió primero e incluyó la inicialización de módulos. Estas observaciones de una sola ejecución sirven para comprobar el recorrido, sin establecer una diferencia de rendimiento entre formatos. La reserva de memoria es estimativa. Falta la verificación integral del candidato en Linux y Windows.

## Canales y análisis de sistemas

En Windows, el lote local de 1f793b4 aprobó 47 pruebas en 26,240 s con Qt fuera de pantalla. Se ejecutó `python -B -X utf8 -m unittest test_channel_analysis test_channels test_workbench_results test_matlab_channels test_stft_profiles test_stft_storage` con `PYTHONPATH=tools;tests;.`. Es evidencia focalizada. Falta validar el conjunto integral en ambas plataformas.

| Cambio | Alcance comprobado |
|---|---|
| 6fb9f67 | Selección y visibilidad independientes, estilos persistentes, reapertura del administrador y del proyecto, historial, figuras vinculadas, XY, procesamiento en lote y procedencia. |
| 241572a | Referencia explícita y múltiples salidas, retardo de impulsos, empates, silencio, comparación con la covarianza de NumPy, ganancia compleja conocida para H1 y H2, rechazo de relojes y unidades incompatibles, cancelación y recuperación JSON. |
| 1f793b4 | Plan común de STFT y perfil personalizado, nombres actuales, cancelación durante la preparación de mapas antes de publicar resultados, comprobación de la diferencia de potencia esperada sin repetir la FFT. |

La [guía de canales](CHANNELS.md) describe las convenciones. La comparación de sistemas requiere registros discretos alineados. La verificación de metadatos no comprueba la sincronía del instrumental. Quedan pendientes la evaluación de registros de gran tamaño en más formatos y la integración transversal en el resto de las herramientas.

## Referencia anterior

La referencia externa es 70888ab, con 2480 de 2481 pruebas aprobadas en Linux. Las mediciones siguientes son locales en Windows con Qt fuera de pantalla. El cierre requiere contrastar ambos entornos y cumplir también los criterios originales de los paquetes WP00 a WP23.

## Integridad de datos y precisión

**AUD-01 · Alta · fa88dad · Verificación local parcial.** En ResultView.export, elegir resultado.csv para varias curvas confirmaba únicamente la ruta base. El bucle escribía cada derivado de inmediato. Ahora toolbox.py solicita una decisión para el conjunto y batch_export.py prepara los archivos en el mismo volumen. El reemplazo conserva los originales durante la publicación. Si se impide restaurarlos, informa la ubicación de respaldo. SigMF empaqueta datos y metadatos en un único archivo al exportar.

En Windows pasaron las 20 pruebas de `python -m unittest test_batch_export test_reconstruction_studies`. Incluyen cancelación desde la vista, renombrado ante dos conflictos sucesivos, falta de espacio simulada, permisos, interrupción, reintento y aparición de un archivo externo. La reversión cubre excepciones recuperables. La visibilidad simultánea de todos los archivos, la recuperación automática tras terminar el proceso por la fuerza y los volúmenes Linux sin enlaces físicos requieren evaluación adicional.

**AUD-03 · Alta · 19842ca · Verificación local parcial.** En record_measurements.select, una rampa de 0 a 4 con paso de 0,1 s y límites [0, 0,3] devolvía [0, 1, 2]. La búsqueda estricta dejaba fuera 0,30000000000000004. uniform_axis.interval_slice comparte con signal_segment la tolerancia local de ocho unidades de precisión, limitada a un dieciseisavo de muestra. Las mediciones admiten extremos intermedios. La extracción exige puntos de la grilla. La búsqueda evita crear el eje completo.

Pasaron 36 pruebas de `python -m unittest test_record_measurements test_sample_coordinates test_basic_usability`. La rampa incluye ahora cuatro valores y energía 0,9 por integración lineal. Se comprobaron ejes invertidos, límites abiertos, valores intermedios, distintas tasas y orígenes. Queda revisar el resto de las regiones temporales y espectrales.

**AUD-02 · Alta · ff36d3b · Verificación local parcial.** La DFT automática copiaba el reloj sin validarlo. Con tres muestras y Fs = −1 informaba −3 s. Con Fs = "8" fallaba la división y con L explícita se aplicaba otra validación. system_clock normaliza campos numéricos y comprueba la resolución temporal. Se aplica en la vista previa, dft_study, operations, fourier y stft_tools. Una señal JSON de tres muestras a 12 Hz con N = 4 informa 0,25 s y 3 Hz de separación. Se compararon fases con la suma directa, con y sin ventana, superposición DTFT y tres orígenes. Sin tasa se mantiene la frecuencia angular digital.

**AUD-09 · Media · ff36d3b · Verificación local parcial.** record_measurements conservaba el inicio anterior al actualizar parcialmente los metadatos. Comparte con signal_segment la sustitución de las claves del reloj. Con inicio 12 s y desplazamiento de una muestra se obtiene 12,5 s a 2 Hz y se omite el instante si falta Fs. Se comprobó también el desplazamiento por fase en sampling.resample y la posición de los centros STFT. Continúa pendiente el barrido completo de consumidores del reloj.

**REG-01 · Alta · ff36d3b · Corregido localmente.** En el primer grupo pasaron 144 de 145 pruebas. La transformada numérica de Laplace de exp(−t)·Step(t) fallaba al consultar is_finite de un float. numeric_integration convierte los extremos numéricos a escalares simbólicos antes de segmentar. Se verificó la igualdad con 1/(1+jΩ) para Ω = −1, 0 y 1 en interpretación unilateral y bilateral. Se repitió también el recorrido de escritorio hasta el informe y la tabla.

Grupo final de regresión en Windows con Qt offscreen, 163 pruebas aprobadas en 41,118 s. Los grupos se solapan. Con tools, tests y la raíz en PYTHONPATH se ejecutó:

```
python -B -X utf8 -m unittest test_sample_coordinates test_workbench_fourier_variants.FourierVariantContracts.test_both_directions_expose_the_method_on_z_and_laplace test_workbench_fourier_variants.FourierVariantContracts.test_dft_preview_validates_clock_for_automatic_length test_math_sampling_fourier test_time_frequency_library test_audit_followup test_spectral_measurements test_advanced_fourier test_record_measurements test_math_dft_pilot test_audit_numeric_clocks test_math_study_workflows test_experimental_contracts test_experimental_generation
```

## Intercambio de señales y estadística

**AUD-04 · Alta · 0a7f3f2 · Verificación local parcial.** Los diálogos modales de data_import quedaban asociados a la ventana con una referencia al resultado. La ruta común libera esa referencia y solicita la destrucción diferida incluso tras cancelar o fallar. En test_workbench_signal_import se realizaron siete importaciones por tamaño de 1000, 100 000 y un millón de muestras NPY. Las 21 referencias débiles a los arreglos caducaron tras soltar los resultados y se verificó que la ventana no conservase diálogos. Falta extender la medición a los inspectores y al consumo residente.

**AUD-05 · Media · 14e1788 · Verificación local parcial.** CsvImportDialog.load ejecutaba el lector en el hilo de Qt. import_progress coordina lectura, cancelación y entrega desde los importadores CSV, NumPy, MATLAB, JSON de señal y binario de data_import. storage comprueba la cancelación cada 4096 filas y utiliza un búfer numérico contiguo. La barra indica avance aproximado por bytes en CSV. Las demás lecturas muestran actividad. Una prueba de un millón de filas canceló desde Qt al recibir progreso, comprobó que el proyecto seguía vacío y reintentó con los mismos campos. Se recuperaron exactamente un millón de valores complejos. Otra identificó la fila 3 y columna 3. Pendiente medir la latencia y revisar la ruta de proyectos JSON y las etapas de conversión largas.

**AUD-06 · Media · 0a7f3f2 · Verificación local parcial.** El CSV v1 omitía la expresión y Signal descartaba el alcance al detectar la discrepancia. storage guarda la expresión explícita en v2 y recupera definiciones v1 presentes en los metadatos. Las definiciones activas pasan por comprobación sintáctica sin ejecución. Una constante global observada en 0 y 1 recupera componente par [1, 1, 1]. La misma tabla finita conserva [0.5, 1, 0.5]. test_csv_definitions cubre además RepeatSamples complejo, expresiones finitas, archivos históricos y rechazo de sintaxis y versiones incompatibles. La comprobación sintáctica no certifica que una fórmula externa reproduzca las muestras. La fórmula ausente de una tabla histórica sin metadatos es irrecuperable.

**AUD-08 · Media · 0a7f3f2 · Verificación local parcial.** El diálogo general elegía paso 0,01 según el contexto de apertura. CSV y MATLAB ahora usan el dominio activo y fijan el paso discreto en 1. Al cambiar de dominio se conserva cada borrador físico. NumPy ya ocultaba el paso discreto. Se ensayaron TSV y M con origen −1, ventanas general y local, y cambios de dominio.

En Windows con Qt fuera de pantalla pasaron 81 pruebas de `python -m unittest test_csv_definitions test_workbench_signal_import test_health_exchange test_workbench_input_drafts test_reconstruction_studies test_batch_export test_audit_numeric_clocks` en 30,868 s. Incluyen las 72 del grupo anterior a la lectura en segundo plano.

**AUD-07 · Media · a8e581f · Verificación local parcial.** monte_carlo_bootstrap centraba la media en la primera observación y perdía el residuo. Para [1e16, 1, −1e16] y [1, 1e16, −1e16] se obtuvieron 0 y 1. Ahora ambas medias son 1/3. La primera corrección con suma compensada dejó una diferencia de una unidad de precisión en una réplica. La acumulación binaria exacta permite redondear después de dividir. La varianza y el error estándar se escalan por separado. Se compararon 432 réplicas con aritmética racional en seis permutaciones y tres escalas. Pasaron 25 pruebas de `python -m unittest test_monte_carlo test_project_catalog` en 7,801 s. Falta cuantificar el coste de la acumulación exacta en registros extensos y revisar los demás estimadores.

## STFT-01 · Alta · Registro de matrices y recuperación

En e949389, ResultJournal.snapshot convertía cada celda compleja en un par de objetos Python. La copia de la entrada en el resultado carecía de identidad compartida con la señal original. Al publicar, Project.add copiaba y serializaba el diccionario completo. En ded8425 el panel prepara bloques inmutables en el trabajador, publica un informe con referencia a la entrada y marca la entrega completa en el historial. La biblioteca permite volver a abrir la STFT desde el menú de reutilización. El explorador recupera los ajustes y coeficientes sin repetir la FFT.

Ensayo de un canal sintético de 543 743 muestras, 48 kHz, suma de tonos de 697 y 1209 Hz. Hann periódica de 32 muestras, salto 16, FFT de 128 puntos y extensión centrada. Los dos procesos calcularon 128 × 33 985 coeficientes complejos. Windows 11 10.0.26300, Ryzen 5 4500U, Python 3.14.10, NumPy 2.5.0 y SciPy 1.18.0. OPENBLAS_NUM_THREADS y OMP_NUM_THREADS en 1.

| Medida en proceso nuevo | Antes | ded8425 |
| --- | ---: | ---: |
| Transformada | 1,895 s | 1,967 s |
| Registro de entrada, matriz e informe | 29,436 s | 0,107 s |
| Incremento del máximo residente hasta el registro | 1759,55 MiB | 142,59 MiB |

La medición anterior ejecutó snapshot del resultado con la copia de entrada sin ID, seguido por Project.add. El perfil actual se reproduce con `python tools/profile_stft_storage.py`. Incluye empaquetado y verificación. SLPROJ ocupó 78 575 861 bytes, tardó 0,679 s en guardarse y 0,150 s en abrirse y materializar las matrices. Igualdad exacta de coeficientes y error absoluto máximo de síntesis de 1,12 × 10⁻¹⁵. Son mediciones individuales. Quedan fuera del cronómetro la lectura MAT, el dibujo, la latencia Qt y el segundo canal.

En Windows pasaron 61 pruebas de `python -m unittest test_stft_storage test_time_frequency_library test_math_project_archive test_math_scientific_storage test_experimental_time_frequency test_touchstone_rf_storage test_workbench_session_documents`. La primera ejecución detectó que una prueba histórica usaba el identificador 3 como versión desconocida. Se conserva el rechazo de la cabecera 3 truncada y se prueba 4 como versión desconocida. La prueba de escritorio bloquea explícitamente la FFT directa durante la reapertura. Se verificaron sesiones, proyectos, cancelación antes del reemplazo, alteración del origen, corrupción de bloques, independencia de copias y reasignación de identificadores. Pendientes la medición integral de interfaz, los distintos perfiles de memoria y la validación Linux.

## Cálculo, inspección y liberación del espectrograma

**d18106d y 36cbe97 · Windows local.** El registro DTMF sintético de 543.743 muestras a 48 kHz se midió con Hann de 32 muestras, salto 16, FFT de 128 puntos y extremos centrados. La matriz de 128 × 33.985 ocupa unos 66,4 MiB en complex128. En una ejecución por variante, la STFT pasó de 1,887 a 0,132 s. Ambas matrices dieron SHA-256 `59c0ee3ec76820acfeae68d6a46404e4923135e709713a4e24adc796c1d5388e` al leer los bytes en orden C. Los lotes reúnen hasta 512 ventanas y 65.536 coeficientes, salvo cuando una ventana individual supera ese tamaño. Cada ventana mantiene su propio escalado binario y la cancelación se comprueba entre lotes.

En una comparación independiente, el primer dibujo con Qt fuera de pantalla pasó de 656 a 334 ms, el zoom de 140 a 112 ms y el cambio de rango de 536 a 122 ms. El incremento del máximo de memoria del proceso pasó de 417,8 a 99,7 MiB durante la visualización. El visor conserva el intervalo ampliado y agrupa los máximos visibles por píxel. El cursor sigue consultando la celda original, incluso por debajo del piso de color. El máximo de un grupo puede proceder de una celda vecina. Ampliar permite distinguirlas. El adaptador utiliza el método interno de composición de Matplotlib y requiere regresión al actualizar esa dependencia.

Con `PYTHONPATH=tools;tests;.`, Qt offscreen y un hilo de BLAS, `python tools/profile_stft_render.py --cycles 20` verificó antes de activar los lotes que las referencias débiles a vista, matriz y mapa desaparecían en cada cierre después de procesar los eventos diferidos y ejecutar el recolector. El máximo del proceso fue 457,0 MiB al finalizar el primer ciclo y 464,4 MiB al finalizar el último. Este ensayo aísla el visor del proyecto. Queda medir el ciclo completo con importación real y persistencia.

Tras activar los lotes pasaron 66 pruebas con `python -m unittest test_spectrogram_image test_stft_storage test_time_frequency_library test_math_project_archive test_math_scientific_storage test_experimental_time_frequency test_touchstone_rf_storage test_workbench_session_documents`. Incluyen señales extremas contiguas, sumas directas, interrupción antes del segundo lote, picos breves, ejes invertidos, cambio de tamaño y conservación del zoom.

**AUD-10 · bc815d3 · Windows local.** El producto binario de duración y frecuencia podía exceder el entero esperado. Se calcula una única cantidad objetivo a partir de las representaciones decimales mediante aritmética racional, conservando el techo de fracciones auténticas. La adquisición con el reloj efectivo y el generador virtual comparten esta regla. Pasaron las 24 pruebas de `python -m unittest test_sdr_acquisition`, incluidas 816 muestras para 17 ms a 48 kS/s y 1.400.000 para 35 ms a 40 MS/s. La prueba usa simulación. Falta contrastar con equipos físicos.

Con los lotes activos se repitieron los 20 ciclos en d0d4615. Se liberaron las tres referencias en cada uno. El pico acumulado pasó de 456,6 a 465,0 MiB.

**AUD-11 y AUD-12 · d0d4615 · Windows local.** La prueba de diagramas inspecciona la región interior completa con contraste, extensión y densidad de trazos. Las pruebas negativas cubren imágenes vacías, transparentes y de bajo contraste. Se admite un dibujo de dos colores legible. La inspección visual del diagrama de pulsos con Qt nativo de Windows permitió leer el período, el ancho, los índices y la explicación. En este equipo el complemento offscreen dibuja caracteres de sustitución. La prueba de contenido por sí sola no certifica la legibilidad de todas las guías.

ToolPage limita la visibilidad de acciones de guardado y exportación a las filas del propio formulario. Los controles de otros contenedores conservan sus reglas. La prueba de Laplace inversa bilateral captura los diagnósticos de QFormLayout durante la búsqueda y comprueba la operación seleccionada, la ayuda y el retorno. Pasaron 65 pruebas en 239,84 s con `python -m unittest test_workbench_help_catalog test_workbench_navigation`. Quedan pendientes la inspección del resto de diagramas, la revisión transversal de los demás formularios y la matriz integrada.

## Perfiles, adquisición multicanal y tiempos de extremo a extremo

En a8d4156, el escritorio y los comandos experimentales `stft-frame` y `stft-reconstruct` comparten `stft_profiles.plan_stft`. Los diez perfiles proponen valores para los campos vacíos. Se conservan las anulaciones manuales y las reglas de Flujos históricos. El panel calcula la estimación sin evaluar la fórmula de entrada. La estimación de memoria aplica el criterio conservador de nueve arreglos complejos y el presupuesto de RAM disponible. No constituye una cuota estricta. Continúa vigente el límite de 8.388.608 celdas por transformada del motor experimental.

Para el perfil DTMF de 48 kHz se usó Hann periódica de 2048 muestras, salto 1024 y NFFT de 2048. La separación de bins fue 23,4375 Hz y el ancho de ruido equivalente fue 35,15625 Hz. Los máximos de la ventana 101 para tonos de 697 y 1209 Hz estuvieron en 703,125 y 1218,75 Hz. En ambos casos el error fue menor que medio bin. Las 532 columnas incluyen la extensión centrada de los bordes. El proyecto guarda la matriz bilateral 2048 × 532 y la representación unilateral usa 1025 × 532 para señales reales.

**446cdc9 · CSV.** Al ejecutar la prueba de un millón de filas en un proceso nuevo, el trabajador podía completar la lectura mientras Qt aún preparaba el primer cuadro de progreso. El control de cancelación no llegaba a recibir eventos. El trabajador ahora cede la ejecución al crear el cuadro y continúa con la primera actualización de Qt o cuando vence la espera acotada. La prueba volvió a cancelar durante la lectura y completó el reintento con los campos originales.

**1f2b4bf · MATLAB.** La importación del proyecto ofrece una selección individual, completa o por lista de canales. La interpretación de los ejes distingue los índices enteros del reloj en segundos. La selección conjunta se prepara en un proyecto temporal y se incorpora en una única revisión. Cada señal guarda el grupo, el identificador propio, el canal original, la orientación, el origen y el intervalo de índices de archivo. Los selectores de herramientas que solo aceptan una entrada conservan la elección individual.

La prueba usa un MAT v5 sintético comprimido de 9.292.184 bytes. Se generaron dos columnas con 543.743 muestras a 48 kHz. El segundo canal lleva 17 muestras de desplazamiento circular y amplitud relativa de 0,75. No se pudo localizar el archivo original `x_DTMF_16_12_26.mat` en las carpetas consultadas. La duración nominal es 543743/48000 ≈ 11,328 s y el último instante corresponde a 543742/48000 s.

En aef8302, el lector aislado de MAT clásico prepara las variables reconocidas en el mismo proceso de inspección cuando hay una única candidata, hasta seis variables y un máximo estimado de 32 MiB en complex128. Al reutilizar los arreglos de solo lectura se comprueba la identidad del archivo. En archivos ambiguos, grandes o HDF5 se conserva la lectura individual. El uso de MAT sigue limitado a archivos de confianza.

Medición local con `python tools/profile_matlab_channels.py`, PySide6 fuera de la ruta de cálculo y BLAS con un hilo. Cada columna contiene una ejecución por variante. El máximo de memoria incluye el proyecto recuperado y la reconstrucción. El tiempo de importación incluye inspección y alta de las señales. Los datos del mapa excluyen el dibujo de Qt.

| Operación | 1f2b4bf | aef8302 |
| --- | ---: | ---: |
| Inspección | 1,699 s | 0,948 s |
| Importación total | 3,292 s | 1,578 s |
| STFT de los dos canales, sucesivas | 107 ms | 96 ms |
| Preparación de ambos mapas | 34 ms | 33 ms |
| Registro de ambas matrices | 69 ms | 66 ms |
| Guardar y reabrir SLPROJ | 431 ms | 432 ms |
| Incremento del pico de memoria | 171,5 MiB | 183,3 MiB |
| Error absoluto máximo tras recuperar e invertir | 1,36 × 10⁻¹⁵ o menor | 1,36 × 10⁻¹⁵ o menor |

Se intercambian unos 12 MiB de pico por una menor latencia de importación. La repetición con el archivo original y la caracterización Linux siguen pendientes. Pasaron 141 pruebas en 58,944 s con el árbol de código de aef8302 en Windows. Comando con `PYTHONPATH=tools;tests;.`, Qt offscreen y un hilo de BLAS.

```text
python -m unittest test_matlab_channels test_workbench_signal_import test_math_input_integrity test_health_exchange test_stft_profiles test_time_frequency_library test_experimental_cli test_stft_storage test_figure_representations test_experimental_boundaries test_experimental_time_frequency test_experimental_workflow test_workbench_help_catalog.HelpCatalogContracts.test_library_dsp_and_wavelet_examples_use_independent_expected_signals
```

## Orden de ejecución y evidencia pendiente

1. Completar protección de archivos y relojes físicos, conservar fórmulas en intercambios y verificar las mediciones y estadísticas.
2. Resolver bloqueos de Qt y el registro de STFT. Medir por separado cálculo, representación, copias, registro y persistencia con idénticos parámetros. Repetir apertura y cierre al menos 20 veces.
3. Consolidar almacenamiento, presupuestos y cancelación antes de extender importación y procesamiento multicanal. Verificar selección, sincronización, comparación, espectrogramas, intercambio y reapertura.
4. Ensayar 1, 2, 4 y 8 canales con 1000, 10 000, 100 000, 543 743, 1, 5, 10 y 20 millones de muestras dentro del presupuesto seguro. Registrar también rechazos, latencia, memoria liberada y errores de integridad.
5. Usar DTMF sintético a 48 kHz con 543 743 filas y dos canales. Comparar con la referencia externa de 16,73 s de registro para 128 × 33 985 coeficientes. Objetivos de importación inferior a 2 s, STFT inferior a 3 s por canal y 6 s para ambos, registro inferior a 500 ms, incremento inferior a 500 MiB por canal y latencia habitual inferior a 100 ms.
6. Validar matemáticamente, actualizar guías y manuales con el ejercicio DTMF, auditar de nuevo el conjunto y presentar evidencia comparable para la Preview. La validación del propietario precede al cierre y a la publicación estable.

## Criterios adicionales de aceptación

Cada casilla requiere evidencia verificable para su alcance completo.

- [ ] AUD-01 corregido y verificado.
- [ ] AUD-02 corregido y verificado.
- [ ] AUD-03 corregido y verificado.
- [ ] AUD-04 corregido y verificado.
- [ ] AUD-05 corregido y verificado.
- [ ] AUD-06 corregido y verificado.
- [ ] AUD-07 corregido y verificado.
- [ ] AUD-08 corregido y verificado.
- [ ] AUD-09 corregido y verificado.
- [ ] AUD-10 corregido y verificado.
- [ ] AUD-11 corregido y verificado.
- [ ] AUD-12 corregido y verificado.
- [ ] Bloqueo de STFT corregido.
- [ ] Almacenamiento científico optimizado.
- [ ] Auditoría transversal de rendimiento completada.
- [ ] Interfaz receptiva durante operaciones extensas.
- [ ] Gestión de memoria verificada.
- [ ] Importación MATLAB optimizada.
- [ ] Detección automática de variables implementada.
- [ ] Reconocimiento de frecuencia de muestreo implementado.
- [ ] Soporte multicanal nativo implementado.
- [ ] Administrador de canales implementado.
- [ ] Visualización multicanal implementada.
- [ ] Procesamiento multicanal implementado.
- [ ] Análisis entre canales implementado.
- [ ] Espectrogramas multicanal implementados.
- [ ] Configuración adaptativa de STFT implementada.
- [ ] Persistencia multicanal verificada.
- [ ] Compatibilidad con proyectos históricos verificada.
- [ ] Pruebas de estrés ejecutadas y documentadas.
- [ ] Validación matemática completada.
- [ ] Pruebas de regresión aprobadas.
- [ ] Biblioteca y ayudas actualizadas.
- [ ] README y manuales actualizados.
- [ ] Auditoría integral posterior completada.
- [ ] Informe comparativo de rendimiento entregado.
- [ ] Ausencia de defectos críticos y altos conocidos pendientes de resolución.
- [ ] Nueva Preview publicada para validación del usuario.

## Hallazgos originales en seguimiento

- AUD-01 — PRIORIDAD ALTA · Sobrescritura involuntaria de archivos durante exportaciones múltiples.
- AUD-02 — PRIORIDAD ALTA · Validación inconsistente de la frecuencia de muestreo en DFT.
- AUD-03 — PRIORIDAD ALTA · Pérdida de la última muestra en intervalos de medición.
- AUD-04 — PRIORIDAD ALTA · Retención de memoria en diálogos de importación.
- AUD-05 — PRIORIDAD MEDIA · Bloqueo de la interfaz durante la importación CSV.
- AUD-06 — PRIORIDAD MEDIA · Pérdida de la definición matemática durante el intercambio CSV.
- AUD-07 — PRIORIDAD MEDIA · Errores de precisión numérica en Bootstrap.
- AUD-08 — PRIORIDAD MEDIA · Paso discreto incorrecto en el importador CSV general.
- AUD-09 — PRIORIDAD MEDIA · Instante inicial incorrecto después del recorte de señales.
- AUD-10 — PRIORIDAD BAJA · Solicitud de muestras adicionales en SDR por errores de redondeo.
- AUD-11 — PRIORIDAD MEDIA · Falso positivo en la validación de diagramas de la biblioteca.
- AUD-12 — PRIORIDAD BAJA · Advertencias de Qt por controles incorrectamente asociados.
