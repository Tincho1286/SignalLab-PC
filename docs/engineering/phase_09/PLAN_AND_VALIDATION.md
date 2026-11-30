# Requisitos y verificación de Fase 09

Los umbrales y universos de Fase 08 se conservan. Antes de la matriz final se añadirán los módulos críticos de las fronteras nuevas, con pruebas de comportamiento por requisito. Es necesario acreditar ≥85 % de líneas globales, ≥75 % de ramas globales y ≥90 % de líneas y ≥85 % de ramas en los componentes críticos en ambos sistemas. Las decisiones y los comprobantes se añaden a este expediente a medida que se verifica cada alcance. [Criterios vigentes](../VALIDATION_MATRIX.md#criterios-vigentes)

| Paquete | Criterio observable de salida | Estado inicial |
| --- | --- | --- |
| WP-00 · Auditoría | Aceptación, merge y base remota cotejados. Inventario de capacidades y brechas por área, contratos y riesgos previos a la implementación. | Auditoría inicial y línea base registradas. |
| WP-01 · Core | Mismo servicio para recorridos equivalentes. Importación y ejecución headless con Qt bloqueado. Identificar las herramientas exclusivamente de escritorio. | Pendiente de integración. |
| WP-02 · Contratos | Matriz de objetos, metadatos y conversiones. Pruebas de rechazo de incompatibilidades y conservación de unidades, fase, reloj y condiciones. | Pendiente. |
| WP-03 · Proyectos | Organizar, buscar, guardar y reabrir un proyecto multidisciplinario. Verificar identidades y relaciones con un proyecto histórico y uno nuevo. | Pendiente. |
| WP-04 · Resultados | Inspeccionar, comparar, reutilizar y exportar desde el catálogo existente. Distinguir estado científico y eliminar solo cuando las dependencias lo permitan. | Pendiente. |
| WP-05 · Interoperabilidad | Matriz por ruta de productores, consumidores, condiciones y conversiones. Acreditar los recorridos de WP-19 y rechazar conversiones implícitas. | Pendiente. |
| WP-06 · CAS | Aplicar condiciones en cada destino, transferir expresiones y matrices de ida y vuelta, conservar aproximación y fórmulas de Fase 08. | Pendiente. |
| WP-07 · Flujos | Solicitud versionada con dependencias explícitas, configurable y reproducible desde las tres interfaces. Casos de referencia inválida, ciclo, incompatibilidad y cancelación. | Pendiente. |
| WP-08 · Ejecución | Presupuesto, avance, cancelación y publicación consistentes. Cancelar o fallar dentro de un flujo y comprobar que no se publican resultados parciales ni se pierden registros anteriores. | Pendiente. |
| WP-09 · Experimentos | Identidad, métricas, semillas y huellas persistidas. Reanudar una corrida y contrastar resultados y número de réplicas ejecutadas. | Pendiente. |
| WP-10 · Comparación | Mismo comparador en escritorio, Python y CLI para pares compatibles. Intersección de muestras sin interpolación implícita. Comparar diferencias con referencias independientes y preservar las condiciones de los modelos. | Señales y transferencias integradas. Falta comparación de otras representaciones y variantes. |
| WP-11 · API | API documentada e invocable sin Qt para proyecto, operaciones, flujos, experimentos y exportación. Mantener las firmas existentes. | Pendiente. |
| WP-12 · CLI | Solicitudes y recibos JSON, códigos de salida, inspección, validación, ejecución, exportación y reanudación aplicables. Paridad verificable y compatibilidad con comandos previos. | Pendiente. |
| WP-13 · Notebooks | Ejemplo externo reproducible que calcula, grafica, compara, guarda y reproduce sin iniciar Qt. | Pendiente. |
| WP-14 · Informes | Informe regenerable a partir de entradas y registros con versiones, ecuaciones, datos, gráficos, métricas y procedencia según la operación. | Pendiente. |
| WP-15 · Formatos | Verificar intercambio CSV, JSON, NumPy, MAT confiable, Touchstone y formatos nativos. Documentar pérdida de metadatos y restricciones con casos de ida y vuelta. | Pendiente. |
| WP-16 · Almacenamiento | Reabrir proyecto multidisciplinario, verificar relaciones y metadatos. Probar corrupción, interrupción del guardado y recuperación sin cambiar los formatos históricos. | Pendiente. |
| WP-17 · Workbench | Recorridos de proyecto, resultados, CAS, cálculo y reutilización accesibles en las áreas actuales. Pruebas funcionales y evidencia de respuesta en ambas plataformas. | Pendiente. |
| WP-18 · Ayuda | Auditoría del contenido por operación. Verificar F1, niveles de ayuda y recorrido reproducible en Biblioteca. | Pendiente. |
| WP-19 · Demostradores A–J | Entregar archivos, entradas, oráculos independientes, tolerancias ya fijadas y salida verificable de los diez recorridos. | Pendiente. |
| WP-20 · Ciencia | Revalidar demostradores acumulados y verificar equivalencia, precisión, límites, compatibilidad histórica y entradas inválidas. | Pendiente. |
| WP-21 · Rendimiento | Cotejar candidatos con perfiles reproducibles del mismo alcance, incluyendo inicio, transferencia, guardado, recuperación y cancelación. | Pendiente. |
| WP-22 · Seguridad | Auditar dependencias, licencias, rutas, validación, formatos y recuperación. Registrar decisiones, riesgos y deuda. | Pendiente. |
| WP-23 · Quality Gate | Matriz acumulativa completa del mismo SHA limpio en Windows y Linux. Cero P0/P1 internos, cobertura trazable, escritorio funcional y sin reducción de umbrales ni exclusiones nuevas injustificadas. | Pendiente. |
| WP-24 · Entrega | Informes y dictámenes independientes. Cuatro paquetes, SBOM, actualizaciones, integridad y manifiesto firmado con publicación pública verificable de 2.7.0 Preview. | Pendiente. |

## Primer recorrido verificable

Partir del comparador existente para señales y transferencias. Mantener el recorrido explícito por índices o por reloj físico. Computar el resultado en una frontera sin dependencias del escritorio y persistirlo con entradas, parámetros y huellas. Reutilizar el mismo resultado estructurado en CLI y Workbench. Las pruebas deben comprobar una diferencia compleja conocida, la fase de DFT, las unidades de amplitud, las densidades incompatibles y la cancelación previa a publicar. Estas verificaciones son parte de WP-10 y sirven como base para el demostrador de paridad, cuyo alcance incluye el flujo completo.

`test_project_comparison` usa una diferencia analítica de módulo 5, bloquea las importaciones de Qt para el comando CLI y comprueba la reapertura y la reproducción tras remapear identificadores a otro proyecto. Verifica también el rechazo por unidades, fase, densidad y reloj, la recepción de métricas en CAS y la publicación atómica ante cancelación o alteración. Los recorridos heredados del escritorio se ejercitan con `test_measurement_views` y `test_workbench_transfer`. [API y comandos](PROJECT_COMPARISON.md)
