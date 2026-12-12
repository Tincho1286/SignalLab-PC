# Deuda técnica priorizada

## Tratamiento previsto en Fases 11 y 12

En WP00 de Fase 11 se verificará la deuda relativa a formularios, presentación matemática, duplicaciones CAS, navegación y rendimiento. Cada hallazgo tendrá un recorrido reproducible, impacto y condición de salida. WP01–WP08 resolverán y verificarán los defectos que correspondan al alcance autorizado. Los riesgos y las excepciones se registrarán con su evidencia y decisión. La Fase 12 conserva la consolidación del conjunto y la reevaluación de los riesgos residuales. [Plan de Fase 11](phase_11/README.md) · [Plan de Fase 12](phase_12/README.md)

## Decisiones de alcance de Fase 08

- El compilador resuelve lazos algebraicos lineales de reloj común. Las cascadas de reloj racional ejecutan etapas con orden explícito. Un planificador general de eventos o una red con lazos no lineales requiere formular su causalidad, su criterio de existencia y su presupuesto antes de incorporar nuevos bloques.
- Los diseños de control acreditados son asignación de polos, observadores y LQR nominal. Un diseño PID nuevo requiere un caso de uso con anti-windup, saturación y convenciones de derivación discretas verificadas. Su evaluación queda separada del análisis de controladores racionales ya posible en LTI.
- El perfil de campos conserva mallas regulares y condiciones verificadas por ecuación. Otros dominios y métodos requieren contrastar unicidad, condiciones de contorno, coste y error de discretización para cada familia.
- El análisis de sensibilidad cubre el lazo nominal y barridos de un parámetro. Los límites de la malla y de la realimentación se registran como hipótesis de la calificación. [Riesgos de 2.6.0](RISK_REGISTER.md#riesgos-residuales-de-260-preview) · [Referencias y decisiones numéricas](phase_08/REFERENCE_ASSESSMENT.md)

## Prioridades activas posteriores a Fase 05

Los expedientes históricos conservan sus recuentos. Para el estado vigente se utilizan la matriz y el grafo del código integrado. Este registro asigna a cada fase el trabajo que modifica su propio contrato y reserva la Fase 12 para la calificación del conjunto. [Auditoría de arquitectura](ARCHITECTURE_AS_IS.md#línea-base-posterior-a-fase-05) · [Riesgos vigentes](RISK_REGISTER.md#situación-posterior-a-fase-05)

| Área | Evidencia y efecto | Tratamiento y salida |
| --- | --- | --- |
| Fronteras y carga diferida · D01/D02 | Las rutas científicas headless comprobadas coexisten con un componente diferido de 274 módulos y controladores de herramientas históricos. | Extraer una frontera por operación al modernizarla. **06** mantiene el motor RF separado de Qt y **09** amplía paridad entre disciplinas. Cotejar grafo, ejecución sin Qt y resultados antes/después. |
| Ejes, metadatos y representación · D04/D06 | `Signal`, transferencias, estados y comunicaciones registran relojes con contratos específicos. Las figuras tienen vistas y escalas propias. | **06** fija frecuencia y referencia por puerto. **08–09** preservan reloj y procedencia al conectar flujos. Contrastar datos de exportación, medidas y figuras con los mismos ejes. |
| Catálogo y alias · D05 | Se observaron 51 herramientas y 25 rutas internas o de compatibilidad fuera de las canónicas. El rótulo de identificación AR cubre ahora MA/ARMA/ARIMA. | **09** alinea rótulos y navegación con métodos reales. Conservar sesiones, destinos y favoritos. Probar búsqueda y reapertura antes de retirar un alias. |
| Recursos y persistencia · D08 | Los límites aplican al perfil medido. La recuperación de campaña entre procesos está acreditada en almacenamiento local. | **06** dimensiona lectura Touchstone. **09** califica archivos y proyectos multidisciplinarios. Criterios de aceptación sobre memoria, rechazo temprano, recuperación y cancelación. |
| Condiciones de inferencia | Intervalos avanzados de PSD, kernels gaussianos adicionales y estimadores no lineales requieren evidencia propia. | Preservar alcance y documentación. Una ampliación exige hipótesis, oráculos y calibración específicos en su fase autorizada. [Deuda de Fase 05](phase_05/TECHNICAL_DEBT_REGISTER.md) |
| Calificación y distribución · D10 | Gate acumulado 2.3.x aprobado. Los contratos de versiones futuras y el objetivo terminal requieren instrumentación por fase. | **06** planificó el gate de 2.4.x. Cada fase resuelve sus brechas antes de cerrar. **12** califica líneas, ramas y funciones con denominadores auditables. [Validación](VALIDATION_MATRIX.md#calificación-de-fase-12) |

## Auditoría histórica

La auditoría separa evidencia observada de cambios propuestos. Los identificadores coinciden con [BACKLOG](BACKLOG.md) y [RISK_REGISTER](RISK_REGISTER.md).

| Deuda | Prioridad | Evidencia y efecto | Tratamiento propuesto |
| --- | --- | --- | --- |
| D01 · Concentración de despacho y control | Alta | `toolbox.py` tiene 1.516 líneas y 98 dependencias salientes en el árbol local. `WorkbenchWindow`, `ToolPage`, `PanelContext` y trabajos de cálculo comparten estado del documento y rutas. | Caracterizar un flujo de extremo a extremo y extraer una frontera de operación con datos tipados, sin mover todas las vistas. |
| D02 · Carga diferida circular | Alta | 229 módulos comparten un componente fuertemente conexo si se cuentan importaciones locales. El grafo al nivel superior permanece acíclico. | Desacoplar en pares pequeños cuando una interfaz común elimine una dependencia concreta. Vigilar importación sin Qt de los motores públicos. |
| D03 · Derivaciones complejas | Alta | Aproximación de McCabe basada en AST: `symbolic._execute` 219, `cas_engine.visit` 164, `z_inverse.inverse` 110. El conteo incluye booleanos y comprehensions. | Fijar casos independientes por regla antes de extraer despachos, condiciones de soporte y normalización. Usar la métrica para seleccionar revisiones, sin objetivo artificial de líneas. |
| D04 · Metadatos y reloj | Alta | El período se representa en `Transfer`/`StateModel` y en metadatos de `Signal`. `system_clock` y `input_clock` enlazan además valores heredados a formularios. | Un contrato de reloj y procedencia que acepte valor ausente, inferido y explícito. Adaptadores para leer esquemas históricos. |
| D05 · Catálogos y rutas | Media | Coexisten descripciones detalladas, familias, grupos heredados, alias de navegación, fichas de ayuda y enlaces a resultados. El buscador normaliza otra parte de los nombres. | Una identidad estable por operación con nombres de presentación y alias versionados. Comprobar cada ruta de resultados y de sesiones antes de retirar un alias. |
| D06 · Lectura de figuras | Media | `signal_plot`/`probe_data` comparten adjuntos de artistas y ejes. Algunas curvas usan vectores completos, otras la geometría visible. | Contrato explícito de serie lógica y coordenadas, separado del estilo Matplotlib. Mantener medidas y tablas sobre datos originales. |
| D07 · Candidatos a código sin uso | Baja | Pyflakes detectó 102 importaciones sin uso, 10 variables sin uso y 2 redefiniciones de importaciones sin uso en el árbol local. Los módulos `input_help`, `interactive_lesson` y `theory_data` quedaron sin importador estático en el grafo de aplicación. | Contrastar reexportaciones, rutas dinámicas y pruebas antes de eliminar. `main.py`, `__main__` y `capabilities` ilustran por qué una búsqueda de importadores no prueba código muerto. |
| D08 · Límites y costos de entradas | Alta | `project.read_document` verifica el costo estimado antes del JSON, mientras `storage.load_json` y `matlab_import.read_script` leen el texto completo al inicio. `MatlabFile.load` consulta el tamaño antes de leer una variable. | Medir y unificar presupuestos por formato. Cubrir archivos válidos de gran tamaño y entradas corruptas con rechazo explicable. |
| D09 · Concentración de errores en la UI | Alta | Los paneles y el worker aplican distintos mecanismos de error recuperable. La guardia estática encontró `show_input_error` sin definir en una ruta del rediseño local. | Contrato de error de entrada, cancelación y fallo interno. Probar ejecuciones fallidas sin descartar datos ni ocultar diagnósticos. |
| D10 · Automatización de auditoría | Alta | CI usa baterías con familias y mínimos. La cobertura, el inventario de binarios y la revisión de vulnerabilidades no aparecen como gates automáticos. | Trazar commit, bloqueo de dependencias, cobertura por dominio, SBOM y verificación de cada artefacto. |

La complejidad es una métrica estructural y las coincidencias de nombres son hipótesis de duplicación. Convolución algebraica y numérica, reconstrucción ideal y muestral, o distintas políticas de ROC pueden requerir implementaciones separadas. Se debe compartir un algoritmo sólo cuando coincidan el dominio, la convención y las garantías.

El [registro de deuda de Fase 02C](phase_02c/validation/FINAL_TECHNICAL_DEBT_REGISTER.md) conserva la prioridad y la evidencia actual de los hallazgos vinculados con Engineering Core. Los hallazgos históricos anteriores quedan como referencia de auditoría.

## Saldo de la continuación autónoma

El registro maestro 02C incorpora mejoras de CAS, recuperación, almacenamiento, concurrencia, edición de polos y publicación de resultados. La brecha global de cobertura conserva prioridad. Revisar por separado las condiciones externas y los objetivos aplicables a componentes críticos nuevos. [Deuda trazable](phase_02c/audit/MASTER_TECHNICAL_DEBT_REGISTER.md#avance-verificable-por-candidato)
