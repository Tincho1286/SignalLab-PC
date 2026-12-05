# WP-01 · Contratos de señales experimentales y streaming

## ADR-010 · Bloques como sobres de transporte

**Decisión.** Una muestra real es un escalar y una muestra I/Q es `x[n] = I[n] + j Q[n]`. El exponente complejo positivo gira en sentido antihorario; con el signo negativo de la DFT directa aparece en frecuencia positiva. Para Fs compleja, los bins centrados cubren `[-Fs/2, Fs/2)`; una señal real tiene simetría conjugada bajo las condiciones usuales. Una frecuencia RF se obtiene de la frecuencia central efectiva más la frecuencia de banda base. El ancho de banda analógico configurado, el útil y el intervalo espectral representable son magnitudes distintas.

La operación expuesta a las herramientas existentes sigue entregando `Signal`, con índices enteros, `sample_rate_hz`, origen de tiempo cuando es conocido y unidades de amplitud. `ExperimentalContext` añade metadata versionada con el reloj, origen, representación, formato de origen, escala (unidades por cuenta), escala completa, ganancia, centro RF, ancho de banda, configuración, origen de dispositivo y calibración opcional. Compatibilidad con metadatos I/Q y reloj de comunicaciones se conserva en los campos `communications_representation` y `center_frequency_hz`. Una frecuencia absoluta requiere centro conocido; una potencia digital no se presenta en watts o dBm sin calibración explícita (`calibrated_watts_per_unit2`). `SampleBlock` representa exclusivamente el transporte incremental y almacena una copia inmutable. Los formatos de almacenamiento IQ se convertirán explícitamente al formato numérico interno; no se interpreta automáticamente la escala de un driver.

**Reloj.** `ExperimentalClock` registra Fs, índice de anclaje, origen en segundos y fuente del reloj. `t(i)=t0+(i-i0)/Fs` sólo existe si `t0` se conoce. La marca ISO 8601 (si está disponible) y la incertidumbre se mantienen separadas; no se generan timestamps de hardware a partir de llegadas al host. La base `observed` es distinta de `sample_clock`. Después de una pérdida indeterminada no puede mantenerse un anclaje extrapolado anterior; un reloj nuevo explícito requiere reinicio señalado. Se verifica resolución numérica, escalas finitas e índices de 64 bits.

**Continuidad.** Cada bloque contiene `first_index`, cantidad, contexto, tipo de discontinuidad y `lost_before` (entero conocido o `None`). `StreamContinuity` verifica los saltos de índice y cambios de configuración antes de aceptar el bloque. No rellena huecos ni confunde muestras observadas con conteo físico. Un consumidor que necesita continuidad rechazará el salto o finalizará el segmento explícitamente; las capturas finitas `concatenate_blocks` rechazan discontinuidades interiores y conservan la procedencia de la primera muestra. El estado de un filtro/oscilador debe cambiar sólo tras completar con éxito el bloque; los reinicios se harán de forma explícita en cada motor.

## Frontera y límites preliminares

| Recurso | Límite lógico inicial | Semántica |
| --- | ---: | --- |
| Bloque | 262.144 muestras | Vector unidimensional real (`float64`) o I/Q (`complex128`); hasta 4 MiB de payload I/Q. |
| Metadata de configuración | 64 KiB serializados | JSON finito, sin ejecución de expresiones. |
| Cola | 8 bloques / 32 MiB por defecto | Ambos límites se aplican; máximo configurable 1.024 bloques y 512 MiB. FIFO, espera cancelable o rechazo contado explícitamente. No es cuota global de RAM. |
| Captura finita para `Signal` | 4.194.304 muestras por defecto | Reserva estimada de 64 bytes por muestra admitida; máximo configurable 16.777.216. Grabaciones más largas requieren almacenamiento incremental. |
| Cancelación en espera de cola | Sondeo cada 25 ms | Intervalo nominal de checkpoint, no una garantía universal de latencia del sistema operativo. |

El motor de ejecución es `ExecutionContext`, con el pool y cancelación cooperativa existentes. La cola nunca sustituye silenciosamente bloques. La política `reject` devuelve `False` y cuenta las muestras rechazadas; el productor o consumidor deberá registrar la discontinuidad correspondiente antes de reiniciar un procesamiento continuo. `close()` despierta a los consumidores y permite terminar de drenar muestras admitidas. No se confunden pérdidas de driver con rechazos de cola ni descargas de visualización. Los límites de los perfiles nativos deben medirse aparte.

## Evidencia inicial

`tests/test_experimental_contracts.py` contrasta registros complejos analíticos, origen e índices negativos, metadata I/Q, conversiones a `Signal`, datos malformados, salto/reinicio explícito, pérdida desconocida, rechazo en saturación, orden concurrente, cierre, límites, cancelación y timeout. Esta evaluación es local y dirigida, no sustituye la matriz de Fase 10 ni constituye una acreditación física.

Prueba dirigida local en Windows: 7 casos aprobados (incluye ronda `Project.encode/decode` y la DFT existente con reloj I/Q). Cobertura de líneas/ramas: `experimental_signal.py` 95,63 % / 90,74 %; `experimental_stream.py` 100 % / 100 %. Comando: `python -m coverage run --branch --source=signallab_pc.experimental_signal,signallab_pc.experimental_stream -m unittest discover -s tests -p test_experimental_contracts.py`.
