# Adaptadores SDR y calificación de dispositivos

El contrato de dispositivo expone identificación, canales, rangos, configuración solicitada, admitida y efectiva, lectura, detención y telemetría. El registro usa la tasa y frecuencia leídas del equipo después de aplicar los ajustes. Los errores de controlador, permisos, ocupación, tiempo de espera y desconexión tienen estados diferenciados.

| Familia | Ruta de integración | Capacidad implementada | Evidencia actual |
| --- | --- | --- | --- |
| SDR virtual SignalLab | Adaptador Python y `SampleBlock` | Generación, reproducción, RX y ráfaga por loopback digital | Pruebas locales con tono de referencia, índices, ganancia, pérdidas y desconexiones |
| PlutoSDR | SoapySDR y módulo PlutoSDR del fabricante o distribución | RX por CF32, reporte de configuración efectiva y API de ráfaga TX si el canal la anuncia | Contrato ejercitado con doble de SoapySDR. Prueba física, driver, firmware y plataforma pendientes |
| RTL-SDR | SoapySDR y módulo RTL-SDR | RX por CF32 de los canales anunciados | Prueba física, revisión de hardware, driver y plataforma pendientes. El dispositivo es receptor |
| USRP | SoapySDR y módulo UHD | RX por CF32 y API de ráfaga TX si el canal la anuncia | Prueba física, versión UHD, modelo, transporte y plataforma pendientes |
| Otros SoapySDR | Descubrimiento explícito y capacidades del canal | Ruta genérica CF32 sujeta al contrato del driver | Compatibilidad por equipo pendiente de evaluación |

En el entorno actual se verificó Windows con el dispositivo virtual y un doble que reproduce la API de SoapySDR. Las ruedas, drivers y dispositivos físicos se califican por plataforma y versión. [API de Python de SoapySDR](https://github.com/pothosware/SoapySDR/wiki/PythonSupport) · [API de dispositivo](https://pothosware.github.io/SoapySDR/doxygen/latest/classSoapySDR_1_1Device.html)

Las 13 pruebas dirigidas aprobaron en Windows. Las líneas y ramas cubiertas fueron 91/93 y 24/26 en el contrato, 317/335 y 90/104 en SoapySDR, y 172/179 y 50/58 en el adaptador virtual. Las pruebas incluyen lectura efectiva del reloj, interrupciones, control de cierre tras error, detención durante ráfaga y simulación de cancelación. Estos resultados dependen del doble de driver para toda operación de SoapySDR.

## Reloj, interrupciones y recepción

La capa SoapySDR se importa al solicitar descubrimiento o apertura. En escritorio y CLI se mantiene en un proceso Python externo. El proceso de SignalLab conserva los contratos de capacidades, configuración efectiva y reloj. Los bloques viajan en formato complejo de 32 bits con un encabezado acotado que incluye cantidad de muestras, flags y marca temporal.

Un bloque con sello de tiempo válido registra el contador entero en nanosegundos y mantiene un eje en segundos relativos a ese anclaje. El controlador puede informar saturación con un número de pérdidas indeterminado. En ese caso, el siguiente bloque abre un segmento nuevo y conserva un índice basado en muestras observadas. Se registra también la aparición tardía de un reloj válido, la discontinuidad de los sellos y el reinicio explícito del flujo. La telemetría diferencia muestras recibidas, timeouts, saturaciones, pérdidas conocidas y eventos de pérdida desconocida. La procedencia incluye la versión de SoapySDR y la del intérprete.

El adaptador virtual puede generar tonos o recibir `Signal` para reproducir un registro. Configura una simulación determinista con las tasas admitidas por la fuente. Se pueden inyectar timeouts, descarte de bloques, saturación, errores y desconexión en una lectura numerada. Las pérdidas conocidas avanzan el índice. Las desconocidas cambian la base a índices observados. El loopback digital exige una acción explícita y presenta el registro cuando se vuelve a iniciar RX.

## Transmisión de una ráfaga

El método de transmisión física recibe configuración explícita, registro I/Q, confirmación y límite de duración. Requiere un equipo en reposo y un canal TX anunciado. Comprueba valores en `[−1,1]`, tasa y centro de la señal y coincidencia exacta de tasa y centro efectivos con los solicitados. El presupuesto admite hasta un segundo y un millón de muestras. El estado `transmitting` se publica durante la operación. Se puede solicitar detención entre llamadas al driver. Se escriben únicamente los datos de la ráfaga y se cierra el stream tras éxito, error o cancelación. La prueba automatizada usa un doble de driver y valida las muestras aceptadas, los flags, la detención y la limpieza; la recepción física de la ráfaga requiere un ensayo controlado posterior.

## Instalación y prueba física

Para probar desde un entorno Python configurado, instalá la biblioteca SoapySDR del sistema, su binding para la versión del intérprete y el módulo PlutoSDR, RTL-SDR o UHD correspondiente. Comprobá la detección con la utilidad oficial del driver. En **Recepción SDR y grabación**, seleccioná Equipo físico, elegí el Python de controladores y buscá el equipo. La misma preferencia se utiliza en VISA. Podés consultar el inventario desde CLI con `experiment sdr-devices --driver-python RUTA_ABSOLUTA` y el argumento `--driver` si querés limitar la búsqueda a un módulo. El entorno debe tener sus controladores disponibles dentro del propio intérprete. La configuración se guarda localmente y requiere una selección explícita del dispositivo para abrirlo.

El proceso aislado se probó con un doble independiente de SoapySDR para verificar el descubrimiento, la lectura binaria, los ajustes efectivos y una saturación que abre un segmento nuevo. El perfil RX rechaza ajustes o apertura de streams TX sin la autorización específica de una única ráfaga. Esa autorización se verifica independientemente en el proceso de controladores, limita canal, configuración, plazo y cantidad de muestras, exige ganancia manual y se elimina al concluir. Antes de activar TX se comprueban los ajustes efectivos, incluida la ganancia. El proceso rechaza escrituras fuera de la ráfaga y emite END_BURST en la última muestra.

La opción **Ráfaga TX / loopback** del laboratorio SDR comienza siempre en modo virtual. Para una prueba física hay que seleccionar un equipo detectado, cargar un registro temporal normalizado con Fs, configurar el centro y la ganancia y confirmar los parámetros expresamente. El registro de proyecto es un comprobante no ejecutable con muestras aceptadas por el driver, ajustes solicitados/efectivos y huella de la fuente. El recuento no mide potencia RF ni garantiza la emisión de cada muestra. La detención y el límite de tiempo actúan sobre las llamadas del proceso; el estado eléctrico del equipo ante desconexión o bloqueo requiere calificación física. Una prueba de TX física requiere autorización, un entorno controlado, frecuencia, tasa, ancho de banda, nivel y duración definidos. No se incluye transmisión automática en proyectos o flujos y no se reanuda tras desconectar.

La calificación de portables, drivers reales y dispositivos físicos sigue pendiente.

Las 29 comprobaciones dirigidas del lote de recepción, transporte aislado y escritorio en Windows aprobaron. La cancelación durante una lectura simulada bloqueada por 60 segundos terminó el proceso en menos de tres segundos desde la orden de cancelación. El mismo conjunto verificó que el flujo rechazara una apertura TX directa en el perfil RX, conservara dos segmentos ante saturación y registrara 1,92 MS/s efectivos ante una solicitud de 2 MS/s. El doble del driver suministró deliberadamente esa diferencia de tasa.

El lote posterior de TX, RX y escritorio reúne 33 pruebas dirigidas aprobadas en Windows (`python -B -X utf8 -m unittest test_sdr_adapters test_driver_runtime test_sdr_transmission test_sdr_desktop test_sdr_acquisition`, 14,099 s). El doble aislado recibió ocho muestras complejas con escrituras parciales, un único END_BURST y cierre comprobable. Rechazó configuración y apertura TX fuera de la autorización. Las pruebas del recorrido virtual confirmaron igualdad de las muestras, procedencia, autorización por ráfaga, rechazo explícito en el diálogo y persistencia CLI sin reemplazar un proyecto cuando falta confirmación. No se activó hardware físico.
