# Consolidación de Flujos, interfaz y Biblioteca

[← Fase 10](README.md)

## Inventario inicial

La línea de partida es `9d3a5d0`, después de la publicación 2.8.7. El inventario se obtiene de los menús, las estaciones de navegación, los artículos y los contratos de Flujos.

| Área | Evidencia inicial | Seguimiento |
| --- | --- | --- |
| Herramientas | Las 125 rutas activas de cálculo tienen una estación y un artículo asociado. El CAS es accesible por su propio documento. | Falta recorrer cada operación y verificar campos, gráficos, resultados y transferencias en su contexto real. |
| Biblioteca | 59 rutas tienen guías por operación y 23 enlazan un ejemplo de herramienta. Las guías generales tienen niveles diferentes de detalle matemático, parámetros y ejemplos. | Se empezó por la cadena FIR, DFT y procesamiento en vivo. Queda comprobar y completar las demás áreas y variantes. |
| Flujos | 36 operaciones comparten el motor de Python, CLI y escritorio. El buscador lateral y el selector modal filtraban de forma diferente. El inspector podía aceptar conexiones que el lienzo rechazaba. | Se usa un solo catálogo y una validación común. El cálculo mantiene los contratos de cada motor. |
| Reutilización | Un filtro guardado entraba al constructor como registro auxiliar. Para llegar desde H(ω) al filtrado en vivo era necesario elegir el impulso y preparar el bloque manualmente. | El resultado de H(ω) abre el diseño FIR por ventana. Desde un FIR o IIR causal se puede crear el bloque conectado al sistema del proyecto. |

## Recorridos incorporados

- El catálogo y el selector comparten búsqueda por términos y modos de ejecución. Se puede buscar «Welch potencia» para encontrar PSD o «pasabajos» para localizar diseño FIR.
- El lienzo y el inspector consultan los mismos contratos de entrada. Si las señales y sistemas ya se conocen, la comprobación incluye los datos que usa el plan finito, como el reloj del filtro. El constructor identifica el bloque con el aviso y permite enfocarlo.
- El enlace desde filtros por tramos usa la respuesta H(ω) calculada. El diseñador obtiene solo el tramo de h[n] que necesita la ventana y conserva la relación de procedencia con el resultado de origen. Los filtros preparados por ventana y los diseños FIR e IIR causales se pueden aplicar desde el mismo menú.
- La Biblioteca agrega guías para siete bloques con sus entradas, fórmulas, límites y ejemplos. **F1** abre la guía específica del bloque cuando está disponible. **Volver al diagrama** recupera el constructor de la sesión actual.
- El ejemplo **De un circuito RC a un espectro discreto** combina diseño analógico, discretización, procesamiento por bloques, DFT y medición. Para RC=T/2, la bilineal da H(z)=(1+z⁻¹)/2. La referencia de prueba usa la recurrencia de dos coeficientes y una DFT independiente. [Definición](../../../signallab_pc/assets/library/workflows/rc-filter-spectrum.json)

## Resultados del proyecto como entradas

Los puertos del diagrama ofrecen **Cargar resultado del proyecto** desde el inspector y desde el menú contextual. El buscador usa las descripciones de los registros y el contrato de entrada del motor para filtrar por tipo. Cuando están disponibles las demás entradas del bloque finito, el buscador también comprueba las restricciones conjuntas que el motor puede determinar con esos metadatos, como el reloj de una señal y su filtro. El flujo en vivo valida su configuración efectiva al preparar e iniciar la ejecución. Si se reemplaza un resultado en una entrada externa exclusiva, se mantiene el nodo y se sustituye su registro. Si la entrada está compartida, se crea otra conexión para conservar las demás ramas. El proyecto conserva los datos originales.

En sentido inverso, **Usar… en → Flujos** lista los bloques consumidores y el puerto que admite el resultado. Permite, por ejemplo, abrir un espectro en DFT inversa, usar una red verificada en una cascada o recuperar una señal I/Q de un experimento de comunicaciones. Una señal temporal con Fs también se puede reproducir en vivo. Si un bloque recién agregado necesita una señal y las presentes no son compatibles, se conserva el resultado transferido y la entrada de señal queda lista para asignar.

El catálogo tiene 43 operaciones. Cada una cuenta con guía desde **F1**, organizada por cálculo, ecuaciones, parámetros, procedimiento, lectura, ejemplo y condiciones. Las referencias se eligieron por disciplina y los ejemplos incluyen casos con soluciones cerradas y estudios reproducibles. Los motores pendientes de adaptación quedan registrados para la revisión de integración. [Guías de los bloques](../../../signallab_pc/assets/library/workflow-blocks.json)

## Operaciones sobre secuencias y resultados del diagrama

| Operación añadida | Registros finitos | Procesamiento en vivo |
| --- | --- | --- |
| Ajuste de amplitud | Factor y desplazamiento complejos con el eje original. | El mismo cálculo por muestra, con reloj y discontinuidades. |
| Suma | Unión de los dos soportes. Cada entrada vale cero fuera de su registro. | Índices compartidos de dos ramas sincronizadas provenientes de la misma fuente. |
| Producto por muestra | Conserva el soporte de la primera entrada. El segundo puerto admite una ventana finita guardada. | Índices compartidos de dos ramas sincronizadas. La salida de banda base queda sin centro RF ni calibración heredada. |
| Convolución | Lineal completa o circular con relleno al mayor largo. | Para el caso causal con respuesta finita, se aplica el FIR de la cadena. |
| Correlación | Lineal o circular con conjugación de la referencia. Admite escalas de suma y normalización energética, y promedio por período en modo circular. | El cálculo de retardos se realiza sobre un registro finito. |
| Generar una ventana | Todas las familias del generador de ventanas del escritorio, con longitud, índice y malla finita. | Prepara coeficientes reutilizables antes de abrir una fuente. |
| Aplicar una ventana | Alinea el registro de coeficientes con la señal. Puede repetir la ventana cada L muestras. Conserva el eje y el reloj de la señal. | Usa el mismo producto por índices de muestra sobre cada bloque recibido, incluso ante discontinuidades. |

Los motores numéricos son los que ya usa SignalLab. Las operaciones finitas verifican el tipo de dato, los ejes y el reloj con los metadatos disponibles. Validan el soporte y estiman memoria antes de calcular. Las ramas en vivo esperan muestras del mismo índice, comprueban la tasa y acotan la cantidad pendiente cuando existe un desfase entre bloques.

El ejemplo **Combinar ramas y medir el espectro** combina un generador virtual, ajuste, suma, producto y DFT. Para un tono real de 1 kHz a 8 kHz, la salida del producto es 3·cos²(πn/4). Al calcular ocho puntos, la referencia es 12 en k=0 y 6 en k=±2. El estudio se ejecutó también desde la CLI sin importar Qt. [Definición del ejemplo](../../../signallab_pc/assets/library/workflows/tone-branch-mixing.json)

El ejemplo **Enventanar por segmentos y medir el espectro** utiliza una ventana Hann periódica de cuatro muestras para ponderar un nivel constante a 8 kHz. El valor esperado de la DFT de ocho puntos es 4 en k=0 y −2 en k=±2. La prueba finita comprueba la procedencia del resultado y el índice inicial; la prueba incremental divide las ocho muestras en tramos de tres y cinco valores y recupera el mismo producto. La prueba de carga de una ventana externa también comprueba la alineación de los índices negativos, una discontinuidad de recepción y el rechazo de una tasa incompatible. [Definición del ejemplo](../../../signallab_pc/assets/library/workflows/repeated-window-spectrum.json)

Resultados del constructor distingue las salidas principales, los bloques intermedios y las entradas de la ejecución completada. El inspector permite abrir la última salida de un bloque. Editar un flujo guardado restaura los resultados asociados al diagrama y los conserva si una ejecución posterior se cancela.

## Revisión inicial de los formularios de escritorio

Se montaron las 125 rutas activas con el backend Qt fuera de pantalla en Windows, en una sesión aislada y sin ejecutar cálculos. Se midió el ancho de la ventana y de las entradas iniciales a tres tamaños. Los cambios dan más ancho a los formularios extensos sin ocultar el resultado, separan la edición de coeficientes de los controles de la tabla y reducen etiquetas de controles con el detalle disponible en sus ayudas.

| Tamaño de ventana | Rutas con desplazamiento horizontal al inicio, antes → después | Rutas con un editor por debajo de 62 píxeles lógicos, antes → después |
| --- | ---: | ---: |
| 1366 × 768 | 19 → 0 | 4 → 0 |
| 900 × 640 | 0 → 0 | 0 → 0 |
| 650 × 540 | 35 → 0 | 0 → 0 |

En una segunda pasada se compactó la barra lateral y se ajustaron los márgenes y los controles que todavía determinaban el ancho mínimo. La entrada más estrecha a 650 × 540 pasó de 452 a 523 píxeles lógicos. La prueba repitió las 125 rutas y obtuvo cero desplazamientos horizontales al inicio en los tres tamaños. Esta medición cubre el montaje y los controles iniciales de cada ruta. Las variantes, las opciones desplegadas, las figuras e informes después de calcular, y la inspección física de DPI requieren evidencia aparte.

## Prueba de recepción en Windows

Se usó el RTL2832U conectado por USB y el entorno de controladores del instalador, con el código de desarrollo y el controlador aislado. Las dos corridas se sintonizaron a 100 MHz con Fs de 2,4 MS/s. Se conservaron métricas agregadas.

| Cadena | Muestras aceptadas | Resultado observado |
| --- | ---: | --- |
| RTL-SDR → FIR Hann de 31 coeficientes desde H(ω) → DFT de 1024 bins | 2.400.000 | Error absoluto máximo de 1,94 × 10⁻¹⁷ en la ventana temporal comparada y 5,94 × 10⁻¹⁵ en la DFT, frente a suma de Fourier, convolución y FFT independientes. |
| RTL-SDR → diseño FIR Hann de 63 coeficientes dentro del diagrama → DFT de 1024 bins | 14.400.000 | Se alcanzaron las muestras pedidas para seis segundos nominales. Se recibió la DFT de salida en modo monitor. |

Se registraron cero pérdidas conocidas o desconocidas y cero desbordamientos en ambas corridas. En la segunda tampoco hubo rechazos de cola. El receptor quedó cerrado al terminar. La evidencia corresponde a este equipo, tasa, sistema operativo y duración. El expediente de calificación física sigue separado.

## Ayuda científica de Fourier y espectros

Las 20 rutas de Fourier y espectros tienen guías de operación. Se documentaron la DFT y su inversa, la comparación con DTFT, las series en ambas direcciones, las transformadas simbólicas, la energía espectral y los nueve estimadores de densidad de potencia. El inventario del escritorio pasa de 59 a 73 rutas con guías de operación y de 161 a 187 guías. También se completaron controles, referencias y ejemplos de espectrograma, Hilbert, Fourier continua numérica, Zoom FFT y Chirp-Z.

F1 resuelve el contexto con los controles de la página y los de su panel. El lector utiliza el procedimiento, las condiciones y el ejemplo de la operación seleccionada. Si el foco coincide con un campo documentado, abre su fila. Los paneles con un formulario compartido, como análisis y síntesis de series, conservan la ayuda de la dirección elegida.

La página de densidad de potencia tenía una segunda regla de visibilidad que anulaba la del estimador y ocultaba el segmento en Bartlett y en espectro cruzado. El panel ahora determina qué entradas están disponibles. Lomb–Scargle usa el tiempo de cada observación y oculta la indicación de Fs. Se verificaron los cambios en el escritorio fuera de pantalla y se contrastaron ejemplos de PSD, energía, DFT y STFT con resultados calculables por separado.

## Filtros por especificaciones

El formulario de IIR rechazabanda permite definir una amplitud común para las dos bandas de paso, conforme al contrato del motor analógico y digital. La indicación previa de tolerancias y el cálculo usan ese mismo valor. El FIR rechazabanda conserva la amplitud independiente de cada intervalo de paso. Los editores de bordes digitales indican que 0 y π son extremos del eje y que los bordes que se cargan deben quedar en su interior.

Se incorporaron 11 guías para las variantes FIR e IIR por bandas. Documentan los tres formatos de tolerancia, la diferencia entre longitud y orden, el uso de una longitud común en comparaciones, las secciones de segundo orden y las conversiones con prototipo analógico. Se verificó la selección por F1 y el cálculo rechazabanda con una amplitud común en los dos dominios. Los borradores e intercambios entre variantes se verificaron en las pruebas de escritorio de filtros.

## Estructura y ejemplos de la Biblioteca

El lector ahora agrupa los capítulos por sus encabezados. Conserva los apartados específicos de las herramientas que intercalaban explicaciones entre el procedimiento, la interpretación y las condiciones de validez. Se preservan los nombres originales de los artículos en el buscador y los títulos visibles quedan dentro de 38 caracteres.

El inventario de 125 rutas públicas de herramientas contiene referencias técnicas y al menos un ejemplo reproducible por ruta. Se incorporaron 49 casos explícitos a las guías generales, 43 ejemplos específicos a variantes existentes y referencias a los artículos que no las tenían. El catálogo actual recoge 198 guías de operación. Cada una incluye un ejemplo y los nombres visibles de sus parámetros documentados. [Material de referencia de los artículos](../../../signallab_pc/assets/library/article-materials.json)

La revisión de los campos montó los formularios que tenían descriptores de parámetros sin nombre asociado y seleccionó sus variantes. Coincidieron los selectores de las 137 guías inspeccionadas. Se recuperaron las etiquetas de 321 campos desde los widgets y se identificaron las dos matrices de estimación gaussiana por las pestañas Diseño A y Ruido R. Se agregó la descripción de la matriz de covarianza previa P. F1 también identifica el campo específico cuando el foco está dentro de un editor compuesto, como una celda de matriz.

Se contrastaron los ejemplos de energía por intervalos y global, potencia periódica, convolución y correlación algebraicas, convolución numérica continua, cuantización y reconstrucción con los valores esperados. El catálogo separa la lectura del procedimiento y ofrece enlaces a referencias de los métodos. La inspección de etiquetas se realizó en Windows mediante Qt fuera de pantalla.

## Comprobación por operación

Se montaron los formularios de las 198 variantes documentadas en la revisión anterior, probando el cambio de operación a 1366 × 768 y 650 × 540. Los desbordamientos se concentraron en síntesis de series, aplicación de filtros en frecuencia, resampling CIC, métodos EDO explícitos y cascadas RF. Se redujo la longitud de los controles sin recortar su significado ni eliminar su ayuda. También se inspeccionó el método FIR multietapa, donde el texto de la opción de cola provocaba otro desbordamiento. Se incorporó su guía específica (199 guías en total). Al volver de CIC a FIR centrado se recupera la ayuda correspondiente al modo de definición de tasa: la guía CIC está deliberadamente por encima de la guía general cuando se elige esa realización.

La verificación posterior se limita a los casos afectados y a la regresión de navegación y ayuda en tamaño compacto. Las medidas son de Qt fuera de pantalla, no de pantallas físicas ni de una combinación particular de fuentes y DPI. Las pruebas de escritorio del candidato califican navegación, transferencia de resultados, CAS, selección de figuras, lectura de tablas e informes. La validación física de instrumentos y SDR conserva su expediente independiente.

## Alcance de integración entre las herramientas y Flujos

| Familia de herramientas | Motor o contrato reutilizable en el diagrama | Frontera de ejecución |
| --- | --- | --- |
| Señales y Fourier | Generación, ventanas, ganancia, suma, producto, convolución, correlación, DFT/IDFT, medidas y densidad espectral | Producto, suma sincronizada y ganancia por bloque; DFT y medidas sobre ventanas. La correlación global y las operaciones circulares necesitan el soporte finito. |
| Filtros, sistemas y muestreo | Diseño FIR/RC, bilineal, filtrado causal FIR/IIR, DDC/DUC, conversión de tasa y realizaciones de estados | Los resultados de los diseñadores, incluido el FIR obtenido de una respuesta ideal, son recursos del procesamiento incremental. Los análisis simbólicos de sistemas no causales no se interpretan como filtros físicos en vivo. |
| Señales aleatorias | Generador IID, PSD, ajuste de distribución, bootstrap y Monte Carlo | PSD y ajuste se observan sobre ventanas. Las campañas y los intervalos de incertidumbre son experimentos de registros. |
| Comunicaciones y RF | Enlaces digitales, extracción de I/Q, comparación de métricas, adaptación, cascada y presupuesto RF | Se conservan experimentos y redes con sus convenciones. Las secuencias calculadas con reloj pueden alimentar el flujo en vivo. |
| DSP embebido, control e ingeniería experimental | Cuantización de realizaciones, simulación de estados, realimentación, STFT, wavelets, intervalos, normalización y comparación | Los modelos preparados son recursos; los procesadores conservan sus memorias o indican el tamaño de ventana. |
| Transformadas algebraicas, CAS, métodos numéricos, mediciones y otros análisis globales | Resultados tipados del proyecto: secuencias, funciones de transferencia, espectros, modelos y otros objetos compatibles con los puertos | El cálculo algebraico completo, la resolución iterativa de problemas y el análisis de registros no son por sí mismos procesadores de muestras. Se reutiliza su salida si el contrato del puerto la admite; un informe genérico no se convierte implícitamente en una señal o un filtro. |

Se mantienen las 43 operaciones del motor compartido y el catálogo de consumidores. No se duplican los algoritmos de diseño ni se crean bloques ficticios que simulen procesamiento en tiempo real. La selección de resultados de cualquier herramienta depende del objeto calculado y de las restricciones del puerto, no del nombre de la herramienta que lo produjo. Las bibliotecas de ayuda son accesibles desde el bloque y la herramienta de referencia.

## Calificación de la consolidación

El candidato se entrega como 2.8.8 Preview desde develop. Se preservan los proyectos existentes, los canales y la LTS 2.0.0. El Quality Gate acumulativo y los comprobantes de distribución corresponden al SHA del candidato; no se da por aprobada la calificación física de los equipos.

La calificación preliminar de fuentes del commit `dbb475c` (ejecución 47553042010) reveló que el catálogo de Flujos importaba NumPy indirectamente durante la carga de la Biblioteca, antes de instalar las dependencias. Los trabajos de pruebas y paquetes no se iniciaron. La metadata de capacidades se aisló en un módulo sin dependencias externas; la comprobación de igualdad entre catálogo y contratos permanece en el motor de Flujos. La regresión ejecuta la carga de la Biblioteca con `python -S`, sin dependencias de cálculo o interfaz.

En el candidato `51ed129` (ejecución 47553355305), Linux completó 1691 casos antes de detenerse por una aserción de la ayuda RF que seguía buscando «Resultados» en la lista de capítulos sin clasificar. El contenido ya se mostraba en «Cómo interpretar la salida», a través del campo `reading`. Se actualizó la prueba del contrato para exigir la interpretación, el procedimiento y el ejemplo de cada variante, y verificar que el contenido aparezca en el visor. No se modificó el cálculo científico ni se eliminaron controles de la suite.

La continuación local de los casos de escritorio detectó además que la guía de especificaciones por método sustituía la ayuda con la banda y unidad de tolerancia elegidas. El visor y sus exportaciones conservan ahora ambos contenidos: la indicación contextual del formulario y la guía del método.

La revisión local retomó los 505 casos desde la primera prueba fallida. Tras resolver la segunda incompatibilidad, se completaron los 83 restantes. Una ejecución dirigida de 137 casos cubrió Flujos, los adaptadores de proyectos, RF, la Biblioteca y la política de publicación; tres casos adicionales cubrieron restricciones de parámetros, ejes y soporte, convolución circular y Kaiser con β=0. Sobre los mismos archivos de motor, la combinación de la cobertura dirigida alcanzó 100 % de líneas y 98,68 % de ramas en `sequence_workflow.py`, y 96,70 % y 89,84 % en `workflow_application.py`. Son mediciones dirigidas locales; los porcentajes globales y acumulativos corresponden a la matriz final.

La ejecución 47557484647 se canceló después de que el portable en Fedora encontrara la LTS firmada y agotara la consulta de Preview sin encontrar un instalador para Linux. El informe fallido se archivó con SHA-256 verificado. La revisión reprodujo otra forma de llegar a ese resultado: ante un fallo en una página posterior, el actualizador descartaba las preliminares encontradas en las páginas anteriores. Ahora verifica los manifiestos por página, conserva el mejor resultado firmado disponible y reintenta errores transitorios con espera acotada. La comprobación del portable también registra cada consulta fallida y exige encontrar ambos canales firmados.

En la ejecución 47560663195 aprobaron las pruebas integrales y la distribución de ambas plataformas, incluido el actualizador en Fedora. El control acumulativo detectó 40/48 ramas cubiertas en el adaptador de DSP embebido y 69/82 en el de estados. Los nuevos casos comprueban el rechazo de configuraciones incompatibles al cargar un flujo. Al combinar las ramas ejecutadas en la prueba dirigida con los informes de Windows y Linux de los mismos módulos, las cifras son 44/48 (91,7 %) y 75/82 (91,5 %), con un mínimo del 85 %. La matriz del candidato completo certifica los resultados finales.

La acción **Raíces…** del CAS ejecuta los modos reales, complejos y numéricos de la hoja simbólica. Las pruebas pasan por la interfaz y comprueban la exactitud de las soluciones, el residuo de una aproximación y la procedencia al operar sobre una ecuación guardada. Los valores iniciales de las búsquedas numéricas se evalúan antes de enviarlos al solucionador, de modo que expresiones como `pi/4` se pueden usar directamente.

En la ejecución 47567891114 del candidato `c454736`, Linux completó 2205 pruebas y los paquetes de ambos sistemas aprobaron. Windows se detuvo esperando que un flujo iniciara su segunda etapa. El control de la prueba esperaba que terminara el trabajador general y podía volver a pulsar Ejecutar mientras el constructor seguía bloqueado. La prueba espera ambos estados, mantiene activos los eventos de Qt y comprueba que la cancelación llegue al trabajador antes de liberar la segunda etapa. Continúa comprobando la ausencia de escrituras parciales. En Windows local se reprodujo además un acceso inválido al confirmar un registro para un puerto. Qt reemplazaba el panel y destruía el selector que aún emitía el cambio. Ahora el panel anterior se retira antes de montar el nuevo y su destrucción se difiere hasta que retorne el control al bucle de eventos.

Las variantes algebraicas de correlación y convolución evalúan la fórmula exacta en el mismo proceso aislado que calcula la integral. El informe conserva la expresión, las condiciones y la procedencia del registro que se grafica. El intervalo manual solo modifica la representación. El generador usa `Min` y `Max` elemento a elemento, también en tramos y con argumentos escalares o expresiones dependientes de la coordenada. Las referencias independientes de la prueba son la autocorrelación triangular de un pulso rectangular, la correlación periódica compleja de dos sinusoides y la convolución que conserva posición y área de Dirac.


## Resultado de la validación

El candidato `890bf4ef0d6b45aa1b76ced01ad95931f0b4982d` aprobó la matriz acumulativa de Windows y Linux. Se completaron 2211 pruebas en Windows y 2211 en Linux. Los instaladores y los portables publicados corresponden a ese commit. Se verificó el manifiesto firmado del canal Preview y se compararon sus instaladores con los adjuntos de GitHub. El actualizador mantuvo 2.0.0 como Stable/LTS. [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/47575424762) · [2.8.8 Preview](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.8.8)
