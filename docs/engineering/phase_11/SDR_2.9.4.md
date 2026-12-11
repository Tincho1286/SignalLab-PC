# SDR y visores · SignalLab 2.9.4

## Causas y cambios

- El modo RF usaba el formateador científico predeterminado (por ejemplo ×10⁸). Los valores de los gráficos siguen en Hz, mientras las marcas explicitan el prefijo SI. La precisión de cada marca depende de la separación visible.
- El navegador inferior muestra la banda completa y conserva mínimos y máximos al reducir el número de puntos dibujados. La selección modifica los límites horizontales del gráfico principal y del waterfall. No cambia la FFT ni sustituye mediciones por datos interpolados.
- El aviso de dB se añadía y retiraba del espacio de lectura en cada dibujo. La información se traslada a la ayuda del control de escala. Los espectros vivos usan los límites de su visor, sin ejecutar de nuevo el análisis de escala estática para cada cuadro.
- En Flujos se ocultaba la pestaña número 2, suponiendo que era Registro. Con más de un visor podía ocultar la constelación u otra salida. Se emplean índices obtenidos al crear las pestañas reales. Cada visor se inicia con su propio buzón limpio y sus controles pertinentes.
- Cuando el Pluto ya tenía la velocidad solicitada (por ejemplo, configurada en el dashboard), se omitía setSampleRate y podía conservarse un búfer DMA inicial de 32.768 muestras. La preparación mide Fs aunque el ajuste no deba reescribirse. A 45 MS/s el búfer se dimensiona en 1.126.400 muestras (alrededor de 25 ms), con el anillo acotado de ocho búferes existente.
- La ruta directa libiio negocia una zona de memoria compartida para cada flujo RX CS8/CS16. Se mantiene la validación de tamaño, código de retorno, orden, discontinuidades y cancelación mediante el proceso aislado. Si el entorno no admite el mapa, se conserva el canal binario. Se decodifican los enteros directamente a la precisión del bloque científico, sin la promoción intermedia de complex64 a complex128. El mapa se cierra y libera al detener la recepción, incluso si el controlador falla.
- El selector automático del búfer usa la capacidad de bloque amplia cuando se toma la tasa efectiva del dispositivo y no un valor supuesto por el formulario.

## Comprobación local

Se utilizó un Pluto sintético con relleno IIO temporizado a 45 MS/s a través del proceso de controladores de producción, no un dispositivo físico. Las muestras eran códigos I/Q con un patrón conocido. El control directo verificó el transporte y el conteo; se ensayó la alternativa binaria y la memoria compartida con CS8 y CS16. Ambos caminos alcanzaron la tasa sintética objetivo sin desbordamientos; la velocidad máxima sin temporización varió entre las mediciones, por lo que no se atribuye una mejora porcentual a la memoria compartida.

La prueba con adquisición, análisis FFT de 1024 puntos por intervalos a 30 cuadros/s y vista Qt offscreen de espectro, waterfall y navegador produjo:

| Formato | Tasa recibida estimada | Muestras procesadas | Desbordamientos | Rechazos de cola | Cuadros dibujados |
| --- | ---: | ---: | ---: | ---: | ---: |
| CS8 | 44,74 MS/s | 189.497.344 | 0 | 0 | 99 |
| CS16 | 44,97 MS/s | 189.497.344 | 0 | 0 | 101 |

Los conteos de muestras recibidas y procesadas coincidieron. Estos perfiles no miden USB, Ethernet ni el firmware real. Cuadros de pantalla sustituidos en el buzón no equivalen a pérdidas de muestras del receptor.

La tasa física de 45 MS/s implica 90 MB/s en CS8 y 180 MB/s en CS16, antes de sobrecarga de transporte. Un enlace USB 2.0 de 480 Mb/s tiene un máximo bruto de 60 MB/s; un enlace de 1 Gb/s, 125 MB/s brutos. Debe evaluarse el enlace efectivo del PlutoSky y los ajustes Tezuka. La meta de 45 MS/s en hardware sigue pendiente de una medición física.

[Procedimiento de revisión](OWNER_ACCEPTANCE_2.9.4.md).
