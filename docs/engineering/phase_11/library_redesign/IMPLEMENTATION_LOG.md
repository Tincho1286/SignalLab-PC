# Avances en la Biblioteca

## Fourier

El commit `1f4474f` amplía las guías de DFT, IDFT, DTFT bilateral e inversa y Fourier continua directa e inversa. Agrega casos que se cargan en las herramientas, diagramas al lado de la explicación y ayuda asociada a controles reales. Los oráculos incluyen sumas de cuatro muestras, la inversa de un solo bin, el peso de las líneas de un coseno, la antitransformada de una banda rectangular y el par gaussiano en frecuencia angular.

## Recepción SDR, importación I/Q y osciloscopio

Los nombres de los campos se contrastaron con los formularios de recepción, el visor y los diálogos de importación y TX. La guía de SDR organiza los parámetros en cinco secciones. Los tooltips del visor y de los diálogos usan las mismas entradas que la Biblioteca. El esquema de la cadena de recepción distingue los ajustes previos al transporte, la rama de registro y la rama de análisis. La guía muestra cómo difieren el filtro RF, la banda observable, la separación entre bins, la densidad por hertz y la pérdida de muestras.

Los dos ejemplos se cargan desde la Biblioteca. El SDR virtual se comprueba en 8192 muestras con una rejilla de 1024 bins a 46,875 Hz por bin. Para el osciloscopio virtual se comprueban las seis amplitudes obtenidas por conversión afín, el paso temporal y la transferencia a DFT. El ensayo usa simulación de escritorio en Windows y la geometría matemática de esos casos. La validación del hardware físico pertenece a ensayos con equipo.

## Ayuda de comandos CAS

El diálogo Comandos permite abrir la referencia del comando seleccionado con su botón de ayuda o F1. Se usa la sintaxis de los artículos existentes para localizar la sección y se conserva el borrador de la hoja. El caso de alias se distingue de la plantilla canónica, por ejemplo `arccosh` frente a `acosh`.

El contrato cruza los 179 nombres registrados, incluidos los operadores lógicos, con guías que contienen argumentos y ejemplos. Se añadieron las formas de los 15 alias que antes dependían de la referencia de su función canónica. Esta verificación comprueba que existe una referencia navegable por nombre. La revisión científica y editorial de cada forma sigue siendo una comprobación independiente.

El manual incorpora construcciones de la hoja, constantes, dominios, restricciones de ecuaciones racionales y lectura de raíces con un ejemplo de cuarto grado. En ejecución local se comprobaron la suma geométrica, el conjunto vacío debido a un polo de la fórmula original y la aproximación de las cuatro raíces del ejemplo. Las pruebas de referencia y navegación del CAS aprobaron en Windows.

## Campos y ayuda contextual de Flujos

La Biblioteca muestra los parámetros de las 48 operaciones de Flujos a partir del esquema real del editor. Los controles simples, los campos opcionales y los elementos de listas resuelven la misma descripción que aparece en la guía. La traza distingue los campos que dependen de una opción. Por ejemplo, Amplitud es el pico de una senoide y el valor eficaz del ruido gaussiano. F1 abre la fila del campo activo y permite regresar al mismo diagrama.

La comprobación identifica 746 apariciones de campos configurables en las ramas del editor, cubiertas por 412 entradas documentadas entre operaciones. El inventario inicial de 892 incluía contenedores, campos internos del documento y otras apariciones que no son editores configurables. El constructor de SDR usa las ayudas de la guía de recepción y abre esa guía desde la fuente conectada. Se validaron las configuraciones guardadas y la ida y vuelta entre el diagrama y la ayuda mediante 25 pruebas de escritorio offscreen en Windows.

## Transformadas de Laplace y Z

Las nueve variantes algebraicas tienen guías independientes que enlazan el soporte o la interpretación a la ROC. Las ayudas cubren los selectores visibles, la entrada por fórmula o tramos, el registro finito y los parámetros del registro de salida. Los esquemas de Laplace y Z aparecen junto al desarrollo de la franja de convergencia. La guía de Z explica el comportamiento de la selección automática de muestras en expresiones racionales de soporte infinito.

Las guías numéricas explican cómo se evalúa la fracción, el método de de Hoog para Laplace y la cuadratura por FFT para Z. La ayuda se actualiza al cambiar la variable o la región, incluso si el formulario vuelve a crear un tooltip. Se añadieron doce casos cargables. Los resultados se contrastaron con sumas de Laurent, ramas geométricas, el soporte de las inversas, el origen de un impulso de Laplace, una exponencial y la clasificación de puntos frente a un polo. En Windows aprobaron los casos de la Biblioteca y las pruebas del motor numérico. También se verificaron el catálogo headless y las referencias internas.

## Muestreo, cambio de tasa, reconstrucción y cuantización

Se incorporaron diez guías de operación en cinco herramientas, con una referencia para cada método de cambio de tasa y para las dos reglas del cuantizador. Se emplean los controles reales para documentar el origen físico, los índices, la fase local, la extensión por cero, el intervalo de SNR y la inspección de núcleos. Cada guía tiene un ejemplo que se carga en el formulario.

Se verificaron diez resultados desde el escritorio. Incluyen el reloj de una secuencia muestreada, el alias firmado, cinco cambios de tasa, los tres valores reconstruidos a un tiempo intermedio y las salidas y errores del cuantizador. Aprobaron también los contratos de reconstrucción, la correspondencia de los esquemas y los campos declarados. Se inspeccionaron los cuatro nuevos diagramas con el backend gráfico nativo de Windows para comprobar sus rótulos y trazas. El renderizado offscreen en este entorno sustituye texto por glifos genéricos y se usó sólo para comprobar la estructura.

## Precarga completa del escritorio

La nueva indicación del propietario prioriza la latencia de navegación frente al tiempo de inicio y al consumo inicial de memoria. El inicio pasa por el catálogo canónico de 125 rutas, configura cada variante, la pinta en una superficie fuera de pantalla con el tamaño del área de trabajo y conserva los widgets reales en sus documentos. También prepara el CAS, el constructor de Flujos, Resultados y la Biblioteca. El progreso muestra el nombre y la posición de cada herramienta. Los servicios y la ventana principal se activan al final de la carga. La apertura de documentos reutiliza las instancias precargadas y la geometría del escritorio se basa en el documento activo.

La precarga no crea borradores ni pestañas de sesión. Al recuperar o abrir una sesión, se conservan las instancias intactas, se reemplazan los formularios anteriores que contenían datos de otra sesión y se preparan nuevamente las rutas que requieren una instancia inicial. Las pruebas recorrieron las 125 rutas y comprobaron identidad de objetos, renderizado previo, captura de sesión vacía, reutilización del CAS y Flujos, apertura de una sesión de recuperación y persistencia de las instancias intactas. Se ejecutaron localmente en Windows con Qt offscreen. La medición comparativa de arranque y navegación permanece en curso.

## Señales, operaciones temporales, medidas y convolución

Se documentaron 31 variantes en 21 rutas, incluidos los dominios continuo y discreto de creación, suma, producto, paridad, medidas de registros y medidas algebraicas globales, por intervalo o por período. Las variantes de convolución incluyen el soporte causal y bilateral, la convención circular de relleno a la longitud mayor, el modelo lineal numérico y la correlación algebraica periódica sin normalización. El esquema de pulsos ilustra la longitud de soporte y el valor máximo de la integral. Las guías enlazan la definición matemática con los controles de dominio y límites reales. El cargador de ejemplos vuelve a resolver los editores activos al cambiar de dominio para completar la entrada correcta.

Los 31 ejemplos cargables se comprobaron en el escritorio con oráculos de amplitud y eje, valores exactos de energía y potencia, parte par e impar, convoluciones cortas y evaluación de respuesta triangular y coseno correlacionado. Aprobaron las pruebas de correspondencia de figuras, estructura de guías, referencias y ejemplos. Se mantiene pendiente la inspección editorial y visual del catálogo completo, junto con la calificación acumulativa.

## Diseño FIR, IIR, RC, segundo orden y polos y ceros

Se incorporaron 18 guías específicas y sus ejemplos cargables para los siete métodos FIR, los cinco perfiles IIR, las tres formas de definir los componentes RC, el modelo de segundo orden y el diseño de raíces en ambos dominios. Se explican los criterios de aproximación, las convenciones de ganancia y fase, las restricciones de paridad, la frecuencia del peine resonante y la geometría del plano de raíces. Los diagramas de ventanas, selectividad, RC y escalón se construyen a partir de las relaciones matemáticas. Se relacionaron los controles de los editores de raíces y del modelo de segundo orden con los campos de la Biblioteca. Las pruebas de Windows contrastaron los 18 diseños cargados con coeficientes de referencia, simetría, puntos de respuesta y la fórmula de la transferencia.

## Primera medición de las 125 herramientas precargadas

El SHA limpio `cb5c2a4bea0fc714b60e34a36935b687ef7b2071` se ejecutó una vez por perfil en Windows con Qt offscreen. Los informes por ruta están en `evidence/windows-desktop-demand-cb5c2a4.json` y `evidence/windows-desktop-preloaded-cb5c2a4.json`. El arranque de escritorio medido pasó de 863 ms a 49 306 ms. La latencia mediana de primera apertura de 125 rutas pasó de 446,86 ms a 123,86 ms y el percentil 95 de 818,57 ms a 152,57 ms. El máximo fue 1276,1 ms y 167,4 ms, respectivamente. El pico de RSS de inicio pasó de 294,5 MiB a 1304,6 MiB. Los picos al final del recorrido fueron 1355,2 MiB y 1371,4 MiB. Las reaperturas presentaron una mediana de 44,72 ms sin precarga y 68,90 ms con precarga. Se identificó el recorrido de todos los widgets por la suspensión de actualizaciones de la ventana completa; el ajuste posterior permite que Qt agrupe la presentación de las vistas ya preparadas. Su medición y la revisión de escritorio real siguen pendientes.

El nuevo perfil sobre `bb59a34` figura en `evidence/windows-desktop-preloaded-bb59a34.json`. Evitar la suspensión recursiva al navegar por herramientas precargadas redujo la mediana de primera apertura a 108,81 ms y el percentil 95 a 135,41 ms. La reapertura presentó una mediana de 53,97 ms. El inicio tardó 50,16 s y alcanzó 1304,42 MiB de RSS. Los tres perfiles son mediciones diagnósticas únicas en el mismo entorno offscreen y con el mismo tamaño efectivo de escritorio. Falta comprobar la presentación física en diferentes resoluciones.

## Conversión, fase, normalización, ventanas propias y muestreo pasabanda

Se añadieron 25 guías de seis herramientas y 27 ejemplos reproducibles. Incluyen las tres direcciones de cada mapeo de frecuencia, la clasificación de tasas pasabanda y sus bordes, las cuatro conversiones racionales, las dos conversiones de respuestas ideales, la normalización en ambos dominios, los métodos de ajuste de fase, la reconstrucción desde módulo lineal, módulo en dB o fase y las cuatro combinaciones de definición y ventana FIR. Se contrastaron las convenciones de fase mínima, ROC y retardo con los motores científicos y los controles de entrada. Los ejemplos cargables aprobaron los oráculos sobre transferencias racionales de primer orden, factores de fase, compensación, rejillas, ganancias, tasas y coeficientes FIR. La revisión detectó además la necesidad de títulos distintos para los ejemplos de ambos métodos de mapeo y de reconstrucción.

## Respuestas temporales, conexiones, estados y ecuaciones

Se incorporaron 32 guías en diez herramientas. La respuesta temporal distingue escalón, impulso y entrada arbitraria en ambos dominios, con un ejemplo adicional que separa estado cero, entrada cero y salida total. Las conexiones aclaran el signo del retorno y el orden de los coeficientes según el dominio. Las guías de estados cubren las dimensiones de las matrices, la selección de canales, los diagnósticos de rango y estabilidad, la simulación y la transferencia. Explican las cinco discretizaciones, incluida la relación entre el estado físico y las coordenadas FOH. Se agregaron esquemas de estados, conexiones, relojes de una cascada y solución de una ecuación diferencial. La descripción del visor de Flujos también distingue la curva de una señal real de las dos componentes de una señal compleja.

La prueba de escritorio `test_system_and_equation_examples_produce_the_documented_results` aprobó en Windows con Qt offscreen. Cargó y ejecutó 33 ejercicios, incluidos 29 nuevos. Contrastó soluciones de primer orden, las dos contribuciones al historial, conexiones a frecuencias distintas de cero, rango de modelos y valores de las matrices discretizadas, además del reloj y las muestras de la cascada. Aprobaron las comprobaciones de estructura de guías y diagramas. Se inspeccionaron las cuatro nuevas figuras con el motor gráfico nativo de Windows. El catálogo alcanza 122 de las 125 rutas con guías de operación específicas. Falta completar el tratamiento de generación, estadística descriptiva e inferencial, y correlación y covarianza de señales aleatorias.

## Correlación, covarianza y momentos de conjunto

Se documentaron las cuatro modalidades con los controles de entrada, los divisores de las estimaciones y las condiciones de alineación e independencia. La guía distingue el significado de un retardo positivo, la normalización con potencia o varianza y el cálculo entre canales simultáneos o trayectorias separadas. El cargador registra en una sola operación las señales de ejemplo para matrices y momentos de conjunto y las selecciona en la herramienta. Se revisó la figura nueva en Windows con el motor gráfico nativo.

La prueba de escritorio `test_covariance_examples_distinguish_lags_channels_and_realizations` aprobó en Windows con Qt offscreen. Contrastó el signo y la escala de un retardo, la autocovarianza centrada, una matriz de canales proporcionales y el incremento de tres trayectorias. Se comprobó que al cambiar el modo de cálculo cambia la ayuda de los controles. El catálogo alcanza 123 de las 125 rutas con guías específicas.

## Estadística de registros, ajustes e inferencia

Se añadieron 15 guías con casos cargables para la descripción, la comparación gráfica con una referencia, los dos estimadores y los once contrastes estadísticos. Las explicaciones vinculan la componente real, imaginaria, módulo o fase con la muestra que se analiza, y distinguen el soporte de cada familia de ajuste y las hipótesis de cada prueba. Los diagramas muestran la diferencia entre área de histograma, acumulación empírica y colas de una distribución de contraste.

En Windows con Qt offscreen, `test_record_statistics_examples_cover_every_contrast` comprobó los estadísticos de los once contrastes y las medidas de los cuatro ejemplos descriptivos o de ajuste. Los valores de referencia incluyen la suma normal de Anderson–Darling, las probabilidades binomial y por rangos, los retardos de Ljung–Box y los estimadores de normal y Poisson. Aprobaron también los contratos de catálogo y diagramas. Las dos figuras se revisaron con el motor gráfico nativo de Windows.

La auditoría de escritorio registró las 125 rutas y 580 alternativas de selectores en el SHA limpio `8e86188`. La comparación con guías posteriores ahora marca como desconocida la observación de una variante nueva y conserva separados los identificadores de la captura y del contenido. La captura permite priorizar campos pendientes. Para la comprobación final hace falta repetirla sobre el mismo SHA del catálogo completo.

## Distribuciones, procesos y modelos de ruido

Se incorporaron 61 guías con casos cargables. Cubren los momentos de 23 distribuciones escalares, la realización y las seis consultas de probabilidad, los tres modelos conjuntos, las trayectorias y momentos de seis procesos y las realizaciones y PSD de cinco familias de ruido. Los parámetros se agrupan según la familia y se describen en los controles de la operación. Los esquemas muestran la diferencia entre masa y CDF, la evolución de trayectorias y el efecto de un FIR sobre una PSD.

Las pruebas de `test_library_distribution_examples` comprobaron los 61 ejemplos en Windows con Qt offscreen. Se validaron las propiedades de las leyes escalares contra momentos analíticos, las probabilidades de la binomial contra conteos directos, seis trayectorias y sus relojes, el área bilateral de cinco PSD y la densidad o masa de los modelos conjuntos. Aprobaron las pruebas de referencia y metadatos de diagramas. Las figuras se inspeccionaron con el motor gráfico nativo de Windows. Las 125 rutas canónicas cuentan con guías específicas, con 395 variantes en total. El cierre requiere comprobar los controles por variante y los entregables acumulativos de la auditoría.

## Primera revisión de controles con las 125 herramientas documentadas

El inventario de escritorio de `be5c574e713d7f947cc37bccd0afacd8023f82c3` abrió las 125 rutas y encontró las 395 guías declaradas. Detectó 124 configuraciones iniciales con guía activa y 2 282 ocurrencias de campos sin tooltip sobre 7 638 observaciones. Un campo repetido entre variantes se cuenta una vez por observación. La comparación de rótulos por texto arrojó 5 749 diferencias. Ese dato incluye rótulos de controles compuestos que tienen un nombre más específico en la Biblioteca, por lo que se añadió a la captura una medición independiente del parámetro al que lleva F1.

La configuración sin guía inicial correspondía a Representar un número. Se añadieron las guías de conversión IQ y binary16/32/64, coeficientes, ejecución básica y las siete operaciones de palabras. Se completaron los parámetros de cuantización de registros y de formatos por etapa. Las guías AR, MA, ARMA y ARIMA ahora describen el origen de los registros, los parámetros de comparación, las innovaciones, los diagnósticos, el pronóstico y la simulación. Al pulsar F1 en un control compuesto, se consulta el editor más cercano al foco.

En Windows con Qt offscreen, 16 ejemplos de precisión aprobaron sus comparaciones de códigos exactos, redondeo en cuatro formatos, valores de FIR y error de cuantización. También aprobaron las pruebas de ayuda sobre matrices, DFT y los controles de los dos paneles de modelos temporales. Queda medir la cobertura de los nuevos vínculos de F1 en toda la interfaz.

## Generación experimental y vínculo con Flujos

Se documentaron los once modos del generador con reloj, incluidos los tres barridos chirp, las envolventes, el multítono y lazos de realimentación de PRBS y MLS. La Biblioteca y el editor de Flujos comparten las definiciones de los parámetros. El formulario del generador conserva ese vínculo al reconstruir sus campos específicos y la ayuda puede abrir el parámetro que tiene el foco. Las tres figuras nuevas ilustran las leyes de frecuencia, los límites discretos de una compuerta y el ciclo de estados de una MLS de orden tres.

Aprobó en Windows con Qt offscreen la prueba de los once ejemplos del generador. Compara las muestras y los metadatos contra las fases integradas, las envolventes, la recurrencia binaria y el reloj calculados por separado. Se revisaron las figuras nativas y se verificó que cada modalidad enlaza su diagrama.

La captura de `c6beafa` confirmó guía activa inicial en las 125 rutas y permitió alcanzar las 408 variantes de esa revisión. De 7 760 ocurrencias observadas, 5 305 llevaron a un parámetro documentado con F1 y 1 872 quedaron sin tooltip. Las cifras corresponden a la geometría y configuraciones observadas en la captura. Siguen pendientes los parámetros de las variantes restantes y la revisión de ejemplos y capítulos teóricos anteriores.

## Comunicaciones y precarga de las vistas actuales

Los editores de comunicaciones ahora comparten las explicaciones de bits, constelación, pulso y reloj en las herramientas que los reutilizan. Se añadieron las unidades y restricciones de las configuraciones de recepción, ruido, propagación, interferencia y barrido. Las entradas de fórmula, muestras, archivos y resultados se enlazan a la guía de la herramienta. Un caso QPSK comprueba los ocho bits y cuatro símbolos recuperados sin ruido. El barrido comprueba la persistencia de cuatro corridas, dos tasas de muestreo y la cantidad de bits evaluados en cada corrida. Ambas pruebas aprobaron en Windows con Qt offscreen.

Sobre el SHA limpio `d5c1b7c`, los cinco contratos de `test_desktop_startup` aprobaron en Windows con Qt offscreen. Se recorrieron las 125 herramientas para comprobar su pintado inicial y la identidad de las vistas utilizadas después. También se verificaron el progreso, el CAS, Flujos y la recuperación de sesión. Este ensayo confirma el mecanismo de precarga. La latencia de navegación y el consumo deben volver a medirse en el candidato acumulativo.

## Convertidores ADC y DAC

Se dividieron las guías de conversión en nueve casos según la fuente, el reloj, la reconstrucción y el método de cuantización. Ahora se explica qué valores se cargan para los umbrales y cada nivel, qué efectos corresponden al instante de muestreo y qué medidas requieren una frecuencia fundamental conocida. La figura de calidad separa la potencia del tono y sus armónicos. La del sigma-delta muestra la banda de medida y la transferencia de ruido linealizada.

Aprobaron en Windows con Qt offscreen los nueve casos cargables. Se verificaron códigos y niveles, instantes irregulares, las tres reconstrucciones, potencia fundamental de 0,5 V², potencia armónica de 0,02 V², THD y las dos salidas de sobremuestreo. Se revisaron los tres diagramas en Windows nativo y se ejecutó el contrato de diagramas de la Biblioteca.

## Bordes y tolerancias de filtros

Se completaron las cinco guías que faltaban para las familias analógicas clásicas y su comparación. Los bordes de las cuatro formas de banda comparten rótulos y explicaciones entre el editor y la Biblioteca. F1 abre el borde de la forma y del dominio activos. Las guías vinculan rad/muestra o rad/s con las tolerancias y los extremos del informe. También se documentaron las seis ventanas que se pueden incluir en las comparaciones FIR.

En Windows con Qt offscreen se comprobaron los enlaces de todos los bordes de las cuatro formas en FIR, IIR y analógico. Los ocho casos analógicos se contrastaron contra el módulo admitido en paso y rechazo o con la media potencia en la frecuencia característica de Bessel normalizado en magnitud. Cada ejemplo de bandas carga los bordes que usa, incluidos sus rótulos e interpretación, y conserva los borradores de las otras formas.

## Estimación espectral y coherencia

Las nueve guías de estimación espectral enlazan el selector de estimador y los campos del registro. El segundo registro tiene sus propios destinos de F1. El texto de Lomb–Scargle distingue el índice de la observación de su instante explícito. Las dos figuras muestran los segmentos de Welch y los tiempos de una adquisición irregular.

En Windows con Qt offscreen se ejecutaron los nueve ejemplos cargados de la Biblioteca y el contrato general de diagramas. Las comparaciones verificaron la calibración bilateral, los bloques completos, el signo de la fase cruzada, los bins con coherencia indefinida, la potencia integrada de DPSS y el máximo de Lomb–Scargle a 1 Hz. Se inspeccionó el render de los diagramas con Qt en Windows.

La captura limpia de `7ed9055`, anterior a este lote, encontró 125 guías activas inicialmente y alcanzó 428 variantes por configuración. En 7 981 observaciones, F1 apuntó a una explicación específica en 6 533 y 1 172 campos carecían de tooltip. El catálogo de esa captura ya cubría los parámetros de los 48 bloques de Flujos y los argumentos de los 179 comandos y alias del CAS. Estas métricas no incluyen todas las combinaciones de opciones anidadas.

## Filtrado adaptativo y opciones avanzadas

Se añadieron 21 guías con ejemplos cargables para identificación, cancelación y predicción. Cada objetivo ofrece un ejemplo por algoritmo, una comparación con los ajustes automáticos y un barrido para cada algoritmo. F1 distingue los dos registros e identifica los controles de paso, piso de energía, regularización, olvido y barrido según el estudio activo. La figura muestra qué muestras actualizan el FIR y qué muestras sirven para evaluar los coeficientes congelados.

En Windows con Qt offscreen se comprobaron los 21 ejemplos contra las fórmulas escalares de la actualización LMS y NLMS y de mínimos cuadrados ponderados para RLS. Las pruebas verificaron tanto la salida y el residuo por muestra como el FIR final y el retardo de predicción. Se revisó la figura con Qt en Windows. El inventario ahora despliega las opciones avanzadas de cada guía activa y registra sus campos adicionales por separado, además de la configuración inicial.

La revisión de `f2d16da` alcanzó las 446 variantes declaradas y las 125 rutas iniciales. Detectó 6 986 destinos específicos de F1 en 8 323 campos observados, incluidos los de las secciones avanzadas. El 83,9 % usa este inventario ampliado. Quedan por observar otras formas de entrada y corregir los campos que todavía carecen de destino.

## Ecuaciones diferenciales numéricas

Los seis métodos enlazan desde sus campos a las explicaciones de intervalo, error, eventos, estados complejos y límites. El formulario usa la sección plegable común para los presupuestos y conserva el botón Límites de ejecución. El ejemplo RK45 muestra un cruce ascendente antes del final. Radau reproduce una solución rígida conocida y BDF integra una rotación compleja hacia atrás. Los otros tres ejemplos comparan los estados con sus recurrencias discretas y muestran el diagnóstico de refinamiento.

En Windows con Qt offscreen aprobaron las once pruebas de ejemplos, núcleo numérico y reutilización desde escritorio y terminal. El contrato de las figuras aprobó y el diagrama del evento se revisó con Qt en Windows. La prueba de navegación también detectó cuatro descripciones anteriores que habían perdido términos científicos importantes. Se restablecieron la diferencia entre fórmula completa y registro graficado, el nombre de la franja de convergencia y la identificación de H(s) y H(z) según la excitación.

## Controles del constructor de Flujos

Flujos permite minimizar y restaurar el mismo borrador desde la barra lateral. El botón Quitar se habilita tanto al seleccionar una entrada externa como al seleccionar una etapa. La barra superior y Propiedades quitan el elemento mediante la misma edición del borrador. Las conexiones dependientes se vacían y se actualizan las asignaciones y salidas que correspondan. La ayuda explica ambas acciones.

Dos pruebas Qt de Windows comprobaron la restauración del borrador y las cuatro combinaciones de tipo de nodo y botón de eliminación. El backend nativo de Windows confirmó que la ventana del constructor expone el botón del sistema para minimizar.

## Monte Carlo y remuestreo de registros

Monte Carlo ahora abre una guía para cada combinación de distribución y magnitud. Las guías reutilizan las definiciones de parámetros de las distribuciones y distinguen los dos modos de ingresar la uniforme. Incluyen los campos de barrido, precisión objetivo, almacenamiento y reanudación. Las explicaciones de Student t, F y Cauchy indican qué momentos requiere cada estudio. Bootstrap diferencia la incertidumbre de una media, una varianza y un evento, incluso si el registro no contiene aciertos.

El catálogo asocia cada variante con sus ejemplos cargables y conserva el listado completo en la guía general. En Windows con Qt offscreen se recorrieron 69 ejemplos de campaña, incluidas las dos solicitudes inválidas de momentos de Cauchy. Los resultados válidos se comprobaron contra valores teóricos independientes, sus réplicas guardadas y la curva de convergencia. Otros cuatro ejemplos de bootstrap comprobaron registros constantes, bloques contiguos, proporciones y el diagnóstico sin eventos. Se revisaron los diagramas con Qt en Windows.

La revisión de `f400c82` alcanzó 515 guías de las 125 herramientas. De 9 186 campos observados, 8 053 abrieron un parámetro específico con F1. Se cerraron las brechas registradas en Monte Carlo y ecuaciones diferenciales numéricas. El control de expresión de filtrado adaptativo y bootstrap conservaba sólo la descripción del selector del modo. Se agregó una explicación para el campo editable y se distinguió del selector de fórmula y de tramos. También se enlazaron directamente los nueve ejemplos de estimación espectral y los seis de ecuaciones diferenciales a sus variantes.

## Enlace y recepción RF

Se separaron los campos de transmisión, trayecto y recepción. La guía de enlace ubica la potencia recibida en los terminales de la antena y compara la sensibilidad en el mismo plano. Las guías de ruido distinguen temperatura de fuente, ruido equivalente de la cascada y ruido integrado. Las de no linealidad cubren uno y dos tonos con calibración por IIP3 y P1dB. Los ejemplos de incertidumbre muestran el margen medio en dB y la probabilidad de obtener un margen no negativo.

En Windows con Qt offscreen se verificaron nueve casos cargables contra la pérdida de espacio libre, kTB, la relación cúbica de pequeña señal y una probabilidad normal de referencia. La prueba comprueba que cada cálculo publique un resultado nuevo y muestre su gráfico. También aprobó el contrato de diagramas de la Biblioteca y se inspeccionaron las figuras de ruido equivalente e intermodulación con Qt en Windows.

## Opciones de entrada y campos en mallas

La auditoría de `226de95` comprobó 519 guías activas de 125 herramientas. Además de 625 opciones de selectores, observó 281 alternativas de entrada desde la configuración inicial y 781 dentro de guías específicas. El inventario registra por separado expresión, tramos, muestras, archivo y resultados. De 10 798 observaciones de campos, 9 580 abrieron una explicación específica con F1. En ese recorrido quedaron cubiertos los campos observados de enlace RF, filtrado adaptativo y bootstrap. El informe registra observaciones de configuraciones reales y aún no cubre todas las combinaciones de opciones anidadas.

En ecuaciones de campos se añadieron las guías de calor y onda con Neumann, y se completaron sus contrapartes Dirichlet y las de Poisson y Laplace. Se documentaron el tamaño de malla, la compatibilidad de las condiciones iniciales, los límites de estabilidad y la frecuencia de guardado. El esquema muestra cómo un extremo con valor fijado difiere de uno con derivada nula. En Windows con Qt offscreen se verificaron los seis casos cargables contra modos discretos analíticos, conservación de la integral, el campo armónico y el modo sinusoidal de Poisson. También se comprobó que siempre se guarda el último cuadro y se inspeccionó el esquema con Qt en Windows.

## Conversión racional, causal y multietapa

Once guías cubren el FIR centrado y por bloques, el uso de un FIR del proyecto, CIC con y sin compensador, y FIR multietapa. Se explica cómo se interpreta el índice inicial, qué reloj se hereda o reinterpreta, y cómo cambia el primer instante por la fase de decimación. La guía de CIC documenta la ganancia, el retardo diferencial y la cuantización con dos bits enteros incluido el signo. Los ejemplos de FIR del proyecto incluyen los coeficientes y la ruta para crearlo antes de seleccionarlo.

En Windows con Qt offscreen se verificaron las once conversiones contra convoluciones directas, resultados exactos de CIC, relojes y posiciones esperadas. Aprobaron el contrato de ayuda compacta y el de diagramas. Se revisó con Qt en Windows el esquema de las tres rejillas. El inventario ahora abre también las secciones plegables adjuntas a cada variante, entre ellas Filtro antialias y Parámetros del CIC.

## Zoom FFT y Chirp-Z

Zoom FFT abre una guía según su ventana. Se documentan las once disponibles, sus parámetros adicionales, la malla simétrica o periódica y la diferencia entre separación de la DFT y paso de evaluación. La ayuda contextual distingue la longitud de la señal de la cantidad de puntos de la transformada. Chirp-Z explica el alcance angular, el radio y la razón radial, con ejemplos sobre un círculo y una trayectoria de radio creciente.

Aprobaron en Windows con Qt offscreen trece casos cargables. Se contrastaron las evaluaciones contra sumas directas sobre índices globales, la fase y el módulo según el contorno, tapers de referencia independientes y un tono complejo entre bins. Se verificaron las rutas de ayuda de RF y el contrato de las ilustraciones. La figura de Chirp-Z se revisó con Qt en Windows.

La captura limpia de `fb2db9a256771e3205080304da3cf5fb0e689f45` alcanzó las 125 rutas y 538 guías. Registró 849 formas de entrada dentro de guías y 281 desde configuraciones iniciales. De 11 238 observaciones de campos, 10 283 abrieron una explicación específica con F1. El inventario ya no muestra brechas de F1 en los campos observados de conversión racional, Zoom FFT, Chirp-Z o ecuaciones de campos.

## Derivación, cuadratura y raíces numéricas

Las guías de derivación distinguen la función escalar del Jacobiano y el efecto de la dirección y el paso. Las de cuadratura explican los dos tamaños de malla, los intervalos impropios y la distinción entre un intervalo y un rectángulo. Las seis guías de raíces documentan la diferencia entre paso pequeño y residuo aceptable, los datos iniciales y el uso opcional de derivada o Jacobiano. Las opciones avanzadas del panel usan el control común que puede abrir el inventario de formularios.

En Windows con Qt offscreen se verificaron los 23 ejemplos cargables contra derivadas de polinomios, integrales exactas y discretas, ceros escalares y un sistema de dos ecuaciones. El ejemplo de Brent sobre una discontinuidad verifica que el método conserva el residuo y no acredita convergencia. Las tres figuras se inspeccionaron con Qt en Windows y aprobó el contrato general de diagramas.

## Líneas de transmisión y adaptación RF

Las guías identifican la referencia de entrada, la impedancia característica y la carga. El esquema de puertos muestra por qué la distancia de la onda estacionaria empieza en la carga. Se completaron los campos de parámetros distribuidos y se separaron la red L, el cuarto de onda y los stubs abierto y cortocircuitado. Cada estudio de sensibilidad explica cuál de las realizaciones permanece fija y cómo leer el máximo de la rejilla.

En Windows con Qt offscreen se cargaron diez casos desde la Biblioteca. Se compararon VSWR, impedancia característica y velocidad con expresiones cerradas. Para la red L, el cuarto de onda y ambos stubs se contrastaron la adaptación, la potencia entregada y las curvas de sensibilidad con ecuaciones de circuito y de línea. Se verificó la ayuda de los cuatro paneles de RF y se inspeccionó el esquema de puertos con Qt en Windows.

El inventario de Windows sobre `fd33d237ddcf681a6f1c7cb2a13443e269e9056f` limpio registró 551 guías en 125 herramientas. De 11 389 observaciones, 10 605 abrieron una explicación de parámetro con F1. Cubrió las 143 observaciones de derivación e integración, 75 de raíces y 157 de líneas RF. Quedan 784 observaciones sin ese enlace. Se generaron los inventarios de formularios, operaciones y trazabilidad con `tools/audit_workbench_ux.py` y `tools/audit_library.py --render-figures`.

## Definición, frecuencia y control de sistemas LTI

Ocho guías distinguen los cuatro modos de entrada de H(s) y H(z). Se documentaron las unidades, la posición de los coeficientes, el intervalo de evaluación, la respuesta por tramos y el uso de bloques de transferencia. El esquema compara la frontera de Fourier con la región de convergencia en ambos planos. Cuatro guías de lazo cubren lugar de raíces, sensibilidad, barrido de K y variación de un coeficiente. F1 toma el editor que tiene el foco aunque el estudio de lazo siga abierto.

La Biblioteca carga el diagrama o la configuración del estudio junto con los datos. Al cargar un ejemplo independiente se descarta el vínculo con una definición importada previa, incluso si los coeficientes coinciden. Se preserva el reloj que pertenece al propio diagrama.

En Windows con Qt offscreen se verificaron 17 ejemplos cargables contra funciones racionales, retardos puros, pasabajos por tramos y polos de lazo cerrado. Se comprobaron las regiones de Laplace y Z, incluida una que excluye el círculo unidad, así como la procedencia de los ejemplos. Aprobaron las cinco pruebas seleccionadas. Se inspeccionó la figura de regiones de convergencia con Qt en Windows.

El inventario de `17e85f986acb8a92c041613adbf65d73ee4bf6fa` limpio abrió las doce guías de análisis de sistemas y resolvió sus 150 observaciones de campos con F1. El inventario global alcanzó 560 guías y 10 746 de 11 464 observaciones con explicación contextual. Quedaron 718 pendientes.

## Optimización y ventanas

Las siete guías de optimización documentan objetivos, residuos, restricciones, derivadas, límites y presupuestos según el método. El esquema muestra la intersección de una igualdad y una desigualdad y sitúa el mínimo factible en el borde. Las cuatro opciones numéricas usan la sección avanzada común, y Newton conserva a la vista el gradiente y el Hessiano. En Windows con Qt offscreen se comprobaron nueve ejemplos contra mínimos analíticos, violaciones explícitas y una parada con dos evaluaciones. También se compararon los residuos de mínimos cuadrados y la curvatura de Newton.

Las once guías de ventanas explican el largo total, los índices, las dos mallas y los efectos de los parámetros de forma. Cada familia tiene un ejemplo simétrico y otro periódico. Se comprobó el soporte publicado, los coeficientes y la DTFT normalizada mediante sumas directas. Para DPSS se obtuvo el vector de referencia de la matriz de concentración y para Dolph–Chebyshev se calculó por separado la transformada inversa de su polinomio. También se comprobaron la ganancia coherente y el ancho de ruido. Aprobaron las tres pruebas seleccionadas, incluido el contrato de figuras de la Biblioteca. Los esquemas se inspeccionaron con Qt en Windows.

El inventario de `6ef4a0d51e4666782d588f6f5d3f8159aef61f0d` limpio resolvió la ayuda de las 112 observaciones de optimización y las 133 de ventanas. En total quedaron 10 899 de 11 500 observaciones con una explicación accesible mediante F1. Permanecen 601 pendientes en el catálogo.

## Energía espectral y correlación numérica

Las tres guías de densidad distinguen el espectro de una secuencia, la cuadratura rectangular de un registro temporal continuo y un espectro complejo ingresado directamente. Se explica cómo el intervalo afecta la energía integrada y cómo se interpreta Parseval. La vista del resultado conserva la fórmula, los valores y el informe de energía. El selector de fuentes descarta las densidades cruzadas, las transformadas sobre contornos Z y otros resultados que no son valores de X sobre un eje angular.

Veinte guías cubren autocorrelación y correlación cruzada, modelos finitos y periódicos y las escalas disponibles en ambos dominios. Los campos identifican su entrada o referencia. Los diagramas muestran retardos positivos mediante una secuencia de impulsos y mediante el solapamiento de dos pulsos. En Windows se contrastaron seis ejemplos de energía con espectros e integrales analíticas y veinte de correlación con sumas directas o cuadraturas gaussianas exactas para productos de segmentos lineales. Aprobaron las once pruebas seleccionadas, incluidas las regresiones de fórmulas y clases espectrales. Las tres figuras se inspeccionaron con Qt en Windows.

El inventario limpio de `5b19440` cubre las 518 observaciones de estos tres paneles. El total global llega a 11 352 de 11 806 observaciones con explicación accesible mediante F1, quedando 454. En el catálogo se registran 578 guías y 569 artículos de ejemplos.

Se mejoró el enlace entre las guías y los ejemplos que ya tenían configuración reproducible. La Biblioteca utiliza la variante indicada en el ejemplo o una coincidencia inequívoca entre todos los selectores de la variante y el formulario guardado. Con formularios que omiten algún selector decisivo, el ejemplo permanece disponible en la lista de la herramienta. Este enlace deja 75 variantes pendientes de un ejemplo directo.

## Registros, Fourier numérica y procesamiento experimental

Se incorporó una descripción compartida del editor de señales, con significado y rótulos según dominio, función de la entrada, índices o armónicos, reloj y período. La usan el editor de muestras, Fourier numérica, series, el estudio de ventanas, la convolución por bloques, Hilbert, STFT y wavelets. Cada fuente de una operación puede abrir una explicación independiente.

Se añadieron 25 ejemplos cargables. Se verificaron las dos cuadraturas de Fourier, los bins de la DTFT superpuesta, la fase con origen distinto de cero y las series directas e inversas. Los dos algoritmos por bloques coinciden con la convolución de referencia. Se comprobaron la señal analítica, la cobertura de la STFT y su síntesis, la separación Haar de aproximaciones y detalles, los umbrales duro y suave, y las coordenadas y frecuencias de un escalograma. La edición de una muestra conserva los demás valores y el eje. Las ocho guías de wavelets explican el estudio CWT, las tres reconstrucciones y las cuatro combinaciones de clase y alcance de umbral.

En Windows con Qt offscreen aprobaron los 25 casos dentro de dos pruebas de integración y el contrato de figuras del catálogo. Se instaló en el entorno local PyWavelets 1.10.0, la misma versión declarada en pyproject.toml.

El inventario de `890099f` limpio encontró 11 820 de 11 935 observaciones con explicación contextual (99,0 %), con 115 pendientes en seis paneles. La cantidad de variantes ascendió a 585.

## Parámetros restantes de filtrado, álgebra lineal, estimación y redes RF

Se completaron los campos localizados por el inventario: intervalos temporales y plegado del filtro en frecuencia, selector y tolerancia de operaciones matriciales, rejilla y regularización de interpolación, datos e intercepto de Wiener, matrices de Kalman, y editor y operaciones de redes RF. El control avanzado de la tolerancia matricial usa el mecanismo compartido.

Las pruebas de escritorio en Windows comprobaron 24 ejemplos adicionales. Las factorizaciones reconstruyen la matriz normalizada, los sistemas y pseudoinversa coinciden con resultados analíticos, y las bases nulas cumplen A·V=0. Se comprobaron cinco métodos de interpolación sobre rectas o cuadráticas, el filtrado discreto con y sin plegado y las cuadraturas continuas. Seis ejemplos de redes utilizan el Touchstone empaquetado del atenuador ideal. Verifican parámetros S y Z, cambio de referencia, cascada, terminación e interpolación. Aprobaron las tres pruebas seleccionadas.

## Continuidad del spectrum SDR y rango vertical

Se separó el historial del visor de las ventanas utilizadas por el estimador científico. En recepción física en vivo, cada fila del waterfall reúne en potencia todas las FFT calculadas desde la actualización previa. En modo Todas no se inventan muestras ni se omite el cálculo de las ventanas que llegan al analizador. El promedio reciente pondera la cantidad de FFT de cada actualización (hasta 16 actualizaciones) y el máximo reciente conserva picos de todas ellas. Las pérdidas se señalan con una fila vacía y reinician el estado científico sin borrar el historial de datos compatibles. Una nueva configuración de frecuencia/resolución o un índice que retrocede abre otro historial. El cálculo finito mantiene una fila por ventana y los informes siguen distinguiendo las pérdidas de recepción.

La selección de FFT automática busca la separación de 1 kHz dentro del presupuesto de historial, con un techo de 32 768 puntos. El dibujo de espectros densos ahora conserva extremos en el intervalo visible y mantiene los datos originales para los cursores. La escala vertical automática usa margen y demora cinco segundos antes de contraer un intervalo por picos breves. El color del waterfall también tiene histéresis. Cambiar entre lineal y dB conserva los artistas del espectro, el waterfall y la selección de frecuencias. Se agregó el selector Rango vertical con límites manuales independientes por vista y escala; se explican en la guía de SDR. No se cambió la calibración de potencia ni se afirma equivalencia con el receptor de otro software sin una comparación física controlada.

En Windows con Qt offscreen aprobaron 50 pruebas de adquisición, SDR de escritorio y cursores antes del control manual; después aprobaron 15 pruebas seleccionadas, incluida la nueva prueba de historial, la regresión de rango manual y persistencia de artistas, el escritorio SDR y el catálogo de figuras. La prueba de historial contrasta dos tonos conocidos y ocho ventanas, una interrupción y una resintonización. La prueba de escala reproduce picos alternos, cambia la unidad de amplitud y aplica límites manuales en las seis vistas. La comparación de emisoras y la capacidad de recepción sostenida en el Pluto físico requieren validación del propietario.

Medición acotada del analizador en esta notebook (2 097 152 muestras complejas sintéticas preparadas previamente, mediana de tres ejecuciones, sin USB, red ni renderizado): con tamaños de bloque de 65 536 y 262 144, respectivamente, a 2,5/10/18/45 MS/s configurados el modo por intervalos procesó 100,74/114,72/75,68/140,88 MS/s equivalentes de entrada; el modo Todas procesó 11,93/7,52/8,10/7,64 MS/s. Se habilitaron hasta cuatro hilos de FFT para los bloques grandes del monitoreo físico y se evitó copiar ventanas sin uso. La capacidad de analizar todas las ventanas a 45 MS/s sigue fuera de lo demostrado; en tasas altas se recomienda Por intervalos mientras se contrasta el rendimiento físico. Las 23 pruebas de adquisición y escalado aprobaron tras esos cambios; las dos regresiones de artistas y trazas también aprobaron después de eliminar una copia redundante en el dibujo.

## Ejemplos directos y ayuda en entradas compuestas

Se enlazaron las 39 variantes pendientes. Se añadieron 38 formularios completos y se enlazó el ejemplo de la recurrencia con prehistoria. Los ejemplos de medición espectral cargan los límites de la banda, y los de comunicaciones preparan registros I/Q con su reloj y cadenas de canal con el editor normal. Cargar un ejemplo deja intactos los resultados del proyecto. Se cotejaron la integral de energía, la inversa de Laplace, los límites de módulos y estabilidad de los filtros, las autocovarianzas, los pronósticos y las muestras o etiquetas de comunicaciones con referencias independientes.

La ayuda de F1 ahora identifica los campos internos de la respuesta en frecuencia, las entradas de Wiener, la serie continua, las líneas armónicas y la medición de espectros. El tooltip usa esa misma explicación cuando el campo carecía de una propia. Las ayudas existentes y los mensajes de validación conservan prioridad. En la primera pasada, la entrada de Wiener intentaba consultar las acciones del proyecto antes de enlazarlas. Se corrigió el orden de construcción y se volvió a verificar la apertura desde el escritorio.

## Inventario del candidato y nombres accesibles

El recorrido completo de `0a9f9b0` abrió las 585 variantes de las 125 herramientas y encontró ayuda de F1 y texto emergente en las 11.976 apariciones relevadas. Cada variante apuntó a un ejemplo cargable. Se renderizaron 1.639 figuras y el catálogo no perdió destinos de navegación interna.

El mismo recorrido identificó 147 apariciones cuyo widget resolvía el significado mediante su guía pero carecía de nombre accesible propio. Se rotularon las tablas y los contadores de dimensiones de matrices, las bandas de FIR, la tabla de polos y ceros, la tabla espectral y el selector de correlación. El perfil de la matriz mide ahora la apertura de la Biblioteca y verifica la reutilización de cada formulario de arranque en el mismo candidato.

## Catálogo sin dependencias y revisión de títulos

El inventario de `67db71e` confirmó los 11.976 campos observados con nombre accesible, ayuda emergente y F1. El control previo de la primera calificación se detuvo antes de reservar los ejecutores de Windows y Linux. El catálogo descriptivo de Flujos importaba el esquema científico al resolver los rótulos y requería NumPy. El catálogo ahora lee sus rótulos como datos y el contrato de Flujos los compara con el esquema real del editor. El catálogo Monte Carlo comparte las definiciones de familia sin importar el motor estadístico.

Se ajustaron los títulos que excedían el límite del índice y se distinguieron los que se repetían dentro de un tema. La búsqueda conserva los títulos originales. La comprobación de fuente sin módulos de terceros cargó los 867 artículos, con títulos de hasta 38 caracteres y sin duplicados por tema. La prueba del estimador cruzado se alineó con el ejemplo de la guía, que comprueba fase y coherencia a ±2 Hz en vez de un caso anterior en Nyquist. Aprobaron los cinco controles seleccionados de fuente, títulos, parámetros Flujos, ayuda PSD y ejemplos por variante.

## Búsqueda de títulos anteriores

Los dos ejecutores de la matriz detectaron una regresión de navegación con los ejemplos de Z. El índice encontraba el título anterior entre las palabras de búsqueda y también devolvía casos relacionados. Ahora el título original forma parte de los alias exactos y el resultado correcto queda primero. La prueba abre ese resultado y verifica los datos del formulario sin iniciar un cálculo. Aprobaron las regresiones de carga por título y búsqueda de los nombres originales.

## Validación local del candidato de Biblioteca

La suite de Windows sobre `79dbee1` descubrió y ejecutó 2.454 pruebas. Pasaron 2.451 pruebas y los 150 casos preventivos. Los tres fallos permitieron corregir las siguientes rutas antes de la matriz de distribución.

- El diálogo de entrada local de cascadas abría la ayuda de un control de resultados recientes que sólo existe cuando el editor está vinculado a un proyecto. La enumeración de controles ahora incorpora ese selector cuando existe. El contrato de escritorio comprueba los tooltips de muestras e índice inicial, la carga del borrador y el resultado con reloj compatible.
- La prueba histórica de ejemplos exigía que el catálogo coincidiera con sus 34 casos de referencia. Ahora verifica la presencia de cada caso y ejecuta las mismas comprobaciones matemáticas y de persistencia. La auditoría de escritorio comprueba la carga de todos los ejemplos.
- El ensayo de hilos nativos vaciaba el entorno real. En Windows, al restablecerlo, los valores vacíos de configuración de Git desaparecían y el ensayo posterior de firma fallaba antes de verificar los paquetes. Ahora el ensayo usa un entorno simulado propio y conserva todas las comprobaciones de configuración.

## Comprobación de ayuda en los portables

La matriz de `7cddb65` construyó los portables de Windows y Linux. Ambos autodiagnósticos se detuvieron al comprobar el ejemplo histórico del ADC. El ejemplo carga muestras de un registro discreto y la Biblioteca ahora abre la guía específica de esa entrada. El chequeo esperaba la guía del ADC con reloj uniforme y entrada continua.

Se actualizó la comprobación para exigir la guía de registro discreto. El autodiagnóstico completo desde el código aprobó después del cambio. También recorrió la ayuda numérica, los estudios de Flujos, la simulación experimental, el CAS y los controles de actualización. La calificación de instaladores y portables sigue a cargo de la matriz del candidato corregido.

## Identidad de carpetas de Monte Carlo en Windows

La suite de Windows de `1462407` abrió el directorio de trabajo con el nombre abreviado `RUNNER~1`. El motor guardó la campaña en el directorio correcto y devolvió su ruta canónica. La prueba comparaba rutas por texto y rechazó la diferencia de representación. Ahora verifica la identidad del directorio que contiene la campaña. Las comprobaciones de réplicas, estimadores y límites estadísticos siguen exigiendo los mismos resultados.

Se reprodujo el rechazo anterior en Windows con un alias 8.3 real del directorio de pruebas. Los dos ensayos de escritorio de Monte Carlo y bootstrap aprobaron con ese mismo alias después de la corrección.
