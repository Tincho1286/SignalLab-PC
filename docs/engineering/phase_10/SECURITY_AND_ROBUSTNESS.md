# Seguridad operacional y robustez experimental

Este expediente añade controles a los riesgos históricos; no modifica las excepciones aprobadas de fases anteriores. Las cifras de este documento son pruebas dirigidas de desarrollo, no la matriz limpia de publicación.

| Superficie | Control implementado y evidencia | Estado de calificación |
|---|---|---|
| Controladores nativos | Intérprete externo elegido explícitamente, proceso separado, IPC local con encabezado JSON de 256 KiB y carga binaria de 8 MiB; secuencia estricta, esquema de respuesta, rechazo de claves duplicadas, números no finitos, tamaños inválidos y plazos acotados | Validado con dobles y proceso externo en Windows; Linux y paquetes pendientes |
| Inventario y configuración SDR | Direcciones y canal anunciados; formatos, rangos, resultados y estados comprobados en ambas fronteras. No se admiten comandos arbitrarios de registro o configuración | Validación dirigida de inventarios malformados, rangos, denominadores, tipos y datos binarios |
| Recepción | Un flujo por equipo. El retorno de activación debe ser satisfactorio. Cada buffer se inicializa con valores no finitos para detectar controladores que informan muestras que no escribieron. Conteos y marcas temporales se verifican antes de avanzar reloj o publicar muestras; un cierre fallido invalida el dispositivo | Pruebas con bloque truncado, contador no entero, marca temporal inválida, desconexión, activación rechazada y limpieza fallida |
| Transmisión | Permiso de una ráfaga, manual y acotado por muestras y duración; comparación de valores efectivos y límite de ganancia. Fin de ráfaga obligatorio; no se permite reactivar el mismo permiso. Cierre directo de flujo activo intenta detenerlo; un fallo impide reabrirlo en el mismo proceso | Dobles prueban que no se activa sin permiso, que no se escribe fuera del ámbito y que un fallo no habilita un nuevo flujo. Estado RF físico pendiente |
| Instrumentación | Lista de consultas de solo lectura en la aplicación y en el proceso nativo; respuestas y tamaño verificados. Un error de cierre se registra sin ocultar el fallo original | Dobles VISA y simulador, pruebas de consulta denegada, respuesta inválida, plazos, cierre y recuperación |
| Dependencias opcionales | SoapySDR, módulos de equipo, PyVISA y sus backends son externos y no se instalan ni distribuyen automáticamente; un usuario que selecciona un intérprete debe confiar en su instalación. No se abre un recurso a partir de una sesión importada | El motor científico funciona sin los controladores; auditoría nativa y paquetes del candidato por confirmar |
| SigMF y binarios | Archivo regular, estructura TAR acotada sin enlaces, comprobación de índices, tamaños, formato, huellas de dataset y segmentos; verificación manual de referencias; importación binaria sin tocar bytes y publicación atómica | Pruebas de corrupción, mutación entre pasadas, falta de espacio, cancelación, reapertura y copia; ver [almacenamiento](SIGMF_STORAGE.md) |
| Recursos | Colas finitas, bloques y FFT acotados, presupuestos por estimación, cancelación y publicación de resultados completos. La memoria interna de un driver de terceros no se controla mediante una cuota estricta | [Perfiles medidos](PERFORMANCE.md); revisar los perfiles sobre cada runner candidato |
| Distribución y actualización | SBOM de componentes distribuidos, auditoría de licencias y versiones corregidas, arranque sin dispositivos, preservación de canales, firma del manifiesto e instaladores/portables por plataforma | Pendiente de Quality Gate sobre el mismo SHA; no se modifica LTS |

## Controles de transporte añadidos

Los mensajes se validan en ambos extremos. El proceso nativo exige secuencia creciente exacta y cierra los recursos si recibe un mensaje inválido. El cliente comprueba el tipo de cada campo de la respuesta, el esquema de éxito/error y el identificador de protocolo. Las operaciones SDR comprueban la dirección y el canal real anunciado. Las respuestas de lectura I/Q no se admiten si el contador o las marcas temporales son incoherentes o el buffer contiene datos incompletos. El cliente valida independientemente los datos de capacidades, inventario, rangos y bloques.

La transmisión requiere un permiso nuevo para cada flujo. La activación fallida no abre una ventana de escritura. Ante un cierre fallido, el proceso invalida el dispositivo para impedir su reutilización. El cierre, cancelación o terminación del proceso no constituye una demostración de que el transmisor se apagó eléctricamente: esa comprobación requiere el banco del propietario y no se ejecuta en pruebas automáticas.

En la frontera de flujos, la reserva de memoria incluye el espacio estimado del motor científico antes de empezar a ejecutar; los límites se contrastaron con un presupuesto exacto y otro un byte inferior, preservando el catálogo cuando se rechaza el flujo. La comparación independiente y las wavelets validan también su contexto experimental. Se añadieron oráculos de potencia calibrada, FFT incompleta o de potencia nula, lectura y copia SigMF e importación sin hardware. El CLI se prueba con sesiones guardadas, con el dispositivo virtual y con un doble explícito de los controladores que no accede al equipo físico; las rutas de error preservan el archivo de salida existente.

## Evidencia dirigida

En Windows aprobaron 72 pruebas de transporte, instrumentación, adquisición y ráfagas (18,867 s bajo cobertura). Un lote complementario de 28 pruebas verificó cancelación, cierre fallido, plazo directo VISA y transporte virtual (6,947 s). La suite de seis pruebas de ráfagas fue repetida de manera focalizada para comprobar las rutas de excepción escritas en líneas explícitas.

| Componente | Líneas | Ramas |
|---|---:|---:|
| driver_host | 94,6 % | 96,9 % |
| driver_wire | 98,1 % | 88,9 % |
| driver_runtime | 92,9 % | 85,4 % |
| native_soapy | 99,6 % | 92,3 % |
| sdr_isolation | 97,9 % | 88,8 % |
| sdr_soapy | 94,3 % | 85,4 % |
| sdr_transmission | 100 % | 100 % |
| native_visa | 97,0 % | 92,1 % |
| instrument_application | 96,8 % | 85,7 % |
| instrument_isolation | 100 % | 96,2 % |
| instrument_scope | 94,8 % | 89,3 % |
| instrument_scpi | 93,0 % | 88,5 % |
| instrument_virtual | 100 % | 100 % |
| instrument_visa | 100 % | 100 % |

La cobertura de los procesos nativos se contrasta tanto con su interfaz de despacho real bajo dobles como con una ejecución del entrypoint externo que preserva la separación de los procesos. Se mantienen las pruebas de arranque real mediante el intérprete aislado. No se excluye el código de controladores; las rutas puramente físicas no se simulan como si fueran un resultado de hardware. Las pruebas de este lote se ejecutan con:

```text
python -B -X utf8 -m unittest test_native_soapy test_sdr_isolation_contracts test_sdr_adapters test_driver_runtime test_sdr_acquisition test_sdr_transmission test_instrument_isolation_contracts test_instrument_scope test_instrument_visa
```

La cobertura definitiva, SBOM nativo, paquetes, actualización y revisión de vulnerabilidades se acreditarán sobre el candidato limpio Windows y Linux. No se autoriza la publicación por este informe aislado.

## Consulta de dependencias

El 3 de diciembre de 2026 se consultaron 36 pares de nombre y versión de los requisitos de producción, calidad, ingeniería y contraste SigMF. OSV informó cero avisos coincidentes en PyPI. El evaluador comprueba que las versiones consultadas coincidan con los cuatro archivos de requisitos. [API pública de OSV](https://google.github.io/osv.dev/post-v1-querybatch/) · [Consulta y resultados](evidence/osv-pypi-2026-12-03.json)

El inventario del portable comprueba el origen por huella de las extensiones PyWavelets y la revisión nativa de TLS en Linux. Siguen vigentes las restricciones de MAT/HDF5 y las evaluaciones de CPython, TLS, Qt y Pillow. [Evaluación anterior](../phase_09/SECURITY_REVIEW.md)
