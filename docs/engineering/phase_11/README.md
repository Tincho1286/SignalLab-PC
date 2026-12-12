# Fase 11 · Scientific Usability & Performance

**Estado.** Cerrada e integrada en `main` el 12 de diciembre de 2026 con la 2.9.10 Preview. El cierre corresponde a la Fase 11. La Fase 12 permanece planificada. [Integración](https://github.com/Tincho1286/SignalLab-PC/pull/1) · [Controles posteriores](https://github.com/Tincho1286/SignalLab-PC/actions/runs/49005547705)

**Última entrega** · [2.9.10 Preview](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.10). [Calificación](QUALIFICATION_2.9.10.md) · [Notas](../../releases/v2.9.10.md) · [Evidencia de Biblioteca](library_redesign/VALIDATION_2.9.6.md).

**Cambios de 2.9.5.** Recepción Pluto de mayor caudal, lectura del espectro con promedio opcional y menor costo de arranque y repintado. [Notas](../../releases/v2.9.5.md).

**Cambios de 2.9.6.** La Biblioteca incorpora guías y ejemplos para cada variante inventariada. El escritorio prepara las 125 herramientas durante el arranque y el visor SDR incluye un rango vertical configurable en todas las vistas. [Notas](../../releases/v2.9.6.md) · [Auditoría de Biblioteca](library_redesign/INITIAL_AUDIT.md) · [Guía de revisión](OWNER_ACCEPTANCE_2.9.6.md).

**Cambios de 2.9.4.** correcciones de formularios, preparación visual e indicador inferior de cálculo; navegador SDR, visores de Flujos y nombres de resultados. [Notas](../../releases/v2.9.4.md) · [Revisión visual](UI_LAYOUT_2.9.4.md) · [Guía de revisión](OWNER_ACCEPTANCE_2.9.4.md).

La referencia de partida es 2.8.8 Preview y su calificación acumulativa. [Auditoría y estado de implementación](AUDIT_AND_BASELINE.md) · [Verificación por operación](OPERATION_VERIFICATION.md) · [Guía de aceptación funcional](OWNER_ACCEPTANCE.md) · [Cierre de Fase 10](../phase_10/README.md) · [Consolidación de Flujos, interfaz y Biblioteca](../phase_10/USABILITY_CONSOLIDATION.md)

El objetivo es perfeccionar las herramientas de SignalLab en todas las disciplinas. La interfaz debe permitir encontrar y completar un cálculo con poco esfuerzo, y el resultado debe ser riguroso, comprensible y reutilizable. El principio de diseño es **simplicidad en la superficie, profundidad científica en el motor**.

La renovación de escritorio de **2.9.2 Preview** tiene un expediente propio con el inventario de las 125 rutas, la línea de base y los criterios de aceptación. [Renovación visual](VISUAL_REDESIGN_2.9.2.md) · [Guía de aceptación 2.9.2](OWNER_ACCEPTANCE_2.9.2.md).

## Paquetes de trabajo y dependencias

| Paquete | Depende de | Entregable verificable |
| --- | --- | --- |
| WP00 · Auditoría y línea base | Autorización de inicio | Inventario trazable de menús, herramientas, operaciones, formularios, motores y comandos CAS. Clasificación de opciones, deficiencias observadas, límites de motores, línea base medible y criterios por herramienta. |
| WP01 · Organización de menús y herramientas | WP00 | Recorridos por problema de ingeniería, catálogo y búsqueda actualizados, alias de compatibilidad y controles esenciales, frecuentes, avanzados o especializados. |
| WP02 · Calidad y legibilidad matemática | WP00 | Contratos de presentación y reutilización de expresiones, con equivalencia y conservación verificadas de dominios, condiciones y metadatos. |
| WP03 · Consolidación del CAS | WP00 y contratos de WP02 | Inventario de comandos, operaciones integradas a los motores comunes, solucionador de raíces y ayuda verificable por comando. |
| WP04 · Formularios y comprensión de parámetros | WP00 y recorridos de WP01 | Fichas de parámetros, formularios contextuales y ayuda integrada vinculada a cada entrada y método. |
| WP05 · Validación y tratamiento de errores | WP00 y contratos de WP04 | Patrón común de validación, errores recuperables junto a su campo y diagnósticos técnicos accesibles. |
| WP06 · Desempeño y capacidad de respuesta | WP00 y cambios relevantes de WP01–WP05 y WP07 para la medición final | Mediciones reproducibles antes y después, objetivos justificados y controles de rendimiento, recursos y cancelación. |
| WP07 · Resultados e integración | WP01–WP05 | Resultados e informes coherentes, exportación y reutilización entre herramientas, CAS, proyectos y Flujos. Biblioteca actualizada. |
| WP08 · Validación y calificación | WP01–WP07 | Auditoría funcional por herramienta, regresiones y referencias independientes, matriz acumulativa Windows/Linux y dictámenes del candidato. |

WP01 y WP02 pueden avanzar en paralelo después de WP00. WP06 puede perfilar desde que exista la línea base y compara los recorridos finales después de WP07. WP08 fija casos y oráculos desde WP00 y acredita la versión completa al finalizar los demás paquetes.

## Alcance por paquete

### WP00 · Auditoría y línea base

Registrar cada operación por su identidad, familia, rutas de entrada y salida, motor y contrato. Identificar problemas de navegación, uso, rendimiento, matemática visible, validación y errores. Clasificar las opciones en esenciales, frecuentes, avanzadas y especializadas. Revisar los límites simbólicos y numéricos, y contrastar el inventario con las mejoras de la Fase 10 para reutilizarlas. Fijar los recorridos, perfiles, entradas y métricas de partida y sus criterios verificables antes de intervenir.

### WP01 · Organización de menús y herramientas

Agrupar operaciones por el problema que resuelven. Dar acceso rápido a los usos cotidianos, acortar recorridos y retirar redundancias cuando todas las capacidades, rutas, alias y proyectos conservan su acceso. Extender los ajustes avanzados cuando ayuden, usar valores iniciales científicamente razonables y mostrar los parámetros que correspondan al método elegido. Preservar la identidad visual de SignalLab.

### WP02 · Calidad y legibilidad matemática

Priorizar una expresión final y legible en notación matemática convencional. Resolver integrales, sumatorias, límites y ecuaciones cuando el motor pueda obtener una solución analítica. Simplificar, factorizar, agrupar o reescribir con tramos, escalones, impulsos, exponenciales y trigonométricas según convenga. Reducir los `Min`, `Max` y nombres internos visibles cuando exista una representación equivalente. Conservar la forma válida cuando la reescritura pierde información o empeora la estabilidad numérica.

Mostrar los intervalos, dominios, hipótesis, regiones de convergencia y condiciones de validez. Distinguir soluciones exactas, aproximaciones, formas implícitas y condiciones pendientes. Si el motor no obtiene una forma cerrada, señalarlo y ofrecer la mejor representación válida disponible. Conservar el desarrollo matemático y la expresión que se reutiliza en CAS y otras herramientas. Verificar equivalencia con identidades, oráculos independientes y casos en bordes, ramas y singularidades, además de comprobar unidades y precisión.

### WP03 · Consolidación del CAS

Auditar qué comandos existen, qué hipótesis admiten y qué operaciones fundamentales faltan. Reutilizar el motor científico y sus contratos para cubrir los siguientes grupos.

- Simplificación, expansión, factorización, sustitución, división polinómica y fracciones parciales.
- Ecuaciones y sistemas con resolución simbólica o numérica. Raíces reales y complejas, exactas o aproximadas, con raíces y multiplicidades de polinomios. Ampliar el solucionador existente según las brechas encontradas y verificar ramas, dominios, multiplicidad y residuo cuando corresponda.
- Derivadas, integrales, límites, sumatorias y series. Transformadas de Fourier, Laplace y Z, sus inversas y series de Fourier.
- Ecuaciones diferenciales y en diferencias. Funciones de transferencia, polos, ceros y estabilidad.
- Álgebra lineal, matrices, autovalores y autovectores, números complejos y operaciones fundamentales de señales y sistemas.

Facilitar el descubrimiento de comandos y el autocompletado con sintaxis, significado de argumentos, ejemplos, formatos admitidos y errores accionables. Probar que los resultados mantienen su significado al reutilizarlos dentro y fuera de la hoja CAS.

### WP04 · Formularios y comprensión de parámetros

Auditar formularios matemáticos, científicos y experimentales por método. Para cada parámetro aplicable, identificar nombre, significado, unidad, formato, valores y rangos, valor predeterminado, dependencias, ejemplo y enlace de ayuda. Usar texto breve en la interfaz y reservar los fundamentos para la Biblioteca. Comprobar que el usuario pueda completar una entrada habitual con la información del formulario y su ayuda contextual.

### WP05 · Validación y tratamiento de errores

Detectar entradas inválidas temprano. Mostrar el dato, su causa y una acción correctiva en el contexto de trabajo, con rango o formato cuando proceda. Marcar el campo y llevarle el foco si ayuda, preservando los datos válidos. Distinguir errores de entrada, advertencias científicas, límites matemáticos y fallos internos. Conservar el diagnóstico técnico en el mecanismo de registro para mantenimiento. Verificar que el cálculo pueda retomarse tras corregir la entrada.

### WP06 · Desempeño y capacidad de respuesta

Medir apertura y navegación, inicialización, respuesta durante el cálculo, motores simbólicos y numéricos, simplificación y renderizado matemático, gráficos, CPU, memoria, reutilización, cancelación y transferencia de datos. Identificar cuánto cuesta cada tramo y medir escenarios en frío y en caliente con datos, tamaño, configuración, plataforma y hardware registrados. Documentar repeticiones y dispersión para distinguir una mejora real de ruido de medición. Incluir la latencia de cancelación y la liberación de recursos.

Fijar los objetivos cuantitativos a partir de WP00. Justificar precarga, caché o inicialización diferida con datos y comprobar invalidación cuando cambian entradas, opciones o condiciones. Evitar recálculos, copias y bloqueo de la interfaz. Acreditar los resultados frente a la misma línea base y conservar precisión, robustez y capacidad científica.

### WP07 · Resultados e integración

Presentar primero el resultado principal con la expresión final, magnitudes, unidades, gráficos y condiciones necesarias para interpretarlo. Organizar después advertencias, interpretación, derivaciones y datos técnicos. Facilitar la exportación y el reuso en CAS, proyectos, Flujos y otras herramientas mediante contratos comunes. Actualizar la Biblioteca y F1 con los parámetros, métodos, resultados y límites reales de cada ruta.

### WP08 · Validación y calificación

Auditar cada herramienta mediante una ficha de organización, accesibilidad, comprensión de parámetros, legibilidad, exactitud, equivalencia, errores, rendimiento, integración y documentación. Incluir proyectos históricos y paridad con Python y CLI donde compartan operación. Fijar previamente oráculos, tolerancias y criterios de recursos. Cada corrección requiere una regresión observable. Ejecutar las matrices oficiales Windows y Linux sobre el mismo SHA limpio y conservar informes, comprobantes de distribución y trazabilidad por caso. [Matriz de validación](../VALIDATION_MATRIX.md#calificación-de-fase-11)

La calificación 2.9.x añade a los componentes críticos acumulativos `series_algebra.py` y `spectral_filter_workflow.py`: se exige ≥90 % de líneas y ≥85 % de ramas en cada uno. La cobertura global continúa en ≥85 % de líneas y ≥75 % de ramas. Se reutiliza el workflow de matemática y distribución con la opción `phase_11`; además de los controles heredados, exige las suites nuevas, la comprobación de Fourier exacta en el ejecutable, y tres repeticiones de los perfiles de navegación y cálculo algebraico enlazadas al mismo SHA. La transición aislada parte de 2.8.8 Preview y de 2.0.0 LTS, sin cambiar la distribución estable.

## Riesgos y controles

| Riesgo | Control propuesto y evidencia de salida |
| --- | --- |
| Una reescritura cambia el dominio, una rama o un borde | Comparar forma original, fórmula mostrada y dato reimportado. Comprobar ambos lados de los bordes, valores singulares e hipótesis explícitas. |
| El CAS y la herramienta especializada divergen | Contrato de operación común y pruebas cruzadas con los mismos datos, supuestos, tolerancias y resultados independientes. |
| Una reorganización rompe navegación o compatibilidad | Verificar alias, favoritos, resultados y proyectos históricos. Debe poder recuperarse el estado previo y abrirse la ayuda correspondiente. |
| Cachés o procesos más rápidos entregan datos desactualizados o parciales | Probar invalidación, cancelación, errores, liberación de recursos y resultados completos. Comparar perfiles equivalentes con evidencia antes y después. |
| El alcance crece o pierde cobertura por priorizar rapidez | Inventario completo y trazabilidad por herramienta en WP00 y WP08. Conservar umbrales y criterios acumulativos. Registrar excepciones con el proceso vigente. |

## Criterios de aceptación y definición de terminado

1. Cada operación del inventario cuenta con una ficha evaluada, hallazgos con disposición y evidencia verificable. Se mantienen las capacidades accesibles, los proyectos históricos y las interfaces Python y CLI aplicables.
2. Los resultados se distinguen por tipo y validez. Las expresiones simplificadas, reutilizadas y exportadas se comprueban contra la matemática original y oráculos independientes, incluidos límites y errores. El CAS documenta los comandos y las brechas resueltas.
3. Los formularios identifican entradas y unidades, usan valores automáticos justificados y permiten corregir errores con los datos válidos intactos. Los resultados, gráficos, reuso y ayuda son verificables por ruta.
4. Los objetivos de rendimiento derivados de WP00 se miden en los mismos perfiles antes y después. Los informes registran los compromisos de tiempo, memoria y capacidad de respuesta y las verificaciones de exactitud, recursos y cancelación.
5. El candidato común aprueba los controles de calidad, cobertura, seguridad, compatibilidad y distribución en Windows y Linux. Se conservan el alcance diagnóstico de las comprobaciones de escalado y el criterio de tratar regresiones por severidad. [Criterios vigentes](../VALIDATION_MATRIX.md#criterios-vigentes)
6. La definición de terminado de la fase exige un Quality Gate aprobado, una Preview calificada según la política vigente, aceptación funcional del propietario y autorización expresa de integración. El merge se verifica y se registra como decisión separada. [Política de entregas](../RELEASE_POLICY.md#de-una-fase-autorizada-a-su-cierre)

El candidato `fc82e64` aprobó el Quality Gate con 2.481 pruebas por plataforma. El cierre y la integración se registraron tras la aprobación del propietario. El inicio de la Fase 12 requiere su propia autorización. [Plan de Fase 12](../phase_12/README.md)
