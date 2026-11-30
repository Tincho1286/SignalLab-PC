# Decisiones de arquitectura de Fase 09

## D-09-01 · Extender las fronteras existentes de aplicación

`Project`, `ExecutionContext`, los modelos de señal y sistema y los adaptadores científicos conservan la autoridad sobre cálculo, ejecución y persistencia. Las rutas de Workbench, Python y CLI consumen los mismos servicios. Las solicitudes reutilizables necesitan identificadores estables de operación, entradas tipadas y dependencias explícitas. Cada operación delega sus reglas científicas en su frontera existente. [ADR 004](../ADR-004-INCREMENTAL-ENGINEERING.md) · [Contratos comunes](../phase_02b/architecture/ADR-002-COMMON-CONTRACTS.md)

## D-09-02 · Comprobar significado científico antes de comparar

El primer recorrido conserva el comparador de señales y transferencias y separa su presentación. Las coincidencias se leen sobre coordenadas explícitas, con el modo por índices y el modo por reloj físico disponibles en el caso discreto. La compatibilidad se comprueba en el catálogo y nuevamente al calcular. La fase, las unidades de amplitud, el significado de una densidad y la normalización intervienen en esa decisión. Los parámetros del informe quedan asociados a las entradas, de forma que Python, CLI y escritorio puedan reconstruir el mismo cálculo.

## D-09-03 · Incorporar etapas de flujo como una sola transacción

La definición secuencial depende de nombres y almacena por separado la asignación a registros del proyecto. Un catálogo privado comparte las entradas anteriores y acumula las nuevas etapas. El commit verifica las referencias externas al lote y conserva las altas concurrentes. El escritorio prepara en segundo plano y confirma en el hilo de la interfaz para que cancelar antes de la entrega descarte el lote completo. Se reutilizan la DFT, la inversa y el comparador científico. [Esquema y reproducción](PROJECT_WORKFLOWS.md)

## D-09-04 · Mantener la organización en la cabecera del registro

El nombre de catálogo, el grupo, las etiquetas y la descripción son propiedades editables del registro. El objeto científico y sus huellas permanecen asociados al mismo identificador. El esquema existente de proyecto admite estos campos opcionales. Archivar en el escritorio permite restaurar el registro y conserva el acceso por dependencias. La eliminación comprobada genera una copia desde una sesión guardada y verifica también sus borradores. [Organización y limpieza del catálogo](PROJECT_CATALOG.md)
