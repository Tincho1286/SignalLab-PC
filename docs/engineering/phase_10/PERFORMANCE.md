# Envolvente experimental y rendimiento

## Perfiles y metodología

`tools/measure_experimental_stream.py` ejecuta cada perfil en un proceso independiente. El dispositivo es virtual y trabaja en modo acelerado; no hay bus USB, Ethernet ni hardware RF real. Se separan:

- **Transporte virtual**: generación por bloques, lectura y control de continuidad. No graba ni calcula espectro.
- **Grabación**: recepción mediante cola acotada y publicación transaccional de SigMF CF32.
- **Monitor**: grabación más cálculo espectral incremental de todas las ventanas (FFT 1.024 rectangular, sin solapamiento), promedio PSD, waterfall de ocho filas y publicación de cuadros hasta 15 Hz.
- **Renderizado**: actualización y dibujo real de las cinco vistas en Qt offscreen, sin adquisición concurrente y fuera de la medición de throughput.

La cantidad de muestras solicitada es Fs × duración nominal. La tasa efectiva del SDR virtual coincide con la solicitada; no equivale al throughput de implementación. Cada perfil mide duración real, CPU, RSS pico, tamaño del archivo, latencia de lectura, colas, pérdidas y cuadros publicados/reemplazados. Para perfiles con escritura mide hasta finalizar el archivo, incluidas la etapa temporal y su publicación; comprueba después ambos extremos del dataset contra un tono exacto. Al detectar poco espacio, reduce de manera explícita la duración nominal y registra el límite. No se modifica ni se omite el control de espacio del escritor.

## Caracterización dirigida en Windows

Entorno: Windows 11 build 26300, AMD64 Family 23 Model 96, seis CPU lógicas, CPython 3.14.10 y NumPy 2.5.5. Bloques de hasta 65.536 muestras, un canal complejo. Se midió una duración nominal de un segundo por perfil, con las excepciones de disco a 20 y 40 MS/s indicadas abajo.

| Fs solicitada / efectiva | Transporte (MS/s) | Grabación (MS/s) | Monitor (MS/s) | Duración nominal con archivo |
|---:|---:|---:|---:|---:|
| 1 MS/s | 15,51 | 5,78 | 4,41 | 1 s |
| 2 MS/s | 15,12 | 6,69 | 5,55 | 1 s |
| 5 MS/s | 14,83 | 7,23 | 5,64 | 1 s |
| 10 MS/s | 14,68 | 7,42 | 4,85 | 1 s |
| 20 MS/s | 14,66 | 7,66 | 5,93 | 0,514 s |
| 40 MS/s | 14,17 | 6,15 | 4,90 | 0,257 s |

Todos los perfiles medidos entregaron la totalidad de las muestras previstas, sin pérdidas ni desbordamientos. Los procesos de grabación presentan entre 145,6 y 148,5 MiB de RSS pico; los de grabación y monitor, entre 158,2 y 168,6 MiB. Las mediciones a 20 y 40 MS/s no son una demostración de grabación sostenida a esas tasas: la fuente acelerada respetó el límite de recursos y dispuso de menos de 0,55 s nominal para preservar espacio de disco. La implementación virtual no impone la tasa de llegada de un dispositivo físico. En particular, los resultados de throughput de 10–40 MS/s muestran que el monitor y la escritura no alcanzan esas tasas en este perfil.

**Perfil prolongado J.** A 1 MS/s, 10 segundos nominales, se recibieron, procesaron y grabaron 10.000.000 muestras (archivo de 80.005.120 bytes) en 1,736 s reales. El throughput fue 5,76 MS/s; CPU del proceso 2,125 s; RSS pico 167,0 MiB; latencias de lectura mediana 5,44 ms y p95 6,25 ms. Se publicaron 18 cuadros; sin consumidor gráfico simultáneo se reemplazaron 17. Ese contador no representa pérdidas de adquisición. El archivo se verificó y se recuperaron sus extremos.

**Fallos y cancelación.** Se inyectó una pérdida conocida de 65.536 muestras y un evento de pérdida desconocida. Se recuperaron 196.608 muestras repartidas en tres segmentos, con un reinicio. La cancelación de una recepción nominal después del primer bloque dejó intacta una grabación anterior; latencia observada 1,21 ms. La adquisición siguiente recuperó 1.024 muestras en el mismo destino. Estos resultados locales caracterizan el simulador; para un bloqueo nativo se aplica el límite del proceso de controladores, no esta latencia.

**Costo gráfico.** En una superficie offscreen de 960 × 465 píxeles, doce actualizaciones por vista con FFT 1.024 y 1.024 muestras temporales: medianas de 47,5 ms (FFT), 48,6 ms (PSD), 72,5 ms (waterfall), 84,4 ms (tiempo) y 64,2 ms (I/Q). La implementación ofrece 15 Hz como valor de origen, con buzón de un solo cuadro. El dibujo puede ser más lento; no se contabiliza como pérdida de muestras. No se califica un escritorio físico mediante este ensayo.

## Mejora aplicada a partir de la medición

El análisis incremental ejecutaba una llamada FFT, cálculo logarítmico, comprobación de finitud y asignación por cada ventana. Ahora utiliza lotes acotados de FFT para señales de escala ordinaria. Las filas de escala extrema conservan la ruta de exponente binario individual; el promedio sigue actualizándose en el mismo orden para que no dependa de cómo se dividió la señal en bloques. La capacidad transitoria se incluye en la estimación de reserva. El monitor solo copia las filas que pueden permanecer en el waterfall, aunque sigue procesando todas las ventanas.

En el perfil local de un millón de muestras, con la misma geometría FFT, la medición previa a este cambio fue 3,47 MS/s y 158,5 MiB de pico aproximadamente; la posterior, 4,41 MS/s y 158,2 MiB. Son mediciones individuales, orientativas (alrededor de 27 % de aumento), no un benchmark estadístico universal. Se contrastó la ruta de FFT batched contra una matriz DFT independiente, incluyendo amplitudes de orden 10⁻¹⁵⁰ y 10¹⁵⁰, y se verificó la equivalencia exacta entre particiones. Aprobaron 23 pruebas dirigidas de motores incremental, adquisición y escritorio.

## Límites y criterio de uso

Los límites de recursos son estimaciones y restricciones explícitas de datos, no una cuota estricta de RSS. Las latencias dependen de la fuente, el controlador, el sistema operativo, los parámetros de FFT, el hardware anfitrión y el destino de almacenamiento. Si el flujo físico no tolera la presión de la cola, deben observarse sus flags de overflow y discontinuidad. Para capturas a altas tasas, registrar en un disco adecuado y elegir condiciones de procesamiento compatibles; no extrapolar estos números a USB, Ethernet o un modelo SDR.

La caracterización se repetirá sobre el SHA limpio del candidato Windows/Linux. Los JSON detallados deben conservar tasa, parámetros, contadores y resultados por perfil. Cualquier perfil recortado o no ejecutado por recursos queda indicado, no aprobado como una medición de su duración original.

Evidencia dirigida: [informe de perfiles Windows](evidence/windows-local-stream-performance.json), previo a la matriz candidata.
