# Requisitos, hitos y matriz de calificación de Fase 10

La ejecución conserva el alcance WP-00 a WP-11 y los criterios de [VALIDATION_MATRIX](../VALIDATION_MATRIX.md). El orden efectivo responde a dependencias: contratos antes de los motores incrementales; almacenamiento y simulación antes de adquisición física; adaptadores y motores antes de exposición integrada. Las comprobaciones dirigidas preceden a una sola matriz integral del candidato limpio; los fallos se diagnostican antes de repetirla.

En 2.8.0 Preview aprobaron la matriz acumulativa y los controles de distribución. El estado de la tabla registra los hitos anteriores a la publicación. La calificación física sigue su matriz por equipo. [Informe final](QUALIFICATION_2.8.0.md) · [Compatibilidad y pruebas físicas](DEVICE_QUALIFICATION.md)

| Paquete | Entrega y evidencia exigida | Estado previo a la matriz |
| --- | --- | --- |
| WP-00 | Estado remoto, candidato, inventario, referencias, riesgos y plan | Auditoría inicial registrada |
| WP-01 | Bloques, Signal, I/Q, unidades, reloj, índices y pérdida observable; aceptar/rechazar muestras, recuperación, presupuesto y cancelación | Contratos, transporte y procedencia integrados en generación, adquisición, instrumentación, almacenamiento y procesamiento. Calificación acumulativa pendiente |
| WP-02 | Generación paramétrica y edición/composición; fórmulas analíticas (fase, frecuencia, chirps, PRBS/MLS, pulsos); tasas, medidas y casos no finitos; integración | Generador en CLI, escritorio y flujos. Edición, composición y medidas ampliadas en escritorio y CLI; medida, normalización y selección en flujos. Calificación acumulativa pendiente |
| WP-03 | STFT, NOLA/COLA, reconstrucción, CWT, DWT, umbralización y señales complejas; oráculos y escalas | STFT y wavelets integradas en escritorio, Python y CLI. Flujos con inversa STFT, espectros de ventana, reconstrucción y umbral wavelet. Calificación acumulativa pendiente |
| WP-04 | NCO, mezcla, DDC/DUC, FIR/IIR, remuestreo, PSD/STFT incremental, medidas y eventos; particiones irregulares, discontinuidad, saturación y prueba prolongada | Procesadores integrados en captura digital y flujos finitos. Calificación sostenida y física pendiente |
| WP-05 | API de capacidades, virtual y adaptadores RTL/Pluto/USRP; configuración solicitada/efectiva, test de drivers ausentes y errores; RX predeterminado y TX seguro | RX y ráfaga TX exclusiva por autorización en proceso externo con pruebas de doble. Loopback digital en Qt, Python y CLI. Paquetes y calificación física pendientes |
| WP-06 | Laboratorio SDR integrado, adquisición de fondo, FFT/PSD/waterfall/temporal/IQ/constelación, medidas, cursores, captura/reproducción y pérdidas distinguibles | Escritorio y CLI verificados localmente con fuente virtual y SigMF. Recepción por proceso aislado. Calificación sostenida y física pendientes |
| WP-07 | Contrato instrumental, perfiles SCPI, adaptadores virtual y opcional físico, timeout, binario/restricciones, salida segura | Perfil de osciloscopio en Python, CLI y escritorio. Proceso de controladores externo aislado probado con VISA de prueba. Calificación física y comprobación de paquetes pendientes |
| WP-08 | SigMF, formatos intercalados endian, captura atómica, intervalos/acceso incremental, interop externa, referencias y recuperación | Motor, CLI y escritorio integrados, contraste SigMF-Python y perfiles prolongados locales. Importación binaria sin recodificar, referencias recuperables, exportación y copia. Calificación acumulativa pendiente |
| WP-09 | Proyectos, comparación explícita de reloj/frecuencia/calibración, nodo de flujos finitos, API/CLI/Qt, biblioteca temática y F1 | Nodos finitos, wavelets, comparación modelo–experimento y señales reutilizables integrados. El flujo usa intervalos SigMF previamente verificados, no accesos externos automáticos. Calificación acumulativa pendiente |
| WP-10 | Doce demostradores A–L, seguridad, perfiles y pruebas físicas donde disponibles | A–I y L ejecutados con referencias independientes en Windows; J medido en seis perfiles y una captura nominal de 10 s; K pendiente físico. Optimizaciones FFT verificadas. Auditoría y calificación acumulativa pendientes |
| WP-11 | Quality Gate, Windows y Linux mismo SHA, cobertura, paquetes y actualizador, guía del propietario, 2.8.0 Preview | Control acumulativo implementado y probado con rechazos de evidencia incompleta o alterada. Matriz, paquetes y publicación pendientes |

## Oráculos y aceptación

- A: exponencial compleja de frecuencia y fase conocidas a través del dispositivo virtual; comprobar valores/muestras, amplitud, reloj y procedencia.
- B/C: mezcla con frecuencia conocida, convolución explícita y rejilla racional independiente; amplitud, imágenes, reloj y continuidad a través de bloques irregulares.
- D/E: chirp con derivada analítica de la fase, señales impulsivas, STFT/inversa con pesos y extensión explícitos, wavelets con contraste analítico/externo y error de reconstrucción.
- F: referencia externa SigMF y muestras binario intercaladas con valores y endianness conocidos; ida/vuelta y verificación de extensión y metadata.
- G: modulación existente y canal de referencia con símbolos/bits alineados; contraste de EVM, SER y BER cuando se conoce la verdad de referencia.
- H: simulación vs adquisición/reproducción, desajuste temporal y de frecuencia conocidos, calibración y ruido documentados.
- I: captura de traza instrumental virtual/perfil concreto, unidades/escala conocidas; probar timeout, respuesta truncada y errores sin activar salida.
- J: adquisición/reproducción prolongada virtual; perfiles 1/2/5/10/20/40 MS/s donde sea viable, contadores separados, tiempo, memoria, disco y cancelación; no afirmar rendimiento físico.
- K: matriz de compatibilidad por dispositivo/driver/plataforma/revisión. Ejecución física sólo sobre equipos realmente disponibles, con evidencia separada. Preparar instrucciones de PlutoSDR sin activar TX por defecto.
- L: proyecto experimental persistido, reapertura y repetición de flujo; comparación de resultados desde Qt, Python y CLI sin importar Qt en rutas headless.

## Límites de calificación

Las pruebas de rendimiento deben identificar tamaño de bloque, FFT, formato, carga, duración, tasa solicitada y efectiva, latencia, CPU, memoria, escritura y pérdidas. Medir por separado transporte, procesamiento y frecuencia de dibujo. Los presupuestos iniciales se registran en los contratos; se ajustarán por evidencia de los perfiles y se distinguirán las cuotas de las estimaciones. Toda operación que no preserve el significado científico al dividirse en bloques se delimitará como finita.

El Quality Gate exige ≥85 % de líneas y ≥75 % de ramas globales, ≥90 % de líneas y ≥85 % de ramas para cada módulo crítico histórico y nuevo, sin excluir adaptadores completos ni reducir denominadores. La matriz incluye pruebas funcionales automatizadas de escritorio; no introduce pruebas obligatorias de DPI. La publicación requiere los controles aplicables aprobados, paquetes de ambas plataformas, firma, hashes, auditoría de dependencias y actualización desde 2.7.4 y 2.0.0 en aislamiento. Las integraciones físicas pendientes se identifican por combinación y no se califican por simulación. La aceptación final física o del alcance corresponde al propietario.
