# Decisiones de arquitectura de Fase 09

## D-09-01 · Extender las fronteras existentes de aplicación

`Project`, `ExecutionContext`, los modelos de señal y sistema y los adaptadores científicos conservan la autoridad sobre cálculo, ejecución y persistencia. Las rutas de Workbench, Python y CLI consumen los mismos servicios. Las solicitudes reutilizables necesitan identificadores estables de operación, entradas tipadas y dependencias explícitas. Cada operación delega sus reglas científicas en su frontera existente. [ADR 004](../ADR-004-INCREMENTAL-ENGINEERING.md) · [Contratos comunes](../phase_02b/architecture/ADR-002-COMMON-CONTRACTS.md)

## D-09-02 · Comprobar significado científico antes de comparar

El primer recorrido conserva el comparador de señales y transferencias y separa su presentación. Las coincidencias se leen sobre coordenadas explícitas, con el modo por índices y el modo por reloj físico disponibles en el caso discreto. La compatibilidad se comprueba en el catálogo y nuevamente al calcular. La fase, las unidades de amplitud, el significado de una densidad y la normalización intervienen en esa decisión. Los parámetros del informe quedan asociados a las entradas, de forma que Python, CLI y escritorio puedan reconstruir el mismo cálculo.

El cotejo por reloj físico admite el error de representación de la rejilla en doble precisión. La tolerancia tiene un tope de un cuarto del período de muestreo más corto y cada par utiliza las muestras originales. Los relojes pueden tener tasas distintas y compartir sólo algunos instantes. La regresión contrasta dos rejillas decimales de 5 y 10 Hz y comprueba que un desfase de 100 µs deje ambas rejillas sin pares comunes.

## D-09-03 · Incorporar etapas de flujo como una sola transacción

La definición secuencial depende de nombres y almacena por separado la asignación a registros del proyecto. Un catálogo privado comparte las entradas anteriores y acumula las nuevas etapas. El commit verifica las referencias externas al lote y conserva las altas concurrentes. El escritorio prepara en segundo plano y confirma en el hilo de la interfaz para que cancelar antes de la entrega descarte el lote completo. Se reutilizan la DFT, la inversa y el comparador científico. [Esquema y reproducción](PROJECT_WORKFLOWS.md)

## D-09-04 · Mantener la organización en la cabecera del registro

El nombre de catálogo, el grupo, las etiquetas y la descripción son propiedades editables del registro. El objeto científico y sus huellas permanecen asociados al mismo identificador. El esquema existente de proyecto admite estos campos opcionales. Archivar en el escritorio permite restaurar el registro y conserva el acceso por dependencias. La eliminación comprobada genera una copia desde una sesión guardada y verifica también sus borradores. [Organización y limpieza del catálogo](PROJECT_CATALOG.md)

## D-09-05 · Regenerar el informe desde el catálogo

La proyección del informe toma una instantánea del proyecto, reutiliza los resúmenes de cada motor y conserva los enlaces a las entradas. Matplotlib Agg genera los gráficos a partir de valores guardados. HTML sirve para lectura e impresión y JSON para intercambio con Python. Las vistas acotadas del informe indican su alcance y la sesión nativa conserva los datos completos. Jupyter queda como entorno externo para reproducir los recorridos. [Informe y notebook](SCIENTIFIC_REPORTS.md)

## D-09-06 · Vincular la campaña nativa con el proyecto

El catálogo de proyecto conserva la definición y una huella del prefijo ordenado de réplicas o corridas. El usuario selecciona el manifiesto explícitamente al reanudar. El motor verifica el prefijo dentro del candado de escritura y sigue desde el último elemento válido. El proyecto conserva el estado anterior como antecedente de la nueva corrida. Así puede comprobarse la continuidad con una carpeta trasladada sin cambiar los formatos de Monte Carlo y comunicaciones. [Campañas y puntos de control](PROJECT_CAMPAIGNS.md)

## D-09-07 · Aplicar el dominio al pasar del CAS a cálculo numérico

La conversión valida la expresión o matriz en el proceso simbólico aislado. La solicitud conserva la coordenada original, sus unidades y el dominio cuando el motor numérico puede aplicarlo. Los extremos se proyectan hacia el interior del dominio cuando hace falta redondearlos. El cálculo aplica la condición a cada evaluación del motor. La procedencia se verifica al incorporar el resultado al proyecto y el retorno al CAS conserva la aproximación. [Intercambio científico](CAS_NUMERICAL.md)

## D-09-08 · Vincular RF a banda base mediante potencia y densidad de ruido

La síntesis y cascada usan la frontera RF existente. La conexión a la carga usa la misma aritmética de adaptación del laboratorio. El flujo conserva el plano de potencia de entrada al receptor, las impedancias, la banda y la desviación compleja observada. A partir de ese plano, convierte potencia y densidad de ruido a Eb/N₀ mediante la tasa bruta declarada. El canal digital normalizado recibe ese cociente y la procedencia del presupuesto. La comparación de calidad exige igualdad científica de la carga útil y la medición. El proyecto registra la adaptación, el presupuesto, la calibración, el canal y los experimentos en la misma transacción. [Condiciones y ejemplo](RF_COMMUNICATIONS.md)

## D-09-09 · Preservar la realización y sus referencias como registros distintos

La discretización entrega el mismo H(z) que obtiene el motor bilineal y conserva la sustitución aplicada. La realización existente entrega las palabras exactas y las dos referencias temporales. Las referencias finitas se guardan en el mismo eje de la salida con las huellas de las entradas y del cálculo. Así se pueden reutilizar desde el flujo y el catálogo sin reconstruir la simulación. La exportación toma las palabras verificadas del registro de la realización y conserva la referencia al reloj efectivo de la ejecución. [Recorrido de DSP embebido](EMBEDDED_WORKFLOW.md)

## D-09-10 · Llevar al estudio de sensibilidad el retorno efectivo del actuador

El flujo toma K del diseño almacenado y construye L(q) = K(qI − A)⁻¹B con la realización de la transferencia de estados existente. Este retorno permite reutilizar el análisis SISO de sensibilidad para un actuador. El proyecto vincula el informe a la planta, al diseño y al punto de apertura. Las trayectorias proceden del motor MIMO existente y la comparación usa sus muestras coincidentes.

Los motores que emiten fracciones locales conservan sus observadores de cancelación. Los porcentajes ya traducidos por un flujo se entregan directamente al trabajador. Se evita que vuelvan a entrar en el observador que los produjo y se conserva la cancelación cooperativa. [Topología y ejemplo](STATE_FEEDBACK_WORKFLOW.md)

## D-09-11 · Reutilizar la forma de onda verificada de un experimento

La selección de una señal I/Q conserva su identificador de origen. Se verifica el informe y se consulta su relación por función para reutilizar la salida. La DFT conserva en la procedencia el reloj de banda base declarado. La inversa reconstruye las coordenadas y la escala con esos datos. Las propiedades de la constelación y del canal siguen en el experimento, que queda vinculado al informe espectral dentro del mismo proyecto. [Proyecto reproducible](MULTIDISCIPLINARY_PROJECT.md)

## D-09-12 · Diferenciar la simulación condicional del remuestreo de la trayectoria

La simulación de la marginal usa el ajuste gaussiano IID de la entrada y la ganancia y energía del FIR real. Sólo se vincula una PSD que provenga de esa salida en el tramo válido. Al remuestrear la trayectoria filtrada, se seleccionan bloques contiguos para conservar parte de la dependencia temporal. El informe hace explícito cuál de estas incertidumbres se está midiendo.

El modo en memoria usa el mismo motor de lotes y semillas que la campaña reanudable. La publicación del flujo conserva la definición y las réplicas completas junto a sus antecedentes. Al cancelar el cálculo en memoria, se descarta el lote del proyecto. La ruta de campañas nativas mantiene los bloques confirmados y el procedimiento previo de recuperación. [Recorrido estadístico](STATISTICAL_WORKFLOW.md)

## D-09-13 · Intercambiar vectores NumPy y preservar datos científicos en los formatos nativos

NPY es el formato de intercambio de un vector homogéneo. En el escritorio se declara el eje al importar. La CLI lo toma como secuencia desde n=0 y la API acepta un eje explícito. La importación comprueba la cabecera, dimensión, tamaño exacto, precisión y presupuesto antes de construir la señal. La lectura de la carga útil admite cancelación por bloques y opera exclusivamente sobre tipos numéricos simples. Los objetos serializados y los contenedores NPZ quedan fuera de este alcance. La escritura usa el reemplazo atómico compartido con las demás exportaciones.

SLBIN se incorpora al selector de archivos y a las exportaciones de señales. Sus datos y metadatos quedan en un objeto científico verificable. Para guardar el grafo de procedencia, borradores, hoja CAS y resultados dependientes se utiliza el proyecto SLPROJ o la sesión JSON. Las huellas comprueban integridad y las firmas del canal de distribución autentican su manifiesto. [Metadatos, alcances y ejemplos](../../file-formats.md)
