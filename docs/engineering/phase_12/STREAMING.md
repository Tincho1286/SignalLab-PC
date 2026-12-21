# Recepción, continuidad y visores en vivo

## Edición de flujos y recuperación

La revisión del constructor comprueba la edición de entradas y etapas con Qt sin pantalla física. Las pruebas de `tests/test_workflow_builder.py` verifican que un parámetro inválido impide agregar una fuente o cambiar de bloque sin perder el texto. También verifican que renombrar conserva conexiones, posición, registro asignado y monitor seleccionado durante la edición. Las casillas de salida del diagrama y de la pestaña Salidas permanecen sincronizadas.

La definición JSON sigue usando el esquema 1. El editor avisa si al reemplazar la definición se perderían ajustes locales de recepción. Al quitar la fuente activa se restablecen los parámetros locales. Los casos de recuperación incluyen cancelación, JSON truncado y un error de escritura simulado seguido de un guardado válido. La prueba de fuente virtual no configura receptores físicos ni inicia transmisiones.

## Entrega de resultados de flujos finitos

El cálculo prepara sus registros fuera del proyecto activo. La interfaz acepta el conjunto cuando sigue abierto el proyecto de origen y sus dependencias no cambiaron. Si se cancela desde el constructor después de calcular, pero antes de entregar, el proyecto queda intacto. Si cambia el proyecto, el constructor y la barra de estado indican que se descartó la ejecución. Las acciones de apertura, reproducción y acceso a TX comprueban que el resultado pertenezca al proyecto activo.

Las pruebas de `tests/test_workflow_builder.py` controlan la entrega mediante la cola de eventos Qt. Simulan un fallo al iniciar el trabajo, un fallo dentro de la DFT y un rechazo al guardar el lote. Verifican que el editor se desbloquea, que se identifica la etapa que falló y que un nuevo intento termina correctamente. Una prueba adicional comprueba que solicitar una ejecución ausente conserva el borrador anterior. El control de TX solo se verifica en la ruta de rechazo, sin iniciar una transmisión.

## CIC, ganancia y fase

La revisión `45120a0` mostraba la ganancia interna incluso al normalizar y el perfil espectral informaba ganancia unitaria aunque se desactivara la normalización. El informe conserva `gain` como ganancia del CIC y distingue la ganancia nominal de salida en `spectral_profile.gain_at_dc`. Para una entrada constante en régimen permanente, sin saturación de entrada ni pérdida del código final por aritmética modular, ambas coinciden cuando se deja sin normalizar.

La fase de decimación desplaza el instante de la primera muestra. La fase de interpolación mantiene el origen y desplaza el impulso. El informe distingue el retardo del filtro y el retardo de la señal con esa inserción. Los ensayos comparan el centroide del impulso con la convolución de tres ventanas rectangulares y comprueban la respuesta estacionaria con fases 0, 1 y 3. También contrastan los nulos de la respuesta con las frecuencias representables contiguas.

En palabras de hasta 53 bits, la entrada se escala por una potencia de dos antes de redondear por bloques. Para palabras mayores se conserva la aritmética racional. Se compararon los seis modos de redondeo, con y sin signo, en las medias unidades y sus vecinos. La prueba de reanudación contrasta el registro modular con una convolución entera reducida una sola vez al final.

En Windows pasaron 37 pruebas dirigidas. La medición local cubrió las 154 líneas y 48 ramas de `cic.py`. La frontera de aplicación cubrió 256 de 257 líneas y 73 de 74 ramas. Sigue pendiente el caso de longitud cero explicado en la sección siguiente.

```text
python -B -X utf8 -m unittest test_cic_invariants test_polyphase_batches test_multirate_stream test_phase07_boundaries test_workbench_filter_studies
```

## Conversión polifásica y continuidad de las muestras

Para una tasa L/M, la salida de índice k se lee en el instante intermedio fase + kM. La verificación inserta L−1 ceros entre muestras, convoluciona y conserva cada M posiciones a partir de la fase indicada. Se incluyen 700 combinaciones reproducibles con semilla 105, coeficientes complejos, historial previo, fragmentos vacíos y descarga final del filtro. Una segunda convolución con unos cuenta los productos que corresponden a muestras reales del registro, incluidas las de valor cero.

El cálculo verifica el reloj de entrada, los relojes intermedios y la salida. Una tasa de salida representable no compensa la pérdida de resolución de un reloj intermedio. Los registros irregulares requieren una reconstrucción uniforme previa. La asociación de la etapa a un filtro guardado comprueba que el FIR sea digital y causal, que los coeficientes coincidan y que el período, si figura en el proyecto, corresponda a la tasa intermedia.

Se probaron cancelación y reintento con el historial original, reinicio desde JSON, límites del contador de muestras y cancelaciones numéricas entre productos complejos que exceden el rango de doble precisión. La [medición de rendimiento](PERFORMANCE.md) incluye la regresión observada en bloques cortos.

En Windows aprobaron 66 pruebas dirigidas. La cobertura local del procesamiento por bloques fue de 176/176 líneas y 56/56 ramas. La frontera de aplicación alcanzó 232/233 líneas y 67/68 ramas. Quedó sin recorrer el retorno para una entrada de longitud cero en la estimación de tamaño. El contrato de Signal exige al menos una muestra y el procesamiento rechaza una etapa sin salida antes de iniciar la siguiente.

```text
python -B -X utf8 -m unittest test_polyphase_batches test_multirate_stream test_phase07_boundaries test_experimental_dsp test_sdr_acquisition test_rational_resampling
```

## Contadores de adquisición

WP07 separa los contadores según la parte del recorrido que los produce. El informe de SDR y el registro de CLI corresponden a una adquisición. Si se vuelve a usar el adaptador, sus contadores acumulados sirven como línea base para la nueva recepción.

| Parte del recorrido | Interpretación |
| --- | --- |
| Fuente y controlador RX | Muestras entregadas al proceso, pérdidas informadas con cantidad conocida, eventos sin cantidad, desbordamientos y lecturas vencidas. Un desbordamiento puede ser también un evento sin cantidad conocida. |
| Transporte al proceso principal | Tiempo de lectura de libiio y espera por espacio en el anillo cuando el adaptador ofrece esos datos. El informe muestra la medición del último tramo. |
| Cola de análisis | Muestras que la aplicación recibió y descartó al saturarse la cola. El pico mide el tamaño de los datos retenidos por la cola. |
| Eje del registro | Discontinuidades que debe manejar el consumidor. Puede incluir pérdidas de origen, descartes de la cola y reinicios de recepción. La continuidad del registro sigue disponible en el campo `capture` de CLI. |
| Buzones de Flujos y SDR | Cuadros que fueron sustituidos por uno más reciente antes de dibujarse. Se cuenta cada visor por separado, incluso si su pestaña estaba en segundo plano. |

Una captura finita puede recortar el último bloque a la cantidad solicitada. El total del controlador puede incluir las muestras del bloque que quedan fuera de ese intervalo. El plazo vencido de una lectura indica una espera agotada. Cuando el origen no informa la cantidad perdida, el programa registra el reinicio sin estimar un número de muestras.

## Evidencia local

- **Saturación de análisis.** Con una cola de un bloque, el receptor simulado informa 128 muestras perdidas y la cola descarta otras 128. Llegan 512 muestras al proceso y se procesan 384. En el eje del registro se conserva una separación conocida de 256 muestras y se señala un reinicio en el límite.
- **Reconexión y salto conocido.** Una fuente de prueba cambia de 8.192 a 2.048 muestras/s. El primer bloque del nuevo reloj inicia otro segmento. Un salto posterior de dos muestras conserva ese reloj y su pérdida conocida.
- **Reproducción SigMF.** Se agrega un desbordamiento simulado a una grabación con una pérdida conocida de tres muestras. El visor continúa sobre índices observados y representa ambas discontinuidades. Si se descarta el primer bloque del segmento con pérdida conocida, el registro conserva las dos muestras del descarte y las tres de la discontinuidad original.
- **Visores paralelos.** Un tono de 3 kHz alimenta tres visores. Se comprueban el pico en frecuencia y la relación de amplitudes entre las dos ramas. Cada buzón reemplaza un cuadro y el informe totaliza tres. Los conteos empiezan de nuevo al reutilizar los buzones y el receptor.
- **Cancelación.** El perfil sintético inyectó una pérdida conocida de 65.536 muestras y un evento de tamaño desconocido. Confirmó tres segmentos, 196.608 muestras entregadas y preservación del archivo previo al cancelar. La latencia observada de cancelación fue de 1,28 ms en esa corrida de Windows. El archivo de prueba se volvió a grabar con 1.024 muestras.

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -B -X utf8 -m unittest test_sdr_acquisition test_sdr_adapters test_continuous_flow_monitors test_live_workflow test_experimental_cli test_sigmf_storage test_sdr_desktop
python -B -X utf8 tools/measure_experimental_stream.py --profile recovery
```

En Windows pasaron 107 pruebas dirigidas. El resultado de escritorio se obtuvo con Qt offscreen. La aprobación física requiere repetir los perfiles con el hardware y el enlace declarados. Quedan pendientes la caracterización prolongada y las mediciones de transporte con equipos reales.

## Reproducción de registros con tiempos explícitos

Un registro puede conservar una Fs nominal y tener observaciones espaciadas de forma irregular. Por ejemplo, los instantes 0, 0,07 y 0,12 s no corresponden al espaciado de 1/16 s. Reproducirlos a 16 muestras/s alteraría el momento de la segunda y la tercera observación.

La preparación de bloques de transporte comprueba la regularidad antes de extraer cualquier segmento, incluso al proporcionar un reloj externo. El menú de resultados, el selector de reproducción y las salidas de Flujos aplican la misma restricción. Los cálculos por índice conservan la energía discreta y el valor eficaz. Se omiten la duración N/Fs y la energía bajo retención uniforme cuando no hay un intervalo fijo. Los registros de simulación con jitter que declaran un reloj nominal y no están marcados como irregulares conservan ese reloj.

La planificación de intervalos físicos, conversión, filtrado por bloques y STFT detecta la incompatibilidad antes de publicar resultados. Para usar esos bloques hay que interpolar primero sobre una rejilla uniforme. En Windows pasaron 130 pruebas dirigidas con Qt fuera de pantalla, sin conectar equipos ni emitir por radio. Con la raíz del proyecto y `tests` en PYTHONPATH se puede repetir el lote con

```text
python -B -X utf8 -m unittest test_workflow_observation_clock test_workflow_builder test_experimental_contracts test_experimental_workflow test_experimental_generation test_experimental_dsp test_experimental_time_frequency test_sdr_transmission test_sdr_acquisition
```

## Recepción aislada y recuperación de errores

Una lectura debe respetar la capacidad del bloque y los límites de memoria compartida. El adaptador comprueba el recuento, las banderas y la marca temporal antes de entregar muestras. Se ensayaron respuestas malformadas y se verificó que no sobrescribieran la memoria de destino.

En el monitor con recuperación habilitada, dos segundos de desbordamientos sin datos después de recibir muestras válidas activan la reconexión. El primer bloque recuperado abre un segmento con pérdida desconocida. Si el cierre falla se conserva el error original y se evita abrir otra conexión. Una cancelación durante la configuración impide activar el nuevo flujo. Los fallos al leer las estadísticas finales ya no impiden el cierre de la cola ni reemplazan una grabación SigMF previa.

En Windows pasaron 153 pruebas dirigidas con receptores simulados. Queda pendiente validar la reconexión con hardware real. La medición local combinada de líneas y ramas fue del 97 % en native_soapy y del 96 % en sdr_acquisition. Para repetir las pruebas con la raíz del proyecto y tests en PYTHONPATH se usa

```text
python -B -X utf8 -m unittest test_sdr_acquisition test_native_soapy test_native_pluto test_sdr_isolation_contracts test_sdr_adapters test_continuous_flow_monitors test_live_workflow test_sigmf_storage
```

## Visores después de una interrupción

Se reprodujo una reconexión con cambio de 8192 a 4096 muestras por segundo. Al recibir solo 8 de las 64 muestras necesarias para una DFT seguida de su inversa, finalizar el visor volvía a publicar el bloque anterior. Ahora se descarta la salida pendiente al reiniciar. El visor de entrada entrega las 8 muestras y la rama procesada espera las otras 56. La prueba verifica el índice inicial, el reloj y los 64 valores reconstruidos.

Una reconexión con la misma tasa también inicia un nuevo historial de picos. En cambio, ante una pérdida breve dentro de la misma recepción se conserva la historia visual y se marca el salto con una fila vacía. El promedio de densidad espectral del nuevo tramo usa únicamente las ventanas posteriores al salto.

En Windows se repitió el lote anterior agregando `test_plot_inspection`. Pasaron 193 pruebas dirigidas y el control estático de 702 archivos. Los ensayos usaron receptores simulados y Qt fuera de pantalla.

## Plazos de la recepción y promedio entre actualizaciones

El plazo total comienza antes de abrir el equipo. El plazo de la primera muestra comienza al activar RX y deja de aplicarse al recibir el primer bloque válido. Cada lectura solicita al controlador como máximo el tiempo restante hasta el primer vencimiento, redondeado hacia arriba al milisegundo. Se vuelve a comprobar el tiempo al recibir los datos. Si vence el plazo total, se conservan solo los bloques ya admitidos y se indica `wall_limit`. Los fallos de lectura de una grabación siguen siendo errores aunque se detecten al vencer el plazo.

La espera entre reconexiones queda acotada por el mismo plazo. El programa comprueba el tiempo antes de reabrir, configurar y reactivar el receptor. Estas verificaciones limitan la admisión de datos y los reintentos. Una llamada nativa que ignore el tiempo solicitado puede tardar más en devolver el control.

En los ensayos con reloj simulado, una primera lectura a los 200 ms con límite de 125 ms dejó intacto el archivo previo. Una interrupción a los 62,5 ms de un presupuesto de 125 ms terminó sin volver a abrir el receptor. Se verificó además el rechazo de una captura que superaba el límite de segmentos en memoria.

Para comprobar el espectro con pantalla lenta se usaron ventanas rectangulares de 64 muestras constantes. Una ventana de amplitud 1 y tres de amplitud 0,25 entre refrescos producen una potencia media de 0,296875 en la fila y un máximo de 1. La media de las últimas dos ventanas vale 0,0625. Pasaron las 162 pruebas del lote de recepción aislada en Windows y el análisis estático de 702 archivos.
