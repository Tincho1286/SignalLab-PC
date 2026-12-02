# Cursores de gráficos en 2.7.4 Preview

Se revisaron las salidas gráficas del catálogo por tipo de artista y por cálculo que las genera. La revisión del código cubrió las ventanas que usan `PlotProbe`, los renderizadores compartidos y las excepciones que interpretan directamente el clic. Las pruebas de escritorio usan Qt offscreen. El rendimiento se midió sobre figuras reproducibles.

| Vistas | Qué se comprobó o corrigió |
| --- | --- |
| Señales, ventanas, edición de muestras, muestreo, aliasing, convolución, diferencia, respuesta temporal, estados y tasas múltiples | Lectura de la muestra almacenada, índices enteros y origen exacto. Los marcadores de A/B se conservan en la misma rejilla al desplazar o ampliar el gráfico. |
| Fourier, DFT y DTFT superpuestas, densidades, análisis LTI, filtros, respuesta en frecuencia, conversión, lazo, estimación y RF escalar | AutoAim elige primero dentro del panel activo. Una escala logarítmica mide la cercanía en pantalla. Los paneles vinculados leen a partir de la referencia y conservan su propia frecuencia. Se distingue el valor científico del piso visible en la medición de bandas. |
| Planos binómico y polar, lugar de raíces, Nyquist, Nichols, Smith, constelación, vectores I/Q, ojo y gráficos de cuantiles | Cercanía en pantalla y captura limitada al área visible. La retención admite una pequeña diferencia de distancia para evitar parpadeo y cambia cuando otro punto está claramente más cerca. El ojo lee en ambas componentes la misma trayectoria y el mismo índice. En el editor, la inserción usa la posición libre y se limita el redibujado durante el arrastre. |
| Espectrograma, inspección por trama y mapas de ecuaciones en derivadas parciales | Lectura de la celda y de las coordenadas evaluadas de su centro, incluso en mallas no uniformes. Las barras de color no actúan como trazas. En la STFT se separa el clic para elegir ventana del clic modificado para fijar A/B. |
| Barras RF, histogramas, CDF, convergencia, remuestreo estadístico y Monte Carlo | Lecturas por intervalo o categoría y selección por escalón donde corresponde. Las barras ocultas quedan fuera del enganche. |
| Interpolación, sistemas numéricos, ecuaciones, optimización, error de aproximación, análisis de precisión y comparación de resultados | Puntos medidos sobre las curvas o nodos dibujados. Se mantienen separados los paneles con ejes independientes. Las curvas auxiliares siguen disponibles en la tabla cuando comparten el eje. |
| Mallas de transferencia H(s) y H(z) | Lectura de vértices dibujados en las coordenadas complejas originales. Al girar la cámara, el cursor fijo se vuelve a proyectar sobre el mismo vértice. El clic de rotación conserva su función. |
| Selector de ROC | El puntero muestra el radio o la parte real usados para seleccionar la región abierta. El clic sigue seleccionando por coordenada libre. |

## Medición de AutoAim

Windows, Qt 6.12.0 en modo offscreen, escala 200 %, 180 movimientos medidos por figura, más 28 de calentamiento. La medición cubre selección de datos y preparación del repintado. El script permite repetir ambas corridas con el mismo perfil. [Benchmark](../../../tools/benchmark_cursor_motion.py)

| Perfil | Percentil 95 en 2.7.3 | Percentil 95 en 2.7.4 |
| --- | ---: | ---: |
| Espectros densos en eje logarítmico | 2,15 ms | 1,27 ms |
| Tres paneles vinculados, 18 curvas | 9,78 ms | 2,20 ms |
| Constelación | 2,21 ms | 1,49 ms |
| Diagrama de ojo | 2,77 ms | 2,18 ms |
| Lugar de raíces | 3,15 ms | 2,92 ms |
| Mapa escalar | 1,86 ms | 1,87 ms |

La primera lectura del lugar de raíces, que incluye la construcción del índice espacial, pasó de 34,61 a 19,82 ms en esta corrida. La verificación visual en un escritorio real sigue siendo independiente de las mediciones offscreen.

El aviso de origen del CAS se verificó en formularios de 270, 375 y 500 píxeles. El cierre comparte la cabecera con el mensaje y las acciones ocupan su propia fila adaptable.

El selector de operaciones de Cuantización y representación se comprobó al alternar entre Azul noche, Vanta Black, Claro y Rosa. El nuevo menú calcula su geometría con el tema vigente antes de abrir. La selección conserva su operación y el desplegable contiene las filas completas.
