# SignalLab Engineering

[English](README.en.md) · [Descargas](#descargas) · [Herramientas](#herramientas) · [Documentación](docs/README.md)

<p align="center"><img src="docs/assets/signallab-banner.svg" alt="Una señal continua y sus muestras discretas sobre el mismo eje" width="1200"></p>

SignalLab Engineering es un laboratorio de escritorio para estudiar y aplicar el procesamiento de señales. Reúne cálculo simbólico, simulación numérica y mediciones para estudiantes, docentes y profesionales. Podés calcular una transformada, diseñar un filtro, analizar sus resultados y reutilizarlos en un proyecto o en el Constructor de Flujos.

## Descargas

| Canal | Qué incluye | Descarga |
| --- | --- | --- |
| **Stable/LTS · 2.0.0** | La edición estable de SignalLab PC para señales, sistemas y filtros. | [Instaladores y portables](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.0.0) |
| **Preview · 2.9.10** | La edición acumulativa de Engineering, con laboratorios avanzados y más opciones de representación en las figuras. | [Instaladores y portables](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.10) |

Ambos canales ofrecen **Windows x64** y **Linux x86_64** e incluyen Python. El instalador registra la aplicación y admite actualizaciones desde **Ayuda → Buscar actualizaciones**. El portable permite ejecutar SignalLab desde una carpeta. Consultá los requisitos, las sumas SHA-256 y el procedimiento de actualización de tu sistema. [Instalación](docs/installation.md) · [Actualizaciones](docs/installed-updates.md)

## Herramientas

| Área | Qué podés resolver |
| --- | --- |
| Señales y sistemas | Generar y comparar señales. Medir energía y potencia. Analizar convolución, correlación, transferencias y diagramas de bloques. [Catálogo](docs/tools.md) |
| Fourier y espectros | Calcular series, DFT, DTFT y Fourier continua. Examinar ventanas, densidades de potencia y espectrogramas. [Manual de Fourier](docs/fourier.md) |
| Filtros y muestreo | Diseñar FIR e IIR, estudiar fase y retardo, cambiar la tasa de muestreo y evaluar aliasing y reconstrucción. [Medidas en frecuencia](docs/frequency-measurements.md) · [Reconstrucción](docs/reconstruction-studies.md) |
| Transformadas, CAS y métodos numéricos | Resolver problemas de Laplace y Z. Trabajar con ecuaciones, matrices y expresiones exactas o aproximadas. [Convenciones](docs/conventions.md) · [Fiabilidad matemática](docs/mathematical-reliability.md) |
| Probabilidad y comunicaciones · Preview | Generar procesos aleatorios, estimar parámetros y simular enlaces, canales y recuperación de símbolos. [Estadística](docs/engineering/phase_05/README.md) · [Comunicaciones](docs/engineering/phase_03/README.md) |
| RF, DSP embebido y simulación · Preview | Analizar redes multipuerto y adaptación, cuantizar filtros e investigar modelos de estado y ecuaciones. [RF](docs/engineering/phase_06/README.md) · [DSP embebido](docs/engineering/phase_07/README.md) · [Simulación](docs/engineering/phase_08/README.md) |
| Flujos e instrumentación · Preview | Encadenar cálculos, reproducir grabaciones y configurar fuentes SDR o instrumentos compatibles. Los recorridos virtuales se pueden ejecutar con la computadora sola. [Flujos y experimentos](docs/engineering/phase_10/DEMONSTRATORS.md) · [Compatibilidad física](docs/engineering/phase_10/DEVICE_QUALIFICATION.md) |

## Primer cálculo

1. Abrí **Acceso rápido** con **Ctrl+K** y buscá **Generar ventanas**.
2. Elegí **Hann**, una longitud de **17** muestras y el centrado alrededor de cero. Presioná **Calcular**.
3. En el informe, verificá el intervalo de **−8 a 8**. Abrí el gráfico para inspeccionar sus muestras. Después podés enviar la ventana a Fourier y comparar su respuesta con la de otras ventanas.

**F1** abre la ayuda de la operación activa. **Archivo → Sesiones** permite guardar el estudio y sus resultados. [Guía de primeros pasos](docs/getting-started.md) · [Sesiones y formatos](docs/file-formats.md)

![Escritorio de SignalLab Engineering con accesos a señales, sistemas, Fourier y mediciones](docs/assets/engineering-workbench.png)

<sub>Captura de la Fase 12 en desarrollo.</sub>

## Arquitectura y verificación

El escritorio combina datos de entrada, cálculos, informes y figuras. Los servicios de cálculo exponen operaciones mediante Python y CLI. El CAS conserva expresiones simbólicas y sus condiciones, y los proyectos relacionan entradas, resultados y procedencia para retomar un estudio.

```mermaid
flowchart LR
    Desktop["Escritorio y Biblioteca"] --> Services["Servicios de cálculo"]
    API["Python y CLI"] --> Services
    Flows["Constructor de Flujos"] --> Services
    Desktop --> CAS["Cálculo simbólico · CAS"]
    Services --> Core["Motores científicos"]
    Flows --> Instruments["SDR e instrumentación"]
    Services --> Projects["Proyectos, resultados y procedencia"]
    CAS --> Projects
```

La matriz de 2.9.10 Preview aprobó **2.481 pruebas tanto en Windows como en Linux**, además de controles de instaladores y actualización. El expediente distingue los cálculos contrastados con referencias independientes de las pruebas de hardware físico. [Evidencia de 2.9.10](docs/engineering/phase_11/QUALIFICATION_2.9.10.md) · [Arquitectura](docs/development/architecture.md) · [Ejemplos de Python y CLI](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md)

La Fase 12 consolida la plataforma para 3.0.0. Los cambios publicados se mantienen en el historial y las condiciones de calificación se detallan en el plan de fase. [Plan de Fase 12](docs/engineering/phase_12/README.md) · [Historial de versiones](docs/releases/README.md)

## Proyecto

[Documentación](docs/README.md) · [Informar un problema](https://github.com/Tincho1286/SignalLab-PC/issues/new/choose) · [Contribuir](CONTRIBUTING.md) · [Privacidad](docs/privacy.md)

SignalLab se distribuye bajo **GPL-3.0-or-later**. [Licencia](LICENSE) · [Avisos de terceros](THIRD_PARTY_NOTICES.md)
