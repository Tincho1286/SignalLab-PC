# Auditoría inicial de Biblioteca y ayuda contextual

La base es `e54c843`, documentación del candidato publicado como 2.9.5 Preview. Su matriz acumulativa aprobó en Windows y Linux. El trabajo de Biblioteca continúa en `develop` en la serie 2.9.x. Este inventario abre la revisión científica y editorial de cada entrada. [Calificación anterior](../QUALIFICATION_2.9.5.md).

## Inventario observado

El recorrido abrió los formularios con un perfil aislado y verificó que la ayuda correspondiente se activara en las 199 variantes declaradas. Probó 576 opciones individuales de selectores y desplegó los campos avanzados disponibles en las configuraciones iniciales. La matriz enlaza cada observación con la ruta, la opción o variante que la mostró, el valor inicial observado y el tooltip.

| Área | Rutas | Guías de operación | Rutas con un ejemplo cargable |
| --- | ---: | ---: | ---: |
| Señales | 26 | 15 | 0 |
| Sistemas | 9 | 3 | 2 |
| Filtros | 13 | 18 | 2 |
| Fourier y espectros | 20 | 33 | 3 |
| Muestreo | 10 | 11 | 4 |
| Transformadas | 7 | 13 | 7 |
| Métodos numéricos | 7 | 47 | 7 |
| Señales aleatorias | 11 | 17 | 6 |
| Comunicaciones | 15 | 22 | 4 |
| RF y microondas | 3 | 16 | 2 |
| Ingeniería experimental | 4 | 4 | 0 |
| **Total** | **125** | **199** | **37** |

La Biblioteca contiene 263 artículos de guía, teoría, referencia y ejercicios. Entre las guías hay 48 para bloques de Flujos y una para la hoja CAS. El inventario de Flujos extrae las opciones, valores iniciales y variantes anidadas desde el esquema que usa el editor. Registra 892 filas entre campos, contenedores opcionales y grupos repetibles. La configuración de fuentes físicas y visores requiere además observar sus editores específicos. El inventario CAS enumera 179 nombres registrados, incluidos alias, junto con sus plantillas, formas de uso y constantes. Las ayudas de operadores y de configuración de la hoja se revisan por separado. [Matriz de trazabilidad inicial](evidence/initial-traceability.json).

## Parámetros y ayuda contextual

De 6.452 apariciones de campos, 3.183 no muestran tooltip y 91 no exponen un nombre que el recorrido pueda resolver. Las apariciones se repiten entre variantes y opciones. En 5.565 no hay coincidencia literal con una etiqueta de la tabla de la guía mostrada. Algunas están explicadas en el cuerpo del artículo, en otra guía o bajo un nombre distinto. La matriz conserva ambas observaciones para verificar caso por caso y asignar un identificador estable al campo. Las variantes anidadas, los editores modales y los controles que aparecen después del cálculo necesitan recorridos adicionales.

- En DFT, **Fórmula** carece de tooltip en la vista inicial y **Muestras de la señal** no tiene una fila con ese nombre en la tabla. La documentación tiene que diferenciar cómo se carga la secuencia, qué tramo recibe la ventana y qué parte afecta la referencia de fase.
- La operación **Definir una red** en RF muestra **Operación** sin tooltip inicial. Las dimensiones y el tipo de matriz dependen de la representación y el número de puertos. La ayuda del selector necesita explicar esas dependencias antes de mostrar los campos particulares.
- **Canal**, **Antena** y **Formato I/Q** ya se mencionan en la ayuda SDR. La documentación distingue varias rutas de adquisición. Falta cotejar cada control condicionado con la tabla activa y con los ajustes efectivos que informa cada controlador.
- El editor CAS tiene plantillas por familia y una referencia de argumentos. De los nombres inventariados, 104 carecen de una ficha de argumentos con su nombre exacto. Parte de ellos son alias. Hay que verificar la aceptación de cada forma con el motor, incluidos los atajos que el buscador de plantillas reconoce.

## Desarrollo científico, ejemplos y figuras

Las 199 variantes declaran procedimiento, lectura de resultados, validez y texto de ejemplo. La declaración no acredita que el ejemplo se pueda cargar ni ejecutar con todos sus datos. Sólo 37 rutas enlazan un ejemplo directamente cargable. La validación de cada caso debe asociar la configuración, el resultado esperado y un oráculo adecuado. En Flujos se conservan los estudios integrados existentes y sus archivos reproducibles como punto de partida.

El inventario renderizó 353 figuras. Entre ellas hay 106 con el título «Recorrido de esta herramienta» y 60 con «Qué representa cada muestra». La revisión visual tiene que identificar qué recurso explica el caso concreto y qué recurso sirve sólo como orientación general. Las figuras cargan desde el artículo cuando se abre. La página de operación muestra muchas de ellas en un grupo al final del método. En las guías nuevas se ubicarán junto al concepto que ilustran y con la configuración del caso. La comprobación de enlaces internos no encontró destinos ausentes. Queda por verificar el destino y la pertinencia de las referencias externas.

## Rendimiento y precarga

El perfil de referencia usa Windows, Qt offscreen y tres procesos independientes con las mismas preferencias. Medianas con los módulos de escritorio ya importados antes de construir la ventana.

| Medición | Tiempo |
| --- | ---: |
| Construir y mostrar el escritorio | 879 ms |
| Primera apertura de DFT desde recientes | 783 ms |
| Abrir la Biblioteca | 189 ms |
| Abrir la guía de análisis LTI | 83 ms |
| Abrir la referencia de argumentos CAS | 62 ms |
| Buscar «retardo» | 18 ms |

Se medirá el costo adicional de preparar las herramientas recientes y la ganancia en su primera apertura comprobando la identidad de la página y su vista. Una página preparada no debe convertirse en un documento abierto ni figurar como borrador de sesión. La recuperación debe conservar el proceso de validación de proyectos. La Biblioteca conserva la carga bajo demanda. [Medición de referencia](evidence/windows-performance-before.json).

## Reproducción

```text
python -B -X utf8 tools/audit_workbench_ux.py --output work/library-296/baseline-workbench.json --operations work/library-296/baseline-operations.json
python -B -X utf8 tools/audit_library.py --forms work/library-296/baseline-workbench.json --output work/library-296/library-audit.json --render-figures
python -B -X utf8 tools/measure_library.py --output work/library-296/library-perf-baseline.json
```

La matriz registra por separado la revisión editorial pendiente, la existencia de texto y las observaciones de interfaz. La aceptación exige el cotejo científico, editorial y visual de las guías, el inventario de campos completo y una matriz de distribución posterior sobre un candidato limpio.
