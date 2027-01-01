# SignalLab PC 3.1 · Rediseño del escritorio

Rama de desarrollo `studio/3.1-preview`. Base científica `3042fc37`, que incluye las correcciones posteriores a 3.0.1 en la biblioteca, el actualizador, STFT y las medidas simbólicas. Candidata prevista `3.1.0-rc.1` en Preview. La serie estable continúa en 3.0.1.

## Contrato de paridad

La [matriz](parity.json) conserva las rutas, familias, operaciones documentadas, puertos, acciones, atajos y referencias de la base. Ejecutá `python -B -X utf8 tools/studio_inventory.py` para detectar pérdidas o cambios de identidad. Cada variante sigue usando su servicio y su documento. La matriz comprueba identidades, mientras que los casos de escritorio y la matriz científica prueban el comportamiento.

| Referencia de 3.0.1 | Inventario observado |
| --- | ---: |
| Variantes públicas y rutas anteriores | 125 + 26 |
| Guías de operación y opciones de entrada documentadas | 585 y 991 |
| Opciones de selectores y de entrada observadas | 628 y 281 |
| Artículos de biblioteca y bloques de Flujos | 871 y 48 |
| Atajos y acciones del buscador | 13 y 6 |

La auditoría de formularios usó el código fuente del paquete oficial 3.0.1, SHA-256 `22b514730884b6574170dcccac4e773efe961316c9eb84f5392aefd800028df2`. En Windows, con Qt fuera de pantalla, el área disponible limitó la ventana a 796 × 796. Las 125 variantes abrieron y ninguna presentó desplazamiento horizontal en el formulario inicial. El pico de memoria del recorrido completo fue de 1452 MiB. Las capturas independientes de Inicio, DFT, FIR, CAS, SDR, Proyecto, Biblioteca y Flujos usaron un área virtual de 1366 × 768 al 100 % con fuentes instaladas. Falta contrastar con pantallas físicas.

## Repetir las mediciones

Usá el mismo equipo, escala, fuentes y entorno de Python en las dos revisiones. Fijá `QT_QPA_PLATFORM=offscreen`, `SIGNALLAB_VISUAL_PROFILE=1`, `OPENBLAS_NUM_THREADS=1` y `OMP_NUM_THREADS=1`. Guardá los perfiles del paquete 3.0.1 y de la candidata en carpetas distintas.

```sh
python -B -X utf8 tools/audit_workbench_ux.py --output inventory.json --operations operations.json
python -B -X utf8 tools/measure_workbench_navigation.py --trials 3 --width 1366 --output navigation.json
python -B -X utf8 tools/studio_inventory.py
```

La comparación de inicio y apertura usa medianas de procesos independientes. Se registra cada diferencia de más del 10 % y se mide por separado la interacción normal. La DFT de referencia usa `cos(pi*n/4)` con 64 muestras desde cero. Debe conservar los dos picos de magnitud 32 en los bins −8 y 8 y distinguir el relleno con ceros al aumentar N.

## Decisión de arquitectura

Se conserva Qt Widgets y el ciclo de vida de `WorkbenchWindow`. Los documentos, los formularios y las figuras existentes son la fuente de datos de la interfaz. Los nuevos controles invocan las acciones originales. Matplotlib conserva los cálculos visuales, las exportaciones y el acceso a las muestras. La evaluación de un visor en vivo alternativo requiere evidencia de fidelidad, memoria, licencia y empaquetado. La disposición se guarda aparte de los archivos científicos.

## Seguimiento

| Fase | Evidencia y trabajo pendiente |
| --- | --- |
| 0 · Referencia | Inventario y medidas locales disponibles. Falta réplica Linux y comparación física. |
| 1 · Identidad | Capturas de referencia disponibles. Revisar prototipo y contraste. |
| 2 · Componentes | Unificar las acciones, los estados y la densidad. |
| 3 · Escritorio | Probar navegación, documentos, inspector, paneles y restauración. |
| 4 · Herramientas | Completar recorridos de DFT, señales, convolución, CAS, Laplace, Z e importación. |
| 5 · Figuras | Comparar vistas, trazas, mediciones y exportaciones. Medir el visor en vivo. |
| 6 · Proyecto | Verificar procedencia, sesiones históricas, recuperación y monitor ausente. |
| 7 · Flujos | Validar edición, puertos, problemas, ramas y ejecución finita y en vivo. |
| 8 · Equipos | Ensayar RX virtual, reproducción, desconexión y cierre. Registrar hardware disponible. |
| 9 · Laboratorios | Revisar cada variante con la matriz de paridad. |
| 10 · Ayuda | Verificar guías, teclado, contraste, escala y documentación en español e inglés. |
| 11 · Rendimiento | Comparar inicio, interacción, memoria y transmisión continua. |
| 12 · Preview | Completar casos A–F, controles Windows y Linux, cobertura de líneas ≥ 95 % por plataforma, firmas y actualización desde 3.0.1. |

Cada fase requiere evidencia de la revisión correspondiente. Una captura o una apertura correcta por sí sola no acredita paridad funcional.
