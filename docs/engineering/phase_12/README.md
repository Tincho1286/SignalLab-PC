# Fase 12 · Final Engineering Consolidation & Qualification

**Versión por definir. Estado:** planificada. La fase conserva el mandato de calificación definitiva anteriormente numerado como Fase 11. Parte del producto integrado hasta Fase 11, de sus referencias independientes y de sus evidencias verificadas. Aplica a toda la plataforma el enfoque de Fase 02C para consolidar las capacidades existentes y preparar su mantenimiento a largo plazo. [Roadmap](../ROADMAP.md#fase-12--consolidación-y-calificación-definitiva) · [Fase 11](../phase_11/README.md) · [Precedente de Fase 02C](../phase_02c/README.md)

Cada fase resuelve sus defectos y deuda o eleva una excepción explícita. La revisión definitiva reevaluará la deuda y los riesgos residuales con evidencia vigente. Su alcance se centra en arquitectura, calidad científica, recursos, seguridad, datos, distribución y mantenimiento del producto resultante.

## Paquetes de trabajo y dependencias

| Paquete original | Depende de | Resultado de calificación |
| --- | --- | --- |
| WP-00 · Integral Audit & Baseline | Cierre de Fase 11 y autorización de Fase 12 | Inventario de capacidades, componentes críticos, funciones, denominadores, recorridos, riesgos y compromisos. Línea base reproducible por plataforma. |
| WP-01 · Architectural Consolidation | WP-00 | Contratos y límites arquitectónicos acreditados, arquitectura compartida y evidencia de mantenibilidad. |
| WP-02 · Scientific & Mathematical Qualification | WP-00 y contratos de WP-01 | Oráculos independientes, casos límite y regresiones. Equivalencia científica y trazabilidad entre interfaces y formatos aplicables. |
| WP-03 · Coverage & Testing Hardening | WP-00 y contratos y oráculos de WP-01–WP-02 | Informes reproducibles que acreditan los cinco umbrales de cobertura y observan los resultados ejecutados. |
| WP-04 · Performance & Resource Optimization | WP-00 y contratos de WP-01 | Perfiles comparables de tiempo, memoria, concurrencia, cancelación, recuperación y estrés prolongado. |
| WP-05 · Security & Dependency Hardening | WP-00 y perfiles de WP-04 cuando apliquen | Inventarios y avisos por artefacto, controles de entradas externas y dependencias, y disposición trazable de riesgos residuales. |
| WP-06 · Workbench & UX Consolidation | WP-00 y expedientes de Fase 11 | Recorridos, presentación y errores verificados frente a sus contratos y al alcance de interfaz vigente. |
| WP-07 · Storage & Interoperability Qualification | WP-01–WP-02 y perfiles de WP-04 | Proyectos históricos, integridad, atomicidad, recuperación e intercambio acreditados con referencias independientes. |
| WP-08 · Documentation & Maintainability | WP-00 y evidencias de WP-01–WP-07 | Documentación reproducible, procedimientos de mantenimiento y registro de deuda, riesgos y excepciones. |
| WP-09 · Distribution & Release Qualification | WP-03–WP-08 | Paquetes e instaladores, procedencia, actualizaciones, integridad y firma con evidencia del candidato de distribución. |
| WP-10 · Final Quality Gate & Project Closeout | WP-01–WP-09 | Matriz acumulativa Windows/Linux y cinco dictámenes independientes. |

Los paquetes de arquitectura, ciencia, recursos, seguridad, escritorio y datos pueden preparar su calificación tras fijar la línea base. Los resultados que dependan de un contrato o perfil se cierran con la versión calificada de ese insumo.

## Criterios de calificación

| Métrica | Umbral mínimo |
| --- | ---: |
| Líneas globales | 99 % |
| Ramas globales | 99 % |
| Funciones globales | 99 % |
| Líneas de componentes críticos | 99 % |
| Ramas de componentes críticos | 99 % |

Fijar el universo, funciones, componentes críticos, denominadores, exclusiones justificadas y protocolo de reconciliación entre sistemas antes de medir. Cada función instrumentada requiere entradas que ejecuten su comportamiento y pruebas con resultados observables. Conservar los denominadores, exclusiones y criterios durante la calificación. La cobertura complementa la validación independiente de la exactitud científica.

La suite conserva las pruebas unitarias, de integración, de extremo a extremo, de propiedades y diferenciales. Incluye mutación cuando aporte evidencia, fuzz seguro, casos de error, recuperación y estrés prolongado. La calificación comprueba arquitectura, mantenibilidad, seguridad y dependencias, rendimiento, memoria, integridad, compatibilidad, interoperabilidad, instrucciones reproducibles y distribución. [Protocolo y criterios acumulativos](../VALIDATION_MATRIX.md#calificación-de-fase-12)

## Riesgos y definición de terminado

Los riesgos principales son una cobertura aparente por cambios de medición, diferencias científicas entre plataformas, persistencia incompatible y paquetes o actualizaciones con procedencia incompleta. Controlarlos con el inventario fijado, comparaciones por plataforma, oráculos independientes, fixtures históricos y comprobantes de distribución del mismo SHA.

El cierre requiere la matriz acumulativa sobre un mismo candidato en Windows y Linux, los cinco umbrales acreditados, los informes de cada paquete y el registro de defectos, deuda y riesgos con evidencia y disposición. El expediente emite dictámenes independientes de **calificación técnica**, **calificación científica**, **distribución definitiva**, **mantenimiento a largo plazo** y **cierre estratégico**. La versión, su nombre y la publicación definitiva quedan sujetos a autorización específica del propietario. [Política de entregas](../RELEASE_POLICY.md)
