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
