# SignalLab Engineering

[English](README.en.md) · [Descargas](#descargas) · [Laboratorios](#herramientas) · [Prácticas guiadas](#prácticas-guiadas) · [Manuales](docs/README.md)

<p align="center"><img src="docs/assets/signallab-banner.svg" alt="SignalLab · Una señal continua y sus muestras discretas sobre el mismo eje" width="1200"></p>

**Un laboratorio de señales, sistemas y comunicaciones para Windows y Linux.** SignalLab reúne cálculo matemático, diseño, simulación y medición en una aplicación de escritorio para estudiantes, docentes y profesionales de ingeniería.

Podés estudiar una señal desde su fórmula, importar una grabación o trabajar con muestras en vivo. Los resultados se pueden reutilizar entre herramientas para comparar un modelo con una medición, probar un diseño o repetir un experimento con otros parámetros.

## Descargas

Elegí **Engineering Preview** para usar Flujos, SDR, comunicaciones digitales y RF. Si buscás la edición estable de señales, sistemas y filtros, descargá **SignalLab PC 2.0 LTS**.

| Edición | Windows x64 | Linux x86_64 | Integridad |
| --- | --- | --- | --- |
| **[Preview 3.0.0-rc.1](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.0.0-rc.1)** | [Instalar](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1-setup.exe) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1.exe) | [Instalar](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1-linux-x86_64.run) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1-linux-x86_64.tar.gz) | [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SHA256SUMS-3.0.0-rc.1.txt) |
| **[Stable/LTS 2.0.0](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.0.0)** | [Instalar](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0-setup.exe) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0.exe) | [Instalar](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0-linux-x86_64.run) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0-linux-x86_64.tar.gz) | [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SHA256SUMS-2.0.0.txt) |

Desde 2.9.10, instalá primero la [actualización de transición 2.9.11](docs/releases/v2.9.11.md) desde Ayuda. Volvé a abrir SignalLab y repetí la búsqueda para instalar RC1.

**Transición a RC2.** Cuando se publique RC2, quienes tengan RC1 o una versión anterior deberán [instalarla manualmente una vez](docs/development/signing.md#transición-manual-a-rc2). Cambia la clave de firma del canal Preview.

Ambas ediciones incluyen Python. En Windows abrí el instalador o ejecutá el portable. En Linux ejecutá el instalador con `sh` o extraé el portable y abrí `SignalLab-PC`. La edición instalada se actualiza desde **Ayuda → Buscar actualizaciones**.

[Requisitos, instalación y verificación de la descarga](docs/installation.md) · [Actualizaciones](docs/installed-updates.md) · [Novedades](docs/releases/README.md)

## Galería

| Escritorio | Gráficos y cursores |
| :---: | :---: |
| [![Escritorio](docs/assets/engineering-workbench.png)](docs/assets/engineering-workbench.png) | [![Gráficos y cursores](docs/assets/engineering-figure.png)](docs/assets/engineering-figure.png) |
| **Álgebra y ecuaciones** | **Flujos en vivo** |
| [![Álgebra y ecuaciones](docs/assets/engineering-cas.png)](docs/assets/engineering-cas.png) | [![Flujos en vivo](docs/assets/engineering-workflow.png)](docs/assets/engineering-workflow.png) |

<details>
<summary>Más capturas de los laboratorios</summary>

| DFT | Filtro FIR |
| :---: | :---: |
| [![DFT](docs/assets/lab-fourier-figure.png)](docs/assets/lab-fourier-figure.png) | [![Filtro FIR](docs/assets/lab-filters-figure.png)](docs/assets/lab-filters-figure.png) |

| Ruido gaussiano | Monte Carlo |
| :---: | :---: |
| [![Ruido gaussiano](docs/assets/lab-random-figure.png)](docs/assets/lab-random-figure.png) | [![Monte Carlo](docs/assets/lab-statistics-figure.png)](docs/assets/lab-statistics-figure.png) |

| Enlace digital | Canal multitrayecto |
| :---: | :---: |
| [![Enlace digital](docs/assets/lab-communications-figure.png)](docs/assets/lab-communications-figure.png) | [![Canal multitrayecto](docs/assets/lab-channels.png)](docs/assets/lab-channels.png) |

| Interpolación | Punto fijo |
| :---: | :---: |
| [![Interpolación](docs/assets/lab-numerical.png)](docs/assets/lab-numerical.png) | [![Punto fijo](docs/assets/lab-fixed.png)](docs/assets/lab-fixed.png) |

| Líneas de transmisión | SDR virtual |
| :---: | :---: |
| [![Líneas de transmisión](docs/assets/lab-rf.png)](docs/assets/lab-rf.png) | [![SDR virtual](docs/assets/lab-sdr.png)](docs/assets/lab-sdr.png) |

</details>

<sub>Seleccioná una captura para ampliarla. Las imágenes corresponden a la edición en desarrollo.</sub>

## Herramientas

| Laboratorio | Qué podés hacer |
| --- | --- |
| [Señales](docs/tools.md#señales) | Generá pulsos, secuencias y señales por tramos. Usá correlación para medir el retardo entre dos registros. |
| [Fourier y espectros](docs/fourier.md) | Descomponé una señal periódica en armónicos. Compará la DFT con la DTFT y seguí los cambios de frecuencia en un espectrograma. |
| [Muestreo](docs/reconstruction-studies.md) | Cambiá la tasa de muestreo para observar aliasing y compará la señal reconstruida con la original. |
| [Señales aleatorias](docs/statistics.md#examinar-una-realización) | Caracterizá el ruido de una medición mediante su autocorrelación y su densidad espectral de potencia. |
| [Sistemas LTI](docs/tools.md#sistemas-lti) | Dibujá un diagrama de bloques, obtené la función de transferencia y observá cómo responde el sistema a un escalón. |
| [Filtros FIR e IIR](docs/tools.md#diseño-y-análisis-de-filtros) | Diseñá por bandas y tolerancias o ubicá polos y ceros. Compará atenuación, fase y retardo de grupo. |
| [Laplace y Z](docs/tools.md#laplace-z-y-ecuaciones) | Calculá transformadas directas e inversas. Explorá cómo cambia la respuesta temporal al elegir otra región de convergencia. |
| [Espacio de estados](docs/state-studies.md) | Simulá un modelo en espacio de estados y examiná la evolución de sus variables para distintas condiciones iniciales. |
| [Calculadora CAS](docs/cas.md) | Resolvé ecuaciones, encontrá raíces de polinomios y trabajá con matrices, derivadas, integrales y series. |
| [Métodos numéricos](docs/numerical.md) | Interpolá mediciones, ajustá curvas y resolvé ecuaciones diferenciales a partir de condiciones iniciales. |
| [Estadística](docs/statistics.md) | Simulá experimentos de Monte Carlo y estimá la incertidumbre de tus mediciones mediante bootstrap. |
| [DSP en punto fijo](docs/fixed.md) | Elegí cuántos bits dedicar a la parte fraccionaria y medí cómo afecta la cuantización a la respuesta de un filtro. |
| [Comunicaciones digitales](docs/communications.md) | Modulá símbolos, observá la constelación I/Q y medí la tasa de error de bit al variar el ruido. |
| [Canales de propagación](docs/channels.md) | Simulá trayectos múltiples y estudiá cómo el desvanecimiento afecta la recepción de una señal. |
| [RF y microondas](docs/rf.md) | Analizá redes multipuerto, explorá la adaptación de impedancias en la carta de Smith y calculá la reflexión de entrada. |
| [SDR e instrumentación](docs/sdr.md) | Sintonizá una banda con un receptor compatible y seguí las transmisiones en el espectro y el diagrama de cascada. |
| [Constructor de Flujos](docs/flujos.md) | Conectá generadores, filtros y visores. Procesá una grabación o compará en vivo la señal original con la filtrada. |

[Catálogo de herramientas](docs/tools.md) · [Formatos de datos](docs/file-formats.md) · [Manuales](docs/README.md)

## Prácticas guiadas

Elegí una pregunta y seguí la guía con los datos del ejemplo. Las cuatro prácticas se pueden hacer en Engineering Preview sin conectar instrumentos.

| Pregunta | Experimento |
| --- | --- |
| [¿Qué frecuencia tiene esta señal?](docs/fourier.md) | Generá 64 muestras de `cos(pi*n/4)` y ubicá los dos picos de la DFT centrada en k = ±8. |
| [¿Qué tensión había entre dos mediciones?](docs/numerical.md) | Interpolá tres lecturas y usá la ecuación de cada tramo para estimar la tensión a los 2 segundos. |
| [¿Cuándo se confunden dos símbolos?](docs/communications.md) | Simulá un enlace 4-PSK, aumentá el ruido y compará la dispersión de la constelación con la tasa de errores. |
| [¿Cuánta señal vuelve hacia el generador?](docs/rf.md) | Cambiá la carga de una línea de 50 Ω y observá cómo se desplaza la reflexión de entrada en la carta de Smith. |

Usá **Ctrl+K** para buscar una herramienta y **F1** para abrir su guía. Desde **Archivo → Sesiones** podés guardar el experimento y retomarlo después. [Primeros pasos](docs/getting-started.md)

## Proyecto

[Análisis con cursores](docs/cursors.md) · [Personalizar la interfaz](docs/appearance.md) · [Ayuda para Windows](docs/windows-downloads.md) · [Ayuda para Linux](docs/linux.md)

<details>
<summary>Arquitectura, pruebas y compatibilidad</summary>

```mermaid
flowchart LR
    UI["Escritorio"] --> CAS["CAS"]
    UI --> F["Constructor de Flujos"]
    UI --> S["Servicios de cálculo"]
    API["Python · CLI"] --> S
    F --> S
    D["SDR · Instrumentos"] --> F
    S --> M["Motores científicos"]
    S --> P["Resultados del proyecto"]
    CAS --> P
    P --> F
    P --> A["Sesiones guardadas"]
```

La RC1 superó 3.206 pruebas integrales y tres pruebas adicionales de RF en cada plataforma. El [informe por sistema](docs/releases/v3.0.0-rc.1.md) incluye la cobertura y la guía de aceptación.

El rendimiento de un receptor físico depende del equipo, el controlador y la conexión. Consultá la [compatibilidad de dispositivos](docs/engineering/phase_10/DEVICE_QUALIFICATION.md) antes de elegir una configuración.

[Arquitectura](docs/development/architecture.md) · [Python y CLI](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md) · [Convenciones matemáticas](docs/conventions.md)

</details>

[Informar un problema](https://github.com/Tincho1286/SignalLab-PC/issues/new/choose) · [Contribuir](CONTRIBUTING.md) · [Roadmap](docs/engineering/ROADMAP.md) · [Privacidad](docs/privacy.md) · [GPL-3.0-or-later](LICENSE) · [Avisos de terceros](THIRD_PARTY_NOTICES.md)
