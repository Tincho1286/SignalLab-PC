# Requisitos y verificación de Fase 09

La calificación acumulativa exige ≥85 % de líneas globales, ≥75 % de ramas globales y ≥90 % de líneas y ≥85 % de ramas en los componentes críticos en ambos sistemas. La matriz incorpora once componentes críticos de las fronteras nuevas y pruebas de comportamiento por requisito. [Criterios vigentes](../VALIDATION_MATRIX.md#criterios-vigentes) · [Resultados de 2.7.0](QUALIFICATION.md)

## Corrección de la espera en el ejemplo de Biblioteca

En el candidato `d9d3a57`, la suite de Linux agotó la espera de cinco segundos del caso que ejecuta RF y Fourier desde la Biblioteca. El caso se reprodujo de forma aislada en Windows con cobertura de ramas. La captura de los hilos mostró al trabajador ejecutando el flujo mientras Coverage.py leía y analizaba código fuente para resolver las ramas del cálculo. Con instrumentación, la espera observada fue de 4,327 s para RF y de 3,200 s para Fourier en una corrida que completó ambos tramos. En la corrida que falló, el trabajador seguía activo al vencer la espera.

El caso usa ahora la espera de 12 s que ya emplean otras pruebas de escritorio con cálculos compuestos. Conserva el trabajador real, las verificaciones de procedencia y el oráculo para las 1097 muestras. El trabajo breve de escritorio en Linux incorpora ese caso con la misma configuración de cobertura, para comprobarlo antes de relanzar la matriz. Los límites de ejecución de los perfiles científicos y los criterios de calificación siguen vigentes. [Suite Linux original](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46693903218/job/142808616081)

## Corrección de los controles de archivo DSP y respuesta de escritorio

El candidato `a8b72d0` completó las 1839 pruebas integrales en cada plataforma y alcanzó los umbrales de cobertura. La calificación DSP posterior reveló que su demostrador comparaba el documento persistido contra el resultado del motor, al que el archivo añade los identificadores de la salida, el sistema y las señales de referencia. La comprobación compara ahora el documento completo esperado y verifica que esos vínculos existan al reabrir. Los comprobantes de códigos binarios y de la convolución conservan su comparación exacta. El caso se ejecuta antes de la suite larga. [Matriz del candidato](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46704094497)

En Windows, el perfil de escritorio agotó la espera de 45 s de una campaña de 512 réplicas con 8192 muestras por réplica. El sondeo frecuente con `QTest.qWait` interfería con el trabajador de Python. En la comprobación local, la campaña con escritura en disco tardó 0,34 s fuera de Qt y 23,65 s bajo ese sondeo. La medición con el bucle normal de Qt completó la campaña en 0,47 s y registró un intervalo máximo entre pulsos de 0,115 s. El mismo mecanismo se usa en comunicaciones. Si vence la espera se solicita la cancelación cooperativa antes de limpiar el perfil. El tamaño de trabajo, la espera de 45 s y el límite del intervalo entre pulsos se aplican a la nueva medición. [Fallo de medición en Windows](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46704094497/job/142845436799)

## Verificación de los casos históricos de intercambio DSP

El candidato `42b48cb` aprobó las 1839 pruebas integrales y los 150 casos preventivos en cada sistema, los demostradores, el empaquetado y las actualizaciones. El perfil de Monte Carlo en escritorio tardó 0,622 s en Windows y 0,248 s en Linux. El control acumulativo de ramas de Fase 07 quedó pendiente en `embedded_exchange.py`, con 123 de 146 ramas cubiertas frente al mínimo de 125. [Matriz de 42b48cb](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46723937372)

La prueba dirigida guarda una cuantización en formato histórico, la reabre y coteja sus palabras exactas, el origen y el reloj. También comprueba el rechazo al seleccionar una señal o un identificador que no existe. Otra prueba verifica el rechazo de dos encabezados binarios inválidos. Sobre el mismo código de aplicación, los 11 casos de intercambio DSP pasaron y ejercitaron dos arcos ausentes en los informes de ambos runners. La unión documentada con cada informe previo alcanza 125/146 ramas, el 85,62 %. La calificación se determina con la matriz completa del nuevo SHA. [Pruebas de formatos](../../../tests/test_embedded_exchange.py)

## Espera del trabajador de Qt en las pruebas funcionales

En `675f1e4`, Linux volvió a agotar la espera de la prueba RF de la Biblioteca al final de la suite. El incremento de 5 a 12 s había permitido completar una validación anterior, pero el sondeo con `QTest.qWait` seguía compitiendo con el trabajador de Python. La espera compartida de las pruebas usa ahora un bucle de eventos de Qt, comprueba la finalización con un temporizador y captura el estado de los hilos si se alcanza el plazo. [Matriz de 675f1e4](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46769032179)

En Windows con la configuración de cobertura de ramas, la espera de RF bajó de 4,327 a 0,153 s y la de Fourier de 3,200 a 0,053 s en corridas dirigidas. Las mismas comprobaciones verifican el resultado de RF, los vínculos y la reconstrucción de 1097 muestras. El caso de Biblioteca se ejecuta al comienzo de la suite acumulativa para detectar un fallo antes de los trabajos largos de cobertura. [Prueba de Biblioteca](../../../tests/test_workbench_help_catalog.py)

## Cobertura combinada de recuperación de campañas

En `eef4289`, las 1841 pruebas por plataforma, los demostradores y la distribución aprobaron. El cálculo acumulativo de cobertura combinada de `campaign_files.py` registró 10 de 12 ramas en Windows y Linux en conjunto. Quedaron sin observar el rechazo de un punto de control malformado y el rechazo nativo de una campaña con otra definición. El informe JSON conservaba este dictamen y el resumen de Fase 09 lo muestra ahora con su numerador, denominador y umbral. [Matriz de eef4289](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46774663579)

La nueva prueba ejecuta dos campañas interrumpidas con semillas distintas y usa el punto de control de la primera. Verifica tanto el rechazo de una huella malformada como que el motor rechace la reanudación con otra definición sin ejecutar réplicas ni modificar los archivos. Finalmente, la campaña compatible conserva y completa las réplicas esperadas. En la comprobación dirigida pasaron 22 pruebas de campañas y 9 del evaluador. Al unir las observaciones dirigidas con los informes originales, el mismo evaluador obtuvo 51/51 líneas y 12/12 ramas. El dictamen oficial requiere la matriz del nuevo SHA. [Prueba de reanudación](../../../tests/test_monte_carlo.py)

| Paquete | Criterio observable de salida | Avance |
| --- | --- | --- |
| WP-00 · Auditoría | Aceptación, merge y base remota cotejados. Inventario de capacidades y brechas por área, contratos y riesgos previos a la implementación. | Auditoría inicial y línea base registradas. |
| WP-01 · Core | Mismo servicio para recorridos equivalentes. Importación y ejecución headless con Qt bloqueado. Identificar las herramientas exclusivamente de escritorio. | Paridad del flujo de estados y ejecución sin Qt verificadas en la matriz. La frontera por interfaz identifica servicios compartidos y herramientas de escritorio. [Contratos](SCIENTIFIC_CONTRACTS.md) |
| WP-02 · Contratos | Matriz de objetos, metadatos y conversiones. Pruebas de rechazo de incompatibilidades y conservación de unidades, fase, reloj y condiciones. | La matriz verificó los recorridos publicados, sus metadatos y los rechazos de entradas incompatibles. [Contratos](SCIENTIFIC_CONTRACTS.md) |
| WP-03 · Proyectos | Organizar, buscar, guardar y reabrir un proyecto multidisciplinario. Verificar identidades y relaciones con un proyecto histórico y uno nuevo. | Proyecto de RF, comunicaciones y Fourier guardado y repetido con sus grupos, vínculos y huellas. La regresión DFT incluye la sesión histórica 2.0.0. |
| WP-04 · Resultados | Inspeccionar, comparar, reutilizar y exportar desde el catálogo existente. Distinguir estado científico y eliminar solo cuando las dependencias lo permitan. | Archivo reversible, eliminación con protección de dependencias y estados para los contratos identificados. [Catálogo](PROJECT_CATALOG.md) |
| WP-05 · Interoperabilidad | Matriz por ruta de productores, consumidores, condiciones y conversiones. Acreditar los recorridos de WP-19 y rechazar conversiones implícitas. | Diez recorridos calificados y consumidores identificados con condiciones y metadatos. [Contratos](SCIENTIFIC_CONTRACTS.md) · [Demostradores](DEMONSTRATORS.md) |
| WP-06 · CAS | Aplicar condiciones en cada destino, transferir expresiones y matrices de ida y vuelta, conservar aproximación y fórmulas de Fase 08. | Integradas matrices de constantes y funciones reales para derivar, integrar y buscar raíces. El caso F comprueba condiciones y procedencia de la aproximación. [CAS](CAS_NUMERICAL.md) |
| WP-07 · Flujos | Solicitud versionada con dependencias explícitas, configurable y reproducible desde las tres interfaces. Casos de referencia inválida, ciclo, incompatibilidad y cancelación. | Integrados Fourier, FIR, RF, simulación digital, DSP embebido, control de estados y el estudio estadístico. Se conserva la ruta de proyecto para CAS y campañas nativas. |
| WP-08 · Ejecución | Presupuesto, avance, cancelación y publicación consistentes. Cancelar o fallar dentro de un flujo y comprobar que no se publican resultados parciales ni se pierden registros anteriores. | La matriz verificó progreso y cancelación en flujos científicos. La cancelación conserva los registros anteriores y permite el reintento. [Perfiles](RESOURCE_PROFILES.md) |
| WP-09 · Experimentos | Identidad, métricas, semillas y huellas persistidas. Reanudar una corrida y contrastar resultados y número de réplicas ejecutadas. | Recuperación calificada de Monte Carlo y comunicaciones. La campaña condicional coincide con la definición y las réplicas de la ejecución nativa. [Campañas](PROJECT_CAMPAIGNS.md) |
| WP-10 · Comparación | Mismo comparador en escritorio, Python y CLI para pares compatibles. Intersección de muestras sin interpolación implícita. Comparar diferencias con referencias independientes y preservar las condiciones de los modelos. | Comparador común para señales y transferencias. Las comparaciones específicas de comunicaciones y estadística conservan sus métricas propias. [Comparación](PROJECT_COMPARISON.md) |
| WP-11 · API | API documentada e invocable sin Qt para proyecto, operaciones, flujos, experimentos y exportación. Mantener las firmas existentes. | Fronteras Python documentadas y casos headless aprobados para proyectos, operaciones compatibles, campañas y exportación. [API](SCIENTIFIC_CONTRACTS.md#frontera-por-interfaz) |
| WP-12 · CLI | Solicitudes y recibos JSON, códigos de salida, inspección, validación, ejecución, exportación y reanudación aplicables. Paridad verificable y compatibilidad con comandos previos. | Validación con `--validate-only` y ejecución con el planificador compartido. Las pruebas acumulativas incluyen CLI histórica, inspección, campañas y exportación. [CLI](PROJECT_WORKFLOWS.md) |
| WP-13 · Notebooks | Ejemplo externo reproducible que calcula, grafica, compara, guarda y reproduce sin iniciar Qt. | Notebook FIR y Monte Carlo elaborado y ejecutado como Python headless. |
| WP-14 · Informes | Informe regenerable a partir de entradas y registros con versiones, ecuaciones, datos, gráficos, métricas y procedencia según la operación. | HTML y JSON con procedencia, tablas y gráficos para registros compatibles. El informe se regenera después de reabrir el proyecto. [Informes](SCIENTIFIC_REPORTS.md) |
| WP-15 · Formatos | Verificar intercambio CSV, JSON, NumPy, MAT confiable, Touchstone y formatos nativos. Documentar pérdida de metadatos y restricciones con casos de ida y vuelta. | NPY y SLBIN integrados al escritorio, Python y CLI. El catálogo de formatos identifica metadatos conservados y condiciones de uso, incluido MAT confiable. [Formatos](../../file-formats.md) |
| WP-16 · Almacenamiento | Reabrir proyecto multidisciplinario, verificar relaciones y metadatos. Probar corrupción, interrupción del guardado y recuperación sin cambiar los formatos históricos. | La matriz verificó guardado cancelado, rechazo de archivos inconsistentes, reapertura multidisciplinaria y recuperación en ambos sistemas. [Perfiles](RESOURCE_PROFILES.md) |
| WP-17 · Workbench | Recorridos de proyecto, resultados, CAS, cálculo y reutilización accesibles en las áreas actuales. Pruebas funcionales y evidencia de respuesta en ambas plataformas. | Los casos automatizados verificaron la selección, ejecución y reutilización en ambos sistemas. Pendiente la aceptación funcional del propietario. [Guía](FUNCTIONAL_ACCEPTANCE.md) |
| WP-18 · Ayuda | Auditoría del contenido por operación. Verificar F1, niveles de ayuda y recorrido reproducible en Biblioteca. | F1 abre la guía de flujos desde Resultados. La matriz verificó la Biblioteca y sus estudios en ambos portables. |
| WP-19 · Demostradores A–J | Entregar archivos, entradas, oráculos independientes, tolerancias ya fijadas y salida verificable de los diez recorridos. | Los diez recorridos se calificaron sobre el mismo SHA en Windows y Linux. [Demostradores](DEMONSTRATORS.md) |
| WP-20 · Ciencia | Revalidar demostradores acumulados y verificar equivalencia, precisión, límites, compatibilidad histórica y entradas inválidas. | Calificación acumulativa aprobada en Windows y Linux. [Resultados](QUALIFICATION.md) |
| WP-21 · Rendimiento | Cotejar candidatos con perfiles reproducibles del mismo alcance, incluyendo inicio, transferencia, guardado, recuperación y cancelación. | Perfiles de integración y escritorio medidos en ambos runners y cotejados con la referencia 2.6.3. [Resultados](QUALIFICATION.md#rendimiento-y-límites) |
| WP-22 · Seguridad | Auditar dependencias, licencias, rutas, validación, formatos y recuperación. Registrar decisiones, riesgos y deuda. | Inventarios nativos verificados para el candidato. Pruebas de entradas, integridad y recuperación aprobadas dentro del alcance documentado. [Seguridad](SECURITY_REVIEW.md) |
| WP-23 · Quality Gate | Matriz acumulativa completa del mismo SHA limpio en Windows y Linux. Cero P0/P1 internos, cobertura trazable, escritorio funcional y sin reducción de umbrales ni exclusiones nuevas injustificadas. | Matriz acumulativa aprobada sobre `f7e0780` en Windows y Linux. [Dictamen](QUALIFICATION.md) |
| WP-24 · Entrega | Informes y dictámenes independientes. Cuatro paquetes, SBOM, actualizaciones, integridad y manifiesto firmado con publicación pública verificable de 2.7.0 Preview. | 2.7.0 Preview publicada con 19 adjuntos, incluidas las cuatro distribuciones y el manifiesto firmado. [Evidencia](QUALIFICATION.md#evidencia-pública) |

## Primer recorrido verificable

Partir del comparador existente para señales y transferencias. Mantener el recorrido explícito por índices o por reloj físico. Computar el resultado en una frontera sin dependencias del escritorio y persistirlo con entradas, parámetros y huellas. Reutilizar el mismo resultado estructurado en CLI y Workbench. Las pruebas deben comprobar una diferencia compleja conocida, la fase de DFT, las unidades de amplitud, las densidades incompatibles y la cancelación previa a publicar. Estas verificaciones son parte de WP-10 y sirven como base para el demostrador de paridad, cuyo alcance incluye el flujo completo.

`test_project_comparison` usa una diferencia analítica de módulo 5, bloquea las importaciones de Qt para el comando CLI y comprueba la reapertura y la reproducción tras remapear identificadores a otro proyecto. Verifica también el rechazo por unidades, fase, densidad y reloj, la recepción de métricas en CAS y la publicación atómica ante cancelación o alteración. Los recorridos heredados del escritorio se ejercitan con `test_measurement_views` y `test_workbench_transfer`. [API y comandos](PROJECT_COMPARISON.md)

## Primer flujo reproducible

`test_project_workflows` contrasta la DFT compleja centrada con la sumatoria directa en un eje de origen negativo. Verifica la recuperación de las muestras, el reloj, las unidades y la procedencia tras la reapertura e incorporación de un proyecto. Cubre entradas incompatibles, fallo en una etapa posterior, cancelación antes de publicar, presupuesto insuficiente y conservación de altas concurrentes. `test_workbench_results` comprueba la reproducción desde las acciones del informe. La prueba de CLI reproduce la corrida desde el archivo guardado y verifica que el proceso no cargue Qt. [Flujo de ejemplo](PROJECT_WORKFLOWS.md)

Validación dirigida en Windows con CPython 3.14.10 y Qt `offscreen`. Aprobaron 17 casos de `test_project_workflows`, `test_project_comparison`, `test_matrix_workflow`, `test_phase_reconstruction` y `test_project_workflow_opens_receipt_and_replays_from_result_actions`. `tools/check_static.py` aprobó. La validación multidisciplinaria, las mediciones de escritorio real y la matriz acumulativa Windows/Linux se registrarán sobre sus candidatos correspondientes.

## Catálogo, procedencia y archivo

`test_project_catalog` verifica que el nombre, grupo, descripción y etiquetas sobrevivan a JSON y SLPROJ. Comprueba que archivar preserve el identificador, las huellas, el reloj y las relaciones con cálculos previos. Comprueba también que la eliminación se detenga frente a un vínculo heredado, una celda CAS, una fórmula cargada y una cancelación. La prueba de escritorio verifica el acceso por el recorrido, el selector de entradas y la restauración. El flujo usa la frontera IDFT que comparte con el escritorio y la CLI DSP y su prueba matemática verifica también la preservación de las unidades de eje. [Organización de proyectos](PROJECT_CATALOG.md)

En Windows con Qt `offscreen` aprobaron 36 casos de `test_project_catalog`, `test_project_workflows`, `test_project_comparison`, `test_workbench_results`, `test_workbench_session_integrity`, `test_workbench_session_documents` y `test_workbench_input_drafts`. Estas pruebas dirigidas preceden a la matriz acumulativa.

## Flujo FIR y medición

El primer tramo del demostrador A reutiliza las fronteras de diseño y aplicación FIR y verifica por separado los coeficientes, la convolución, la energía, la reconstrucción y el rechazo por reloj incompatible. Pasaron 16 pruebas dirigidas de flujos, comparación y catálogo, incluida la reproducción desde Resultados en Windows con Qt `offscreen`. Aprobó `tools/check_static.py`. [Oráculo y criterios del recorrido A](DEMONSTRATORS.md)

## Informes regenerables y ejecución externa

`test_project_reporting` compara el informe estructurado antes y después de reabrir un SLPROJ. Comprueba fórmulas, unidades, vínculos, PNG generados desde muestras, cancelación de una escritura y escape de texto importado. La prueba ejecuta el comando de exportación con Qt bloqueado. Las celdas del notebook se ejecutan en Python con Agg, prueban la convolución contra los coeficientes analíticos, verifican el informe de Monte Carlo y reabren un proyecto que conserva ambas disciplinas. La prueba de escritorio exporta desde la acción **Exportar resultado**. Aprobaron 30 casos dirigidos de informes, flujos, catálogo y Resultados en Windows, además de `tools/check_static.py`. [Informe y notebook](SCIENTIFIC_REPORTS.md)

El resumen compartido de Monte Carlo conserva la presentación y el manejo de campañas interrumpidas del escritorio. Aprobaron los 19 casos de `test_monte_carlo` y `test_monte_carlo_desktop`.

## Recuperación desde el proyecto

`test_project_campaign` interrumpe Monte Carlo después de confirmar un bloque, reabre un proyecto y verifica las cuatro réplicas calculadas al reanudar. Contrasta la cota superior con el caso binomial analítico y las réplicas con una ejecución desde cero. Rechaza además carpetas atrasadas y prefijos modificados con huella nativa recalculada. Para comunicaciones, adopta un archivo de corrida cerrado antes de actualizar el catálogo, comprueba su conservación byte a byte y compara las métricas y semillas con una corrida completa. La prueba de escritorio inicia la reanudación desde Resultados y la de terminal completa el caso en un proceso sin Qt. En Windows pasaron 38 pruebas dirigidas de estas rutas y de los motores de Monte Carlo y barridos de comunicaciones. [Demostrador J](DEMONSTRATORS.md#j--recuperar-una-campaña-y-continuar)

## CAS y cálculo numérico

`test_cas_numerical_handoff` comprueba la integral de una expresión simplificada bajo hipótesis, el rechazo de intervalos incompatibles, la raíz de una ecuación, la solución de dos matrices de constantes y el retorno al CAS con su condición de aproximación. La prueba desde CLI se ejecuta sin importar Qt. La ruta de escritorio valida la matriz en el proceso simbólico, ejecuta el solver existente y recupera la solución en el CAS. Aprobaron 23 casos dirigidos de hoja CAS, matrices y escritorio en Windows y 10 casos del lote de intercambio, cálculo numérico y sesiones. [Contrato y ejemplos](CAS_NUMERICAL.md)

## Red RF, comunicaciones y medición comparada

`test_project_link_workflow` verifica por separado el oráculo BPSK y el balance de potencia de la red con y sin adaptador. Verifica también la relación entre la densidad de ruido RF y la varianza simulada, el reloj, las unidades del informe, la procedencia, la reapertura SLPROJ y la repetición vía CLI sin Qt. Las pruebas de fallo ejercitan la cancelación tras producir etapas intermedias, una red incompatible y la comparación con bits distintos. La prueba de escritorio confirma el selector tipado y el informe de calibración.

La validación de cascadas coteja todas las frecuencias en Hz. La lectura usa el eje ya guardado en el registro RF y conserva el formato histórico. La prueba encadena tres atenuadores, comprueba que la transmisión sea `0,5³` y rechaza una rejilla desplazada de igual longitud. También verifica que un enlace sin recepción permita recuperar la señal transmitida y que se excluya del selector de comparaciones de calidad. La comparación comprueba los mismos pilotos y reloj antes de cotejar las mediciones.

Pasaron 29 pruebas dirigidas en Windows, incluida la selección del flujo desde el escritorio con Qt `offscreen`. El adaptador de RF y comunicaciones cubrió 148/157 líneas (94,27 %) y 70/80 ramas (87,50 %). [Recorrido y condiciones de compatibilidad](RF_COMMUNICATIONS.md)

Aprobaron 60 casos dirigidos en Windows con CPython 3.14.10 y Qt `offscreen`. El lote incluyó flujos de proyecto, informes, almacenamiento y motores de RF y comunicaciones. `tools/check_static.py` aprobó en 542 archivos. Se ejecutó la receta de terminal completa desde un Touchstone y se guardaron los dos ejemplos como proyectos SLPROJ temporales. Falta la matriz acumulativa y la verificación de escritorio real. [Guía reproducible](RF_COMMUNICATIONS.md) · [Oráculos B y C](DEMONSTRATORS.md#b--enlace-digital-y-calidad)

## DSP embebido, reloj y exportación

`test_project_embedded_workflow` comprueba la sustitución bilineal del RC, las dos recurrencias racionales de referencia, los códigos en I3Q3 y las diferencias medidas sobre el eje físico original. Verifica que una referencia finita alterada impida guardar y que una referencia no finita quede como diagnóstico. La ruta rechaza relojes incompatibles y colas sin resolución temporal. Al cancelar después de la realización se descarta el flujo completo. La prueba de escritorio exporta el CSV desde la acción de Resultados. La de terminal reimporta las palabras del binario SLQ1 generado sin Qt y verifica la repetición tras incorporar el proyecto.

Aprobaron 42 casos dirigidos en Windows con CPython 3.14.10 y Qt `offscreen`. Se incluyeron los motores de punto fijo y cuantización, los formatos embebidos, los flujos de proyecto y los informes. `tools/check_static.py` aprobó en 544 archivos. La matriz acumulativa de ambas plataformas queda pendiente. [Recorrido y API](EMBEDDED_WORKFLOW.md) · [Oráculo D](DEMONSTRATORS.md#d--diseño-discretización-realización-y-vectores)

El planificador y el motor verifican los mismos límites de la realización cuando se conoce la forma del filtro. Los límites consideran la cola, el orden directo o las secciones, el número de operaciones y la traza de estados en la estructura elegida. El orden posterior a una bilineal se confirma al ejecutar, porque la cancelación algebraica puede reducirlo. Los diagnósticos indican la etapa que excedió el límite.

Pasaron 30 casos dirigidos de flujos de proyecto, punto fijo y exportación en Windows. La cascada de dos secciones reprodujo los códigos del producto de sus respuestas al impulso. El prototipo pasa altos coincidió con la sustitución analítica en continua, la frecuencia de referencia y Nyquist. Se verificó que un desborde o una referencia en coma flotante no disponible dejan intacto el catálogo. El adaptador de DSP embebido alcanzó 95/101 líneas (94,06 %) y 38/44 ramas (86,36 %) con subprocesos incluidos. La matriz integral queda pendiente.

## Control de estados, sensibilidad y paridad de interfaces

`test_project_state_workflow` compara las trayectorias de primer orden continuas y discretas con las respuestas cerradas, comprueba el diseño por polos y LQR y contrasta S y T con sus formas analíticas. La prueba MIMO conserva los canales y sus unidades y rechaza un reloj incompatible. El caso de cancelación detectó que el porcentaje de una etapa volvía al observador de fracciones del motor. La corrección separa ambos canales de progreso y mantiene los puntos de cancelación. La prueba de regresión verifica la entrega del porcentaje agregado.

La prueba de Workbench verifica que el selector acepte los registros correspondientes, que se abra el informe y que coincidan las huellas de modelos y salidas, la topología y las métricas con Python y la CLI sin Qt. Aprobaron 78 casos dirigidos en Windows con CPython 3.14.10 y Qt `offscreen`, incluida la regresión de flujos de RF, DSP embebido y recuperación de campañas. `tools/check_static.py` aprobó en 545 archivos. [Recorrido E y paridad I](DEMONSTRATORS.md#e--control-simulación-y-sensibilidad) · [Guía reproducible](STATE_FEEDBACK_WORKFLOW.md)

La validación previa MIMO y el motor aplican la misma comprobación de ejes. Las pruebas rechazan antes de iniciar una simulación con diferente tasa, primer índice, tiempo físico, dominio o cantidad de muestras. En continuo también comprueban unidades, inicio y paso. La prueba del encadenamiento FIR en modo `valid` verifica que se use el eje efectivo posterior al filtrado, con su desplazamiento de tiempo. Pasaron 51 pruebas dirigidas en Windows. El adaptador de estados cubrió 168/180 líneas (93,33 %) y 70/82 ramas (85,37 %). [Contrato de los ejes](STATE_FEEDBACK_WORKFLOW.md)

## Proyecto reproducible de RF, comunicaciones y Fourier

`test_project_multidisciplinary` comprueba la reutilización del mismo registro I/Q, el recuento de 1097 muestras, la DFT contra sumatoria independiente, la reconstrucción, las unidades de amplitud y el reloj. Reabre el SLPROJ y verifica los grupos de catálogo, las dependencias y la repetición con la misma huella del espectro. El informe regenerado contiene la red de origen, el presupuesto y la tasa de símbolos. La prueba de escritorio utiliza el selector real y abre la comparación.

Aprobaron 49 casos dirigidos en Windows con CPython 3.14.10 y Qt `offscreen`, incluidas las regresiones de la sesión DFT histórica, los relojes de muestreo y los motores de comunicaciones. Se ejecutó también el recorrido completo desde CLI sin Qt, con importación Touchstone, reapertura y repetición. `tools/check_static.py` aprobó en 545 archivos. [Demostrador H](DEMONSTRATORS.md#h--reapertura-de-un-proyecto-multidisciplinario) · [Pasos para reproducirlo](MULTIDISCIPLINARY_PROJECT.md)

## Estudio estadístico, espectro e incertidumbre

`test_project_statistics_workflow` verifica el ajuste normal, la convolución válida, el desplazamiento del reloj y la integración del periodograma. Contrasta la referencia de Monte Carlo con los momentos derivados de la ganancia y energía del FIR. Valida las 48 remuestras por bloques contra un cálculo independiente y verifica que una PSD con otro antecedente o una cancelación tardía no publique registros parciales.

El planificador de Monte Carlo coteja los antecedentes de las etapas nuevas y de los registros guardados. La repetición en un SLPROJ reabierto conserva la huella de la campaña y rechaza sustituir el ajuste, el filtro, la señal o la PSD por un objeto de otra corrida. Se verificaron la masa puntual de un FIR nulo, la integral de una PSD unilateral de Bartlett y las réplicas de probabilidad de un evento con un oráculo independiente. Pasaron 28 casos dirigidos en Windows, incluida la revisión desde Qt `offscreen`. El adaptador estadístico cubrió 194/205 líneas (94,63 %) y 74/86 ramas (86,05 %). [Contrato estadístico](STATISTICAL_WORKFLOW.md)

La campaña integrada y la nativa producen las mismas réplicas y el mismo informe para la misma definición. La CLI crea y reabre el SLPROJ sin Qt y el escritorio muestra por separado los dos intervalos. Aprobaron 75 casos dirigidos en Windows con CPython 3.14.10 y Qt `offscreen`, incluidas las regresiones de estadísticas, campañas y flujos de proyecto. `tools/check_static.py` aprobó en 546 archivos. [Demostrador G](DEMONSTRATORS.md#g--proceso-aleatorio-filtrado-y-dos-medidas-de-incertidumbre) · [Contratos transversales](SCIENTIFIC_CONTRACTS.md)

## Preparación de la calificación acumulativa

El workflow de matemática incorpora la selección manual `phase_09` para un candidato 2.7.x Preview en `develop`. Conserva los controles acumulados hasta Fase 08 y contrasta los identificadores de pruebas y las huellas de las fuentes entre cada plataforma. Los recorridos A–J se prueban dentro de la suite integral para evitar una segunda ejecución de los mismos casos. El gate identifica los casos concretos que faltan. Comprueba 85 % de líneas y 75 % de ramas globales, y 90 % de líneas y 85 % de ramas en cada componente crítico de integración. La diferencia global se calcula por plataforma frente a la 2.6.3 aprobada. [Gate automatizado](../../../tools/check_quality_gate_09.py) · [Línea base 2.6.3](../phase_08/QUALIFICATION_2.6.3.md)

El empaquetado de Fase 09 ejecuta el autodiagnóstico sobre los mismos portables que usaría la publicación. El control verifica la fase de la DFT de un impulso desplazado, la reconstrucción con su reloj y unidades, la reapertura del proyecto, la repetición del flujo y la generación del informe. El comprobante se coteja con el SHA-256 del portable de distribución. El instalador verifica el salto desde 2.0.0 LTS y, para 2.7.0, desde 2.6.3 Preview. El publicador exige un gate de la Fase 09 con el mismo SHA y versión antes de aceptar archivos de la familia 2.7.x.

En Windows aprobaron 70 pruebas dirigidas de los recorridos integrados y otras 19 del publicador, comprobantes y controles del CAS. El autodiagnóstico nuevo se ejecutó desde el árbol de fuentes. La primera medición dirigida identificó brechas en manejo de errores, límites y combinaciones de entradas válidas. La cobertura de esta muestra no es la de la suite integral y las ejecuciones CLI en subprocesos requieren el instrumento de cobertura del gate. La comprobación con binarios congelados, la evaluación funcional de escritorio y la matriz Windows/Linux se harán sobre el candidato.

## Intercambio de archivos y recuperación

La regresión de NPY abre un vector complejo de NumPy escrito con otro orden de bytes, conserva sus muestras, exige un eje cuando corresponde y comprueba el recorrido DFT y exportación desde la CLI con Qt bloqueado. El selector de Resultados y la acción de Archivo comparten el lector. Un SLBIN incompleto se rechaza antes de modificar el proyecto abierto. La cancelación de exportaciones mantiene el archivo anterior en JSON, CSV, NPY y SLBIN.

El gate identifica los casos de ida y vuelta de Touchstone, MATLAB confiable, CSV, NPY y SLBIN. También exige los casos históricos de JSON y SLPROJ, de recuperación de la hoja CAS y de errores al guardar. El autodiagnóstico de distribución comprueba NPY y SLBIN a partir de la misma señal. La prueba desde fuentes corroboró ambos recorridos. Su ejecución en los portables se registra como parte de la matriz. [Alcance y comandos de intercambio](../../file-formats.md)

## Ejemplos reproducibles en la Biblioteca

**Resultados → Guía y ejemplos de flujos** y **F1** desde Resultados abren la misma ayuda. Está enlazada a cuatro ejemplos ejecutables de BPSK, RF, Fourier e incertidumbre. Las guías distinguen el procedimiento en el escritorio, las ecuaciones, sus unidades y las condiciones de interpretación. Los archivos del ejemplo se incluyen en el paquete y se reutilizan desde Python y CLI.

En la regresión funcional, el atenuador de la guía se ofrece junto a redes compatibles. Cancelar el selector deja el proyecto intacto. La corrida de RF admite el atenuador y sus resultados en el mismo lote. El flujo de Fourier vuelve a usar el mismo registro I/Q del experimento y reconstruye sus 1097 muestras dentro de la tolerancia del demostrador H. [Cómo reproducir el proyecto](MULTIDISCIPLINARY_PROJECT.md)

## Entradas válidas y repetición verificable

El menú de reutilización ofrece repetir un flujo cuando su registro conserva procedencia verificada. La apertura coteja la huella de la definición y comprueba que las entradas pertenezcan a los vínculos directos del cálculo. Al repetir una comparación también se comprueba el orden de sus dos entradas. Los informes copiados pueden seguir consultándose como datos del proyecto.

El selector y la planificación FIR comparten la comprobación de realimentación del denominador. Una lista de coeficientes con ceros finales sigue representando el mismo FIR. Un denominador con realimentación o un filtro organizado en secciones queda fuera de esa operación. La prueba contrasta la convolución válida con `[3, 5]` y comprueba el desplazamiento del reloj en una muestra. Los flujos que producen sistemas durante la ejecución vuelven a validar sus coeficientes al llegar a la operación.

La ruta de reanudación acepta los registros nativos de Monte Carlo de fases anteriores. El control compara semilla, definición y prefijo y guarda solo las réplicas nuevas. Una campaña que ya está completa comprueba que su resultado siga en el proyecto antes de devolver el mismo identificador. El gate incorpora estas regresiones junto a las de ejecución, archivos históricos y cancelación.

La medición dirigida de 52 pruebas en Windows usó `tools/engineering.coveragerc` y reunió los informes de los subprocesos, incluida la CLI. Los cuatro componentes del lote superaron el 90 % de líneas y el 85 % de ramas exigidos a los componentes críticos. La medición corresponde a este subconjunto y queda pendiente la calificación acumulativa Windows/Linux.

| Componente | Líneas cubiertas | Ramas cubiertas |
| --- | --- | --- |
| Solicitudes y flujos de proyecto | 260/270 (96,30 %) | 95/106 (89,62 %) |
| Comparación reproducible | 69/70 (98,57 %) | 15/16 (93,75 %) |
| Catálogo y estados científicos | 86/92 (93,48 %) | 51/58 (87,93 %) |
| Registro y reanudación de campañas | 99/104 (95,19 %) | 33/38 (86,84 %) |

La validación previa se comparte entre el plan usado por el Workbench, la API Python y el comando `project workflow --validate-only`. Lee las asignaciones, comprueba los tipos y calcula los recursos estimados para los resultados retenidos y la decodificación de entradas. Los controles que precisan evaluar el contenido y los motores conservan su validación durante la ejecución. La CLI entrega el mismo recibo JSON que Python sin agregar registros ni modificar el archivo de entrada.

En Windows pasaron 40 pruebas dirigidas de flujos. El caso de paridad comprobó la huella de la solicitud, la ejecución CLI con las importaciones de Qt descartadas, el rechazo por presupuesto y la reconstrucción DFT posterior. La cobertura de la frontera de flujos en ese lote fue 272/284 líneas (95,77 %) y 94/106 ramas (88,68 %). [Ejemplos y contrato de validación](PROJECT_WORKFLOWS.md)

## Conservación del período de Fourier y del dominio del CAS

Al pasar de DTFT inversa algebraica a numérica se copiaban la fórmula y los índices de salida, pero la cuadrícula conservaba su inicio anterior. La copia ahora lleva el inicio del período declarado y mantiene la cantidad de frecuencias de la cuadrícula de destino. La prueba usa `X(ω) = ω` en `[0, 2π]`. La integral de síntesis en `n = 0` da `π`, frente a `0` si se integra la misma fórmula en `[-π, π]`.

El destino numérico del CAS admite condiciones formadas por bandas disjuntas. La conversión conserva los extremos abiertos y cada integración queda dentro de un solo intervalo válido. Las regresiones contrastan integrales y derivadas con resultados analíticos, comprueban la lectura de condiciones históricas y verifican el rechazo de dominios y coeficientes matriciales que quedan fuera de la precisión admitida. [Alcance de la conversión](CAS_NUMERICAL.md)

En Windows, la medición dirigida combinó los casos de `test_cas_numerical_handoff`, `test_workbench_fourier_variants`, `test_workbench_cas_controls` y tres ejecuciones de seguimiento. El traspaso CAS cubrió 220/236 líneas (93,22 %) y 92/106 ramas (86,79 %). La copia de entradas de Fourier cubrió 97/99 líneas (97,98 %) y 43/50 ramas (86,00 %). La medición incluye subprocesos simbólicos y CLI, además del escritorio con Qt `offscreen`. La matriz integral del candidato sigue pendiente.

## Copia entre herramientas

El cambio de vista conserva el borrador de respuesta temporal si el origen es un diagrama o una definición directa de H(ω). Cuando el análisis produce una transferencia compatible, se puede reutilizar desde Resultados. La copia de entradas cargadas comprueba todos los destinos antes de cambiar sus campos. Una DFT guardada en bins queda excluida de una entrada que requiere muestras temporales.

Pasaron 55 pruebas dirigidas con Qt `offscreen` en Windows. Se verificaron la copia de modelos continuos, el rechazo de un modelo discreto en Discretizar, y la conservación de los campos cuando falla la compatibilidad de la segunda entrada. La frontera de copia alcanzó 128/134 líneas (95,52 %) y 55/62 ramas (88,71 %).
