# Ventanas temporales y convolución por bloques

[← Herramientas](tools.md)

Usá la STFT para ver cómo cambia el espectro durante un registro. Si querés estudiar cómo se divide una convolución en tramos, usá el inspector de bloques. Ambas herramientas conservan el origen y el reloj de los resultados reutilizables.

## Leer un espectrograma

En **STFT y espectrograma**, elegí la longitud de ventana, el solapamiento y los puntos de FFT. La ventana es periódica, como corresponde al análisis espectral. Por defecto se completan ambos extremos del registro con ceros para que las ventanas también cubran sus bordes. Esto prepara el análisis del registro observado; no determina la señal real fuera de él.

Elegí la escala del mapa según lo que quieras medir.

| Escala | Interpretación |
| --- | --- |
| Nivel relativo en dB | Compara cada celda con el máximo global de amplitud. |
| Amplitud lineal | Muestra `|FFT(x·w)| / Σw`. |
| Densidad bilateral | Muestra `|FFT(x·w)|² / (2π·Fs·Σw²)`. |
| Densidad en dB | Expresa esa densidad respecto de una unidad cuadrada por unidad de frecuencia angular. |

En rad/muestra se utiliza Fs=1. En rad/s se utiliza la tasa de muestras por segundo. La suma de densidad multiplicada por el paso angular coincide con la potencia del tramo ponderada por la ventana al cuadrado. No se resta la media ni se presenta un tramo como una estimación completa del proceso aleatorio.

El rango en dB modifica el piso visible. El informe y los valores complejos exportados conservan la definición original. La escala lineal no admite magnitudes fuera de float64; en ese caso se puede utilizar dB. Una matriz nula se identifica como tal y no produce densidades negativas.

## Distinguir los dos tonos de una grabación DTMF

El perfil DTMF de Engineering Preview permite inspeccionar a la vez el tono grave y el agudo de una pulsación. Podés probarlo con el archivo sintético incluido o con un registro propio.

1. Abrí **Resultados → Administrador de canales → Ejemplo DTMF**. Para un archivo propio, elegí la importación de MATLAB y seleccioná la variable que contiene las muestras.
2. Si la matriz tiene 543 743 filas y dos columnas, elegí **Muestras × canales**. Para ver el primer canal, seleccioná **Un canal** y escribí 1. Con **Todos los canales** se crea una señal por columna.
3. Elegí **Secuencia discreta · índices n**. Seleccioná la variable del eje `t` y, en **Interpretar eje como**, elegí **Tiempo en segundos**. Para 48 kHz la diferencia entre tiempos sucesivos es 1/48 000 s. La secuencia conserva los índices enteros y el reloj permite convertir a segundos y Hz.
4. En **STFT y espectrograma**, cargá el canal y elegí **DTMF**. Dejá vacíos los campos de longitud, solapamiento y FFT para aplicar el perfil. A 48 kHz se usan 4096 muestras de Hann, un avance de 480 muestras y una FFT de 4096 puntos.
5. En la figura, seleccioná **Segundos y Hz** y **Unilateral** para la señal real. El encuadre automático se ajusta a las frecuencias con actividad. La escala de nivel relativo con 60 dB de rango permite comparar los tonos y sus lóbulos. Para inspeccionar otras frecuencias elegí **Escala vertical → Ajustar rango → Rango completo**.

La separación entre bins es 48 000/4096 = 11,71875 Hz. El ejemplo suma sinusoides de 697 y 1209 Hz. Los dos máximos de la ventana central se ven en 691,41 y 1207,03 Hz. La diferencia respecto de los tonos nominales se debe a la rejilla de la FFT. La ventana cubre 85,33 ms y los centros de ventanas sucesivas se separan 10 ms.

Con una señal real a 48 kHz, la banda unilateral completa llega a 24 kHz. El encuadre automático usa el máximo de cada frecuencia a lo largo de todas las ventanas para incluir tonos breves. Considera los niveles dentro de 40 dB del pico y los picos más débiles que se distinguen de su entorno. Si el espectro es ancho o la señal es nula, muestra el intervalo completo. El encuadre conserva la matriz de coeficientes. Para revisar un tono débil, ajustá los límites en **Escala vertical**.

[Práctica con ambos canales y comprobación del retardo](engineering/phase_12/CHANNELS.md)

## Elegir y reutilizar un tramo

Hacé clic sobre el mapa o utilizá el número de ventana y sus botones anterior/siguiente. Mientras está activo el zoom o el desplazamiento, los clics conservan su función de navegación. La franja clara marca la extensión temporal completa de la ventana seleccionada, incluyendo los ceros de análisis cuando corresponda.

En **Ventana seleccionada** se pueden consultar el espectro complejo, el tramo original, los pesos de la ventana, su producto y la densidad bilateral del tramo. Cada salida utiliza las acciones habituales de informe, gráfico, exportación, CAS y reutilización que correspondan a su tipo. Los registros conservan sus índices o tiempos originales.

Elegí si la fase se refiere al origen del registro o al comienzo de cada tramo. Con el origen del registro se incluye el desplazamiento temporal. Con el origen local, el índice de cada tramo empieza en cero. El módulo y la densidad son iguales en ambas vistas. La exportación guarda las unidades y la referencia elegidas.

## Segundos y frecuencia angular física

Una secuencia con Fs registrada permite elegir **Segundos y rad/s** en la figura. Se utiliza el tiempo de la primera muestra si está guardado; si sólo existe Fs, la referencia es t=n/Fs. Sin reloj, la secuencia conserva índices y rad/muestra. Los registros continuos ya utilizan segundos y rad/s.

Cambiar la vista no remuestrea la señal. Las columnas reutilizadas y el CSV adoptan las unidades elegidas. Una densidad por rad/s incluye el factor de escala correspondiente; no basta con cambiar la etiqueta del eje.

## Reconstruir desde la STFT

**Reconstrucción → Reconstruir registro desde STFT** aplica IFFT, pondera y suma los tramos y divide por la suma de ventanas al cuadrado. La salida recupera la longitud, el origen y el reloj del registro. El informe muestra la cobertura mínima y una medida del error respecto de la entrada almacenada.

La cobertura se comprueba sobre todas las muestras. Una ventana que se anula en el borde puede perder información si no se completan los extremos; un salto demasiado grande también puede dejar huecos. En esos casos no se publica una reconstrucción completa ficticia: se indican las muestras afectadas y se propone completar los extremos o aumentar el solapamiento. El umbral también evita dividir por coberturas numéricamente insignificantes.

## Inspeccionar OLA y OLS

Después de calcular **Convolución por bloques**, abrí **Inspeccionar bloques**. El navegador permite recorrer los bloques y elegir su entrada, salida FFT, contribución válida y salida total en el mismo intervalo.

En **solapamiento-suma (OLA)**, cada bloque aporta su convolución lineal y su cola se suma a las contribuciones vecinas. Esa contribución puede diferir de la salida total en los mismos índices; no es un error ni se descarta la cola.

En **solapamiento-almacenamiento (OLS)**, la entrada incluye M−1 muestras de historia. Se descartan las primeras M−1 salidas circulares y se conservan las L nuevas, o las que faltan de la cola final. La figura distingue las muestras descartadas de los puntos FFT finales no utilizados. Los datos reutilizados mantienen esos índices y describen su función en los metadatos.

Estas convenciones siguen la reconstrucción por suma ponderada y la condición de cobertura no nula descritas en la [referencia de NOLA de SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.check_NOLA.html). La [referencia de Welch](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.welch.html) explica la distinción entre espectro y densidad; aquí la densidad se expresa por frecuencia angular y conserva ambas mitades del espectro.
