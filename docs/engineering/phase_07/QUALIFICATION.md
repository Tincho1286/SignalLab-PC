# Trazabilidad y calificación de Fase 07

| WP | Implementación | Evidencia reproducible |
| --- | --- | --- |
| 00 | Auditoría y convenciones | Contrato numérico, plan inicial y riesgos de cambio. |
| 01–02 | Palabras exactas y barridos de cuantización o acumulador | Enumeración racional, congruencia de bits, cálculos de RMS y comparación de registros. |
| 03–04 | Diseño por bandas, filtros selectivos, realizaciones I/II/TII y SOS | Evaluación directa en frecuencia y comparación de métodos sobre el mismo formato Q, recurrencias de referencia, polos, estados, eventos y ciclos. |
| 05 | Polifásico, half-band reutilizable, CIC, compensación y cadena | Convolución explícita, comparación por particiones, invariantes de reloj, análisis de bandas de alias e imágenes. |
| 06–08 | ADC, DAC, FFT, dither y sigma-delta | Tablas de transiciones, códigos, DNL/INL, tonos coherentes, potencias y validación de reloj. |
| 09–10 y 16 | Formatos, procedencia y persistencia | Lectura independiente de bytes, sesión reabierta, conversiones CLI y cancelación con destino previo preservado. |
| 11–12 | Workbench, ayuda por modo y ejemplos cargables | Comparación de operaciones de escritorio con el servicio, fórmulas e inspección del resultado. |
| 13–14 | Demostradores A–G y oráculos | `tools/fixed_dsp_demonstrators.py` y pruebas científicas de la suite integral. |
| 15 | Presupuestos, respuesta de escritorio y recuperación | `tools/measure_fixed_dsp.py` ejecuta ocho perfiles a dos escalas, cada uno en un proceso independiente. |
| 17–18 | Matriz acumulativa y revisión | Workflow `mathematics.yml`, Quality Gate 07, informe de distribución, guía de aceptación. |

## Envolvente y riesgo residual

| Área | Límite y alcance |
| --- | --- |
| Palabras exactas | Hasta 4096 bits en operaciones escalares e intercambio. La realización usa hasta 256 bits por formato, 65 536 muestras incluidas las colas y límites conjuntos de trabajo y traza. |
| Filtros y multirrate | Diseño especializado hasta 513 coeficientes. Hasta ocho etapas por cadena, 262 144 muestras acumuladas y 33 554 432 operaciones estimadas. El informe usa 16 384 frecuencias para los picos de imagen y alias de una banda común que termina al 80 % de su Nyquist. Las cifras son estimaciones por rejilla y por etapa. |
| Conversión | ADC y DAC de hasta 16 bits con registro de hasta 131 072 muestras. El DAC y la apertura se evalúan sobre una captura finita. La FFT admite 262 144 muestras y distingue condiciones en que ENOB o relaciones entre potencias no se pueden estimar. |
| Intercambio | Hasta 524 288 palabras, 256 vectores y 128 MiB por archivo, sujetos al presupuesto admisible. El JSON histórico de proyectos se conserva. |
| Cancelación y memoria | Se miden RSS, reserva máxima, tiempo y latencia de cancelación para los perfiles de referencia. La reserva es una estimación. En llamadas nativas, las comprobaciones cooperativas actúan entre operaciones. |
| Distribución | La firma del manifiesto protege la autenticidad del canal de actualización. La firma del ejecutable y la reputación de la descarga se gestionan según la evidencia de distribución y la política vigente. |

La suite acumulativa y los paquetes requieren ambas plataformas sobre un único SHA limpio. Los informes verifican los umbrales globales de 85 % en líneas y 75 % en ramas, y los controles designados de 90 % y 85 %. Las diferencias se computan respecto de 2.4.1 con el mismo criterio de medición. Las pruebas de escritorio automatizadas usan Qt offscreen. La revisión funcional del propietario se registra una vez entregada la Preview. [Incidencias verificables](tracked-findings.json) · [Política de entregas](../RELEASE_POLICY.md)
