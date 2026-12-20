# Auditoría complementaria de la Fase 12

La referencia externa es 70888ab, con 2480 de 2481 pruebas aprobadas en Linux. Las mediciones siguientes son locales en Windows con Qt fuera de pantalla. El cierre requiere contrastar ambos entornos y cumplir también los criterios originales de los paquetes WP00 a WP23.

## Integridad de datos y precisión

**AUD-01 · Alta · fa88dad · Verificación local parcial.** En ResultView.export, elegir resultado.csv para varias curvas confirmaba únicamente la ruta base. El bucle escribía cada derivado de inmediato. Ahora toolbox.py solicita una decisión para el conjunto y batch_export.py prepara los archivos en el mismo volumen. El reemplazo conserva los originales durante la publicación. Si se impide restaurarlos, informa la ubicación de respaldo. SigMF empaqueta datos y metadatos en un único archivo al exportar.

En Windows pasaron las 20 pruebas de `python -m unittest test_batch_export test_reconstruction_studies`. Incluyen cancelación desde la vista, renombrado ante dos conflictos sucesivos, falta de espacio simulada, permisos, interrupción, reintento y aparición de un archivo externo. La reversión cubre excepciones recuperables. La visibilidad simultánea de todos los archivos, la recuperación automática tras terminar el proceso por la fuerza y los volúmenes Linux sin enlaces físicos requieren evaluación adicional.

**AUD-03 · Alta · 19842ca · Verificación local parcial.** En record_measurements.select, una rampa de 0 a 4 con paso de 0,1 s y límites [0, 0,3] devolvía [0, 1, 2]. La búsqueda estricta dejaba fuera 0,30000000000000004. uniform_axis.interval_slice comparte con signal_segment la tolerancia local de ocho unidades de precisión, limitada a un dieciseisavo de muestra. Las mediciones admiten extremos intermedios. La extracción exige puntos de la grilla. La búsqueda evita crear el eje completo.

Pasaron 36 pruebas de `python -m unittest test_record_measurements test_sample_coordinates test_basic_usability`. La rampa incluye ahora cuatro valores y energía 0,9 por integración lineal. Se comprobaron ejes invertidos, límites abiertos, valores intermedios, distintas tasas y orígenes. Queda revisar el resto de las regiones temporales y espectrales.

**AUD-02 · Alta · ff36d3b · Verificación local parcial.** La DFT automática copiaba el reloj sin validarlo. Con tres muestras y Fs = −1 informaba −3 s. Con Fs = "8" fallaba la división y con L explícita se aplicaba otra validación. system_clock normaliza campos numéricos y comprueba la resolución temporal. Se aplica en la vista previa, dft_study, operations, fourier y stft_tools. Una señal JSON de tres muestras a 12 Hz con N = 4 informa 0,25 s y 3 Hz de separación. Se compararon fases con la suma directa, con y sin ventana, superposición DTFT y tres orígenes. Sin tasa se mantiene la frecuencia angular digital.

**AUD-09 · Media · ff36d3b · Verificación local parcial.** record_measurements conservaba el inicio anterior al actualizar parcialmente los metadatos. Comparte con signal_segment la sustitución de las claves del reloj. Con inicio 12 s y desplazamiento de una muestra se obtiene 12,5 s a 2 Hz y se omite el instante si falta Fs. Se comprobó también el desplazamiento por fase en sampling.resample y la posición de los centros STFT. Continúa pendiente el barrido completo de consumidores del reloj.

**REG-01 · Alta · ff36d3b · Corregido localmente.** En el primer grupo pasaron 144 de 145 pruebas. La transformada numérica de Laplace de exp(−t)·Step(t) fallaba al consultar is_finite de un float. numeric_integration convierte los extremos numéricos a escalares simbólicos antes de segmentar. Se verificó la igualdad con 1/(1+jΩ) para Ω = −1, 0 y 1 en interpretación unilateral y bilateral. Se repitió también el recorrido de escritorio hasta el informe y la tabla.

Grupo final de regresión en Windows con Qt offscreen, 163 pruebas aprobadas en 41,118 s. Los grupos se solapan. Con tools, tests y la raíz en PYTHONPATH se ejecutó:

```
python -B -X utf8 -m unittest test_sample_coordinates test_workbench_fourier_variants.FourierVariantContracts.test_both_directions_expose_the_method_on_z_and_laplace test_workbench_fourier_variants.FourierVariantContracts.test_dft_preview_validates_clock_for_automatic_length test_math_sampling_fourier test_time_frequency_library test_audit_followup test_spectral_measurements test_advanced_fourier test_record_measurements test_math_dft_pilot test_audit_numeric_clocks test_math_study_workflows test_experimental_contracts test_experimental_generation
```

## Orden de ejecución y evidencia pendiente

1. Completar protección de archivos y relojes físicos, conservar fórmulas en intercambios y verificar las mediciones y estadísticas.
2. Resolver bloqueos de Qt y el registro de STFT. Medir por separado cálculo, representación, copias, registro y persistencia con idénticos parámetros. Repetir apertura y cierre al menos 20 veces.
3. Consolidar almacenamiento, presupuestos y cancelación antes de extender importación y procesamiento multicanal. Verificar selección, sincronización, comparación, espectrogramas, intercambio y reapertura.
4. Ensayar 1, 2, 4 y 8 canales con 1000, 10 000, 100 000, 543 743, 1, 5, 10 y 20 millones de muestras dentro del presupuesto seguro. Registrar también rechazos, latencia, memoria liberada y errores de integridad.
5. Usar DTMF sintético a 48 kHz con 543 743 filas y dos canales. Comparar con la referencia externa de 16,73 s de registro para 128 × 33 985 coeficientes. Objetivos de importación inferior a 2 s, STFT inferior a 3 s por canal y 6 s para ambos, registro inferior a 500 ms, incremento inferior a 500 MiB por canal y latencia habitual inferior a 100 ms.
6. Validar matemáticamente, actualizar guías y manuales con el ejercicio DTMF, auditar de nuevo el conjunto y presentar evidencia comparable para la Preview. La validación del propietario precede al cierre y a la publicación estable.

## Criterios adicionales de aceptación

Cada casilla requiere evidencia verificable para su alcance completo.

- [ ] AUD-01 corregido y verificado.
- [ ] AUD-02 corregido y verificado.
- [ ] AUD-03 corregido y verificado.
- [ ] AUD-04 corregido y verificado.
- [ ] AUD-05 corregido y verificado.
- [ ] AUD-06 corregido y verificado.
- [ ] AUD-07 corregido y verificado.
- [ ] AUD-08 corregido y verificado.
- [ ] AUD-09 corregido y verificado.
- [ ] AUD-10 corregido y verificado.
- [ ] AUD-11 corregido y verificado.
- [ ] AUD-12 corregido y verificado.
- [ ] Bloqueo de STFT corregido.
- [ ] Almacenamiento científico optimizado.
- [ ] Auditoría transversal de rendimiento completada.
- [ ] Interfaz receptiva durante operaciones extensas.
- [ ] Gestión de memoria verificada.
- [ ] Importación MATLAB optimizada.
- [ ] Detección automática de variables implementada.
- [ ] Reconocimiento de frecuencia de muestreo implementado.
- [ ] Soporte multicanal nativo implementado.
- [ ] Administrador de canales implementado.
- [ ] Visualización multicanal implementada.
- [ ] Procesamiento multicanal implementado.
- [ ] Análisis entre canales implementado.
- [ ] Espectrogramas multicanal implementados.
- [ ] Configuración adaptativa de STFT implementada.
- [ ] Persistencia multicanal verificada.
- [ ] Compatibilidad con proyectos históricos verificada.
- [ ] Pruebas de estrés ejecutadas y documentadas.
- [ ] Validación matemática completada.
- [ ] Pruebas de regresión aprobadas.
- [ ] Biblioteca y ayudas actualizadas.
- [ ] README y manuales actualizados.
- [ ] Auditoría integral posterior completada.
- [ ] Informe comparativo de rendimiento entregado.
- [ ] Ausencia de defectos críticos y altos conocidos pendientes de resolución.
- [ ] Nueva Preview publicada para validación del usuario.

## Hallazgos originales en seguimiento

- AUD-01 — PRIORIDAD ALTA · Sobrescritura involuntaria de archivos durante exportaciones múltiples.
- AUD-02 — PRIORIDAD ALTA · Validación inconsistente de la frecuencia de muestreo en DFT.
- AUD-03 — PRIORIDAD ALTA · Pérdida de la última muestra en intervalos de medición.
- AUD-04 — PRIORIDAD ALTA · Retención de memoria en diálogos de importación.
- AUD-05 — PRIORIDAD MEDIA · Bloqueo de la interfaz durante la importación CSV.
- AUD-06 — PRIORIDAD MEDIA · Pérdida de la definición matemática durante el intercambio CSV.
- AUD-07 — PRIORIDAD MEDIA · Errores de precisión numérica en Bootstrap.
- AUD-08 — PRIORIDAD MEDIA · Paso discreto incorrecto en el importador CSV general.
- AUD-09 — PRIORIDAD MEDIA · Instante inicial incorrecto después del recorte de señales.
- AUD-10 — PRIORIDAD BAJA · Solicitud de muestras adicionales en SDR por errores de redondeo.
- AUD-11 — PRIORIDAD MEDIA · Falso positivo en la validación de diagramas de la biblioteca.
- AUD-12 — PRIORIDAD BAJA · Advertencias de Qt por controles incorrectamente asociados.
