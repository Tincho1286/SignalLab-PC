# Trazabilidad de Fase 08

| Paquetes | Estado | Evidencia |
| --- | --- | --- |
| WP-00 | Auditoría inicial y protocolo registrados. Se amplían con cada implementación. | [Auditoría](AUDIT_AND_SCOPE.md) · [Plan](PLAN_AND_VALIDATION.md) |
| WP-01 | Simulación MIMO ZOH y FOH integrada con el estado físico y el reloj. | [Simulación e interoperabilidad](STATE_MODELS.md#simulación-mimo-con-entradas-registradas) · [Cascadas multitasa](MULTIRATE.md). Pendiente el demostrador acumulativo. |
| WP-02 | Compilador de grafos lineales de reloj común y cascadas multitasa con puertos y relojes tipados. | [Simulación de diagramas](REALIZATION_SIMULATION.md) · [Cascadas con relojes racionales](MULTIRATE.md). Los lazos acreditados corresponden a reloj común. |
| WP-03 | Nyquist, Nichols, retardo al cruce, refinamiento de cruces agrupados y métricas temporales. | [Análisis de lazo](LTI_FREQUENCY.md). Pendiente la calificación acumulativa. |
| WP-04 | LQR, asignación de polos, observación nominal, continuación de raíces y sensibilidad en lazo SISO. | [Diseño de control y observación](STATE_MODELS.md#asignación-de-polos-y-observador) · [Estudios de lazo](LTI_FREQUENCY.md#lazo-de-control). Pendientes la comparación de diseños y el estudio de incertidumbre parametrizada. |
| WP-05 | PBH, FOH, diseño LQR y asignación de polos, observadores y valores singulares de la respuesta MIMO. | [Modelos de estado](STATE_MODELS.md). Pendientes la paridad de CLI para los valores singulares y la evaluación de reducción. |
| WP-06 | Primer recorrido validado en Windows. | [Álgebra lineal numérica](NUMERICAL_LINEAR_ALGEBRA.md). Incluye factorizaciones, diagnósticos, sistemas, ajuste, autovalores y espacio nulo. Pendiente la calificación acumulativa. |
| WP-07–08 | Derivación, cuadratura y ecuaciones numéricas validadas inicialmente en Windows. | [Métodos numéricos](NUMERICAL_METHODS.md). Pendientes los incrementos simbólicos de CAS y la calificación acumulativa. |
| WP-09 | Interpolación y ajuste probados inicialmente en Windows. | [Interpolación](INTERPOLATION.md). |
| WP-10 | Optimización escalar y multivariable, límites y restricciones probados inicialmente en Windows. | [Optimización](OPTIMIZATION.md). |
| WP-11 | Integración de problemas de valor inicial validada inicialmente en Windows. | [EDO numérica](NUMERICAL_ODE.md). Incluye paso fijo, adaptativo, métodos rígidos y evento terminal. |
| WP-12 | Calor, onda, Laplace y Poisson con alcance regular acreditado inicialmente en Windows. | [EDP numérica](NUMERICAL_PDE.md). Pendientes los perfiles acumulativos de candidato. |
| WP-13 | Evaluación compleja con ROC e inversión numérica racional probadas inicialmente en Windows. | [Transformadas racionales numéricas](TRANSFORM_NUMERIC.md). Pendiente la calificación acumulativa y las comparaciones de interoperabilidad. |
| WP-14 | Cálculo multivariable, operaciones matriciales y clasificación con procedencia numérica. | [Hoja CAS](CAS.md). Verificación inicial en Windows. Sigue pendiente la calificación acumulativa. |
| WP-15–18 | Primer recorrido de estados disponible desde Workbench, Python y CLI. | [API, ayuda y ejemplo de discretización](STATE_MODELS.md#api-y-cli). Continúan pendientes los demostradores completos A–J. |
| WP-19–22 | Primer incremento con oráculos y verificación de persistencia de estados. Evidencia de candidato pendiente. | [FOH MIMO, PBH, interoperabilidad, presupuesto y cancelación](STATE_MODELS.md#primera-evidencia). |
| WP-23–24 | Pendiente de calificación. | Matriz acumulativa, documentación final y entrega. |
