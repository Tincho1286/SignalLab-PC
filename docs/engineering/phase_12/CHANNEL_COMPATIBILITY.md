# Compatibilidad de las herramientas con canales

Esta matriz clasifica el recorrido disponible para cada operación del catálogo. Las variantes de un mismo menú pueden tener capacidades distintas. Por ejemplo, la DFT permite lotes y la DTFT algebraica trabaja con una definición. Los nombres de la última columna identifican las variantes en el catálogo técnico. La clasificación se revisa cuando cambia ese catálogo.

| Clase | Cómo se utiliza |
|---|---|
| A | Varios canales forman parte de un mismo cálculo o modelo. El orden y la asociación de las entradas importan. |
| B | El Administrador de canales aplica el cálculo a cada registro marcado. Conserva la separación entre señales. |
| C | Se eligen dos entradas con papeles explícitos. La autocorrelación puede tomar el mismo canal en ambas posiciones. |
| D | Elegí un único registro compatible por ejecución. Para repetir con otro canal hay que cambiar la entrada. |
| E | El cálculo parte de una expresión, modelo, matriz, especificación o generador. No interviene una colección de señales del proyecto. |

La clasificación describe el manejo de señales. Un bloque de radio, un puerto RF o un vector de parámetros de un optimizador no equivalen por sí mismos a canales de muestras. En operaciones con varias modalidades se indica el alcance de la modalidad clasificada. La tabla documenta el diseño y los recorridos disponibles. La validación funcional de cada variante se registra por separado.

## Señales, sistemas y filtros

| Clase | Alcance | Variantes |
|---|---|---|
| E | Definir una señal, una ventana o medir una expresión. La importación múltiple se hace desde el proyecto. | basic:generate window_signal:0 expression_measures:global expression_measures:interval expression_measures:periodic |
| B | Desplazar, reflejar en n = 0 o ajustar la amplitud de secuencias alineadas desde el administrador. | basic:shift basic:reverse basic:scale |
| D | Editar muestras, separar en componentes o transformar el tiempo. El administrador también permite extraer un intervalo común. | signal_editor:0 basic:parity time_transform:0 time_transform:1 time_transform:2 time_transform:3 time_transform:4 |
| B | Medias, RMS, energía y potencia por registro. La búsqueda de cruces pertenece al análisis individual. | basic:measures |
| C | Dos operandos para suma, producto, correlación o convolución numérica. En convolución por bloques la segunda secuencia es el núcleo. | basic:sum signal_product:0 correlation:0 correlation:1 basic:convolve basic:circular basic:continuous_convolve dsp_extensions:blocks |
| E | Operandos definidos por fórmulas. | convolution_algebra:0 correlation_algebra:0 |
| A | Asignar cada entrada del sistema y observar sus salidas. Respuesta frecuencial por canales de un modelo MIMO. | multirate_cascade:0 state_space:simulation state_space:frequency |
| C | Elegir el puerto de entrada y el de salida para extraer una transferencia del modelo. | state_space:transfer |
| E | Análisis y conversión del modelo o interconexión de sistemas. | system_analysis:0 interconnection:0 state_space:analysis state_space:discretize |
| D | Respuesta temporal a una señal propia. Para aplicar un mismo filtro digital a varios registros usá Filtrar por bloques en el administrador. | systems:9 |
| E | Diseño, ajuste y conversión de filtros y circuitos a partir de especificaciones o funciones. | systems:0 systems:1 systems:2 systems:6 systems:8 course_tools:fir course_tools:iir course_tools:analog course_tools:gain course_tools:phase course_tools:convert frequency_filter:0 |
| D | Enventanar una respuesta al impulso proporcionada por el usuario. | fir_window:0 |

## Espectros, muestreo y transformadas

| Clase | Alcance | Variantes |
|---|---|---|
| B | DFT centrada, inversa con origen, señal analítica, Hilbert o envolvente por canal real. | basic:dft basic:idft dsp_extensions:hilbert |
| A | Espectrogramas con un plan común y mapas vinculados. La reconstrucción individual se realiza desde los coeficientes de cada canal. | dsp_extensions:stft |
| D | Un registro, espectro o conjunto de coeficientes por cálculo numérico. | fourier:0 fourier:1 fourier:3 fourier:4 fourier:5 fourier:6 fourier:7 course_tools:fft course_tools:band course_tools:lines rf:spectral inverse_dtft:0 |
| E | Transformación de una expresión simbólica. | dtft_symbolic:0 dtft_symbolic:1 fourier_symbolic:0 fourier_symbolic:1 |
| B | Cambio racional L/M con el mismo reloj e intervalo de partida. | rational_resampling:0 |
| D | Cambio de tasa individual, reconstrucción o cuantización de una secuencia. | sampling:2 sampling:3 sampling:4 |
| E | Definición de muestreo, cálculo de límites, formatos y modelos de convertidor. | sampling:0 sampling:1 sampling:5 course_tools:bandpass_sampling course_tools:mapping converter:0 |
| D | Z directa a partir de un registro. Las operaciones por fórmula conservan su propia interpretación. | transform_lab:z |
| E | Evaluación de fórmulas, inversión numérica o resolución de ecuaciones. | transform_lab:laplace transform_numeric:0 transform_numeric:laplace transform_numeric:z symbolic:4 difference_equation:0 |
| E | Problemas planteados mediante ecuaciones, matrices, funciones o tablas de puntos. | numerical_matrix:0 numerical_ode:0 numerical_methods:calculus numerical_methods:roots numerical_field:0 numerical_interpolation:0 numerical_optimization:0 |

## Estadística, comunicaciones e instrumentación

| Clase | Alcance | Variantes |
|---|---|---|
| D | Caracterizar un registro, ajustar un modelo o remuestrear observaciones. | random:statistics random_model:fit statistical_experiment:bootstrap |
| C | Correlación de registros o estimación a partir de entrada y referencia. Para varias salidas frente a X usá Comparar con referencia. | random_correlation:0 estimation:wiener estimation:adaptive |
| E | Generación de realizaciones, análisis de modelos, estimación con datos matriciales o campañas. | random:generate random_model:model estimation:gaussian estimation:kalman statistical_experiment:campaign |
| E | Simular un enlace, barrer parámetros o generar símbolos. | communications:link communications:sweep communications:modulate |
| D | Aplicar una etapa a una señal, procesar observaciones o recuperar símbolos. I y Q son componentes de una misma señal compleja. | communications:pulse communications:awgn communications:multipath communications:fading communications:carrier communications:impairments communications:propagation communications:channel_pipeline communications:receive communications:decide |
| C | Interferencia externa o comparación de transmisión y recepción. | communications:interference communications:measure |
| E | Modelos de redes, líneas y enlaces de radiofrecuencia. | rf:network rf:line rf:link |
| D | Seleccionar una entrada de recepción o una traza del instrumento. | sdr_capture:0 instrument_scope:0 |
| E | Generar una señal de ensayo. | experimental_generate:0 |
| B | Reducción de ruido por registro. Para estudiar escalas y bandas manualmente, elegí una señal. | experimental_wavelet:0 |

## Recorridos fuera del catálogo

El administrador admite la selección conjunta de registros, la extracción sincronizada, la vista XY y el análisis respecto de una referencia. Desde Resultados se puede reutilizar una señal individual. En Flujos cada fuente y puerto se asigna de forma explícita. El seguimiento de la sincronización de ramas independientes en vivo requiere pruebas adicionales. El CAS opera con expresiones. Los contenedores de navegación y las rutas históricas que redirigen a otra herramienta no se cuentan como motores adicionales.
