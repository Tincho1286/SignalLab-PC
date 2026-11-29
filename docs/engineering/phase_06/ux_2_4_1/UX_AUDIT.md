# Auditoría inicial de usabilidad

La línea base de trabajo es `caf068cbeb76800b59c6f05d0d7777f6812c1366` con los cambios locales de la revisión de 2.4.0 identificados en el inventario. La publicación original deriva de `1eb462e`. El recorrido usa el Workbench de Windows, un perfil temporal y la configuración de entrada seleccionada desde la interfaz. Se inspeccionaron los contratos en Python y los contenidos de la biblioteca en JSON. [Inventario funcional](evidence/before.json) · [Entrega anterior](../PHASE_06_CLOSEOUT.md)

## Cobertura de observación

Se abrieron las nueve áreas, 54 documentos por problema, las 109 rutas públicas y CAS. Se activaron 450 opciones de los selectores de entrada presentes en la configuración de partida. El inventario registra los campos visibles, la ayuda de campo, el nombre de cada variante elegida y las pestañas de resultado. Se cuenta cada control visible o entrada de tabla una sola vez. El recorrido cambia un selector por vez y preserva su valor anterior. Las combinaciones científicas de entradas se contrastan con las suites y demostradores acumulados.

| Área | Rutas previstas y abiertas | Opciones observadas | Formulario inicial más ocupado |
| --- | ---: | ---: | --- |
| Señales | 26 | 41 | Transformación temporal afín, 8 controles |
| Sistemas | 8 | 31 | Simulación en espacio de estados, 12 |
| Filtros | 13 | 76 | FIR por bandas, 9 |
| Fourier | 20 | 61 | Zoom FFT, 12 |
| Muestreo | 9 | 23 | Cuantización, 10 |
| Laplace y Z | 4 | 2 | Ecuación en diferencias, 5 |
| Aleatorias | 11 | 122 | AR/MA/ARMA, 14 |
| Comunicaciones | 15 | 78 | Barridos, 24 |
| RF y microondas | 3 | 16 | Presupuesto de enlace, 13 |

Las rutas públicas tienen artículos y guías de campo. Se observaron siete contextos al abrir F1 en el estado inicial. El mismo texto de diseño analógico se usa en Bessel por orden y por bandas. Los once ejemplos de la biblioteca actual se concentran en ecuaciones, sistemas y transformadas. [F1 y contexto](../../../../signallab_pc/guide_context.py) · [Catálogo de ayudas](../../../../signallab_pc/library_catalog.py)

## Hallazgos y trazabilidad inicial

| ID | Prioridad | Hallazgo observado | Causa y corrección propuesta |
| --- | --- | --- | --- |
| UX-01 | Alta | Las 16 variantes observadas en RF y las 78 opciones de comunicaciones carecen de contexto específico en F1. En Bessel por orden aparece una instrucción de bordes y tolerancias. | El despachador de `configured_guide` contempla unos pocos dominios. Extender los contextos con los selectores reales y conectar cada variante con su teoría y resultados. |
| UX-02 | Alta | La biblioteca de comunicaciones y estimación ubica varios temas bajo fundamentos o categorías deducidas del título. | La categoría responde a una lista histórica y a palabras sueltas. Asignar familias científicas explícitas y mantener identificadores, búsquedas y accesos anteriores. |
| UX-03 | Alta | Enlace y barridos exponen 19 y 24 campos de entrada al empezar. Una misma grilla mezcla la señal, el pulso, el ruido y las decisiones de sincronización. | Los formularios comparten datos mediante `_link_fields`, con una sola superficie. Introducir un control común de opciones avanzadas y preservar las reglas que muestran los campos según el método. |
| UX-04 | Alta | La edición de redes de la Preview publicada exigía una lista de coeficientes y otra de frecuencias. La corrección local carga matrices por frecuencia, con una referencia escalar o por puerto. | Se infirió la forma por la longitud del texto. Consolidar el editor matricial, conservar la selección y los borradores, contextualizar S, Z, Y y ABCD y verificar pega, errores y reúso. |
| UX-05 | Alta | La carta de Smith activaba cursores para la grilla. Reflexión, VSWR y otras curvas aparecían sobre el intervalo inicial de Matplotlib. Ruido y dispositivos tenían el lanzador de figuras deshabilitado. | La grilla entraba en la detección de trazas, la curva adaptativa carecía de límites de partida y no existían vistas de ruido y productos. Los cambios locales introducen un marcador de Smith, límites desde las muestras y nuevas figuras. Retener la evidencia y comprobar el recorrido publicado. |
| UX-06 | Alta | El ejemplo de biblioteca abre su herramienta y escribe entradas aunque exista un borrador. El catálogo tampoco ofrece ejemplos como redes, adaptación, canal, estimación o filtrado adaptativo. | `apply_example` carga directamente y el registro actual está orientado a expresiones. Ampliar los ejemplos en datos y proteger los borradores antes de aplicar la configuración. |
| UX-07 | Media | Monte Carlo y filtrado adaptativo exponen semilla, precisión, parámetros de estimador y validación junto a entradas principales. En ARMA figuran hasta 14 controles. | Los paneles ajustan la visibilidad por modelo con reglas locales. Mantener visibles las hipótesis esenciales y desplegar configuración reproducible con un patrón común. |
| UX-08 | Media | Distintas rutas informan de manera desigual la unidad, el origen de un valor y el significado de un resultado indefinido. La ayuda de RF agrupa redes, terminaciones y conversiones en cuatro explicaciones de campo. | Las vistas tienen modelos de presentación diferentes. Añadir unidades y alcance científicos en el punto de lectura, enlazar con la documentación pertinente y conservar las magnitudes calculadas. |
| UX-09 | Media | Los errores señalan el editor en herramientas que usan `FieldError`. Algunas rutas recientes capturan toda excepción y muestran una advertencia del diálogo sin recuperar el contexto del formulario. | Extender las reglas de `validation` a los casos de entrada, dominio científico, recursos y errores internos. Mantener diagnóstico técnico. |
| UX-10 | Media | La barra de navegación cortaba el nombre de RF y podía ocultar herramientas en ventanas bajas. El estado local acorta la etiqueta y calcula el ancho con la métrica del estilo. | La barra fijaba un ancho y deshabilitaba el desplazamiento en parte del rango de alturas. Conservar el nombre accesible completo y comprobar la navegación compacta. |

## Reproducción y evidencia visual

```text
python -B -X utf8 tools/audit_workbench_ux.py --output work/ux241/before.json --screenshots work/ux241/before
```

La ejecución inicial usó el backend Qt Windows con la ventana fuera de pantalla. La evidencia visual es diagnóstica. La calificación usa la matriz acumulada del candidato. Las capturas cubren redes multipuerto, líneas, ruido en cascada, enlace digital, fading y filtrado adaptativo. [Capturas de partida](evidence/before)
