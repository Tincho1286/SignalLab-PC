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

Quedan en curso la revisión individual de las demás guías y de Flujos, y la calificación acumulativa.
