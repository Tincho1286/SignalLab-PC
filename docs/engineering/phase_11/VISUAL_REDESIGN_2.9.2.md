# Renovación del escritorio científico · 2.9.2 Preview

## Alcance y control de cambios

Fase 11 — Scientific Usability & Performance. Línea de partida: `ef89bab` (2.9.1 Preview y entrega de informes como primera vista). No se modifican algoritmos, convenciones, esquemas de proyecto ni controladores SDR. `develop` es el único destino de los cambios; `main` y la LTS quedan fuera del alcance.

## WP00 · Auditoría de partida

Revisión del catálogo, la navegación, los formularios, las acciones y la presentación de resultados. La auditoría de montaje y selectores ejecutada sobre la línea de partida registró **125 rutas, 576 alternativas de selector, 199 guías y 75 contextos iniciales**. A 1280 × 850 efectivos, la mediana de primera apertura recorriendo el catálogo fue 408,5 ms; el pico de memoria de ese recorrido fue 1 428 852 736 bytes. No apareció desplazamiento horizontal inicial en ese tamaño. Esta observación no certifica el cálculo de cada variante.

Se descartó una primera toma offscreen: Qt en Windows había usado un escritorio virtual de 800 × 800 y no había cargado ninguna fuente. La revisión reproducible registra la geometría efectiva e instala en el entorno de medición las fuentes del sistema ya presentes. No se incorpora ninguna fuente a la distribución ni se presentan las capturas como prueba de monitor físico.

### Hallazgos y decisiones de diseño

| Componente | Problema observado | Decisión de implementación |
| --- | --- | --- |
| Navegación lateral | Iconos con texto debajo, celdas altas y navegación vertical difícil de escanear. | Navegador de escritorio en filas horizontales, disciplina activa inequívoca, modo sólo iconos cuando el ancho no permite una columna rotulada. |
| Inicio y catálogo | Cabecera tipo tarjeta con ilustración, botones repetidos y cuadrícula dominante; el contenido científico ocupa el segundo plano. | Directorio de herramientas compacto, búsqueda y accesos recientes en la misma jerarquía; títulos, descripciones breves y secciones sin protagonistas decorativos. |
| Documentos y cabecera | La pestaña identifica un documento y el título se repite a gran escala; el selector de operación parece otro panel independiente. | Barra de comandos técnica y cinta de configuración más baja; títulos, área y variante reconocibles en una misma composición. |
| Formularios | Altura mínima universal de 34 px, etiquetas apiladas incluso cuando una entrada escalar cabe a su lado, grandes márgenes en cada superficie. | Control escalar compacto, adaptación por contenido y ancho real, fórmulas, matrices, ayudas y editores complejos conservan todo el ancho; opciones avanzadas no pierden semántica ni accesibilidad. |
| Resultados | Superficies de tarjeta redondeadas y acciones que convierten la cabecera en otra capa visual. | Superficie de trabajo rectilínea con comandos localizados, selector de vistas coherente e informe como primera vista tras calcular; figura independiente y tablas accesibles sin recalcular. |
| Estilos | Reglas base y complementarias comparten selectores con geometrías contradictorias. | Métricas de escritorio centralizadas y tokens de tema existentes; los estados semánticos prevalecen sobre el acento ornamental. |
| CAS | El editor y la hoja funcionan, pero la jerarquía entre entrada, salida, navegación y estado puede leerse como formularios separados. | Hoja técnica con entrada claramente delimitada, referencias y estados legibles, controles de comandos e historial integrados. |
| Flujos / SDR / proyecto | Los componentes especializados heredan el estilo táctil y necesitan contexto visual para sus modos de trabajo. | Paneles, barras de comandos, catálogo de bloques, puertos y estados en la misma gramática visual; conservar contratos y seguridad. |
| Figuras | Ventana independiente, controles e inspector existentes; secciones de alto contraste y márgenes consumen altura útil. | Cabecera y barra de herramientas compactas, gráfico protagonista y banda de lecturas estable; mantener precisión, cursores y renderizado diferido. |

### Referencias de interacción (no diseños reproducidos)

- [MATLAB — Desktop Layout](https://www.mathworks.com/help/matlab/matlab_env/overview-of-new-desktop-layout.html): paneles que se activan bajo demanda, figuras y búsqueda global accesibles desde el escritorio.
- [GNU Radio Companion — Guided Tutorial](https://wiki.gnuradio.org/index.php/GNURadioCompanion): catálogo de bloques, conexiones por puertos y propiedades contextuales de cada nodo.
- [Wolfram — Using a Notebook Interface](https://reference.wolfram.com/language/tutorial/UsingANotebookInterface.html): relación visual explícita entre entradas, salidas y texto de una hoja de cálculo.

Se aplican estos patrones a los componentes existentes de SignalLab, sin reproducir sus interfaces ni añadir motores.

### Línea de base de rendimiento

La comparación válida utiliza tres ejecuciones por carga en Windows, Qt offscreen, 1280 × 850 efectivos, fuentes del sistema, OpenBLAS/OMP con un hilo y el mismo protocolo reproducible (`SIGNALLAB_VISUAL_PROFILE=1 python tools/measure_workbench_navigation.py`). Los tiempos son métricas comparativas locales, no tiempos garantizados para toda máquina.

| Caso | Inicio (ms) | Primera apertura (ms) | Reapertura (ms) | Cálculo (ms) | Mayor hueco UI (ms) | Primera figura (ms) | Pico final RAM (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Generar señal | 6895.5 | 775.5 | 21.5 | 124.9 | 88.0 | 424.1 | 329.7 |
| Respuesta temporal | 7703.1 | 1657.4 | 29.8 | 3024.3 | 192.9 | 351.2 | 350.6 |
| Enlace digital | 6658.0 | 440.9 | 12.2 | 117.2 | 52.3 | 180.0 | 326.8 |

### Inventario visual reproducible

[`visual-before`](evidence/2.9.2/visual-before/) contiene el inventario por operación, los perfiles de rendimiento y la geometría de las 125 rutas en los dos temas. Cada ejecución también generó 20 capturas; se conservan las representativas de inicio, formulario, FIR, informe, figura, CAS, catálogo de proyecto, Biblioteca, Flujos y SDR.

En ambos temas: altura mediana útil del formulario 492 px; 68,95 % de controles escalares iniciales completamente visibles; altura mediana de dichos controles 34 px; recorrido de desplazamiento vertical mediano 138 px; cero desplazamientos horizontales en esta resolución. Trece rutas presentan candidatos a etiquetas limitadas (medición conservadora de geometría, no diagnóstico automático de recorte). Es particularmente necesario reducir la altura de los formularios largos de simulación de estados y filtrado adaptativo.

![Inicio antes](evidence/2.9.2/visual-before/navy/home.png)

![Formulario antes](evidence/2.9.2/visual-before/navy/basic-generate.png)

## WP01 · Dirección del sistema visual

Gramática técnica de escritorio: bordes finos y radios discretos, capas de fondo próximas entre sí, texto principal de alta legibilidad, única acción primaria por operación, color temático sólo para selección y significado científico. Diseño responsive por espacio disponible y naturaleza del control, no por tipos de cálculo. Conservar tipografía matemática vectorial, tablas numéricas monoespaciadas y librería de símbolos propia. Los temas oscuro y claro conservan la misma geometría y semántica de estados.

## Implementación en el escritorio

| Paquete | Cambio | Comprobación |
| --- | --- | --- |
| WP01 Sistema visual | Métricas comunes para controles, paneles, espaciado y separadores. Contraste de foco, selección, error y deshabilitado con los tokens de cada tema. | Capturas y geometría en oscuro y claro. Pruebas de temas, selectores y ventanas angostas. |
| WP02 Entorno principal | Barra de comandos más baja, título alineado con su disciplina, resultados activos en el estado inferior y menú de documentos abiertos. | Abrir, cambiar, cerrar y restaurar documentos conserva el borrador y la variante. |
| WP03 Navegación | Catálogo por disciplina, filas laterales rotuladas en escritorio ancho, iconos con nombre accesible en modo compacto, favoritos y búsqueda global. | Inventario de las entradas públicas y pruebas de navegación y ayuda contextual. |
| WP04 Formularios | Filas escalares alineadas, editores de matrices y coeficientes a ancho completo, celdas de interpolación con altura proporcional y controles avanzados en su sección. | Comparación geométrica y validación por método. Las filas conservan sus widgets, condiciones, valores y destinos de foco. |
| WP05 Resultados | Informe como vista inicial tras calcular. Orden de presentación que sitúa el informe antes de vistas auxiliares, con las acciones de gráfico, reutilización y exportación encima del contenido. | Pruebas de recálculo desde Valores, respuesta MIMO, realizaciones aleatorias y gráfico algebraico solicitado. |
| WP06 Figuras | Cabecera y separadores más bajos, controles e inspector con los mismos estados visuales del escritorio. | Figuras abiertas con ejes, cambio de tema con datos y escala conservados, cursores, zoom y tablas de lecturas. |
| WP07 CAS | Entradas identificadas por `In [n]`, resultados por `rN`, separación visual entre celdas, historial junto al estado y errores destacados. | Evaluación exacta, aproximaciones, navegación de referencias, exportación y persistencia de la hoja. |
| WP08 Áreas especializadas | Bandejas de bloques y propiedades junto al lienzo, nodos con cabecera y puertos diferenciados, catálogo de proyecto y secciones de fuente y adquisición SDR. | Flujos finitos y en vivo, sesiones históricas, ruta virtual SDR y cancelación, registros y procedencia. |
| WP09 Interacción | Foco visible, acceso por teclado a los documentos y controles, acciones contextuales y recuperación del foco al navegar. | Pruebas de teclado, recuperación de errores, cancelación y ajuste de paneles. |
| WP10 Arquitectura | Secciones de catálogo creadas al abrir la disciplina y conservadas para la siguiente visita. Se reutilizan el selector de variantes, los widgets científicos y la entrega de informes. | Perfil de procesos nuevos, reapertura, cálculo y primera figura con los mismos datos de referencia. |
| WP11 Validación | Inventario por ruta, controles de interfaz y regresiones, pruebas integrales y calificación de los paquetes y el actualizador. | Evidencia local y Quality Gate del candidato en Windows y Linux. |

### Hallazgos durante la implementación

La primera distribución en dos columnas comprimía las notas de los coeficientes y el cuadro de interpolación. Los editores compuestos pasaron a filas de ancho completo. Las etiquetas con texto envuelto recuperaron su altura por contenido. En las opciones de FIR y SDR, los nombres cortos permiten leer el modo activo en el ancho normal del panel. La auditoría verifica por separado el desplazamiento horizontal y la geometría efectiva de cada campo, ya que una barra de desplazamiento oculta podía enmascarar un recorte.

## Comparación visual

Se inspeccionaron las 125 rutas a 1280 × 850 en cada tema. Las mediciones y capturas representativas se conservan en [visual-after](evidence/2.9.2/visual-after/).

| Medida del formulario inicial | 2.9.1 de referencia | 2.9.2 candidata, claro y oscuro |
| --- | ---: | ---: |
| Campos escalares completamente visibles | 473 de 686 (69,0 %) | 644 de 686 (93,9 %) |
| Altura mediana útil | 492 px | 601 px |
| Altura mediana de controles escalares | 34 px | 28 px |
| Desplazamiento vertical mediano | 138 px | 0 px |
| Rutas con desplazamiento horizontal | 0 | 0 |
| Rutas con indicios geométricos de etiquetas recortadas | 13 | 0 |

![Inicio de 2.9.2 con tema oscuro](evidence/2.9.2/visual-after/navy/home.png)

![Informe de una señal con tema claro](evidence/2.9.2/visual-after/light/calculated-report.png)

## Recorridos y regresiones locales

La ejecución de 123 rutas sin instrumentos entregó resultados en 102 formularios iniciales y abrió 84 figuras. Los 21 rechazos de entrada inicial correspondieron a campos o registros requeridos. Se completaron esos recorridos con guías y ejemplos, incluida la cascada multirrata y el muestreo pasabanda. La unión de ejecuciones entregó resultados en las 123 rutas. Aprobaron las 197 configuraciones de guía de ese conjunto después de corregir dos supuestos del banco de auditoría sobre el panel Fourier y de preparar la realización FIR para la guía de tasa racional. Las otras dos rutas se controlan con adquisición virtual SDR e instrumento simulado en la suite. [Ejecuciones registradas](evidence/2.9.2/operation-execution.json).

Las 88 pruebas dirigidas del candidato cubrieron navegación, formularios, informe inicial, gráficos desde resultados, sesiones, Biblioteca y métodos numéricos. El control estático examinó 637 archivos Python. Una pasada integral local sobre una revisión intermedia se interrumpió cuando las capturas detectaron el ajuste pendiente de las filas de interpolación. La calificación integral corresponde al SHA de la matriz de distribución.

## Rendimiento del candidato

Medianas de tres procesos nuevos por caso mediante el mismo perfil de la línea de base. La memoria es el pico total de cada proceso. El mayor hueco de interfaz se midió entre pulsos de Qt durante el cálculo y la entrega del resultado. [Datos de las nueve ejecuciones](evidence/2.9.2/visual-after/navigation.json).

| Caso | Inicio (ms) | Primera apertura (ms) | Reapertura (ms) | Cálculo (ms) | Mayor hueco UI (ms) | Primera figura (ms) | Pico final RAM (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Generar señal | 4150,4 | 511,7 | 14,7 | 72,2 | 53,5 | 326,3 | 326,2 |
| Respuesta temporal | 4114,9 | 964,4 | 18,7 | 1522,6 | 114,2 | 210,0 | 345,8 |
| Enlace digital | 4086,3 | 401,1 | 11,0 | 105,3 | 52,1 | 164,3 | 323,4 |

Los tres recorridos locales mantuvieron o mejoraron los tiempos observados y la memoria de pico. Las diferencias incluyen la variación de la máquina entre series de mediciones. Los perfiles de la matriz vuelven a comprobar arranque, navegación, entrega científica y primera figura en cada plataforma.

## Estado de calificación

El inventario, los perfiles y los recorridos locales corresponden al candidato publicado como 2.9.2 Preview. La matriz de Windows y Linux aprobó 2.364 pruebas por plataforma sobre el mismo SHA. El informe de calificación reúne el resultado de la matriz, las coberturas y las huellas de los paquetes. [Calificación 2.9.2](QUALIFICATION_2.9.2.md).
