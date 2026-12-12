# Recepción, continuidad y visores en vivo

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
