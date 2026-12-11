# Avances en la Biblioteca

## Fourier

El commit `1f4474f` amplía las guías de DFT, IDFT, DTFT bilateral e inversa y Fourier continua directa e inversa. Agrega casos que se cargan en las herramientas, diagramas al lado de la explicación y ayuda asociada a controles reales. Los oráculos incluyen sumas de cuatro muestras, la inversa de un solo bin, el peso de las líneas de un coseno, la antitransformada de una banda rectangular y el par gaussiano en frecuencia angular.

## Recepción SDR, importación I/Q y osciloscopio

Los nombres de los campos se contrastaron con los formularios de recepción, el visor y los diálogos de importación y TX. La guía de SDR organiza los parámetros en cinco secciones. Los tooltips del visor y de los diálogos usan las mismas entradas que la Biblioteca. El esquema de la cadena de recepción distingue los ajustes previos al transporte, la rama de registro y la rama de análisis. La guía muestra cómo difieren el filtro RF, la banda observable, la separación entre bins, la densidad por hertz y la pérdida de muestras.

Los dos ejemplos se cargan desde la Biblioteca. El SDR virtual se comprueba en 8192 muestras con una rejilla de 1024 bins a 46,875 Hz por bin. Para el osciloscopio virtual se comprueban las seis amplitudes obtenidas por conversión afín, el paso temporal y la transferencia a DFT. El ensayo usa simulación de escritorio en Windows y la geometría matemática de esos casos. La validación del hardware físico pertenece a ensayos con equipo.

Los cambios dejan pendientes la revisión individual de las demás guías, la ayuda integral de CAS y Flujos y la calificación acumulativa.
