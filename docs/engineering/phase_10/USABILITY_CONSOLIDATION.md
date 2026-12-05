# Consolidación de Flujos, interfaz y Biblioteca

[← Fase 10](README.md)

## Inventario inicial

La línea de partida es `9d3a5d0`, después de la publicación 2.8.7. El inventario se obtiene de los menús, las estaciones de navegación, los artículos y los contratos de Flujos.

| Área | Evidencia inicial | Seguimiento |
| --- | --- | --- |
| Herramientas | Las 125 rutas activas de cálculo tienen una estación y un artículo asociado. El CAS es accesible por su propio documento. | Falta recorrer cada operación y verificar campos, gráficos, resultados y transferencias en su contexto real. |
| Biblioteca | 59 rutas tienen guías por operación y 23 enlazan un ejemplo de herramienta. Las guías generales tienen niveles diferentes de detalle matemático, parámetros y ejemplos. | Se empezó por la cadena FIR, DFT y procesamiento en vivo. Queda comprobar y completar las demás áreas y variantes. |
| Flujos | 36 operaciones comparten el motor de Python, CLI y escritorio. El buscador lateral y el selector modal filtraban de forma diferente. El inspector podía aceptar conexiones que el lienzo rechazaba. | Se usa un solo catálogo y una validación común. El cálculo mantiene los contratos de cada motor. |
| Reutilización | Un filtro guardado entraba al constructor como registro auxiliar. Para llegar desde H(ω) al filtrado en vivo era necesario elegir el impulso y preparar el bloque manualmente. | El resultado de H(ω) abre el diseño FIR por ventana. Desde un FIR o IIR causal se puede crear el bloque conectado al sistema del proyecto. |

## Recorridos incorporados

- El catálogo y el selector comparten búsqueda por términos y modos de ejecución. Se puede buscar «Welch potencia» para encontrar PSD o «pasabajos» para localizar diseño FIR.
- El lienzo y el inspector consultan los mismos contratos de entrada. Si las señales y sistemas ya se conocen, la comprobación incluye los datos que usa el plan finito, como el reloj del filtro. El constructor identifica el bloque con el aviso y permite enfocarlo.
- El enlace desde filtros por tramos usa la respuesta H(ω) calculada. El diseñador obtiene solo el tramo de h[n] que necesita la ventana y conserva la relación de procedencia con el resultado de origen. Los filtros preparados por ventana y los diseños FIR e IIR causales se pueden aplicar desde el mismo menú.
- La Biblioteca agrega guías para siete bloques con sus entradas, fórmulas, límites y ejemplos. **F1** abre la guía específica del bloque cuando está disponible. **Volver al diagrama** recupera el constructor de la sesión actual.
- El ejemplo **De un circuito RC a un espectro discreto** combina diseño analógico, discretización, procesamiento por bloques, DFT y medición. Para RC=T/2, la bilineal da H(z)=(1+z⁻¹)/2. La referencia de prueba usa la recurrencia de dos coeficientes y una DFT independiente. [Definición](../../../signallab_pc/assets/library/workflows/rc-filter-spectrum.json)

## Resultados del proyecto como entradas

Los puertos del diagrama ofrecen **Cargar resultado del proyecto** desde el inspector y desde el menú contextual. El buscador usa las descripciones de los registros y el contrato de entrada del motor para filtrar por tipo. Al conectar, valida el conjunto de entradas disponibles antes de aplicar el cambio. Si reemplaza un resultado en una entrada externa exclusiva, mantiene el nodo y sustituye su registro. Si la entrada está compartida, crea otra conexión para conservar las demás ramas. El proyecto conserva los datos originales.

En sentido inverso, **Usar… en → Flujos** lista los bloques consumidores y el puerto que admite el resultado. Permite, por ejemplo, abrir un espectro en DFT inversa, usar una red verificada en una cascada o recuperar una señal I/Q de un experimento de comunicaciones. Una señal temporal con Fs también se puede reproducir en vivo. Una orden de transferencia describe el uso del dato y el cálculo se realiza en su modo correspondiente.

El catálogo actual tiene 36 operaciones. Cada una cuenta con guía desde **F1**, organizada por cálculo, ecuaciones, parámetros, procedimiento, lectura, ejemplo y condiciones. Las referencias se eligieron por disciplina y los ejemplos incluyen casos con soluciones cerradas y estudios reproducibles. Los motores que aún carecen de adaptador y los resultados que no tienen un puerto de entrada compatible no aparecen como destinos ejecutables. [Guías de los bloques](../../../signallab_pc/assets/library/workflow-blocks.json)

## Primera pasada sobre los formularios de escritorio

Se montaron las 125 rutas activas con el backend Qt fuera de pantalla en Windows, en una sesión aislada y sin ejecutar cálculos. Se midió el ancho de la ventana y de las entradas iniciales a tres tamaños. Los cambios dan más ancho a los formularios extensos sin ocultar el resultado, separan la edición de coeficientes de los controles de la tabla y reducen etiquetas de controles con el detalle disponible en sus ayudas.

| Tamaño de ventana | Rutas con desplazamiento horizontal al inicio, antes → después | Rutas con un editor por debajo de 62 píxeles lógicos, antes → después |
| --- | ---: | ---: |
| 1366 × 768 | 19 → 0 | 4 → 0 |
| 900 × 640 | 0 → 0 | 0 → 0 |
| 650 × 540 | 35 → 32 | 0 → 0 |

Los formularios compactos a 650 × 540 todavía requieren revisión de distribución, en especial al expandir opciones. Esta medición cubre el montaje y los controles de entrada de la operación inicial de cada ruta. Las variantes, las figuras e informes después de calcular, y la inspección física de DPI requieren evidencia aparte.

## Prueba de recepción en Windows

Se usó el RTL2832U conectado por USB y el entorno de controladores del instalador, con el código de desarrollo y el controlador aislado. Las dos corridas se sintonizaron a 100 MHz con Fs de 2,4 MS/s. Se conservaron métricas agregadas.

| Cadena | Muestras aceptadas | Resultado observado |
| --- | ---: | --- |
| RTL-SDR → FIR Hann de 31 coeficientes desde H(ω) → DFT de 1024 bins | 2.400.000 | Error absoluto máximo de 1,94 × 10⁻¹⁷ en la ventana temporal comparada y 5,94 × 10⁻¹⁵ en la DFT, frente a suma de Fourier, convolución y FFT independientes. |
| RTL-SDR → diseño FIR Hann de 63 coeficientes dentro del diagrama → DFT de 1024 bins | 14.400.000 | Se alcanzaron las muestras pedidas para seis segundos nominales. Se recibió la DFT de salida en modo monitor. |

Se registraron cero pérdidas conocidas o desconocidas y cero desbordamientos en ambas corridas. En la segunda tampoco hubo rechazos de cola. El receptor quedó cerrado al terminar. La evidencia corresponde a este equipo, tasa, sistema operativo y duración. El expediente de calificación física sigue separado.

## Validación pendiente de la consolidación

Completar los recorridos restantes del constructor y auditar formularios, gráficos e informes por área, incluyendo navegación con teclado y pantallas reducidas. Ampliar las guías por variantes y sus ejemplos con oráculos comprobables. El candidato de la próxima Preview se califica en Windows y Linux tras completar esas revisiones.
