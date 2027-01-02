# Ramas, entregas y mantenimiento LTS

La rama de trabajo y publicación es `main` para Preview y Stable. El rediseño 3.1 se integró desde `studio/3.1-preview`. La rama temporal se eliminó después de comprobar la integración y la publicación de la [Preview 3.1](../releases/v3.1.0-rc.1.md). Para revisar una versión histórica o preparar el mantenimiento LTS, usar su etiqueta, SHA o un worktree con HEAD desacoplado. La política se aplica también a correcciones y publicaciones. [Estado del proyecto](PROJECT_STATE.md)

## De una fase autorizada a su cierre

| Gate | Responsable | Controles y decisión |
| --- | --- | --- |
| A · Calificación técnica | Codex | Auditar y planificar el alcance autorizado, modernizar herramientas relacionadas e implementar. Validar con oráculos independientes, probar lo nuevo y las regresiones, corregir defectos y aprobar el Quality Gate. Ejecutar la matriz Windows/Linux sobre el mismo SHA limpio. Verificar los paquetes y publicar la Preview. |
| B · Aceptación funcional | Propietario | Probar la Preview en sus equipos y decidir si satisface el uso esperado. Los hallazgos se corrigen en nuevas Preview, con sus pruebas aplicables, Quality Gate y SHA propio. |
| C · Integración y cierre | Propietario y Codex | El propietario autoriza expresamente la integración. Codex verifica en `main` el resultado y registra el cierre. El inicio de la fase siguiente requiere autorización independiente. |

La autorización de inicio habilita el trabajo de esa fase. Si el alcance cambia sustancialmente, el propietario decide antes de implementar. La aceptación funcional de una Preview se registra por separado del permiso para integrarla en `main`. [Quality Gate permanente](VALIDATION_MATRIX.md#criterios-vigentes) · [Roadmap](ROADMAP.md)

### Ciclo de una fase

1. Registrar la autorización de inicio y auditar capacidades, motores y rutas existentes.
2. Fijar requisitos científicos, oráculos, tolerancias, recursos y componentes críticos.
3. Implementar en `main`, probar la matemática y la interfaz aplicable y mantener las regresiones acumuladas.
4. Calificar un candidato limpio. Ejecutar la matriz de Windows y Linux para ese SHA y conservar los resultados.
5. Empaquetar, cotejar procedencia e integridad, verificar el manifiesto y publicar la Preview calificada.
6. Recibir la revisión funcional del propietario y tramitar cada corrección autorizada con causa, prueba de regresión, nuevo SHA y nueva Preview.
7. Registrar la aceptación funcional y, si se autorizó una rama temporal, la decisión de integración.
8. Verificar el árbol y los controles en `main` y registrar el cierre. La siguiente fase comienza con su propia autorización.

## Publicar Preview

Codex tiene autorización permanente para publicar las Preview de fases autorizadas una vez aprobada la calificación técnica. Esa autorización cubre la publicación y su **nueva etiqueta numérica** en el SHA calificado. Cada corrección se publica bajo un número nuevo dentro de la familia y revalida el candidato. Las Preview son acumulativas.

Antes de publicar, reunir el informe aprobado y comprobantes del mismo SHA, portables e instaladores Windows x64 y Linux x86_64, fuentes, avisos de licencia, notas, sumas SHA-256, procedencia e inventarios. Verificar firma Ed25519 del manifiesto, versión, canal, metadatos y hashes de los instaladores. Tras publicar, verificar artefactos, enlace al SHA y elección del canal desde el actualizador. [Guía de publicación](../development/releases.md) · [Firma de manifiestos](../development/signing.md)

Si firmar o publicar requiere una acción del propietario, pedir únicamente esa intervención y usar los controles existentes. La rotación o modificación de claves de producción, las etiquetas históricas, las excepciones de riesgo y cualquier cambio de criterios de calidad requieren aprobación específica. La autorización permanente se limita al canal Preview de fases autorizadas.

Las pruebas funcionales automatizadas de interfaz permanecen en ambas plataformas. DPI, escalados y escritorio manual se usan como diagnóstico y seguimiento. Un defecto funcional conocido o una regresión automatizada se trata según su severidad y los criterios del Quality Gate. [Reglas de validación](VALIDATION_MATRIX.md#criterios-vigentes)

Calificar la Preview con el workflow de la familia sobre el candidato exacto. Un fallo de infraestructura se reintenta en el trabajo fallido del mismo SHA cuando el entorno lo permite. Un cambio de código requiere un nuevo candidato. Las correcciones reciben números incrementales de la familia, por ejemplo 2.4.1 y 2.4.2 en Fase 06. Las publicaciones previas conservan su etiqueta y sus artefactos. [Guía de distribución](../development/releases.md)

## Candidatos de Fase 12

La Fase 12 se desarrolla directamente en `main`. Cada candidato `3.0.0-rc.N` usa un SHA limpio alcanzable desde esa rama y requiere el Quality Gate 12 para su versión y revisión exactas. La publicación del RC se prepara en Preview, con su etiqueta nueva, el manifiesto de ese canal y comprobantes de construcción de ambos sistemas. Los candidatos usan orden numérico dentro de la familia. Por ejemplo, `rc.10` es posterior a `rc.2`. [Plan de Fase 12](phase_12/README.md)

La versión final 3.0.0 requiere aceptación funcional y autorización explícita del propietario. El código, los binarios y el manifiesto de la edición final se califican juntos después de fijar su versión y canal. El soporte para candidatos no habilita la publicación estable.

## Stable/LTS y Preview

| Canal | Versiones | Fuente | Actualizador |
| --- | --- | --- | --- |
| Stable | Versiones finales desde `3.0.0` | SHA aprobado de `main` y Quality Gate 12 con 95 % de líneas por plataforma | Manifiesto firmado `stable`. |
| Preview de fases 03–11 | Serie 2 desde `2.1.0` | SHA limpio alcanzable desde `main` con calificación aprobada | Activación explícita y manifiesto firmado `preview`. |
| Preview desde Fase 12 | Candidatos `X.Y.Z-rc.N` desde `3.0.0-rc.1` | SHA limpio alcanzable desde `main` con Quality Gate 12. Desde RC3 se exige un mínimo del 95 % de líneas globales por plataforma. | Activación explícita y manifiesto firmado `preview`. |

Desde 3.0.1, la matriz comprueba la instalación sobre 3.0.0 y el actualizador admite saltos directos a versiones posteriores firmadas. El orden es numérico. Cada final supera a sus candidatas. Los componentes de la versión admiten valores de 0 a 65535 y el número de candidata va de 1 a 65534.

La publicación de `v3.0.0` cierra el mantenimiento de 2.0.x. Mantener inmutables sus etiquetas, código fuente y artefactos, y los de cada actualización. La integración en `main` cambia el código aprobado de esa rama. El canal LTS se rige por sus propias etiquetas, publicaciones y manifiesto.

Cada corrección LTS se prepara sobre la última etiqueta de mantenimiento en un checkout desacoplado y usa una versión nueva. Requiere autorización específica del propietario para etiqueta, firma y publicación. Propagar a `main` las correcciones aplicables con su origen identificado, pruebas de regresión y las aprobaciones de integración correspondientes. La familia planificada 2.9.x de Fase 11 seguirá el ciclo de Preview una vez autorizada la fase. La publicación de 3.0.0 Stable cierra el mantenimiento de 2.0.x y requiere la comprobación del paso desde RC3. [Roadmap](ROADMAP.md)

Los manifiestos conservan el esquema que entiende 2.0.0. Ed25519 autentica canal, versión e instaladores. Authenticode continúa en el seguimiento E-04, separado del mecanismo firmado del actualizador y de la autorización de distribución. [Auditoría de distribución](DISTRIBUTION_INFRASTRUCTURE_AUDIT.md) · [Guía de firma](../development/signing.md)
