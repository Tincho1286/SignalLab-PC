# Canales de un proyecto

[Consultar la compatibilidad de cada herramienta](CHANNEL_COMPATIBILITY.md)

## Práctica de dos canales DTMF

Abrí **Resultados → Administrador de canales → Ejemplo DTMF**. El ejemplo crea un archivo MAT temporal. El primer canal suma dos tonos de 697 y 1209 Hz. El segundo contiene la misma suma con amplitud multiplicada por 0,75 y un desplazamiento circular de 17 muestras hacia la derecha. Las últimas 17 muestras del original aparecen al inicio de la salida. Este detalle explica la discontinuidad en el primer milisegundo.

1. **Inspección.** En el importador MATLAB buscá la matriz de 543 743 filas por dos columnas. Usá **Ver primeras muestras del intervalo** para inspeccionar valores.
2. **Variables.** Elegí `x` como señal y **Muestras × canales** como orientación. Cada columna representa una señal completa.
3. **Reloj.** Seleccioná `t` como eje e interpretalo en segundos. La separación de 1/48 000 s entre muestras corresponde a 48 kHz. El registro empieza en cero y su duración nominal es 11,328 s.
4. **Selección.** Elegí **Secuencia discreta**, **Todos los canales** e **Importar selección**. También podés importar el ejemplo como señal continua muestreada para observar el eje en segundos. Para seguir con la DFT y la comparación usá las secuencias discretas.
5. **Tiempo.** Marcá **Ver** en las dos filas. Superponé las señales y ampliá los primeros 5 ms. El canal de salida alcanza una amplitud menor.
6. **FFT.** Marcá **Procesar** en ambas señales originales. Elegí **DFT centrada** y pulsá **Procesar**. Para pasar del eje angular a Hz usá $f=48000\,\omega/(2\pi)$. Los picos positivos de la DFT completa quedan en 697,035 y 1209,042 Hz. Sus reflejos negativos se deben a que las muestras son reales.
7. **Espectrograma.** Con los originales marcados, elegí **STFT y espectrogramas → DTMF**. A 48 kHz la ventana Hann de 4096 muestras cubre 85,33 ms y avanza 480 muestras (10 ms). En el análisis individual dejá vacíos los tres campos avanzados para que se aplique el perfil.
8. **Frecuencias.** En un mismo instante buscá las dos franjas horizontales. La FFT evalúa frecuencias separadas por 11,71875 Hz. Los tonos de 697 y 1209 Hz alcanzan sus máximos cerca de 691,41 y 1207,03 Hz. El encuadre automático conserva los coeficientes originales. Para explorar todo el espectro usá **Escala vertical → Ajustar rango → Rango completo**.
9. **Correlación.** Elegí **Comparar con referencia** y seleccioná el canal 1 como X. El máximo de la correlación normalizada se ubica en +17 muestras, es decir, unos 0,354 ms de retraso de Y.
10. **Niveles.** Dividí el valor eficaz de Y por el de X. La relación debe ser 0,75. La relación de potencias medias es su cuadrado, 0,5625.
11. **Exportación.** Dejá marcados en **Procesar** solo los dos originales y elegí **Exportar → Canales marcados**. Guardá un lote SLBIN e importalo en un proyecto vacío para comparar los valores.
12. **Recuperación.** Guardá el proyecto completo en SLPROJ antes de cerrarlo. Al abrirlo nuevamente, comprobá los informes y ambos mapas.

![Señales superpuestas, espectro de la ventana central y retardo del ejemplo DTMF](dtmf.png)

Los valores indicados corresponden al ejemplo generado. Para una captura propia, revisá los tonos por intervalos y medí la relación entre canales sin presuponer que uno es una copia retardada del otro.

## Editar registros sincronizados

Marcá **Procesar** en las secuencias discretas que quieras editar. Tienen que compartir índices y reloj. Elegí la operación en **Procesar marcados** y pulsá **Procesar**. Cada salida queda vinculada con su registro original. Si un canal falla, se descarta todo el lote.

| Operación | Parámetros | Resultado |
|---|---|---|
| Desplazar en muestras | Retardo entero k. Usá un valor negativo para adelantar. | $y[n]=x[n-k]$. Con k = 3, la muestra de índice −2 pasa al índice 1. Se conserva el instante de n = 0. |
| Reflejar respecto de n = 0 | Sin parámetros | $y[n]=x[-n]$. Si los índices iban de −2 a 1, ahora van de −1 a 2 y las muestras aparecen en orden inverso. |
| Ajustar amplitud | Ganancia a y suma b, reales o complejas. | $y[n]=a x[n]+b$. Con a = 1/2 y b = 0, todas las amplitudes se reducen a la mitad y se conserva la relación entre canales. |

Para sumar un valor distinto de cero, elegí canales con las mismas unidades de amplitud. Si el registro proviene de un instrumento, la salida ajustada conserva la frecuencia de muestreo y pierde la referencia de escala completa y la calibración de potencia originales. Para medir la potencia recibida usá el registro sin editar.

Abrí **Resultados → Administrador de canales**. Cada fila representa un registro. Las dos casillas de la izquierda son independientes.

| Procesar | Ver | Uso |
|---|---|---|
| Sí | Sí | Calcular y dibujar la señal. |
| Sí | No | Procesar el registro sin agregar otra curva. |
| No | Sí | Mantener el original a la vista mientras procesás una copia. |
| No | No | Conservar el registro para usarlo después. |

Al seleccionar una fila podés consultar el historial, cambiar el color, renombrarla o enviarla a otra herramienta. El nombre se guarda en el proyecto. Los datos originales permanecen disponibles. Para un gráfico XY, marcá **Ver** en dos filas. La primera ocupa el eje horizontal. Si necesitás comparar niveles, superponé los canales o activá la misma escala vertical en los paneles vinculados.

## Compartir una selección de canales

**Exportar → Canal actual** guarda la señal de la fila activa. Para compartir varias señales, marcá **Procesar** en cada una y elegí **Exportar → Canales marcados**. La columna **Ver** solo controla la visualización.

El título de la ventana de guardado indica cuántos registros de origen acompañan a las señales elegidas. Por ejemplo, si dos salidas derivan de una misma entrada, el archivo incluye las dos salidas y una sola copia de la entrada. Revisá ese recuento antes de compartir los datos. La entrada queda desmarcada y oculta en la copia. El proyecto de trabajo conserva su selección y sigue pendiente de guardado si tenía cambios.

| Formato | Cuándo elegirlo |
| --- | --- |
| SLPROJ | Para abrir la selección como proyecto o recuperar algunos de sus canales. |
| JSON | Para inspeccionar los registros e intercambiarlos en texto. Los archivos grandes pueden requerir más memoria. |
| SLBIN multicanal | Para intercambiar los datos binarios y su historial entre versiones con soporte para lotes SLBIN 2. El lector de señales individuales anterior solo admite SLBIN 1. |

Al importar señales, revisá nombres, cantidades de muestras, orígenes, pasos y unidades. Podés cambiar las marcas antes de confirmar. El administrador conserva el orden del catálogo y las referencias entre resultados. Los canales pueden tener relojes distintos. La importación no los remuestrea ni los alinea. En una herramienta con una sola entrada elegí la fila que querés usar. Para conservar la procedencia en el proyecto, hacé la importación desde Resultados.

## Importar audio y matrices

Desde la importación de señales del proyecto, elegí un archivo WAV o NPY. La numeración de las muestras y los canales del diálogo empieza en 1. En **Canales** escribí **Todos** o una lista como `3,1` para importar primero el tercero y después el primero. Una herramienta con una sola entrada pide elegir un único canal.

En un archivo WAV cada trama contiene una muestra de cada canal. El reloj procede del archivo. Se aceptan RIFF de un bloque de audio con PCM de 8, 16, 24 o 32 bits y flotante IEEE de 32 o 64 bits. Los enteros conservan las cuentas PCM. Para 8 bits se resta 128, de manera que el silencio quede en cero. Los datos flotantes conservan su nivel incluso si superan la unidad. Ningún formato se normaliza por el pico del archivo. Antes de comparar grabaciones de distinta profundidad, convertí a una escala común.

Para una matriz NPY de 48 000 filas y 2 columnas con audio estéreo elegí **Muestras × canales**. Si cada fila es una señal, elegí **Canales × muestras**. La matriz conserva la parte imaginaria y su orden de almacenamiento. El formato NPY por sí solo no define un reloj. Indicá Fs en Hz si conocés la tasa, o usá índices sin unidades de tiempo. Los vectores de objetos y las matrices de más de dos dimensiones se rechazan.

**Origen del archivo** corresponde a la primera muestra, incluso al importar un recorte. Por ejemplo, con origen 0 y Fs de 48 kHz, las muestras 48 001 a 96 000 inclusive abarcan un segundo. El registro comienza en n = 48 000, que corresponde a t = 1 s. **Ver primeras muestras del intervalo** muestra hasta cinco tramas y seis canales. La validación de todos los datos seleccionados se hace durante la importación.

En Python, el intervalo incluye el primer índice y excluye el último. Los canales se numeran desde cero. Este ejemplo recupera el segundo de audio anterior con los canales invertidos.

```python
from signallab_pc.sample_file import inspect_samples, read_samples

audio = inspect_samples("estereo.wav")
proyecto = read_samples(audio, channels=[1, 0], interval=(48000, 96000), project=True)
for canal in proyecto.channel_headers():
    print(canal["title"], canal["count"], canal["metadata"]["time_start_s"])
```

La entrada directa `--signal` de la CLI admite WAV mono. Para un WAV multicanal, guardá el proyecto y elegí el registro mediante `--session` y `--record`.

## Importar una tabla de mediciones

Abrí el CSV o TSV desde el proyecto y revisá las primeras líneas. Si la primera fila contiene solo números, el importador propone conservarla como datos. El selector de encabezado indica cuántas filas se omiten. Para archivos con coma decimal, elegí tabulación o punto y coma como separador.

Supongamos que un instrumento guarda esta tabla con el tiempo en milisegundos.

| Entrada | tiempo (ms) | I | Q |
|---:|---:|---:|---:|
| 1 | 0,1 | 2 | 3 |
| 2 | 0,2 | 4 | 6 |
| 3 | 0,3 | 6 | 9 |

1. Elegí **Secuencia discreta**. Comprobá que el eje sea la columna 2 y que la unidad sea **Tiempo (ms)**. La separación de 0,1 ms equivale a 10 kHz. La vista previa estima Fs con las filas visibles. La importación comprueba la uniformidad del intervalo completo que elegiste.
2. Activá **Importar varios canales**. Marcá las filas 1 y 3. En la fila 3, escribí 4 en **Imaginaria** y elegí el nombre **Salida IQ**. Dejá desmarcada la fila 4 porque aporta la parte imaginaria de la tercera columna. También podés indicar la unidad de amplitud de cada señal.
3. Para importar las dos últimas muestras, elegí desde 2 hasta 3. Con origen 0, los dos registros comienzan en el índice 1 y en el instante 0,0002 s. La entrada contiene 2 y 3. La salida contiene $4+6j$ y $6+9j$.

En una secuencia discreta, **Índice n** exige enteros consecutivos. Las opciones de tiempo conservan un reloj físico junto con los índices. Si solo importás una fila con tiempo, indicá Fs porque un único instante no permite deducir el período. Con una tabla de amplitudes sin eje, seleccioná **Sin columna** e indicá el origen y, si lo conocés, el muestreo. El intervalo cuenta las filas de datos desde 1 y omite líneas vacías.

En una entrada individual, elegí las columnas real e imaginaria de una sola señal. Los archivos CSV propios de SignalLab se abren directamente con su dominio y su definición guardada.

## Procesar los canales por separado

Con **Medidas por canal**, los registros marcados quedan reunidos en un informe. Cada fila usa el intervalo y la unidad de su señal. La energía de una secuencia se calcula sumando las muestras al cuadrado en módulo. En una señal continua muestreada el cálculo integra la reconstrucción indicada en el informe. Compará energías solo cuando tengan el mismo significado físico.

Para señales reales, **Transformada de Hilbert** entrega la componente en cuadratura. **Señal analítica** la incorpora como parte imaginaria y **Envolvente** calcula el módulo de esa señal compleja. El motor usa una extensión periódica del registro y los extremos pueden verse afectados si los valores inicial y final no encajan. Si una entrada ya es compleja se detiene el lote sin descartar su parte imaginaria.

## Medir un sistema con una entrada y varias salidas

1. Cargá la entrada y las salidas como registros discretos. Verificá las unidades, el inicio, la longitud y la frecuencia de muestreo. Para medir retardo físico necesitás una captura sincronizada.
2. Marcá **Procesar** en las salidas. Elegí **Comparar con referencia** y seleccioná la entrada X. Si X también está marcada, se usa una sola vez.
3. Pulsá **Procesar**. El informe queda en el proyecto junto con las correlaciones y, si hay suficientes datos, las densidades cruzadas. Cada fila de las matrices usa el mismo orden que las columnas. X aparece primero.

Por ejemplo, si X contiene un impulso en la muestra 4 e Y contiene el mismo impulso en la muestra 9, el máximo aparece en +5. A 1 kHz corresponde a 5 ms. Un máximo aislado describe el desplazamiento de mayor similitud. Para atribuirlo a una propagación real, comprobá que los relojes estén sincronizados y que no haya otras copias de la señal.

### Cómo interpretar el informe

- La correlación se calcula como $R_{yx}[k]=\sum_n y[n+k]x^*[n]/N$ sobre los pares disponibles. La versión normalizada divide por la raíz del producto de las potencias medias. Los extremos tienen menos pares. Un empate o un registro constante deja el retardo indeterminado.
- El informe resta el valor de X al de Y. La amplitud es RMS. La energía discreta es la suma de los módulos al cuadrado. La potencia media es esa suma dividida por N. Si la amplitud está en voltios, la potencia media se expresa en V². Para convertir a vatios hace falta conocer la carga.
- Las matrices usan muestras centradas y covarianza con divisor N−1. La correlación de la matriz mide asociación a retardo cero tras restar las medias. Puede diferir del valor a retardo cero de la curva normalizada.
- Con Fs y al menos ocho muestras, Welch usa una ventana Hann de longitud $L=\min(256,\lfloor N/2\rfloor)$ y comparte $\lfloor L/2\rfloor$ muestras. El informe indica cuántas muestras finales quedaron fuera. Se conserva la componente continua.
- La densidad cruzada usa $S_{yx}=E[YX^*]$ con normalización por Fs y energía de la ventana. La fase es la de Y respecto de X. Para un retardo de d muestras, la fase ideal es $-2\pi f d/F_s$ módulo $2\pi$.
- $H_1=S_{yx}/S_{xx}$ resulta útil cuando el ruido no correlacionado está principalmente en la salida. $H_2=S_{yy}/S_{yx}^*$ supone ruido principalmente en la entrada. Una coherencia $|S_{yx}|^2/(S_{xx}S_{yy})$ baja exige cautela con ambos estimadores. Una coherencia alta por sí sola tampoco demuestra causalidad.
- **N/D** indica que falta una condición para estimar el dato o que se excedió el rango numérico. El umbral relativo de cada denominador es $10^{-12}$ de su máximo espectral. Es una protección numérica. La incertidumbre de una medición real depende también del ruido y del número de segmentos.

### Cómo interpretar una curva ausente

Si uno de los registros es silencio, el programa conserva la correlación física cero. La correlación normalizada y el retardo quedan indefinidos porque falta energía en una entrada.

Con niveles extremadamente altos o bajos puede ocurrir lo contrario. Por ejemplo, si $y[n]=-0.5x[n]$, el cuadrado de la amplitud puede exceder el rango numérico aunque la ganancia sea perfectamente representable. El informe avisa si omite una curva física por este motivo. Las relaciones espectrales se calculan con señales escaladas por potencias de dos y se compensa la diferencia de escalas al obtener la ganancia. En las frecuencias con excitación suficiente, ambos estimadores deben dar −0,5 y una diferencia de fase de π radianes, equivalente a −π.

## Comparar espectrogramas

Elegí **STFT y espectrogramas** y un perfil. Antes de calcular, revisá la cantidad de ventanas, la memoria estimada y las condiciones de reconstrucción. Con **Personalizado** podés ajustar longitud, solape y puntos FFT. Dejá en blanco los ajustes que quieras calcular automáticamente. Aumentar los puntos FFT con ceros acerca los bins. Para separar tonos próximos suele hacer falta observar más tiempo por ventana.

Todos los canales seleccionados comparten una grilla. Si sus duraciones u orígenes difieren, prepará registros alineados antes del cálculo. Los mapas se generan desde los coeficientes almacenados. Cancelar durante su preparación descarta el lote completo.

**Color común** usa el máximo de toda la selección como referencia. Si dos celdas tienen el mismo color, representan el mismo nivel incluso cuando están en páginas distintas. **Color por canal** muestra los 80 dB inferiores al máximo de cada mapa. Sirve para distinguir detalles en un canal débil. Para comparar niveles entre canales, volvé a la escala común. Cambiar de escala conserva el intervalo visible y los valores de las celdas.

## Comprobar el reloj antes de comparar

Si las marcas de tiempo incluyen muchos segundos desde una fecha de referencia, la resta de dos tiempos cercanos puede dar una estimación imprecisa de Fs. En MATLAB, el importador distingue una tasa declarada en el archivo de una estimada a partir del eje. Si conocés la tasa de adquisición y el archivo solo contiene tiempos y muestras, podés ingresar el valor en Hz. SignalLab comprueba cada instante frente a ese reloj. En una tabla CSV, elegí primero las unidades de la columna temporal.

Por ejemplo, para 48 kHz con inicio en 1 700 000 000 s, el período es aproximadamente 20,833 µs. La precisión de las marcas absolutas puede ocultar una fracción de microsegundo. Si una fila se desplaza medio período, la importación se detiene. Revisá las unidades y los posibles saltos o duplicados en la captura.

Para comparar canales sincronizados, cada índice compartido debe representar el mismo instante. Si un canal registra la frecuencia de muestreo o el instante inicial, los demás también deben aportar ese dato. Dos señales sin frecuencia registrada pueden compararse por índices. Si tienen el mismo origen y declaran inicios diferentes, corregí la alineación antes de continuar.

En el espectro cruzado, la frecuencia de análisis también debe explicar los desplazamientos de origen. Por ejemplo, a 8 Hz un registro que empieza en n = −1 y t = −0,125 s coincide en n = 0 con otro que empieza en t = 0. A 16 Hz esos datos son incompatibles. El análisis conserva las muestras y evita asignar una frecuencia desconocida al registro original.

## Recorrer una selección grande

Las vistas con paneles separados muestran hasta doce canales por página. Usá **Representación → Canales visibles** para cambiar de grupo y la barra vertical para recorrerlo. En los mapas y en las señales vinculadas, el intervalo horizontal se mantiene al cambiar de página. En las señales independientes, cada eje conserva su propio intervalo al cambiar de componente. El título indica qué canales se ven. Guardar la figura exporta la página visible completa, incluso los paneles que requieren desplazamiento. Para ver todas las señales en un único eje, elegí la vista superpuesta.
