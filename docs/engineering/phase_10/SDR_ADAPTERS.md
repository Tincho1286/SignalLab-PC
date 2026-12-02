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

La capa SoapySDR se importa al solicitar descubrimiento o apertura. Un bloque con sello de tiempo válido registra el contador entero en nanosegundos y mantiene un eje en segundos relativos a ese anclaje. El controlador puede informar saturación con un número de pérdidas indeterminado. En ese caso, el siguiente bloque abre un segmento nuevo y conserva un índice basado en muestras observadas. Se registra también la aparición tardía de un reloj válido, la discontinuidad de los sellos y el reinicio explícito del flujo. La telemetría diferencia muestras recibidas, timeouts, saturaciones, pérdidas conocidas y eventos de pérdida desconocida.

El adaptador virtual puede generar tonos o recibir `Signal` para reproducir un registro. Configura una simulación determinista con las tasas admitidas por la fuente. Se pueden inyectar timeouts, descarte de bloques, saturación, errores y desconexión en una lectura numerada. Las pérdidas conocidas avanzan el índice. Las desconocidas cambian la base a índices observados. El loopback digital exige una acción explícita y presenta el registro cuando se vuelve a iniciar RX.

## Transmisión de una ráfaga

El método de transmisión física recibe configuración explícita, registro I/Q, confirmación y límite de duración. Requiere un equipo en reposo y un canal TX anunciado. Comprueba valores en `[−1,1]`, tasa y centro de la señal y coincidencia exacta de tasa y centro efectivos con los solicitados. El presupuesto admite hasta un segundo y un millón de muestras. El estado `transmitting` se publica durante la operación. Se puede solicitar detención entre llamadas al driver. Se escriben únicamente los datos de la ráfaga y se cierra el stream tras éxito, error o cancelación. La prueba automatizada usa un doble de driver y valida las muestras aceptadas, los flags, la detención y la limpieza; la recepción física de la ráfaga requiere un ensayo controlado posterior.

## Instalación y prueba física

Para probar desde un entorno Python configurado, instalá la biblioteca SoapySDR del sistema, su binding para la versión del intérprete y el módulo PlutoSDR, RTL-SDR o UHD correspondiente. Comprobá la detección con la utilidad oficial del driver antes de abrir SignalLab. La integración de un entorno externo compatible desde los paquetes portables y los procedimientos específicos del propietario forman parte de la calificación pendiente. Se recomienda un ensayo de recepción antes de autorizar una ráfaga TX cableada y atenuada. La orden de prueba define equipo, frecuencia, tasa efectiva, ancho de banda, nivel y duración.
