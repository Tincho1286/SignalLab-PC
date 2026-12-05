# Procesamiento incremental y conversión digital de frecuencia

Los procesadores reciben `SampleBlock` y publican un resultado junto con su estado posterior. El estado anterior sirve para reintentar el mismo bloque tras un error o una cancelación. Una discontinuidad, otro reloj o una configuración nueva requieren iniciar un segmento. El estado de adquisición conserva el conteo de pérdida en los índices de entrada.

## Oscilador, filtros y tasa

El NCO representa la fase en una palabra de 64 bits. Para un tono a frecuencia `f`, el incremento es `round(2^64·f/Fs) mod 2^64`. La fase avanza mediante aritmética modular exacta. El error acumulado por cuantización del incremento está acotado por `n/2^65` ciclos después de `n` muestras. `retune(f)` aplica la frecuencia nueva desde la próxima muestra y conserva su fase. Los modos que usan una frecuencia constante admiten particiones irregulares.

`StreamingFilter` conserva los retardos internos de las realizaciones causales BA y SOS de `Transfer`. Se puede especificar el estado inicial de esa realización. La continuación exige el mismo plan y un índice consecutivo. Se comprueba el período de muestreo declarado por el filtro. Los filtros con adelanto se estudian como operaciones finitas cuando requieren información futura.

- DDC multiplica por `exp(−j·2π·f·t)` en el reloj de entrada y luego aplica el filtro y la conversión racional de tasa.
- DUC primero convierte la tasa y luego multiplica por `exp(+j·2π·f·t)` en el reloj de salida.
- `PolyphasePlan` hereda los coeficientes del FIR, la interpolación `L`, el diezmado `M` y la fase `p` de la rejilla intermedia. La tasa es `Fs·L/M` y el primer instante de salida está desplazado `p/(L·Fs)` desde la primera entrada. Los coeficientes determinan el retardo causal. El vaciado opcional agrega la cola del FIR con extensión cero.
- Si existe una frecuencia central, los ejes RF trasladan su centro para conservar la referencia de la frecuencia absoluta en la banda representable. Esta operación cambia muestras digitales y guarda su procedencia. La sintonización del hardware se hace mediante su adaptador.

`convert_record` y `experiment convert` invocan el mismo motor que procesa bloques. La fase, el origen y la cola son opciones del experimento.

```text
python -m signallab_pc experiment convert --session chirp.slproj --record ID --mode ddc --offset-hz 2000 --down 2 --output banda-base.slproj
```

## Espectro y estadísticas

`process_spectrum` entrega coeficientes complejos centrados y densidad bilateral por Hz para cada ventana completa. Guarda un remanente de hasta `L−1` muestras y actualiza el promedio de densidades de Welch sin almacenar las ventanas anteriores. El promedio da el mismo peso a cada ventana y conserva el promedio de CC. La agregación y sus índices se mantienen al cambiar la partición. `finish_spectrum(..., pad_tail=True)` completa el último bloque parcial cuando aporta muestras nuevas y declara los ceros agregados. El valor por defecto usa solo ventanas completas.

`process_statistics` conserva media, energía, potencia y RMS. La media usa una suma exacta acumulada en unidades del menor subnormal binary64 y se redondea al informar el cociente. La energía se acumula con escala adaptativa de componentes. Los cruces por módulo se detectan entre bloques, con un conteo de todos los eventos y un límite de detalle por bloque. La señal mantiene la información espectral y temporal necesaria para análisis que requieran el registro completo, como una DFT global, una reconstrucción wavelet o estimación de una distribución completa.

## Admisión y evidencia inicial

- El oscilador acepta hasta 262.144 muestras por bloque. El filtro causal usa fragmentos internos de hasta 4.096 muestras para comprobar cancelación. La conversión usa el presupuesto existente de 8.388.608 productos polifásicos por bloque y ajusta la partición finita según coeficientes y relación de tasas.
- El análisis admite hasta 65.536 puntos de FFT y 2.097.152 celdas devueltas en una llamada. El productor puede entregar bloques menores para solapamientos altos. Las colas de WP-01 aplican límites de muestras retenidas y cuentan los rechazos explícitos.
- Aprobaron 11 pruebas dirigidas de NCO, filtros, DDC/DUC, STFT, Welch y estadísticas y 7 de polifase histórica en Windows. Los oráculos fueron fase racional, recurrencia, convolución sobre rejilla intermedia, sumas DFT directas, densidad calibrada y acumulación en casos extremos. Líneas y ramas locales de los nuevos módulos: DSP 222/223 y 67/70, análisis 172/173 y 37/38.
- En pruebas sintéticas locales, el NCO produjo 8.388.608 muestras por bloques de 65.536 en 0,453 s. La generación más el análisis de 1.048.576 muestras con ventanas de 2.048 puntos produjo 1.023 cuadros en 0,477 s y conservó 1.024 muestras en el estado. Los perfiles de hardware, disco, actualización gráfica y latencia acumulativa forman parte de la calificación de Fase 10.
