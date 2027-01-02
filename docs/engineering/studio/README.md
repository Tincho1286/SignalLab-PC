# SignalLab PC 3.1 · Rediseño del escritorio

La [Preview 3.1.0-rc.2](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.1.0-rc.2) se publicó desde `main` en la revisión `e1186f1b`. Incluye importación y reproducción de SigMF, el gestor de señales y herramientas RF. [Guía de RC2](../../releases/v3.1.0-rc.2.md)

La [Preview 3.1.0-rc.1](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.1.0-rc.1) se publicó desde `main` en la revisión `b3660fd7`. La base científica `3042fc37` incluye las correcciones posteriores a 3.0.1 en la biblioteca, el actualizador, STFT y las medidas simbólicas. La serie estable continúa en 3.0.1.

## Escritorio en uso

[Notas de la candidata 3.1.0-rc.1](../../releases/v3.1.0-rc.1.md)

[Inicio de 3.0.1](screens/inicio-3.0.1.png) · [Inicio de 3.1](screens/inicio.png) · [Tema claro](screens/inicio-claro.png)

[DFT con ayuda de N](screens/dft-inspector.png) · [CAS junto al informe](screens/dft-cas.png) · [Flujo con tres etapas y minimapa](screens/flujos.png) · [Comparación FIR](screens/fir-compare.png)

[Dos espectrogramas](screens/channels.png) · [Selector de figuras](screens/picker.png) · [Visores sincronizados](screens/pair.png) · [Módulo y fase de S₂₁](screens/rf.png)

Las capturas se tomaron con Qt en Windows, en un área virtual de 1366 × 768 al 100 %. El buscador, las sesiones y los accesos directos están en Inicio. La barra de actividad permite pasar de una disciplina a Proyecto, Flujos, Equipos o Biblioteca. El menú de documentos conserva los títulos completos y las pestañas se desplazan cuando falta ancho.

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
python -B -X utf8 tools/measure_workbench_navigation.py --interactions --width 1366 --output interactions.json
python -B -X utf8 tools/studio_inventory.py
python -B -X utf8 tools/capture_candidate_ui.py --output capturas --size 1366 768 --examples
python -B -X utf8 tools/measure_experimental_stream.py --profile live-paint
```

La comparación de inicio y apertura usa medianas de procesos independientes. Se registra cada diferencia de más del 10 % y se mide por separado la interacción normal. La DFT de referencia usa `cos(pi*n/4)` con 64 muestras desde cero. Debe conservar los dos picos de magnitud 32 en los bins −8 y 8 y distinguir el relleno con ceros al aumentar N.

## Decisión de arquitectura

Se conserva Qt Widgets y el ciclo de vida de `WorkbenchWindow`. Los documentos, los formularios y las figuras existentes son la fuente de datos de la interfaz. Los nuevos controles invocan las acciones originales. Matplotlib conserva los cálculos visuales, las exportaciones y el acceso a las muestras. La evaluación de un visor en vivo alternativo requiere evidencia de fidelidad, memoria, licencia y empaquetado. La disposición se guarda aparte de los archivos científicos.

## Resultados de la comparación

En la revisión `c8410a71`, la auditoría de los 125 formularios reprodujo los mismos valores predeterminados, selectores, opciones, pestañas de resultados, ejemplos y guías de la referencia. Solo variaron los tiempos de apertura. El pico de memoria fue de 1448 MiB frente a 1452 MiB en 3.0.1. La matriz conserva 26 rutas históricas, 48 bloques y 871 artículos. El buscador pasó de 6 a 13 acciones.

Las medianas de tres procesos por tarea y versión se midieron en Windows, con Qt fuera de pantalla a 1366 × 768. Cada celda indica 3.0.1 → escritorio 3.1 en milisegundos.

| Tarea | Inicio | Primera apertura | Reapertura | Cálculo | Figura |
| --- | ---: | ---: | ---: | ---: | ---: |
| Señal temporal | 3048 → 2745 | 766 → 789 | 8,8 → 9,7 | 857 → 891 | 124 → 124 |
| Enlace digital | 2879 → 2782 | 283 → 309 | 4,6 → 6,0 | 60 → 65 | 106 → 111 |
| Generación | 2949 → 2831 | 335 → 333 | 5,9 → 7,4 | 50 → 49 | 194 → 195 |

La mayor diferencia en primera apertura fue del 9 % en el enlace digital. Las reaperturas tardaron hasta 1,5 ms más. El ensayo de renderizado en vivo con datos virtuales y 12 actualizaciones por vista dio un percentil 95 de 54 ms para FFT y 58 ms para tiempo. Falta comprobar la cadencia sostenida y el objetivo de 30 cuadros por segundo con adquisición continua.

En el ensayo FIR a 48 kS/s se aplicó un tono complejo de 6 kHz a dos diseños de 63 coeficientes. El retardo de grupo fue de 31 muestras en ambos. La magnitud en el tono pasó de 1,005 a 0,004 al cambiar los bordes de 0,3π–0,4π a 0,1π–0,2π. Las columnas A y B distinguen la entrada y la salida por rótulo y color. La comparación mantiene el eje común y las muestras originales.

La prueba de monitor virtual procesó 30 millones de muestras a una tasa nominal de 1 MS/s sin rechazos. Simuló 30 segundos de señal con ejecución acelerada. El buzón del visor conservó el cuadro más reciente. Esta medición corresponde al transporte y al cálculo, con la calificación física y la cadencia de pantalla pendientes.

En `c6574668` se midieron 24 acciones de cada tipo tras dos repeticiones de calentamiento. El percentil 95 de cambio entre CAS y DFT fue de 6,9 ms, el del inspector de 4,3 ms, el del modo enfoque de 5,1 ms y el de la navegación por iconos de 14,8 ms. El ensayo incluye el procesamiento de eventos de Qt en un área virtual de 1366 × 768.

## Recorridos de aceptación

En la revisión `1c133da7`, el percentil 95 de las cuatro acciones de escritorio estuvo entre 4,4 y 15,7 ms. Frente a 3.0.1, las primeras aperturas variaron un +0,1 % para la señal temporal, un +2,9 % para el enlace digital y un −0,5 % para generación. El cálculo temporal pasó de 872 a 990 ms en ese ensayo.

En `6764476c`, cinco pares de ejecuciones alternadas de 3.0.1 y 3.1 dieron medianas de 2940 y 2860 ms para el inicio, 794 y 789 ms para la primera apertura de señal temporal, 909 y 914 ms para el cálculo y 128 y 129 ms para la figura. Se midieron 125 formularios y 2610 configuraciones. Solo difirieron los tiempos de apertura. El recorrido de 3.1 tuvo un pico de 1456 MiB.

Una fuente virtual a 192 kS/s y actualización a 60 Hz entregó 46,36 cuadros distintos por segundo por visor durante 20 s en una prueba anterior. Otra prueba a 48 kS/s detectó diferencias de un bloque durante el cálculo del segundo espectro. Los visores ahora preparan las imágenes con un único plazo de actualización y entregan la pareja completa en una sola operación. La interfaz puede seguir leyendo el cuadro anterior mientras se prepara el siguiente.

La revisión `652782b4` añadió el acceso a varios canales en STFT y el selector compartido de figuras. Se verificaron dos tonos de 6 kHz y 3,5 kHz a 48 kS/s, y la apertura simultánea de DFT y DFT inversa con cierre independiente. El selector conserva los controles propios de cada figura.

En una sola selección se abrieron también la DTFT de un impulso, con 9 puntos entre 0 y π/4, y las medidas de energía de una señal continua, con 11 muestras entre −2 y 2 s. Se comprobó el origen de ambos registros en el proyecto. Al editar la expresión de energía se retiró su gráfico del selector y la DTFT siguió abierta.

Los ensayos locales se ejecutaron con datos sintéticos, Qt fuera de pantalla y el motor de la aplicación. Cada recorrido indica lo que falta comprobar antes de la publicación.

| Caso | Evidencia | Pendiente |
| --- | --- | --- |
| A · DFT | Se exportó el informe HTML del coseno y se reutilizó su espectro en IDFT. Se recuperaron las 64 muestras con tolerancia de 10⁻¹². Al aumentar N a 256 se conservaron las 64 muestras observadas. En el eje centrado, A y B leyeron −8 y 8 con magnitud 32. El CSV de extremos identifica los 17 puntos del intervalo y el nombre del eje. | Comparar los pasos de la tarea en ambos sistemas. |
| B · FIR | Dos filtros de 63 coeficientes, dos pares de bordes y retardo de 31 muestras. La comparación conserva la referencia de ambos registros al cambiar el tema. | Probar la misma secuencia con la exportación de las mediciones. |
| C · Flujos | El aviso identifica el puerto «Registro con Fs» al quitar el cable del tono. Deshacer lo restaura. El ensayo a 48 kS/s mantuvo 6 kHz durante la edición, pausó la vista con la recepción activa y reabrió el JSON sin arrancar la fuente. Al reiniciar se aplicaron 3,5 kHz. Los índices coincidieron en las 1289 consultas de ambas ejecuciones, sin pérdidas. | Repetir el ensayo prolongado con la revisión final. |
| D · Comunicaciones | Las muestras y las métricas de tres enlaces 4-PSK de 160 bits coincidieron con el servicio de cálculo. Se usaron semillas 15, 41 y 2026, Eb/N₀ de 0, 6 y 14 dB y sincronización ideal, asistida y estimada. Los errores fueron 10, 72 y 0 respectivamente. La señal transmitida se reutilizó en DFT. | Comprobar la reapertura de los tres experimentos en ambos sistemas. |
| E · RF | La red sintética Touchstone de 50 Ω y 80 frecuencias entre 1 y 20 MHz muestra módulo y fase de S₂₁ con eje común. Se verificaron ambas curvas, los cursores, la exportación Touchstone y la carta de Smith. | Ensayar con datos medidos cuando haya equipo disponible. |
| F · Recuperación | El guardado de dos señales de 262144 muestras tuvo una mediana de 70 ms en `b27f5007`. Tras interrumpir el proceso con DFT y CAS abiertos en 1920 × 1080, se recuperaron los dos borradores, las muestras y la división a 1366 × 768 en `6764476c`. | Verificar un cambio de monitor físico. |

## Seguimiento

| Fase | Evidencia y trabajo pendiente |
| --- | --- |
| 0 · Referencia | Inventario y medidas en Windows. Pendientes la réplica Linux de la auditoría y el contraste con pantallas físicas. |
| 1 · Identidad | Temas claro y oscuro, tarjetas, paneles, botones y diagramas renovados. Contraste mínimo observado de 5,69 y 4,93 para texto en superficies principales. Falta la revisión presencial de las tareas. |
| 2 · Componentes | Acciones compartidas por menú y buscador, controles compactos, estados de foco y temas. Pendiente la revisión de diálogos especializados. |
| 3 · Escritorio | Inspector, problemas, tareas, registro, vista dividida y disposiciones personalizadas. Probados el cambio de documento y la restauración de borradores. Falta probar varios monitores. |
| 4 · Herramientas | DFT de 64 muestras con picos −8 y 8 de magnitud 32. Se conservó L al aumentar N a 256. Comprobadas la exportación y la reutilización en IDFT. |
| 5 · Figuras | Comparación con eje común, medidas sobre curvas vinculadas y aviso de reducción visual. Se comprobaron exportaciones CSV y la conservación de unidades en ejes compartidos. |
| 6 · Proyecto | Sesiones recientes, protección de borradores, selección múltiple y filtro de resultados sin vínculos. Probada la recuperación de sesiones históricas y de la división al reabrir ambos documentos en una pantalla virtual más chica. |
| 7 · Flujos | Minimapa, alineación, copias de ramas, deshacer y rehacer conexiones, bloques y posiciones. Pendiente un ensayo prolongado de edición y captura con fuente virtual. |
| 8 · Equipos | Pausa independiente de la recepción, comparación de las primeras dos salidas de un flujo y vista RF con módulo y fase. Ensayos con generador virtual y red sintética. |
| 9 · Laboratorios | Se prepararon las 583 guías de cálculo con datos de prueba. Se obtuvieron 581 resultados y dos rechazos previstos al pedir momentos no finitos de Cauchy. Las dos rutas de adquisición física se comprueban por separado con fuentes de prueba. |
| 10 · Ayuda | F1 junto al campo, copia del ejemplo de la operación activa, pruebas de guías y diez perfiles virtuales entre 100 y 200 %. Pendientes la lectura con tecnología de asistencia y la revisión de textos largos en pantallas físicas. |
| 11 · Rendimiento | La revisión publicada pasó los perfiles de navegación, álgebra y Biblioteca en ambos sistemas. Los ensayos con recepción virtual midieron la entrega de cuadros y las pérdidas. |
| 12 · Preview | Publicada `3.1.0-rc.1` con la matriz y las cinco revisiones aprobadas. Se verificaron los instaladores, el manifiesto firmado y la actualización desde 3.0.1. |

## Integración y publicación

La [calificación de `b3660fd7`](https://github.com/Tincho1286/SignalLab-PC/actions/runs/53218998226) pasó 3.809 pruebas por plataforma. Windows cubrió 102.815 de 105.937 líneas (97,05 %) y Ubuntu cubrió 102.792 (97,03 %). La [integración en main](https://github.com/Tincho1286/SignalLab-PC/actions/runs/53218986738) aprobó sus cinco controles.

Los instaladores conservaron una sesión al actualizar desde 3.0.1 y rechazaron descargas alteradas. Se comprobaron los hashes de los 18 adjuntos, el manifiesto firmado y la selección de 3.1 al habilitar preliminares en Windows y Linux. El canal estable ofrece 3.0.1. [Informe de calificación](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.1.0-rc.1/quality-gate-12.md)

## Validación de RC2

La [matriz de RC2](https://github.com/Tincho1286/SignalLab-PC/actions/runs/53251753527) completó 3.823 pruebas por sistema. La cobertura de líneas alcanzó el 96,96 % en Windows y el 96,94 % en Linux. Los dos instaladores actualizaron RC1 y conservaron la sesión. [Informe de publicación](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.1.0-rc.2/quality-gate-12.md)

La [suite de `6764476c`](https://github.com/Tincho1286/SignalLab-PC/actions/runs/53155570120) aprobó 3808 pruebas y los dos portables. Windows cubrió 102753 de 105878 líneas (97,05 %) y Ubuntu cubrió 102733 (97,03 %). Las modificaciones posteriores de RF, cursores y sincronización requieren una nueva medición.

En `3f391056`, la [matriz de escritorio](https://github.com/Tincho1286/SignalLab-PC/actions/runs/53114597874) pasó en Windows y Linux. La [suite integral](https://github.com/Tincho1286/SignalLab-PC/actions/runs/53114805453) registró 3804 pruebas aprobadas en Windows, con 102475 de 105589 líneas cubiertas (97,05 %) y 35200 de 38258 ramas (92,01 %). El límite de 45 minutos interrumpió la construcción del paquete en Windows y la suite de Linux. El siguiente ensayo usa 100 minutos en Windows y 85 en Linux. La calificación de la entrega requiere resultados de la revisión final en ambas plataformas.

La rama `develop` se integró en `43c57598`. Los dos commits exclusivos quedaron en el historial de desarrollo y en el tag histórico `v2.9.11`. La [matriz de integración](https://github.com/Tincho1286/SignalLab-PC/actions/runs/53108619042) pasó en ambos sistemas antes de eliminar la rama.

La rama temporal `studio/3.1-preview` se eliminó tras confirmar que todos sus commits estaban en `main`. La publicación de una estable 3.1 requiere una autorización posterior. [Procedimiento de distribución](../../development/releases.md)
