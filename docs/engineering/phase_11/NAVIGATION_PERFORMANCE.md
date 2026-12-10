# Fase 11 · Rendimiento de apertura, cálculo y gráficos

Se eligieron el generador, la respuesta temporal y el enlace digital a partir de las aperturas más costosas del inventario. Un perfil instrumentado atribuyó el costo del generador a la detección simbólica de períodos para dos entradas inicialmente sin repetición. En respuesta temporal se montaban los paneles en un divisor y, al recibir el ancho real, se trasladaban a las pestañas del modo compacto. El enlace construía controles, cursores y ventanas de diez figuras vacías al abrir el formulario.

El generador detecta el período cuando se activa la repetición para una fórmula. Conserva la selección manual al plegar la opción y actualiza la detección al cambiar la fórmula. La disposición monta los paneles cuando conoce el ancho. Los gráficos se registran en el selector desde el inicio y los controles de cada ventana se construyen cuando hay datos o se abre la figura. Los informes con formato se preparan una sola vez y el dibujo de sus fórmulas se difiere hasta que la vista se muestra o se solicita para exportar. Las vistas de precisión y de fase conservan sus títulos desde el primer gráfico.

## Mediciones

Se ejecutaron tres procesos nuevos por recorrido y versión, uno por vez. Cada proceso abrió la herramienta desde Inicio, la reabrió cinco veces, calculó y abrió una figura. Se usó Windows, CPython 3.14.10, Qt 6.12.0 fuera de pantalla, ventana solicitada de 1280 × 850 y un hilo de BLAS. La primera apertura incluye el procesamiento de eventos de Qt. Los datos de cálculo incluyen la entrega y el informe disponible para reutilización. El tiempo de figura del enlace incluye preparar la constelación. La memoria es el pico del proceso de escritorio después de las cinco reaperturas. [Perfil de referencia](evidence/navigation-before.json) · [Perfil con cambios](evidence/navigation-after.json)

| Recorrido | Primera apertura, ms | Reapertura, ms | Cálculo y entrega, ms | Primera figura, ms | Pico de memoria al abrir, MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Generador discreto | 746 → 495 | 14,5 → 14,2 | 226 → 252 | 173 → 172 | 316 → 307 |
| Respuesta al escalón | 1048 → 907 | 12,7 → 12,7 | 1605 → 1640 | 144 → 146 | 334 → 325 |
| Enlace digital | 567 → 350 | 8,6 → 8,4 | 88 → 87 | 134 → 155 | 318 → 305 |

Las medianas de primera apertura bajaron entre 13 % y 38 % en los tres casos. El generador y la respuesta al escalón demoraron 26 y 35 ms más en el primer cálculo respectivamente. La primera figura del enlace demoró 20 ms más. El arranque se mantuvo entre 3,7 y 4,0 s en las medianas, con cambios de signo según el recorrido. La respuesta temporal conserva el mayor tiempo de cálculo y entrega de las tres herramientas. Los resultados justifican continuar el perfil del renderizado y la entrega de esa herramienta, y medir los recorridos en Linux antes de generalizar las conclusiones.

Reproducir con `python -B -X utf8 tools/measure_workbench_navigation.py --output work/navigation.json`. La referencia usa el código del escritorio en `641c7a3` y el mismo perfil instrumentado de la comparación. La medición posterior corresponde a `7dfd502` con árbol limpio. Las salidas se contrastaron con `cos(πn/3)` en 65 índices enteros, `1−exp(−t)` en 33 instantes y 160 bits recuperados sin errores para un enlace sin ruido. El recorrido valida que una figura con ejes se pueda abrir desde el comando principal del resultado.

Se ejecutaron dos grupos de regresión locales. El primero cubrió 61 pruebas de navegación, formularios, cursores y enlace digital. El segundo cubrió 54 pruebas de entregas, filtros, reutilización y figuras sobre el código de `7dfd502`. En el enlace se comprobó también el cambio desde una figura abierta a otra que aún no tenía ventana, la conservación del menú de figuras y la exportación. Las pruebas fuera de pantalla acreditan los recorridos automatizados. La calificación oficial de Windows y Linux sigue pendiente para el candidato completo.

## Pantalla de inicio

La entrada de escritorio crea y pinta una ventana de carga antes de importar el entorno científico. Usa el logo de SignalLab, su versión y los colores del tema guardado. La barra señala tres etapas de trabajo completadas, correspondientes a la carga inicial, la construcción del escritorio y su apertura. El escritorio se abre al terminar la construcción. La pantalla se cierra también ante una interrupción de la inicialización y antes de mostrar la recuperación de sesiones.

La prueba `test_desktop_startup` verifica la visibilidad durante la construcción real y la transición al escritorio, junto al cierre en caso de fallo. Se inspeccionó el render local mediante el backend nativo de Windows, con el tema oscuro y el tema claro a un factor de dispositivo simulado de 2. La carga del ejecutable portable antes del comienzo de Python depende de su desempaquetado y sigue precediendo a esta ventana. El empaquetado y la ejecución en Linux se acreditarán en el candidato final.
## Perfil transversal de cálculo y entrega

El banco `tools/audit_workbench_calculations.py` mide la apertura del formulario, el trayecto desde la acción principal hasta el fin de sus trabajadores y la mayor separación entre sucesivas observaciones del bucle de eventos. En la línea base `373001b1033278bda046c624c62e743dea3cbe28` se obtuvieron 102 entregas de 123 rutas con datos iniciales. La mediana fue de 305,59 ms para abrir el formulario, 222,76 ms para cálculo/entrega y 140,54 ms para la mayor separación dentro de cada caso. El percentil 95 de esa última magnitud fue 418,67 ms y el máximo 731,60 ms en Hilbert. Esta medición exploratoria de un caso por ruta incluye acciones síncronas de la interfaz y no constituye una medida aislada del motor ni una comparación estadística de rendimiento entre algoritmos. Sirve para seleccionar perfiles repetibles de cálculo, preparación del informe y gráfica, además de las mediciones de navegación anteriores.

[Resultados individuales y clasificación](OPERATION_VERIFICATION.md#ejecución-inicial-de-las-rutas-de-escritorio) · [Perfil base](evidence/calculations-other-before.json)

### Entrega sin construir figuras ocultas

El perfil de Hilbert atribuyó una parte del bloqueo del escritorio a la preparación del informe y de la figura después de terminar el motor científico. La presentación de fórmulas creaba una figura Matplotlib temporal por expresión; también se preparaba el informe técnico de metadatos aunque no estuviera visible, y se volvía a aplicar HTML cuando las notas de cálculo no habían cambiado. La entrega construía ejes, leyendas, controles y ventanas de gráficos no solicitados.

Se preparan ahora los SVG directamente con los glifos, posiciones y reglas de MathText, conservando la fuente y las dimensiones. Las fórmulas y los datos técnicos de las pestañas ocultas mantienen su texto disponible para el proyecto y la exportación; se aplica el formato cuando se muestran o se exportan con formato. Las figuras de `ResultView` se preparan al solicitarlas desde la acción principal, un selector o la tabla de valores; si ya están abiertas se actualizan. Un nuevo cálculo invalida la preparación del anterior. Los paneles compuestos con superposiciones o anotaciones que necesitan ejes durante la entrega conservan esa preparación, pero no construyen la ventana externa hasta que se pide. Se evita el diseño preliminar de la figura separada al tamaño del antiguo contenedor.

En Windows, CPython 3.14.10 y Qt offscreen, se repitieron tres veces las mismas cinco rutas en un proceso por perfil, con un hilo de BLAS. Se mide por separado la entrega y el acto de abrir/dibujar la figura. La línea base es `b07697bc4bbaa463bc366f1f4281784adb01824c` con cambios sólo en el banco para añadir repeticiones; el perfil posterior registra la huella del parche de implementación. Las medianas, en milisegundos, son:

| Recorrido | Cálculo y entrega antes → después | Mayor separación del bucle de eventos antes → después | Primera figura antes → después | Cálculo + figura antes → después |
| --- | ---: | ---: | ---: | ---: |
| Generar señal | 205,13 → 27,23 | 189,62 → 27,23 | 445,10 → 578,82 | 644,97 → 606,05 |
| Transformación afín | 189,68 → 34,83 | 170,21 → 34,81 | 316,45 → 366,45 | 505,74 → 401,28 |
| Respuesta temporal LTI | 2061,90 → 1937,10 | 332,47 → 67,09 | 349,58 → 401,57 | 2406,09 → 2333,20 |
| DFT | 131,10 → 30,94 | 131,09 → 30,93 | 353,03 → 402,42 | 495,13 → 455,63 |
| Hilbert | 199,15 → 36,20 | 199,15 → 36,19 | 459,17 → 592,76 | 657,57 → 790,12 |

Los resultados y ejes se entregaron en las 15 ejecuciones de cada perfil. En las 15 ejecuciones posteriores, `figure_before_open` registra cero ejes y ninguna ventana externa; la apertura crea los ejes y muestra la figura. Se reduce la demora hasta poder leer y reutilizar el resultado, y especialmente la separación entre observaciones de eventos. Parte del trabajo pasa a la primera apertura del gráfico: esa latencia crece y la mediana conjunta de Hilbert aumentó en este perfil. No se presenta como una aceleración de todos los escenarios. La optimización posterior deberá considerar también el costo de primera apertura y las reaperturas. La muestra exploratoria de tres casos contiene un primer caso frío y no acredita límites estadísticos de producción.

El comando de comparación es `python tools/audit_workbench_calculations.py --route dsp_extensions/hilbert --route basic/dft --route basic/generate --route systems/9 --route time_transform/0 --repeat 3 --open-figure --output work/phase11/delivery-profile.json`. Los perfiles leídos desde sus archivos preservan el estado del código, la configuración de cada caso y las duraciones individuales: [antes](evidence/delivery-profile-before.json), [después](evidence/delivery-profile-after.json).

En el código final de esta tanda aprobaron las cinco pruebas de `test_workbench_transform_reuse` y doce pruebas específicas de interfaz, entrega y gráficos. Se comprueba la misma imagen vectorial de referencia a triple resolución (fracciones, sumatoria, integral y raíz), su retintado sin cambiar la máscara, la exportación antes de abrir el documento, la invalidación de muestras al recalcular, la navegación tabla ⇄ cursores, la gráfica de frecuencia superpuesta, el lugar de raíces, la captura simulada, la carta de Smith y la selección de figuras de comunicaciones. El control estático aprobó en 633 archivos. Se interrumpió un grupo local más amplio sin disponer de su resultado final; no se contabiliza como aprobado. Las pruebas específicas posteriores y el perfil final sí terminaron. No se ejecutó una matriz de publicación.


## Corrección posterior a 2.9.0: repintado de cursores con escala fraccionaria

El diagnóstico de una figura de módulo y fase con 35 desplazamientos del cursor reprodujo la alteración a escala efectiva 0,85. La captura del backing store antes de una actualización completa difería en 4.090 píxeles, aunque el búfer RGBA de Matplotlib era idéntico. La causa era la presentación parcial de QtAgg: las regiones lógicas enteras se convierten a límites de píxeles físicos fraccionarios y cada subimagen se posiciona desde un origen redondeado distinto. No se alteraban los valores de las señales ni el cálculo del cursor.

Se mantiene la restauración localizada de píxeles y el redibujado exclusivo de los marcadores. Con escala efectiva no entera se presenta el raster almacenado desde un único origen de Qt, sin volver a calcular ni redibujar la figura Matplotlib; con escala entera se conservan las regiones de repintado pequeñas. En Windows con Qt offscreen, la comparación después de los desplazamientos y de un repintado completo dio cero píxeles distintos a 75, 85, 90, 100, 125, 150 y 200 %. La regresión automatizada prueba 85, 125 y 100 %, la restauración de la imagen al retirar el cursor, la ausencia de nuevos eventos de dibujo y la optimización para escala entera. Aprobaron cuatro pruebas dirigidas, incluidas las de enganche, tabla y recepción en vivo. La validación física de la pantalla del propietario y la calificación de la siguiente Preview permanecen pendientes.
