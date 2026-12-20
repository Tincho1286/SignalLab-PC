# Documentación de SignalLab Engineering

[← Proyecto](../README.md) · [Descargar la última estable](https://github.com/Tincho1286/SignalLab-PC/releases/latest) · [Novedades de la 2.0.0](releases/v2.0.0.md)

## Empezar

| Guía | Cuándo usarla |
| --- | --- |
| [Instalación](installation.md) | Elegir entre instalador y portable y revisar los requisitos de Windows o Linux. |
| [Primer cálculo](getting-started.md) | Abrir una herramienta y obtener el informe y el gráfico. |
| [Sesiones e intercambio](file-formats.md) | Importar señales o fórmulas, exportar resultados y recuperar una sesión. |
| [Actualizaciones](installed-updates.md) | Elegir el canal y actualizar una instalación. |

## Trabajar con señales y sistemas

| Guía | Qué cubre |
| --- | --- |
| [Catálogo de herramientas](tools.md) | Entradas, operaciones y salidas de cada área. |
| [Tablas y ediciones](basic-usability.md) | Pegar, editar, deshacer y combinar muestras. |
| [Períodos y trenes](periodic-signals.md) | Repetir señales y escribir trenes de pulsos o impulsos. |
| [Fourier y análisis espectral](fourier.md) | Elegir entre serie, CTFT, DTFT, DFT, PSD y STFT y comprobar su interpretación. |
| [Calculadora simbólica](cas.md) | Resolver ecuaciones, usar supuestos, hacer transformadas y reutilizar resultados exactos o aproximados. |
| [Gráficos y cursores](cursors.md) | Leer coordenadas, medir diferencias y mover el plano de polos y ceros. |
| [Medidas de registros](record-measurements.md) | Leer energía temporal, componentes y cruces. |
| [Respuesta temporal](temporal-responses.md) | Comparar transitorios y calcular medidas de respuesta. |
| [Medidas en frecuencia](frequency-measurements.md) | Revisar niveles y bandas de un filtro. |
| [Reconstrucción](reconstruction-studies.md) | Comparar los núcleos de reconstrucción y sus efectos. |
| [Espacio de estados](state-studies.md) | Interpretar coordenadas, equilibrios y memoria. |
| [Apariencia](appearance.md) | Elegir un tema o usar una foto de fondo. |

Dentro de la aplicación, **F1** abre la ayuda de la herramienta activa. La biblioteca explica cada entrada y muestra esquemas de bandas, ventanas, raíces y ejes para interpretar el resultado.

## Prácticas de laboratorio

Buscá el nombre de cada herramienta con **Ctrl+K**. Las prácticas usan datos sintéticos y se pueden repetir sin instrumentos externos. Las capturas corresponden a la edición de Engineering en desarrollo. Algunas funciones requieren la [Preview](../README.md#descargas).

| Disciplina | Práctica |
| --- | --- |
| [Métodos numéricos](numerical.md) | Interpolar tres mediciones. |
| [Estadística y señales aleatorias](statistics.md) | Medir la incertidumbre de una media. |
| [DSP en punto fijo](fixed.md) | Elegir los bits de una representación. |
| [Comunicaciones digitales](communications.md) | Interpretar una constelación y medir errores. |
| [Canales de propagación](channels.md) | Simular una señal con un eco. |
| [RF y microondas](rf.md) | Medir una línea de transmisión. |
| [SDR e instrumentación](sdr.md) | Capturar muestras I/Q y examinar una banda. |

## Construir un flujo

El Constructor de Flujos combina operaciones sobre datos guardados y fuentes en vivo. El ejemplo **Tono filtrado en vivo** conecta un generador digital, un filtro FIR y visores de espectro y tiempo. Sirve para comparar una señal antes y después del filtro en un recorrido reproducible. [Manual de Flujos](flujos.md) · [Demostradores de ingeniería experimental](engineering/phase_10/DEMONSTRATORS.md)

![Constructor de Flujos con un tono de 6 kHz conectado a un filtro FIR y a visores de espectro y tiempo](assets/engineering-workflow.png)

## Interpretar el resultado

Las [convenciones matemáticas](conventions.md) explican tiempo, índices, frecuencia y normalizaciones. La [guía de fiabilidad](mathematical-reliability.md) describe cómo se muestran las condiciones, las singularidades removibles y los cálculos pendientes. La [nota sobre sinc y transformada Z](z-transforms.md) muestra cómo influye el soporte de la señal.

El alcance académico está organizado por materia en [Sistemas y Señales I/II](scope/sys-i-ii.md) y [Señales Aleatorias](scope/random-signals.md).

## Versiones y contribuciones

[Notas por versión](releases/README.md) · [Historial](../CHANGELOG.md) · [Objetivos](roadmap.md) · [Archivo histórico](history/README.md)

[Guía de desarrollo](development/README.md) · [Cómo contribuir](../CONTRIBUTING.md) · [Licencia](license.md) · [Privacidad](privacy.md)

[Roadmap de Engineering](engineering/ROADMAP.md) · [Modernización de herramientas](engineering/TOOL_MODERNIZATION_PLAN.md) · [Estado de fases](engineering/PROJECT_STATE.md)
