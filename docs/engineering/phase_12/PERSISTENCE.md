# Compatibilidad de proyectos y recuperación

[Fase 12](README.md) · [Sesiones e intercambio](../../file-formats.md)

## Entrega de resultados y cambios simultáneos

El lote temporal y el proyecto activo compartían el mismo catálogo después de confirmar la operación. Una edición posterior del lote podía modificar un proyecto ya guardado sin avanzar su revisión. Ahora cada uno conserva su propio catálogo y comparten únicamente los registros inmutables.

Un cambio del proyecto desde una llamada de progreso o cancelación podía invalidar las comprobaciones de procedencia. La entrega vuelve a verificar la revisión antes de aplicar los cambios. Si hubo una edición durante la confirmación, se conserva esa edición y se rechaza la entrega en conflicto. Es posible volver a ejecutar la operación con el proyecto actualizado. Los enlaces históricos dentro de `calculated_data` también participan en la verificación de entradas al publicar resultados preparados.

Al recuperar filtros antiguos sin período explícito, una observación irregular impide deducir una frecuencia uniforme, incluso si otra rama de la procedencia declara una Fs. Los sistemas con período propio mantienen su valor.

En Windows pasaron 152 pruebas, incluidas la reapertura en JSON y SLPROJ, la conservación de cambios simultáneos, la cancelación y la recuperación de registros históricos. Con la raíz del proyecto, `tests` y `tools` en PYTHONPATH, el lote se reproduce con

```text
python -B -X utf8 -m unittest test_project_transactions test_project test_project_catalog test_project_workflows test_project_state_workflow test_math_project_archive test_math_historical_project test_project_multidisciplinary test_project_reporting test_matrix_workflow test_channel_exchange test_channels test_channel_edits test_health_exchange test_communications_storage test_adaptive_filter test_fixed_application test_state_application
```

## Transferencias históricas y reutilización en el CAS

Al abrir un resultado de transferencia sin el formulario original, la biblioteca clasificaba `1/(s+1)` como una expresión en z. La causa era el valor digital asignado por omisión al faltar el dominio en la solicitud.

La lectura ahora contrasta la variable de salida con los dominios disponibles en el resultado y en la solicitud. Si faltan esos campos y la fórmula usa solo uno de los símbolos s o z, se recupera esa coordenada. Una respuesta en frecuencia mantiene su variable angular y sus unidades. Una ganancia constante sin dominio o una combinación de declaraciones incompatibles queda disponible para copiar y trabajar en el CAS sin elegir una transformada inversa arbitrariamente.

Las pruebas recorren la escritura y lectura en ambos formatos, la elección de destino y la recuperación del modelo exacto dentro de la hoja. En Windows pasaron 77 pruebas de este lote. Con la misma configuración que en el apartado anterior se ejecutan mediante

```text
python -B -X utf8 -m unittest test_project_expression_domain test_math_expression_systems test_cas_lti test_cas_signal_products test_correlation_variants test_health_exchange test_workflow_contracts.WorkflowContracts.test_system_exact_only_definition_remains_reusable
```

## Borradores de funciones por tramos

Antes se guardaba la expresión generada a partir de las filas. Si una condición estaba incompleta, por ejemplo `n <`, la lectura sintáctica fallaba y la sesión recuperaba una cadena en lugar del editor por tramos. También se perdía el modo de edición de una expresión condicional escrita a mano.

El escritorio guarda ahora el contenido de cada celda y la vista elegida. La lectura comprueba la estructura y los tipos durante la preparación de la sesión, antes de sustituir el proyecto activo. La misma estructura de borrador se usa en JSON y en el espacio de trabajo de SLPROJ. Las cadenas de las versiones anteriores siguen pasando por la detección histórica de tramos.

Las pruebas de `test_workbench_session_documents` cambian de fórmula a muestras en DTFT, guardan el proyecto con una condición incompleta y vuelven a la tabla. También comprueban la recuperación de la vista matemática y la apertura de una condición escrita manualmente, que debe producir las muestras 4, 1, 4, 4 y 4 en los índices −2 a 2. Las versiones de editor desconocidas y las filas dañadas deben dejar intacto el proyecto abierto.

## Condiciones de las celdas del CAS

Durante la restauración, la hoja compara la condición de dominio, la condición de frecuencia, la coordenada y las unidades del resultado registrado con las de la celda correspondiente. Si falta un dato en una de las copias, la otra permite recuperarlo en memoria. Un origen numérico se conserva aunque el resultado simplificado tenga forma exacta. Las discrepancias explícitas detienen la apertura de la hoja.

La comprobación trabaja con los datos serializados y no ejecuta cálculos al abrir la sesión. Si ambas copias carecen de una condición histórica, la restauración no puede inferirla. El archivo original se conserva.

## Matrices STFT

El registro signallab-stft de esquema 1 enlaza la señal de entrada por ID y verifica su contenido al incorporarla al proyecto. Conserva los coeficientes complejos de doble precisión, el eje angular, los centros y las ponderaciones de la ventana. Cada arreglo se guarda en orden C con bytes little-endian y bloques de hasta 1 MiB. El catálogo comparte los bloques inmutables entre instantáneas. La reapertura crea arreglos editables independientes.

SLPROJ usa la cabecera 3 cuando incluye estos registros, con los bloques fuera del manifiesto y control de integridad del archivo completo. Las versiones 1 y 2 siguen disponibles para proyectos de señales y redes RF. El escritor JSON transmite los bloques en Base64. Los informes anteriores conservan su representación histórica. La reapertura directa de coeficientes requiere un registro del nuevo esquema.

Para inspeccionar una matriz en Python, usá `signallab_pc.stft_storage.restore(project, key)`. En el escritorio, seleccioná el informe en Resultados y elegí **Abrir en STFT y espectrograma** en el menú de reutilización. [Ensayo de conservación y rendimiento](AUDIT.md#stft-01--alta--registro-de-matrices-y-recuperación)

## Archivos de versiones publicadas

El corpus se generó con el escritor de cada versión a partir de su commit publicado. Usa señales y redes de prueba, sin datos personales. El [manifiesto de productores](../../../tests/fixtures/phase12-persistence/producer-manifest.json) identifica la versión, el SHA y la huella SHA-256 de cada archivo. Git conserva los bytes originales, incluidos los saltos de línea del JSON de la LTS.

| Productor | Archivo | Verificación científica |
| --- | --- | --- |
| 2.0.0 LTS | Sesión JSON con muestras complejas, DFT y sistema LTI | La DFT responde a la convención de fase histórica. La inversa recupera las muestras, el índice, la tasa y el instante inicial. El modelo conserva la ROC izquierda. |
| 2.4.1 Preview | Proyecto binario con una red RF | Se verifican nombres de puertos, frecuencias, impedancias y parámetros complejos junto con la procedencia almacenada. |
| 2.5.1 Preview | Proyecto binario con cuantización I2Q6 | Se conservan los códigos enteros, la saturación, la señal cuantizada y las dependencias del registro de error. |
| 2.9.10 Preview | Sesión binaria con una ejecución DFT/IDFT y hoja CAS | El flujo conserva su entrada vinculada y se puede repetir. Se recuperan la variable simbólica exacta, la celda, el borrador y la configuración de la hoja. |

La suite abre cada archivo histórico, guarda copias con el escritor actual en JSON y `.slproj`, reabre las copias y compara datos, referencias y escritorio. Verifica también que los originales conservan su huella. Las pruebas históricas existentes siguen cubriendo los esquemas de proyecto y sesión anteriores a estas entregas y los diagramas de realización en sus tres versiones.

## Generar otras copias de prueba

Desde un clon que tenga los commits de los productores y el entorno de Python fijado por el proyecto, ejecutá el generador con un directorio de salida nuevo. Los productores se ejecutan en directorios temporarios. Los identificadores de proyecto y sus fechas se generan en cada ejecución, de modo que una copia nueva tiene su propio manifiesto.

```text
python -B -X utf8 tools/generate_phase12_persistence_corpus.py work/phase12-persistence-corpus
```

La suite integral descubre estas comprobaciones junto con las de recuperación. En desarrollo pueden ejecutarse en forma focalizada.

```text
python -B -X utf8 -m unittest discover -s tests -p test_math_historical_project.py
```

## Recuperación y guardado

La recuperación periódica identifica cada cambio del catálogo, incluidos el título, las etiquetas y el estado archivado. El escritor toma una instantánea y las ediciones posteriores quedan pendientes de guardado. El guardado manual sigue la misma regla. La envolvente de la sesión se valida antes de sustituir un JSON o un proyecto binario existente.

El corpus local cubre sesiones guardadas y ejecuciones de Flujos. El editor de Flujos guarda su definición de trabajo en un archivo JSON propio. Las preferencias globales del escritorio se verifican por separado del proyecto. Queda pendiente la evidencia integral de persistencia sobre el candidato que se califique en Windows y Linux.

## Entrega de resultados entre proyectos

La prueba `test_desktop_delivery` espera a que termine el cálculo en segundo plano antes de procesar su evento en Qt. En ese intervalo se sustituye el proyecto, se modifica la tabla o se solicita cancelar. Así se puede reproducir el problema sin depender de cuánto tarda el procesador.

El escritorio comprueba la identidad del proyecto antes de entregar resultados y errores. Si el proyecto cambia durante la presentación, el registro automático omite la entrega anterior. Una cancelación tampoco genera una copia automática. El control evita nuevas publicaciones en el proyecto equivocado y no revierte cambios que una herramienta ya haya confirmado por su cuenta.

La mediana deslizante compara la revisión de la tabla con la que recibió al iniciar el cálculo. Editar o deshacer antes de recibir la respuesta exige recalcular. Una ejecución válida registra una sola salida vinculada a su entrada, que se conserva para repetir el cálculo.
