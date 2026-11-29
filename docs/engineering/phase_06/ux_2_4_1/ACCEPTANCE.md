# Revisión funcional de 2.4.1 Preview

## Definir una red multipuerto

1. Abrí **RF → Redes multipuerto → Definir una red**. Elegí **S · Reflexión y transmisión**, dos puertos y referencia común de 50 Ω.
2. En «Frecuencia de esta matriz (Hz)» escribí `100e6`. En la primera fila ingresá `0` y `0.02`. En la segunda ingresá `0.8` y `0`. También podés copiar el bloque desde una planilla y pegarlo con Ctrl+V a partir de la celda superior izquierda.
3. Agregá una matriz para `200e6`. En la fila 2, columna 1 escribí `0.7+0.1j`. Volvé a la matriz de 100 MHz y comprobá que conserva `0.8` en esa celda.
4. Calculá y reutilizá el resultado en **Analizar parámetros y puertos**. Seleccioná el par 2,1. A 100 MHz el módulo lineal de S₂₁ vale 0,8 y en dB es aproximadamente −1,94. El par 1,2 da 0,02 o −33,98 dB.
5. Volvé a la definición y pulsá F1. La guía debe explicar las cuatro convenciones, los datos y cómo continuar el análisis. En «Medir una red S de dos puertos», rechazá la sustitución si querés conservar el borrador abierto.
6. Guardá y reabrí el proyecto. Verificá las frecuencias, el orden de las matrices en el editor, sus celdas y la representación. El consumidor de la red debe seguir identificando el resultado original del proyecto.

Probá una frecuencia repetida, un coeficiente con una variable libre o un bloque que no entra en la tabla. El formulario debe indicar dónde corregir el dato y conservar lo ingresado. Cambiá a **Convertir representación** y seleccioná ABCD, o cambiá la impedancia en **Cambiar referencias**. Al volver a la definición, esta debe conservar su representación y sus referencias.

## Figuras y lectura

- **Líneas y adaptación**. Usá carga 82 Ω con línea de 50 Ω sin atenuación. La reflexión debe rondar −12,31 dB y el VSWR, 1,64. La carta de Smith debe mostrar un único indicador de consulta al elegir un punto de la trayectoria.
- **Enlace, ruido y dispositivos**. Calculá Ruido en cascada, Compresión y distorsión y Presupuesto de enlace. Abrí sus gráficos desde Resultados. Comprobá las unidades de las figuras y cambiá la vista en el selector.
- **Opciones avanzadas**. Ajustá la malla de frecuencias en una línea. Plegá las opciones y calculá. La malla debe conservar el número de puntos ingresado.
