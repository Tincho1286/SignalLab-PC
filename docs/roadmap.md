# Objetivos del proyecto

SignalLab PC ofrece un laboratorio para estudiar señales y sistemas, comprobar métodos y reproducir experimentos. La hoja de ruta organiza las mejoras previstas por fase. Cada inicio requiere autorización y las familias de versiones orientan la planificación.

| Fase | Familia | Objetivo |
| --- | --- | --- |
| 10 · SDR e ingeniería experimental | 2.8.x | Cerrada con 2.8.8 Preview. Reúne procesamiento experimental, SDR, SigMF, instrumentación y Flujos. |
| 11 · Usabilidad científica y desempeño | 2.9.x | 2.9.1 Preview publicada y calificada; pendiente de aceptación funcional. Mejora la organización, el rendimiento, la legibilidad matemática y el CAS. |
| 12 · Consolidación y calificación definitiva | Por definir | Planificada. Verificar el producto completo, con la calidad y cobertura finales necesarias para su mantenimiento. |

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

La fase de usabilidad científica perfeccionó las herramientas existentes para que sean más claras, rápidas y precisas. La 2.9.1 Preview está disponible para evaluación funcional. Las Preview calificadas siguen el ciclo de validación, publicación y aceptación del proyecto. Stable/LTS 2.0.x tiene su propio mantenimiento. [Roadmap de Engineering](engineering/ROADMAP.md) · [Plan de Fase 11](engineering/phase_11/README.md) · [Plan de Fase 12](engineering/phase_12/README.md) · [Política de entregas](engineering/RELEASE_POLICY.md)
