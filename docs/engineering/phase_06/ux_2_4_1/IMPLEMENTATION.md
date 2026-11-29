# Cambios y verificación de la interfaz

| Hallazgo | Cambio | Evidencia local |
| --- | --- | --- |
| UX-01, UX-08 | F1 selecciona la ayuda de la operación en RF, comunicaciones, estimación, experimentos estadísticos, AR/MA/ARMA, ventanas y Bessel. La guía incluye condiciones de validez, interpretación, ejemplo y referencias. | El recorrido usa los selectores de cada guía y comprueba que la operación activa coincide con el identificador documentado. |
| UX-02 | Comunicaciones digitales y Estadística y estimación tienen categorías propias. Los artículos siguen apuntando a las rutas existentes. La búsqueda de RF incluye parámetros S, VNA, Touchstone y matriz. | Catálogo de la biblioteca, búsqueda y acceso por F1 cubiertos en las pruebas de navegación. |
| UX-03, UX-07 | Las opciones avanzadas se pliegan en RF, comunicaciones, Wiener, filtrado adaptativo y experimentos. La operación activa sigue determinando qué campos son pertinentes y el plegado conserva sus valores. | Inventario de campos iniciales y desplegados. Pruebas de escritorio con ejecución y resultados. |
| UX-04 | La definición usa la grilla matricial compartida. Las referencias, frecuencias y dimensiones se identifican en el formulario. El modo de convertir tiene parámetros propios. Se guardan la selección y el borrador de cada matriz. | Pega desde portapapeles, entradas complejas, errores de frecuencia y coeficientes, cálculo, reúso y restauración de matrices. |
| UX-05, UX-10 | Smith usa un solo marcador de lectura. Reflexión y VSWR abren con el dominio real de las curvas. Ruido y distorsión ofrecen gráficos. La etiqueta RF cabe en la barra lateral. | Pruebas de límites de ejes y medidas independientes, gráficos de ruido y dispositivos, navegación compacta. |
| UX-06 | Los ejemplos de la biblioteca cargan datos de demostración y solicitan confirmación si la herramienta ya tiene un documento abierto. El cálculo se inicia con la acción habitual. | Verificación de que cargar un ejemplo no publica resultados. Las pruebas ejecutan los ejemplos desde su herramienta. |
| UX-09 | Las matrices señalan la frecuencia o celda que requiere corrección. La entrada inválida en un campo avanzado abre su sección. Los errores de recursos, tiempo, acceso y cálculo se distinguen de los errores de datos. | Pruebas de datos incorrectos y recuperación. El diagnóstico técnico de cálculo conserva el tipo y el detalle de la causa. |

## Ejemplos con resultados comprobables

| Ejemplo | Oráculo |
| --- | --- |
| Red S de dos puertos | S₂₁ = 0,8 y S₁₂ = 0,02 a 100 MHz. Se verifica la asignación fila/columna. |
| Adaptación de cuarto de onda | La sección presenta una impedancia de √(50·100) Ω y VSWR = 1 en 1 GHz. |
| Enlace QPSK sin ruido | Se recuperan cuatro símbolos. La observación coincide con la constelación transmitida en el orden de la trama. |
| Canal con dos trayectorias | La entrada impulsiva recupera los taps h[0] = 1 y h[4] = 0,25. |
| Cadena de Markov alternante | La matriz de transición produce exactamente 0, 1, 0, 1, 0, 1 desde estado inicial cero. |
| Estimación gaussiana | El promedio de 1 y 3 es 2 y su varianza teórica es 0,5 con ruidos independientes de varianza unitaria. |
| Identificación con LMS | La recurrencia escalar del error parte de 2 y divide por dos a cada paso. El coeficiente al cuarto paso es 1,875. |

Referencias técnicas de los modelos y las convenciones. [Steer · Parámetros de dispersión](https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Fundamentals_of_Microwave_and_RF_Design_%28Steer%29/07%3A_Microwave_Network_Analysis/7.03%3A_Scattering_Parameters) · [Tse y Viswanath · Canal inalámbrico](https://web.stanford.edu/~dntse/Chapters_PDF/Fundamentals_Wireless_Communication_chapter2.pdf) · [MIT · Comunicaciones digitales](https://ocw.mit.edu/courses/6-450-principles-of-digital-communication-i-fall-2009/pages/lecture-notes/) · [Widrow et al. · Filtrado adaptativo](https://isl.stanford.edu/people/widrow/papers/j1975adaptivenoise.pdf)

El recorrido local y las capturas constituyen evidencia funcional de los formularios. La calificación oficial de Windows y Linux corresponde al candidato limpio que se publique con sus comprobantes.

## Recorrido local

Se abrieron las 109 rutas públicas y CAS con Qt Windows. La auditoría visitó 434 opciones visibles desde la configuración inicial y 86 configuraciones con guía específica, todas alcanzables. En 37 rutas se activa una guía contextual desde el estado inicial. Los módulos históricos mantienen su artículo base y sus guías de campo. Se agregaron contextos para las convenciones de Laplace y Z, los dos dominios del filtro definido en frecuencia y las dos formas de especificar una conversión de tasa. [Inventario revisado](evidence/after.json) · [Capturas revisadas](evidence/after) · [Cobertura de ayuda](HELP_COVERAGE.md)

En «Definir una red» se inspeccionó cómo queda la grilla en la primera pantalla. La corrección colocó Puertos y Frecuencia sobre la tabla. El selector de matriz aparece al cargar una segunda frecuencia y la impedancia de referencia sigue disponible en los datos de definición. [Formulario inicial](evidence/before/rf-network.png) · [Formulario revisado](evidence/after/rf-network.png)

Las 62 pruebas de matrices, ejemplos de la biblioteca, espacio de trabajo y gráficos pasaron localmente. También se verificó el acceso histórico a los ejemplos, el reúso de transformadas y las rutas de estimación y experimentos. La revisión estática recorrió 454 archivos Python. [Pruebas de escritorio de RF](../../../../tests/test_rf_workbench.py) · [Pruebas de ejemplos](../../../../tests/test_guided_examples.py)
