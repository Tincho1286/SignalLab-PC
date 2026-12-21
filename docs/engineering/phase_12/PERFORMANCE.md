# Rendimiento y recursos

[Fase 12](README.md) · [Compatibilidad de proyectos](PERSISTENCE.md)

## Paso del CAS a cálculo numérico

Al cargar una respuesta y volver a usarla en un cálculo, el proceso aislado repetía la conversión. Incluso una expresión escalar cargaba los motores de resolución de matrices, filtros y estadística. La conversión escalar ahora carga únicamente sus dependencias y la primera validación sigue ejecutándose en un proceso cancelable.

El proceso que solicita la conversión conserva hasta 32 pares de solicitud y respuesta, con un máximo de 64 KiB por par. El límite de 2 MiB corresponde a los datos serializados. El contenedor, las copias temporales y la memoria del proceso aislado se contabilizan aparte. Las entradas más antiguas por uso se descartan primero. La clave incluye la expresión, el destino, las restricciones de dominio, la información de procedencia que usa la conversión y el presupuesto de memoria. Una respuesta recuperada se decodifica de nuevo para que las matrices y las condiciones sean independientes. El cálculo de destino y la verificación de los registros del proyecto se repiten en cada uso.

Medición local de Windows con CPython 3.14.10 y un hilo de BLAS y OMP. Se midió la primera conversión de cada respuesta y la mediana de las tres repeticiones en el mismo proceso. La creación de la celda y la ejecución del cálculo de destino quedan fuera del tiempo medido.

| Entrada | Fase 11 primera (ms) | Fase 12 primera (ms) | Fase 11 repetida (ms) | Fase 12 repetida (ms) |
| --- | ---: | ---: | ---: | ---: |
| x² + 1 | 2.875,20 | 1.866,49 | 2.893,18 | 0,064 |
| Matriz [[2, 1], [0, 3]] | 2.741,54 | 2.344,86 | 2.808,73 | 0,097 |
| 1/(x − 2) | Rechazada | 1.854,02 | Sin medición | 0,073 |

Para comparar, ejecutar el mismo archivo `tools/profile_cas_conversion.py` con `--common` desde la raíz de cada revisión, usando la ruta absoluta del archivo de Fase 12. La revisión histórica es `fc82e6404cb778bd4eaca04dea4cb3571b52d995`. Sin esa opción se comprueba también la exclusión de x = 2 y se evalúa la función a ambos lados. La versión histórica rechazó esa condición de dominio. Hubo otras tareas activas durante la comparación. Los valores son observaciones de este equipo, sin garantía de latencia en otros sistemas.

## Conversión CIC con entrada I2Q14

Se midió la cadena completa de cálculo con 16.384 valores reales de distribución normal de media cero y desviación 0,5, generados por `np.random.default_rng(9)`. Se usaron 48 kHz, factor 4, tres etapas, retardo diferencial 1, fase 1, normalización activa, redondeo al par más cercano y bloques de 1.024 entradas. Se conservó el mismo código de salida y se registró una muestra saturada en ambas direcciones.

| Operación | Referencia `45120a0` | Entrada por bloques |
| --- | ---: | ---: |
| Decimación | 138,1 ms | 26,0 ms |
| Interpolación | 232,0 ms | 71,2 ms |

Mediana de tres llamadas a `process_rates` después de una de calentamiento. Windows ejecutaba la campaña integral en otro árbol de trabajo. Las huellas de salida coincidieron con la referencia. Estas mediciones incluyen la elaboración del informe y no incluyen la presentación gráfica.

## Cambio de tasa por bloques

Antes de esta revisión, cada muestra de salida requería una llamada a NumPy desde Python. El nuevo recorrido agrupa las salidas que comparten coeficientes y opera sobre vistas solapadas. Para ciclos de 12 fases distintas o más, procesa juntas varias fases con una zona de trabajo acotada. La elección depende de la relación entre tasas y se mantiene al cambiar el tamaño de bloque. La conversión de frecuencia digital en vivo y las cadenas de cambio de tasa usan el mismo cálculo.

Medianas locales en Windows, en milisegundos por bloque complejo, con una ejecución de calentamiento y siete mediciones. La referencia es `a1859e3`. Se ejecutaba otra campaña de pruebas en la misma máquina. Son mediciones del núcleo de cálculo y no miden el rendimiento de un receptor físico, el transporte de datos ni el gráfico.

| L/M | Entradas | Antes | Después |
| --- | ---: | ---: | ---: |
| 3/2 | 32.768 | 137,240 | 3,176 |
| 1/4 | 32.768 | 24,988 | 1,581 |
| 2/3 | 1.024 | 2,214 | 0,353 |
| 160/147 | 1.024 | 3,596 | 0,677 |
| 147/160 | 256 | 1,062 | 0,410 |
| 3/2 | 16 | 0,243 | 0,295 |

En bloques muy pequeños, preparar las vistas puede costar más que la reducción del tiempo de cálculo. La prueba de 16 entradas conserva esa regresión de 52 µs. Los resultados de redondeo pueden variar respecto al algoritmo anterior. La comprobación de particiones exige igualdad de muestras entre bloques del nuevo algoritmo.

```python
from statistics import median
from time import perf_counter
import numpy as np
from signallab_pc.multirate_stream import PolyphasePlan, filter_block

for up, down, n in [(3,2,32768),(1,4,32768),(2,3,1024),(160,147,1024),(147,160,256),(3,2,16)]:
    plan = PolyphasePlan.antialias(up, down, phase=down-1)
    x = np.random.default_rng(4).standard_normal(n) + 1j*np.arange(n)/n
    output = filter_block(plan, x, final=True)
    times = []
    for _ in range(7):
        start = perf_counter()
        output = filter_block(plan, x, final=True)
        times.append((perf_counter()-start)*1000)
    print(up, down, n, len(output.values), output.products, median(times))
```

La [verificación del flujo](STREAMING.md) incluye el historial, la fase de salida, el costo matemático y la recuperación tras una cancelación.

## Cursores y cambios de componente

Para reproducir el ensayo en Windows, configurá `PYTHONPATH` con la raíz del proyecto y `tools`, `QT_QPA_PLATFORM=offscreen` y un hilo para OpenBLAS y OpenMP. Ejecutá `python tools/profile_channel_interaction.py`. La prueba representa la misma exponencial compleja de un millón de muestras en cuatro ejes enlazados. Verifica las lecturas originales y el intervalo ampliado al cambiar entre parte imaginaria, módulo y parte real.

Sobre el código de referencia `3666d4b`, cien consultas de posición fraccionaria en un eje entero tardaron 235,61 ms. La búsqueda promovía el eje completo a coma flotante. El pico temporal medido con tracemalloc era de 8 000 824 bytes. Con búsqueda binaria sobre los índices originales, la misma secuencia tardó 3,64 ms con un pico de 272 bytes. La medición cubre la consulta del dato y excluye el dibujo del cursor.

El selector reutiliza ejes y trazas en vistas temporales. La preparación de los tres cambios de componente bajó de 148–162 a 22–43 ms por cambio en vista completa y de 225–253 a 8–15 ms con zoom. En otra pasada con dibujo explícito, rasterizar los cuatro ejes llevó 122–176 ms en vista completa y 90–98 ms con zoom. El dibujo sigue superando el objetivo de 100 ms en la vista completa. Estos intervalos corresponden a tres operaciones por vista, sin medir el compositor del escritorio ni la latencia percibida.

Una comprobación local adicional utilizó dos canales reales de 543 743 muestras a 48 kHz importados desde MATLAB. El cambio de componente tardó 6,82–13,19 ms y la rasterización 79,40–89,95 ms en vista completa. Con zoom fueron 2,87–4,77 ms y 59,30–65,46 ms respectivamente. El archivo original queda fuera del repositorio.

### Latencia con la ventana de canales abierta

La función `measure_window` del mismo script abre la ventana, espera a que se estabilice y alterna parte imaginaria, módulo y parte real durante cuatro ciclos. Mide desde el cambio del selector hasta el último evento de dibujo de cada operación. Comprueba el valor original de cada canal en la muestra 500 012. Cada uno de los doce cambios produjo un solo evento de dibujo en ambas variantes.

Se compararon los módulos de dibujo de `d65f589` con la optimización por columnas sobre Windows 11 Home, Ryzen 5 4500U, CPython 3.14.10, NumPy 2.5.0, Matplotlib 3.11.2 y PySide6 6.12.1. Qt funcionó en modo offscreen a 100 dpi. Se usaron las mismas dimensiones, señales, controles y número de hilos en ambas pasadas.

| Señales y lienzo | Mediana anterior | Mediana nueva | Percentil 95 nuevo | Máximo nuevo |
|---|---:|---:|---:|---:|
| MAT local de dos canales, 780 × 578 | 69,54 ms | 56,75 ms | 61,18 ms | 62,26 ms |
| Cuatro paneles de un millón de muestras, 766 × 728 | 144,33 ms | 94,76 ms | 96,64 ms | 96,70 ms |

La vista temporal agrupa los trazos verticales que ocupan la misma columna de pantalla y conserva los extremos a ambos lados del cero. Las columnas vacías siguen transparentes. Al ampliar hasta distinguir muestras individuales se recupera el trazado habitual. Los gráficos superpuestos, las exportaciones y los grosores fuera de 1 a 1,5 píxeles conservan el dibujo de Matplotlib. Las vistas intercaladas de datos complejos calculan mínimos y máximos por bloques para limitar las copias.

La medición excluye la apertura inicial y la presentación del sistema operativo. El resultado de estos dos ensayos no garantiza la misma latencia con otros tamaños, escalas DPI, equipos o números de canales. La prueba aislada de cuatro ejes a 1000 × 800 aún registró 115 ms de dibujo en el primer cambio.

### Figuras en áreas de trabajo de poca altura

En la prueba de Clarke a 683 × 360, abrir los controles reducía el lienzo de 244 a 44 píxeles en las distribuciones de envolvente y fase, y a 31 píxeles en autocorrelación y PSD Doppler. Matplotlib advertía que los ejes se habían quedado sin espacio. El límite de la ventana se respetaba aun cuando los gráficos eran ilegibles.

La ventana de figuras mantiene el encabezado fuera del desplazamiento. El resto del contenido puede desplazarse cuando la barra y la tabla no caben junto al gráfico. La altura del lienzo anterior deja de condicionar la altura solicitada al volver a abrir los controles. La comprobación local con Qt offscreen registró al menos 236 píxeles de lienzo al desplegarlos. La prueba `test_clarke_report_and_figures_fit_the_short_work_area` verifica también la altura útil de ambos ejes, el acceso a la lectura inferior y la vuelta al inicio al cerrar los controles. Queda pendiente la inspección visual en escritorios reales.

## Ensayo aislado de canales

Con el entorno de desarrollo activo, ejecutá `python tools/profile_channel_stress.py --output medicion.jsonl` desde la raíz. Elegí un archivo nuevo. El controlador registra la revisión, las dependencias y el estado del árbol. Inicia un proceso por combinación de 1, 2, 4 y 8 canales con ocho longitudes entre mil y veinte millones de muestras. Cada proceso elimina sus datos temporales al finalizar.

Cada caso utiliza los primeros canales de una colección determinista. Incluye dos tonos DTMF, una copia retrasada 17 muestras con ganancia 0,75, ruido real, una exponencial I/Q, un barrido de frecuencia, impulsos de amplitud extrema, un tono con componente continua y ruido complejo independiente. Se interrumpe una importación NPY, se vuelve a importar, se aplica una ganancia de −0,5 y se registra el lote. Se comparan todas las muestras originales y calculadas, incluso después de recuperar el proyecto SLPROJ. La exportación SLBIN de los originales se vuelve a leer y se verifica por separado.

La admisión inicial reutiliza la estimación del lector. El ensayo combinado prevé ocho arreglos complejos por canal y reserva un margen de disco de 1 GiB. Un rechazo por este margen es una decisión preventiva del ensayo. No representa un límite rígido de la aplicación ni una operación completada.

La duración de cada acción se mide en segundos. El tiempo transcurrido incluye la entrega a Qt. Durante las acciones en segundo plano se registra la pausa máxima entre eventos de un temporizador de 10 ms. En el registro y el dibujo síncrono se informa la duración completa de la llamada en el hilo de interfaz. Qt se ejecuta fuera de pantalla. La memoria residente inicial, máxima y final se mide en bytes e incluye bibliotecas del proceso. La diferencia entre pico y valor final no mide por sí sola fugas de memoria.

### Resultados del ensayo de canales en Windows

Mediciones sobre un Ryzen 5 4500U en Windows 11 con Python 3.14.10, NumPy 2.5.0, SciPy 1.18.0, Matplotlib 3.11.2 y PySide6 6.12.1. Se usó un hilo para BLAS y Qt fuera de pantalla. Cada combinación se midió una vez por revisión. Las cifras comparan ejecuciones locales y pueden variar con la carga del equipo.

Las dos series completas tuvieron los mismos 26 casos admitidos. Cada serie procesó 109 821 145 muestras sumando los canales de todos los casos admitidos. En todos ellos se canceló una lectura y se completó el reintento. Las muestras se recuperaron sin diferencias en la selección y en el proyecto. Los tres rechazos del lector fueron 10 millones × 8, 20 millones × 4 y 20 millones × 8. El presupuesto adicional del ensayo descartó 5 millones × 8, 10 millones × 4 y 20 millones × 2. Esos seis casos quedan sin validar de extremo a extremo.

| Muestras por canal | Canales | Dibujo inicial (ms) | Trazado adaptativo (ms) | Con distribución reutilizable (ms) |
|---:|---:|---:|---:|---:|
| 1 000 | 1 | 196 | 177 | 135 |
| 10 000 | 8 | 2255 | 713 | 505 |
| 543 743 | 2 | 368 | 276 | 231 |
| 1 000 000 | 8 | 1700 | 1052 | 930 |
| 20 000 000 | 1 | 722 | 572 | 520 |

La mediana del tiempo de dibujo entre los 26 perfiles pasó de 599 a 390 ms. Los picos de memoria residente de cada serie fueron 1,998 y 2,015 GB respectivamente. Durante las acciones en segundo plano, la mayor separación observada entre eventos del temporizador pasó de 36,16 a 33,33 ms. El dibujo síncrono todavía supera los 100 ms. El tercer ensayo cubre solo las cinco filas de la tabla. Queda pendiente medir navegación y respuesta durante el dibujo en escritorios físicos.

[Serie inicial de baf9084](evidence/channel-stress-baf9084.jsonl) · [Serie de 1385715](evidence/channel-stress-1385715.jsonl) · [Cinco perfiles de 0d907bb](evidence/channel-layout-0d907bb.jsonl)

### Hallazgos y regresiones

- **GRA-12-01 · Alta · 1385715.** En `signal_plot.py`, 10 000 muestras por canal provocaban más trabajo que 100 000 por el umbral fijo de 12 000. El trazado usa ahora el ancho en píxeles y agrupa los tallos con separadores. Se evita volver a buscar extremos si se conserva el intervalo visible. El zoom que sale del registro deja el eje vacío y recupera los extremos al volver. `test_dense_stems` contrasta máximos, mínimos adyacentes, lectura exacta de muestras omitidas en pantalla, zoom inverso y SVG. Pasaron 77 pruebas de gráficos e instrumentos en Windows.
- **GRA-12-02 · Media · 0d907bb.** El cálculo general de márgenes se repetía en cada dibujo y los títulos largos podían salirse del panel. `channel_map_layout.py` y `channel_plot.py` reutilizan la geometría de los paneles temporales y ajustan los títulos al ancho, conservando el nombre original. `test_channel_figures` comprueba cuatro títulos extensos, unidades, ejes vinculados e independientes y exportación. Pasaron 78 pruebas de gráficos y canales.
- **REC-12-01 · Media · 6182944.** El rechazo de 5 millones × 8 indicaba más RAM libre de la que se solicitaba sin explicar la fracción utilizable. `resources.py` muestra la estimación y el presupuesto aplicable. `execution.py` aclara cuándo esperar a que termine otra tarea puede liberar suficiente reserva. `test_math_resource_envelope` verifica límites de un byte y reservas simultáneas. Pasaron 27 pruebas de recursos e importación. Los registros originales de las series conservan el mensaje anterior.

## Guardado y apertura de sesiones

El escritor JSON de 2.9.10 convertía todas las muestras del proyecto en listas de pares complejos antes de escribir. La indentación agregaba bytes al archivo y trabajo al intérprete. El escritor actual serializa bloques de hasta 8.192 muestras y conserva los campos y las versiones de los formatos de proyecto y sesión. Al terminar el archivo temporal, sincroniza su contenido y sustituye el destino. Una cancelación antes del reemplazo descarta el temporal y conserva el archivo anterior.

El perfil usó dos señales complejas de 262.144 muestras cada una, con una semilla fija para los valores. Cada lectura y cada escritura corrió en un proceso independiente en el mismo equipo con Windows 11 y Python 3.14.10. Se hicieron tres repeticiones por operación. La carga parte de un archivo recién escrito y comprueba todas las muestras, los índices y el reloj. El pico de memoria residente incluye Python, las bibliotecas y los datos del proceso. [Mediciones de 2.9.10](evidence/storage-2.9.10.json) · [Mediciones con escritura por bloques](evidence/storage-phase12.json)

| Operación | Tiempo mediano en 2.9.10 | Tiempo mediano en Fase 12 | Pico residente mediano en 2.9.10 | Pico residente mediano en Fase 12 |
| --- | ---: | ---: | ---: | ---: |
| Guardar JSON | 3,214 s | 0,830 s | 185,9 MiB | 114,7 MiB |
| Abrir JSON | 0,795 s | 0,647 s | 236,4 MiB | 208,1 MiB |
| Guardar `.slproj` | 0,100 s | 0,074 s | 114,7 MiB | 115,2 MiB |
| Abrir `.slproj` | 0,040 s | 0,040 s | 117,6 MiB | 117,1 MiB |

El JSON pasó de 50,63 a 20,63 MiB en ese perfil. El binario conservó 8,00 MiB y sigue siendo el mismo formato, con dos componentes de 64 bits por muestra. La diferencia de tiempo entre corridas del binario sirve como referencia de variación de la medición. El tamaño relativo de los dos archivos depende de los valores. El lector JSON sigue materializando el documento completo.

La lectura de 2.9.10 abrió también un JSON guardado con el escritor de Fase 12 y recuperó la misma ejecución de Flujos y la misma hoja CAS. La suite comprobó una exportación con múltiples bloques, ceros con signo, una componente subnormal y dependencias preservadas. También interrumpió una escritura con muestras ya volcadas al temporal y verificó que el destino anterior se mantuviera legible. Pasaron 58 pruebas focalizadas de sesiones, archivos, CAS y Flujos.

## Arranque, navegación y Biblioteca

El perfil de la primera apertura de Biblioteca identificó la normalización de texto de búsqueda como el costo principal. El índice normaliza títulos, términos y cuerpos de 871 artículos. La búsqueda conserva la misma normalización Unicode y omite la comprobación individual de caracteres combinantes en los tramos ASCII. Al pasar de una búsqueda a un artículo específico, el selector cambia el tipo y borra el filtro en una sola actualización. El escritorio dibuja únicamente el artículo solicitado.

Las vistas previas de fórmulas ahora calculan y dibujan el contenido cuando están visibles. La prueba cambia de la entrada por lista a la entrada por fórmula y verifica la primera presentación. También edita la fórmula con la vista desactivada y verifica que se dibuje la nueva expresión una sola vez al reactivarla.

Se midieron tres procesos nuevos por revisión, alternando el candidato de Fase 11, el punto anterior a la corrección y el nuevo código. Se usó el mismo equipo con Windows 11, Python 3.14.10, Qt offscreen y una ventana efectiva de 1.462 × 850. El tiempo de arranque en frío se mide desde el inicio del perfil, antes de importar Qt, hasta que la ventana procesa sus primeros eventos. El perfil comprueba que al iniciar se haya creado únicamente el catálogo de herramientas. [Muestras y huellas](evidence/desktop-performance.json)

| Operación | Fase 11 | Antes de la corrección | Fase 12 |
| --- | ---: | ---: | ---: |
| Arranque en frío | 6.903 ms | 6.491 ms | 5.950 ms |
| Construcción de la ventana después de importar el escritorio | 1.212 ms | 1.279 ms | 902 ms |
| Primera apertura de DFT | 950 ms | 934 ms | 788 ms |
| Reapertura de DFT | 19,45 ms | 16,51 ms | 19,88 ms |
| Primera apertura de Biblioteca | 555 ms | 547 ms | 335 ms |
| Salto de búsqueda a una guía | 95,33 ms | 78,34 ms | 68,22 ms |
| Búsqueda de referencia | 17,72 ms | 16,01 ms | 21,49 ms |

La apertura de Biblioteca fue más rápida en las tres repeticiones frente a las dos referencias. La búsqueda de referencia conservó su resultado y fue más lenta en este perfil. Los tiempos de arranque y de primera apertura de DFT variaron entre corridas. El pico de memoria residente al arrancar estuvo alrededor de 297 MiB en las tres revisiones.

El recorrido completo a 1.546 × 850 confirmó la creación bajo demanda y la reutilización de las 125 herramientas. En esa pasada la mediana de primera apertura subió de 445,06 a 487,52 ms y la de reapertura de 36,78 a 38,57 ms. Pasaron 28 pruebas de arranque, navegación, entrada de fórmulas y Biblioteca en Windows con Qt offscreen.

Respuesta temporal registró la mayor diferencia individual de la pasada completa. Se aisló esa ruta en tres procesos nuevos por revisión con una ventana compacta de 796 × 796. Las medianas de primera apertura fueron 2,283 s antes del cambio y 2,257 s después. La prueba contrastó las muestras con la solución analítica de un escalón de primer orden y verificó la primera figura. La medición compacta caracteriza la ruta por separado. La diferencia del recorrido completo queda abierta para una repetición a la misma geometría.

## Repetir la medición

Ejecutá el perfil con el entorno de Python fijado por el proyecto. El argumento `--source` permite usar un directorio con las fuentes de la versión de referencia. El informe conserva las huellas de los módulos de persistencia efectivamente usados.

```text
python -B -X utf8 tools/measure_session_storage.py --output work/session-storage.json
python -B -X utf8 tools/measure_session_storage.py --source RUTA_A_LAS_FUENTES_2_9_10 --output work/session-storage-2.9.10.json
```

El perfil de escritorio admite una pasada corta para DFT y Biblioteca y un recorrido de las 125 herramientas. Para repetir la referencia histórica, exportá el paquete `signallab_pc` del SHA indicado en la evidencia a un directorio temporal. El perfil verifica la ubicación del paquete Python importado por cada proceso.

```text
python -B -X utf8 tools/measure_library.py --focus --trials 3 --output work/desktop-focus.json
python -B -X utf8 tools/measure_library.py --trials 1 --output work/desktop-catalog.json
python -B -X utf8 tools/measure_library.py --trial --focus --source RUTA_A_LAS_FUENTES
python -B -X utf8 tools/measure_workbench_navigation.py --trial temporal
```

Queda pendiente repetir los perfiles en Linux y completar las mediciones acumulativas del candidato para cálculo, figuras, Flujos y SDR.

### Síntesis por lotes de la STFT

Prueba local en Windows con Ryzen 5 4500U, un hilo para OpenBLAS y OpenMP y una señal sintética exp(0,1 j n) de 543743 muestras. Se usó Hann periódica, relleno en ambos extremos y longitud FFT igual a la ventana. Se midió exclusivamente la síntesis con perf_counter tras calcular la matriz.

| Ventana | Salto | Ventanas | Base 54e5832 | Por lotes | Error absoluto máximo |
|---|---|---|---|---|---|
| 128 | 16 | 33985 | 1,214 s | 0,297 s | 6,48 × 10⁻¹⁶ |
| 2048 | 1024 | 532 | 0,059 s | 0,053 s | 1,02 × 10⁻¹⁵ |

Son mediciones individuales. La mejora se concentra en los registros con muchas ventanas cortas. Cada lote reúne hasta 512 ventanas y 65536 coeficientes, salvo que una única FFT supere ese tamaño. Para niveles extremos se alinea la escala de las contribuciones superpuestas antes de normalizar. La prueba con amplitudes de 10⁻²⁵⁰ y 10²⁵⁰ corresponde a ventanas independientes. Dentro de una misma FFT sigue rigiendo la precisión de los coeficientes complejos.

### Tamaño útil de las figuras independientes

Al pasar de 549 a 550 píxeles lógicos de ancho, los cuatro botones del encabezado recuperaban simultáneamente sus textos. En una figura de 360 píxeles de alto con el título «Respuesta en frecuencia del sistema en lazo cerrado», el área disponible para el contenido bajaba de 284 a 169 píxeles. El encabezado ahora mide cada botón con el tema activo y da prioridad al texto de «Representación». El título ocupa una línea y puede leerse completo en la ayuda emergente y mediante el nombre accesible. En el mismo escenario se midieron 307 píxeles de alto a los anchos de 549, 550 y 683.

El ensayo de geometría en Windows con Qt fuera de pantalla cubrió los diez temas, ocho anchos de ventana (360, 390, 549, 550, 600, 683, 780 y 1200) y cinco escalas simuladas (85, 100, 125, 150 y 200 %). Las 400 combinaciones conservaron los botones dentro del encabezado, con espacio para su contenido. La comprobación en escritorios físicos sigue pendiente.

En el análisis de polos y ceros, la fila de coordenadas exigía 349 píxeles en el ensayo con Segoe UI. A 390 píxeles el rótulo y el selector siguen juntos. A 320 y 275 píxeles el rótulo se mantiene entero y el selector pasa debajo. Al reemplazar un selector, las acciones anteriores quedan inactivas aunque su menú siga abierto.

Pasaron 28 pruebas en Windows con la carpeta tests en PYTHONPATH y QT_QPA_PLATFORM=offscreen mediante `python -m unittest test_figure_representations test_channel_figures test_workbench_appearance test_workbench_result_presentation`. La prueba integrada detectó que la configuración general de formularios volvía a dividir el rótulo al abrir la herramienta. Ahora respeta los rótulos declarados de una sola línea.

## Recursos al abrir y cerrar Flujos en vivo

En Windows con Qt fuera de pantalla se abrió cinco veces el ejemplo de tono filtrado y se cerró el visor antes de recibir muestras. Tras procesar las eliminaciones diferidas y ejecutar el recolector, las referencias débiles al diálogo, el panel, la vista, el lienzo y la figura habían caducado en los cinco ciclos.

Al simular tres fallos consecutivos en la aplicación de ajustes del receptor, el constructor retenía uno, dos y tres diálogos ocultos. La cantidad total de widgets subía a 833, 1480 y 2127. El visor ahora incorpora el panel al diálogo antes de aplicar los ajustes y programa la eliminación del diálogo incluso si falla ese paso. En las mismas tres repeticiones quedaron cero diálogos y 186 widgets cada vez. Estos recuentos miden objetos de Qt. No cuantifican la memoria física liberada por el sistema operativo.

Las pruebas de regresión verifican la destrucción de los controles, la conservación del borrador y la reapertura después de un error. También comprueban que cerrar antes del primer evento impide iniciar la recepción. El selector de representación registra su actualización como ranura de Qt para que la destrucción de controles no invoque un método inexistente.

Pasaron 76 pruebas en 31,814 s con `python -m unittest test_workflow_builder test_live_workflow test_sdr_desktop.SdrDesktopTests.test_flow_start_opens_each_connected_visualizer_and_stop_keeps_project_unchanged test_figure_representations`. No se usó radio física.

Con `-Wdefault` y sin importar SignalLab se reprodujeron el aviso de atributo obsoleto al mostrar la barra de Matplotlib y el aviso del recolector al finalizar Python con el backend Qt. El diagnóstico de cierre identificó una propiedad de Qt asociada a `ColorButton.get_color` del editor de Matplotlib. Los avisos siguen visibles y se deben reevaluar al actualizar las dependencias.
