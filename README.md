# SignalLab PC

<p align="center">
  <img src="docs/assets/signallab-banner.svg" alt="Una señal continua y sus muestras discretas sobre el mismo eje" width="1200">
</p>

SignalLab PC es un laboratorio de escritorio en español para **Sistemas y Señales I y II** y procesamiento digital de señales. Podés estudiar señales continuas y discretas, calcular transformadas, analizar sistemas y diseñar filtros. Las herramientas combinan cálculo simbólico, simulación numérica, informes y gráficos.

[Descargas](#descargas) · [Herramientas](#herramientas) · [Primeros pasos](#primeros-pasos) · [Documentación](#documentación)

## Descargas

| Canal | Cuándo elegirlo | Descarga |
| --- | --- | --- |
| **Estable / LTS** | Para clases, ejercicios y uso habitual. La versión estable vigente es **2.0.0**. | [Descargar estable](https://github.com/Tincho1286/SignalLab-PC/releases/latest) |
| **Preview** | **2.9.7** agrega resolución algebraica y numérica con selección automática. También agiliza el arranque y corrige el cambio de tema y la ventana de Flujos. | [Descargar Preview](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.7) |

Cada versión ofrece un **instalador** y un **portable** para **Windows x64** y **Linux x86_64**. Ambos incluyen Python y las dependencias. Elegí el instalador para actualizar desde **Ayuda → Buscar actualizaciones**, o el portable para ejecutar la aplicación desde una carpeta. El canal estable es el predeterminado. Podés habilitar las preliminares desde el actualizador. [Instalación y requisitos](docs/installation.md) · [Cómo actualizar](docs/installed-updates.md)

## Herramientas

| Área | Qué podés hacer |
| --- | --- |
| **Señales** | Crear señales con fórmulas, tramos o muestras. Generar ventanas y calcular convolución, correlación, energía y potencia. |
| **Sistemas LTI** | Cargar una función de transferencia H(s) o H(z), o deducirla de un diagrama de bloques. Analizar respuestas, polos, ceros y retardo de grupo. |
| **Filtros** | Diseñar FIR e IIR, definir filtros ideales por bandas y convertir filtros analógicos a digitales. |
| **Transformadas y ecuaciones** | Calcular Laplace y Z, obtener sus inversas y resolver ecuaciones lineales diferenciales o en diferencias. |
| **Métodos numéricos · Preview** | Resolver matrices, ecuaciones no lineales, EDO y EDP. Calcular derivadas e integrales, interpolar y buscar mínimos. |
| **Muestreo y espectros** | Estudiar aliasing y reconstrucción, cambiar la tasa de muestreo, comparar DFT y DTFT y estimar espectros. |
| **Señales aleatorias** | Generar procesos aleatorios y analizar sus estadísticas y espectros. |
| **Comunicaciones digitales · Preview** | Diseñar y simular enlaces, aplicar modelos de canal y medir BER, SER y EVM. |
| **RF y microondas · Preview** | Definir o importar redes multipuerto, estudiar líneas, adaptar cargas y analizar ruido, potencia y distorsión. |
| **Cálculo simbólico (CAS)** | Simplificar expresiones y operar con ecuaciones y matrices. |

<p align="center">
  <img src="docs/assets/workbench-200.png" alt="Diseño de un filtro FIR con bandas de paso, transición y rechazo" width="1080">
  <br><sub>Diseño FIR por bandas y tolerancias.</sub>
</p>

[Catálogo completo](docs/tools.md) · [Alcance de Sistemas y Señales I y II](docs/scope/sys-i-ii.md) · [Alcance de Señales Aleatorias](docs/scope/random-signals.md)

## Primeros pasos

1. Buscá una herramienta con **Ctrl+K** y cargá sus datos. **F1** abre la ayuda de la operación activa.
2. Presioná **Calcular**. Consultá el informe o elegí **Abrir gráfico** para medir valores y comparar curvas.
3. Desde **Resultados**, retomá una salida guardada o enviala a una herramienta compatible. Por ejemplo, podés llevar un FIR recién diseñado a **Respuesta temporal** para estudiar su efecto sobre una señal.

La guía de inicio muestra cómo generar una ventana Hann, ver sus muestras y enviarla a Fourier. [Primer cálculo](docs/getting-started.md)

## Documentación

- **Uso diario** · Entradas, teclas rápidas, gráficos y mediciones. [Biblioteca de guías](docs/README.md) · [Gráficos y cursores](docs/cursors.md)
- **Datos y cálculo** · Formatos de intercambio, sesiones y criterios para interpretar resultados. [Archivos y sesiones](docs/file-formats.md) · [Convenciones matemáticas](docs/conventions.md)
- **Versiones** · Cambios y correcciones de cada entrega. [Historial de versiones](docs/releases/README.md) · [Novedades de 2.9.7](docs/releases/v2.9.7.md)

## Desarrollo y contribuciones

Engineering Core ofrece operaciones DSP desde Python y la consola. La documentación de desarrollo incluye ejemplos de DFT, FIR y cambio de tasa, además del trabajo en comunicaciones digitales y modelos de canal. [Guía de desarrollo](docs/development/README.md) · [Ejemplos de Python y CLI](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md)

La fase en desarrollo, **2.9.x**, se centra en el uso diario de las herramientas, el rendimiento, la presentación matemática y el CAS. La Fase 12 queda dedicada a la calificación definitiva del producto, con versión por definir. [Roadmap público](docs/roadmap.md) · [Roadmap de Engineering](docs/engineering/ROADMAP.md) · [Política de entregas](docs/engineering/RELEASE_POLICY.md)

La Fase 09 y su consolidación de escritorio (09B) están cerradas e integradas en `main`. La entrega 2.7.4 permanece en Preview. [Expediente de integración](docs/engineering/phase_09/PHASE_09_INTEGRATION.md)

La Fase 10 está cerrada e integrada en `main`. La entrega acumulativa **2.8.8 Preview** amplía SignalLab hacia la **ingeniería experimental** con generación de señales, STFT y wavelets, procesamiento por bloques, SDR, grabaciones SigMF e instrumentación SCPI. Los recorridos virtuales funcionan sin equipos externos. La compatibilidad física se documenta por equipo y plataforma. [Expediente de Fase 10](docs/engineering/phase_10/README.md) · [Demostradores](docs/engineering/phase_10/DEMONSTRATORS.md) · [Compatibilidad física](docs/engineering/phase_10/DEVICE_QUALIFICATION.md)

La **familia 2.9.x Preview** perfecciona la experiencia de análisis: reconoce espectros de líneas, entrega coeficientes algebraicos de Fourier, conserva los resultados exactos del CAS y simplifica la reutilización. La 2.9.1 añade valores automáticos y bilaterales coherentes y evita deformaciones gráficas al mover los cursores con escalas fraccionarias. Windows y Linux aprobaron la calificación acumulativa; la entrega está disponible para revisión funcional, sin sustituir la LTS 2.0.0. [Fase 11](docs/engineering/phase_11/README.md) · [Notas y calificación](docs/releases/v2.9.1.md)

En **Flujos**, construí una cadena de operaciones y cargá resultados del proyecto en los puertos compatibles. Los bloques distinguen cálculos sobre registros, recursos y procesamiento en vivo. La nueva Biblioteca explica los parámetros, las condiciones de validez y los resultados de los bloques. También podés reproducir una grabación al ritmo de su reloj o conectar un SDR para observar una rama en vivo. [Guía de recepción SDR](docs/engineering/phase_10/SDR_ACQUISITION.md) · [Novedades de la Preview](docs/releases/v2.9.1.md)

El laboratorio estadístico de la Preview ofrece generación, inferencia y experimentos reproducibles desde el escritorio, Python y la consola. El expediente incluye ejemplos de generación, ajuste y análisis de señales de canal. [Fase 05](docs/engineering/phase_05/README.md)

El laboratorio RF de la Preview reúne redes multipuerto, líneas, adaptación, enlace y ruido. Los mismos modelos usan Touchstone y se pueden analizar desde el escritorio, Python o la consola. [Laboratorio RF](docs/engineering/phase_06/README.md) · [Ejemplos de cálculo](docs/engineering/phase_06/RF_API_EXAMPLES.md)

La 2.4.1 Preview incorpora edición de matrices por frecuencia, ayuda contextual y ejemplos con resultados comprobables. [Expediente de la revisión](docs/engineering/phase_06/ux_2_4_1/README.md)

El laboratorio de DSP embebido enlaza formatos IQ, realizaciones de filtros, cadenas multirrate y modelos de convertidores. [Expediente de Fase 07](docs/engineering/phase_07/README.md)

La Fase 08 incorpora simulaciones con estados y relojes explícitos, estudios de control y un área de cálculo numérico. Los demostradores enlazan las herramientas con referencias matemáticas y proyectos que podés abrir. [Simulación y métodos numéricos](docs/engineering/phase_08/README.md) · [Demostradores](docs/engineering/phase_08/DEMONSTRATORS.md)

Abrí el Constructor de flujos desde **Flujos** en la barra lateral o desde **Inicio** para encadenar operaciones y repetir el estudio desde su informe. En la DFT directa podés elegir la ventana de análisis, ajustar la resolución y comparar ambos cálculos sobre la misma señal. [Notas de la entrega](docs/releases/v2.7.3.md) · [Ejemplos reproducibles](docs/engineering/phase_09/DEMONSTRATORS.md) · [API y terminal](docs/engineering/phase_09/SCIENTIFIC_CONTRACTS.md#frontera-por-interfaz)

Si encontrás un problema, incluí la versión de SignalLab, los datos de entrada y el resultado esperado. [Informar un problema](https://github.com/Tincho1286/SignalLab-PC/issues/new/choose) · [Cómo contribuir](CONTRIBUTING.md)

SignalLab PC es software libre bajo **GPL-3.0-or-later**. [Licencia](LICENSE) · [Avisos de terceros](THIRD_PARTY_NOTICES.md) · [Privacidad](docs/privacy.md)
