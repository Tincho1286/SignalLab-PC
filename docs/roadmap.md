# Objetivos del proyecto

SignalLab PC busca ofrecer un entorno claro para estudiar señales y sistemas, explorar métodos y desarrollar cálculos. Las líneas de trabajo de esta página describen mejoras pendientes; no constituyen un calendario ni una promesa de contenido para una versión concreta.

## Carga de datos y unidades

Hacer más visible qué representa cada dato al cargarlo o reutilizarlo. Esto incluye distinguir índices, segundos, rad/s y rad/muestra, y explicar cuándo una conversión necesita conocer el período o la frecuencia de muestreo. El objetivo es que los parámetros puedan elegirse por su significado, además de por su formato.

## Ayudas con casos completos

Ampliar las explicaciones con una figura y un ejemplo resuelto para cada concepto. Cada caso debe relacionar los datos de entrada con el método y la interpretación de la salida: por ejemplo, cómo una ROC determina el soporte o cómo una ventana modifica un filtro. Las ayudas deben poder consultarse desde la herramienta correspondiente.

## Medición en los gráficos

Ampliar las mediciones por intervalos y bandas, a partir de las lecturas de trazas y mapas ya disponibles. La prioridad es que la posición seleccionada, las unidades y el valor mostrado sean fáciles de reconocer, manteniendo una distinción clara entre muestras, curvas y celdas.

## Cálculos simbólicos más comprensibles

Mostrar con mayor claridad la etapa en curso cuando un cálculo tarda y explicar qué parte del resultado pudo resolverse. Los desarrollos deben aprovechar pasos realmente calculados y mantener visibles las condiciones matemáticas. La expresión principal debe seguir siendo legible sin exigir que se despliegue toda la explicación.

## Cobertura y coherencia matemática

Consolidar las herramientas de Sistemas y Señales I/II y Señales Aleatorias, revisando que las operaciones relacionadas compartan convenciones y permitan reutilizar resultados compatibles. Las explicaciones deben distinguir soluciones simbólicas, aproximaciones numéricas y comprobaciones realizadas sobre un registro o intervalo.

## Seguimiento de los avances

El [historial de cambios](../CHANGELOG.md) y las [notas de versiones](releases/README.md) describen las mejoras ya publicadas. Los [alcances de Sistemas y Señales I/II](scope/sys-i-ii.md) y [Señales Aleatorias](scope/random-signals.md) permiten contrastar estas líneas de trabajo con los contenidos de cada área.

La hoja de ruta de Engineering combina laboratorios nuevos y mejoras en las herramientas existentes. La siguiente fase prevista aborda punto fijo y DSP embebido, con autorización de inicio independiente. Antes de cada implementación se revisan las capacidades ya presentes y se define el alcance verificable. Las fases calificadas llegan a Preview desde `develop`. Stable/LTS 2.0.x tiene su propio mantenimiento. [Roadmap de Engineering](engineering/ROADMAP.md) · [Plan de modernización](engineering/TOOL_MODERNIZATION_PLAN.md) · [Política de entregas](engineering/RELEASE_POLICY.md)
