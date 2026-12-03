# Calificación de dispositivos y controladores

La tabla separa la validación simulada de la certificación física. La ruta SoapySDR se limita a las capacidades anunciadas mediante su API, no a todos los modelos existentes. Las aplicaciones de escritorio y CLI ejecutan el controlador en un intérprete externo seleccionado de manera explícita.

| Equipo / revisión | Driver / versión | Plataforma | RX | TX | Configuración y rendimiento | Evidencia / limitación |
|---|---|---|---|---|---|---|
| SDR virtual de SignalLab | Motor de la aplicación | Windows local | Validado mediante simulación | Loopback digital validado | Reloj sintético preciso; perfiles de throughput separados | Demostradores A, J y L, suite `test_sdr_*` |
| SDR virtual de SignalLab | Motor de la aplicación | Linux | Integrado, pendiente matriz de candidato | Integrado, pendiente matriz | Pendiente de evidencia del SHA candidato | No representa un dispositivo físico |
| Doble de API SoapySDR (Pluto) | Stand-in con constantes y métodos de SoapySDR, versión simulada fake-0.8 | Windows local | Validado mediante simulación | Validado mediante simulación de ráfaga, escrituras parciales y cierre | Reloj efectivo, pérdida desconocida, plazo y aislamiento comprobados | `test_sdr_adapters`, `test_driver_runtime`; ningún equipo activado |
| PlutoSDR (revisión y firmware por registrar) | SoapySDR + SoapyPlutoSDR, versiones por registrar | Windows / Linux | Integrado, pendiente prueba física | Integrado, pendiente prueba física controlada | No calificado; CF32 y capacidades anunciadas | El propietario debe registrar las versiones, transporte, configuración solicitada/efectiva y métricas |
| RTL-SDR (modelo y revisión por registrar) | SoapySDR + módulo RTL-SDR, versiones por registrar | Windows / Linux | Integrado, pendiente prueba física | No compatible: receptor | No calificado; rangos dependientes del dispositivo | No ofrecer TX si el hardware no lo anuncia |
| USRP (modelo, revisión y transporte por registrar) | SoapySDR + UHD, versiones por registrar | Windows / Linux | Integrado, pendiente prueba física | Integrado, pendiente prueba física controlada | No calificado; depende de canal, transporte y módulo | Sin hardware disponible en el entorno de ejecución |
| Otros equipos SoapySDR | Módulo no identificado | Windows / Linux | No evaluado por modelo | No evaluado por modelo | No evaluado | El descubrimiento genérico no acredita compatibilidad |
| Tektronix MDO3000 (modelo y firmware por registrar) | PyVISA IVI o PyVISA-py y backend nativo | Windows / Linux | Captura analógica detenida integrada; pendiente prueba física | No aplicable; perfil de solo lectura | Escala y trazas probadas con dobles; rendimiento físico pendiente | `test_instrument_scope`, `test_driver_runtime` |

## Procedimiento de recepción con PlutoSDR

1. Preparar un entorno Python local con SoapySDR y el módulo de PlutoSDR que corresponda a la plataforma. Registrar el sistema operativo, versión del intérprete y librería, versión del módulo, modelo, revisión y firmware. Verificar el inventario de dispositivos con la herramienta oficial del proveedor antes de abrir SignalLab.
2. Abrir SignalLab sin activar TX. Entrar en **Ingeniería experimental → Recepción SDR y grabación**, elegir equipo físico y seleccionar ese intérprete en **Elegir Python de controladores…**. Buscar y seleccionar el Pluto detectado.
3. Elegir un centro dentro de las capacidades anunciadas, una Fs admitida, ganancia manual o AGC y ancho de banda compatible. Utilizar una fuente de señal recibida permitida y un entorno de prueba adecuado. Indicar una cantidad de muestras acotada; comenzar con un registro breve antes de aumentar duración. Guardar el informe de configuración efectiva.
4. Abrir FFT, PSD, waterfall, tiempo y constelación. Comprobar la relación entre el pico en banda base y la frecuencia RF, las unidades, los cursores, continuidad y contadores. Un tono de prueba de referencia requiere un nivel y frecuencia conocidos; no interpretar automáticamente dBFS como dBm.
5. Grabar un SigMF, elegir un intervalo, reabrir el archivo y contrastar muestras, reloj y centro. Si se cambia la tasa o desconecta el equipo, verificar que el estado y las pérdidas se distinguen y que el registro anterior permanece intacto.
6. Si se decide evaluar TX, hacerlo únicamente mediante una prueba física expresamente autorizada y preparada por el propietario, en banco controlado con medidas de aislamiento y atenuación adecuadas y carga apropiada. SignalLab requiere habilitación individual de cada ráfaga y mantiene RX como predeterminado. La validación debe comprobar la emisión y detención mediante instrumentación externa; el recuento del driver por sí solo no demuestra potencia ni salida física. Ninguna prueba automática transmite RF.

## Registro de la prueba física

Guardar una ficha separada por cada combinación de equipo, driver, plataforma y transporte:

- Equipo, modelo, revisión, número de canales (sin divulgar identificadores privados), firmware y fecha.
- Versiones exactas de las bibliotecas y módulos; entorno / backend y sistema operativo.
- Configuración solicitada y efectiva: Fs, centro, ancho de banda, canal, formato y ganancia.
- Modo RX o, únicamente si se autorizó, ráfaga TX; entorno de prueba, duración, tamaño de bloque y FFT.
- Muestras recibidas, procesadas, guardadas, pérdidas conocidas/desconocidas, timeout, desconexión, throughput y memoria.
- Frecuencia y amplitud contrastadas con el valor de referencia, incertidumbre y limitaciones de calibración.
- Identificador del proyecto, SHA-512 de la grabación y evidencia de reapertura; resultado de detención / cancelación.
- Clasificación: hardware real validado, simulación, integración pendiente, no compatible o no evaluado. Acreditar solo los parámetros y condiciones probados.

El cierre definitivo de Fase 10 exige la evidencia física pendiente o la aceptación explícita por el propietario de su alcance. No se adjudica esa decisión en este documento.
