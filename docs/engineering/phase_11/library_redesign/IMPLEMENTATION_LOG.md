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

Quedan en curso la revisión individual de las demás guías, los ejemplos de variantes y la calificación acumulativa.
