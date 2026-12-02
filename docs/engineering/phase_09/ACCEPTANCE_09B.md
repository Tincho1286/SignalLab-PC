# Guía de aceptación · 2.7.1 Preview

Usá un proyecto nuevo y guardalo en un archivo SLPROJ aparte. Registrá plataforma, tamaño de ventana, escalado y tema. Anotá el primer paso que te generó dudas y qué resultado observaste.

| Tarea y punto de partida | Antes | Recorrido para 2.7.1 | Resultado esperado |
| --- | --- | --- | --- |
| Encontrar la longitud de una DFT desde Inicio | El ajuste estaba en Ventanas y resolución. | Buscá «Longitud DFT» con **Ctrl+K** y elegí la transformada directa. | El foco queda en **Longitud de la DFT N (puntos)**. Con seis muestras y N=8 hay ocho bins separados π/4 rad/muestra. |
| Cambiar la ventana de análisis desde Fourier | Los nombres de las longitudes variaban entre formulario y ayuda. | En **DFT / FFT → Ventanas y resolución**, ingresá L=4 y N=8 y elegí Hann para un registro de seis muestras. | Se aplica Hann sobre las primeras cuatro muestras. La DFT evalúa ocho puntos. |
| Configurar un filtro digital desde Diseño de filtros | En la guía se veía primero el esquema de métodos de diseño. | Abrí **Diseñar filtro → Bandas y tolerancias → FIR**. Pulsá F1 y elegí **Esquemas**. | La primera ilustración describe amplitud y tolerancias. **Ampliar esquema** abre el dibujo en una ventana propia. |
| Descubrir parámetros de frecuencia desde Inicio | La búsqueda dependía de nombres de herramientas y variantes. | Buscá «Frecuencias y puntos» y elegí **Analizar un sistema**. | Se abre el área de entradas. F1 documenta el intervalo, los puntos y las unidades del dominio activo. |
| Comparar dos señales discretas | La comparación ya tenía su acceso propio. | Guardá dos registros alineados con valores [1, 2] y [1, 4]. Abrí **Resultados → Comparar resultados** y elegí ambos en ese orden. | La diferencia B−A es [0, 2] y su RMS es √2. |
| Consultar una raíz desde Análisis de sistemas | La lectura del plano mostraba la posición del mouse. | Analizá H(s)=1/(s+2) y abrí **Polos y ceros**. Acercá el cursor a −2, fijá A y alejá el puntero. | El cursor indica un polo en −2. A queda fijo mientras el cursor libre acompaña el puntero. |
| Medir un módulo desde la respuesta en frecuencia | La medición usaba los puntos calculados. | Calculá H(s)=1/(s+1) en 2001 puntos entre 0 y 2 rad/s. En módulo lineal, leé Ω=1. | El módulo es 1/√2. |
| Transferir un resultado de señal | La transferencia ya estaba disponible desde Resultados. | Guardá una señal y elegí **Usar señal en…** para abrir una transformada de Fourier compatible. | La señal conserva su origen y su reloj. |
| Crear un flujo desde Inicio | El escritorio abría definiciones preparadas o repetía una corrida. | Abrí **Constructor de flujos**. Creá una entrada, añadí DFT, DFT inversa y comparación. Marcá las salidas y pulsá **Validar**. | Se indican las tres etapas. Al ejecutar, la señal recupera sus muestras y su índice inicial. |
| Consultar una operación desde CAS | Los comandos tenían una referencia propia. | En F1, buscá **Argumentos de comandos CAS** y consultá assume. | La sintaxis explica cada argumento y ofrece una fórmula para copiar. |
| Buscar un concepto desde Biblioteca | Las consultas por longitudes requerían conocer el título de la guía. | Buscá «zero-padding» y abrí la guía de DFT con ventana. | El artículo distingue la separación entre bins y la duración observada. |
| Corregir una entrada desde DFT | La transformada directa deducía la longitud del registro. | Ingresá N=0 y calculá. Corregí el mismo campo a N=8. | El mensaje identifica el campo. El segundo cálculo completa ocho bins. |
| Abrir resultados intermedios desde un flujo | El recorrido se consultaba tras ejecutar un JSON preparado. | En el constructor, abrí **Filtrado e incertidumbre**, validá y ejecutá. En Resultados, abrí **Recorrido**. | Aparecen la entrada, el ajuste, el FIR, la salida, la PSD y los informes estadísticos. |
| Guardar y repetir un estudio | La repetición cargaba el diálogo de asignaciones. | Guardá, cerrá y reabrí el proyecto. En el informe del flujo, elegí **Editar flujo…** desde **Usar resultado en…**. | El constructor abre las etapas y asignaciones registradas. Podés repetir o cambiar los registros compatibles. |
| Cambiar de tema en Biblioteca | Algunos dibujos conservaban su paleta anterior. | Desplazate hasta un esquema y alterná Azul noche, Claro, Blanco y Vanta Black. | El esquema adopta el tema y se conserva la posición de lectura. |

## Recorridos complementarios

- **Muestreo y A/D.** Reconstruí un registro por retención de orden cero y por interpolación lineal. Medí en el instante de una muestra y cotejá con la tabla del resultado.
- **Fourier algebraico.** Calculá la DTFT de `sin(pi*(n-4)/2)/(pi*(n-4))` con soporte bilateral completo. Por continuidad, la muestra en n=4 vale 1/2. En un período, el módulo vale uno dentro de |ω|<π/2 y cero fuera de la banda. La fase en paso corresponde a un retardo de cuatro muestras. La frecuencia varía sobre un eje continuo y el espectro puede presentar saltos.
- **Transformadas.** Calculá la inversa Z de −18/(z+1) con ROC exterior. La secuencia causal vale −18 en n=1, 18 en n=2 y alterna a partir de ese índice. Para probar la inversa numérica, elegí hasta 4096 índices enteros entre −4096 y 4096 y un radio de contorno dentro de la región de convergencia.
- **Métodos numéricos.** Interpolá (0,1), (1,3) y (2,5). El resultado algebraico debe representar 1+2x.
- **Señales aleatorias.** Generá un histograma de dos intervalos con [0,1,2,3,4,4]. En x=2 la lectura muestra el segundo intervalo, densidad 1/3 y recuento 4.
- **Comunicaciones.** Acercá el puntero a una observación de la constelación. Revisá la posición I/Q y su procedencia. En el ojo, fijá A y comprobá que I y Q correspondan a la misma trayectoria.
- **RF.** Diseñá un adaptador de cuarto de onda de 50 Ω a 100 Ω. En Smith, consultá la portadora. La reflexión se acerca a cero y la impedancia a 50 Ω.

## Cancelación y actualización

Con un proyecto que ya tenga resultados, iniciá un flujo que incluya un cálculo suficientemente largo para poder pulsar **Cancelar cálculo**. Al finalizar la cancelación, el catálogo debe conservar los registros anteriores. Volvé al constructor y comprobá que se recuperen las etapas y sus asignaciones.

En una instalación de prueba de 2.7.0, abrí **Ayuda → Buscar actualizaciones…**, elegí el canal Preview y consultá las versiones. Debe ofrecer 2.7.1. Después de aplicar la actualización, abrí el proyecto de prueba y repetí un flujo guardado. Una instalación 2.0.0 con el canal Stable/LTS seleccionado sigue su propio canal. [Canales e instalación](../../development/releases.md)

El [expediente de experiencia de uso](UX_09B.md) reúne las pruebas automatizadas y las capturas. La aceptación humana se registra por plataforma después de probar el paquete entregado.
