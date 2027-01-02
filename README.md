# SignalLab PC

[English](README.en.md) · [Descargas](#descargas) · [Primer cálculo](#primer-cálculo) · [Flujos](#flujos) · [Laboratorios](#laboratorios) · [Galería](#galería) · [Manuales](docs/README.md)

<p align="center"><img src="docs/assets/signallab-banner.svg" alt="SignalLab PC · Una señal continua y sus muestras discretas sobre el mismo eje" width="1200"></p>

**Un laboratorio de señales, sistemas y comunicaciones para Windows y Linux.** Escribí una fórmula, pegá muestras de una medición o conectá un receptor. Podés seguir la misma señal desde el dominio temporal hasta el espectro, diseñar un filtro y comprobar qué cambió al aplicarlo.

SignalLab PC está pensado para estudiantes, docentes y profesionales de ingeniería. El escritorio y las guías están en español. Las prácticas de esta página usan datos sintéticos y se pueden hacer sin instrumentos externos.

[![Escritorio de SignalLab PC con el catálogo de herramientas y los documentos abiertos](docs/assets/engineering-workbench.png)](docs/assets/engineering-workbench.png)

## Descargas

**3.0.0 reúne las 12 fases del plan de desarrollo de SignalLab Engineering** en una sola versión estable. [Qué incluye esta entrega](docs/releases/v3.0.0.md)

**3.1 Preview** · Importá SigMF para analizar I/Q, reproducí tramos con su reloj original y calculá las dimensiones de tu antena. Activá **Incluir preliminares** en **Ayuda → Buscar actualizaciones**. [Descargar 3.1.0-rc.2](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.1.0-rc.2) · [Guía de uso](docs/releases/v3.1.0-rc.2.md) · [Capturas del escritorio](docs/engineering/studio/README.md)

**[SignalLab PC 3.0.1 · Versión estable](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.0.1)** · [Sumas SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SHA256SUMS-3.0.1.txt) · [Novedades](docs/releases/v3.0.1.md)

| Sistema | Instalador | Portable |
| --- | --- | --- |
| Windows x64 | [Descargar instalador (.exe)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1-setup.exe) | [Descargar ejecutable (.exe)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1.exe) |
| Linux x86_64 | [Descargar instalador (.run)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1-linux-x86_64.run) | [Descargar archivo (.tar.gz)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1-linux-x86_64.tar.gz) |

Los dos formatos incluyen Python y las dependencias del laboratorio. Elegí el **instalador** para tener un acceso en el menú de aplicaciones y recibir actualizaciones desde SignalLab. Elegí el **portable** para abrir el programa desde una carpeta y actualizarlo descargando una nueva copia.

- **Windows** · Abrí el archivo que termina en `-setup.exe` para instalarlo en tu cuenta. El ejecutable portable se abre directamente. [Avisos de Windows](docs/windows-downloads.md)
- **Linux** · Necesitás un escritorio gráfico y glibc 2.35 o posterior. Ejecutá `sh ./SignalLab-PC-3.0.1-linux-x86_64.run` desde la carpeta de descarga. Para usar el portable, extraé el archivo y ejecutá `./SignalLab-PC` desde la carpeta resultante. [Requisitos gráficos y compatibilidad](docs/linux.md#compatibilidad-y-escritorio)

<details>
<summary>Verificar la descarga y actualizar desde una versión anterior</summary>

Compará la huella del archivo descargado con la línea del mismo nombre en [SHA256SUMS-3.0.1.txt](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SHA256SUMS-3.0.1.txt). Para el instalador de Windows, usá PowerShell.

```powershell
Get-FileHash -Algorithm SHA256 .\SignalLab-PC-3.0.1-setup.exe
```

Para el instalador de Linux, usá la terminal.

```sh
sha256sum SignalLab-PC-3.0.1-linux-x86_64.run
```

Si la huella difiere, descartá la descarga. Antes de actualizar, guardá la sesión completa.

Si tenés 3.0.0 o una versión anterior, verificá el instalador de 3.0.1 y ejecutalo sobre la misma carpeta. A partir de 3.0.1, **Ayuda → Buscar actualizaciones** permite saltar directamente a una versión posterior firmada. Para probar candidatas, elegí **Incluir preliminares**.

[Instalación](docs/installation.md) · [Actualizaciones](docs/installed-updates.md) · [Historial de versiones](docs/releases/README.md)

</details>

## Primer cálculo

### ¿Dónde aparecen los picos de una señal?

Probá con un coseno de período 8 muestras. La transformada discreta de Fourier (DFT) permite comprobar su frecuencia y ver cómo se distribuye la amplitud entre los índices del espectro.

1. Pulsá **Ctrl+K**, buscá **DFT** y elegí la transformada directa.
2. En **Expresión**, escribí `cos(pi*n/4)`. Usá índice inicial **0** y **64 muestras**.
3. En **Observación y resolución**, fijá **L = 64**, **N = 64** y la ventana **Rectangular**. Pulsá **Calcular** o **Ctrl+Enter**.
4. Abrí el gráfico y elegí **Índice k centrado**. Usá los cursores para leer el módulo y la fase en los dos picos.

**Resultado esperado.** El registro contiene ocho períodos completos. Los picos aparecen en **k = −8 y k = 8**, con módulo **32** y fase **0**. Corresponden a frecuencias angulares de ±π/4 rad por muestra. En los demás índices, el módulo es cero salvo por errores de redondeo.

[![DFT centrada con dos picos de módulo 32 en los índices −8 y 8](docs/assets/lab-fourier-figure.png)](docs/assets/lab-fourier-figure.png)

Conservá las 64 muestras observadas y cambiá solo **N a 256**. Los ceros agregados producen una grilla más densa. Los máximos pasan a k = ±32 y la frecuencia angular del tono se mantiene. Para distinguir dos tonos muy cercanos, probá observar más muestras de la señal.

[Primeros pasos](docs/getting-started.md) · [Fourier y análisis espectral](docs/fourier.md) · [Mediciones con cursores](docs/cursors.md)

## Flujos

### ¿Qué le hace un filtro a un tono de 6 kHz?

En **Flujos → Ejemplos**, elegí **Tono filtrado en vivo**. El generador produce muestras complejas I/Q a 48.000 muestras/s. Una rama muestra el espectro de entrada. La otra aplica un filtro FIR de 63 coeficientes y muestra la salida en tiempo y frecuencia.

[![Diagrama del tono filtrado con el generador, el diseño FIR, los visores y las propiedades del bloque](docs/assets/engineering-workflow.png)](docs/assets/engineering-workflow.png)

Pulsá **Validar** y después **Iniciar flujo en vivo**. Compará el pico de 6 kHz en los dos espectros. Detené el monitor, seleccioná el diseño FIR y cambiá el primer corte de **0,4 a 1 rad/muestra**. Al repetir el ensayo, el tono debería pasar con mayor amplitud. Su frecuencia angular es π/4 rad/muestra, aproximadamente 0,785, y queda dentro de la nueva banda de paso.

Para construir tu propio flujo, arrastrá cables entre puertos compatibles y elegí las salidas que querés conservar. **F1** abre la guía del bloque seleccionado. Las guías de los **48 bloques** explican qué conectar, qué parámetros completar y qué resultado entrega cada etapa. Si falta una conexión o un parámetro es inválido, el aviso resalta en ámbar el bloque y la fila correspondiente.

[Manual de Flujos](docs/flujos.md) · [Ejemplos experimentales](docs/engineering/phase_10/DEMONSTRATORS.md)

## Laboratorios

Elegí un área según la pregunta que quieras resolver. Cada enlace lleva a la guía de la herramienta o a una práctica con datos de ejemplo.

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

| Pregunta | Qué probar y qué esperar |
| --- | --- |
| [¿Qué tensión había entre dos mediciones?](docs/numerical.md) | En **Interpolación y ajuste**, elegí **Lineal por tramos**. Ingresá los pares (0 s, 0 V), (1 s, 2 V) y (3 s, 1 V). A los 2 s la interpolación da **1,5 V**. |
| [¿Cómo cambia la constelación con el ruido?](docs/communications.md) | En **Enlace digital**, simulá 4096 bits con semilla 2026, 4-PSK y mapeo Gray. Con el mismo pulso RRC, compará $E_b/N_0$ de 6 y 12 dB. Observá la concentración de los puntos y la tasa de error de bit (BER). |
| [¿Cuánta señal vuelve al generador?](docs/rf.md) | En **Líneas y adaptación**, usá la línea ideal de 50 Ω de la guía. Con una carga de 100 Ω, el módulo de la reflexión es **1/3** y la relación de onda estacionaria (VSWR) vale **2**. |
| [¿Cómo se captura una banda sin un receptor?](docs/sdr.md#primera-captura-sin-receptor) | En **Recepción SDR y grabación**, elegí **SDR virtual · ruido I/Q**. Pedí 65.536 muestras a 48.000 muestras/s y guardalas en **Proyecto**. El informe debe indicar unos **1,365 s** de registro. |

## Datos y proyectos

Una entrada compatible puede combinar un registro importado con una señal calculada. Por ejemplo, sumá una medición de un CSV a una secuencia generada y enviá el resultado a Fourier con **Usar señal en…**. Para continuar con un sistema, usá **Usar filtro en…**.

| Tarea | Formatos y opciones |
| --- | --- |
| Importar muestras | Pegá una tabla o abrí CSV, TSV, JSON, NumPy `.npy` o una señal `.slbin`. Revisá el origen, el paso y las unidades antes de calcular. |
| Intercambiar datos de laboratorio | Seleccioná variables numéricas compatibles de MATLAB `.mat` o importá una red Touchstone `.sNp` o `.ts` en RF. |
| Compartir un resultado | Exportá los datos de la herramienta o una selección de **Resultados** en JSON con sus dependencias. |
| Retomar un estudio | Entrá en **Archivo → Sesiones → Guardar sesión completa**. Usá `.slproj` o JSON para conservar resultados, vínculos, herramientas abiertas y borradores compatibles. |

**Ctrl+K** busca herramientas y resultados. **F1** abre la ayuda contextual. **Vista → Tema** permite ajustar los colores del escritorio y los gráficos. Si un valor impide calcular, **Ir al campo** te lleva a la entrada que necesita corrección.

El cálculo se realiza en tu equipo. SignalLab funciona sin cuentas de usuario y la consulta de actualizaciones se puede desactivar. [Privacidad](docs/privacy.md) · [Formatos de datos](docs/file-formats.md) · [Edición de muestras](docs/basic-usability.md) · [Apariencia](docs/appearance.md)

## Galería

Seleccioná una captura para ampliarla. Las imágenes muestran el escritorio en español y prácticas de la fase de desarrollo de la serie 3.0. [Origen de las capturas](docs/assets/README.md)

| Gráficos y cursores | Álgebra y ecuaciones |
| :---: | :---: |
| [![Gráficos y cursores](docs/assets/engineering-figure.png)](docs/assets/engineering-figure.png) | [![Álgebra y ecuaciones](docs/assets/engineering-cas.png)](docs/assets/engineering-cas.png) |

<details>
<summary>Más capturas de los laboratorios</summary>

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

## Proyecto y código fuente

SignalLab PC es software libre bajo GPL-3.0-or-later. Si trabajás desde el repositorio con el entorno de Python configurado, podés ejecutar la DFT de un vector NumPy y guardar el estudio para abrirlo en el escritorio.

```sh
python -m signallab_pc dft --signal muestras.npy --output estudio.slproj
```

El comando devuelve un `result_id` que permite recuperar el espectro. Consultá los [ejemplos de Python y CLI](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md) y la [guía de desarrollo](docs/development/README.md).

**Validación de 3.0.1.** La misma revisión superó 3.789 pruebas por sistema. La cobertura de líneas fue del 97,16 % en Windows y del 97,14 % en Linux. [Matriz de pruebas](https://github.com/Tincho1286/SignalLab-PC/actions/runs/52966279408) · [Informe de cobertura](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/quality-gate-12.json)

<details>
<summary>Arquitectura y compatibilidad de equipos</summary>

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

El rendimiento de un receptor físico depende del equipo, el controlador y la conexión. Consultá la [compatibilidad de dispositivos](docs/engineering/phase_10/DEVICE_QUALIFICATION.md) antes de elegir una configuración.

[Arquitectura](docs/development/architecture.md) · [Python y CLI](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md) · [Convenciones matemáticas](docs/conventions.md)

</details>

[Informar un problema](https://github.com/Tincho1286/SignalLab-PC/issues/new/choose) · [Contribuir](CONTRIBUTING.md) · [Roadmap](docs/engineering/ROADMAP.md) · [Privacidad](docs/privacy.md) · [GPL-3.0-or-later](LICENSE) · [Avisos de terceros](THIRD_PARTY_NOTICES.md)
