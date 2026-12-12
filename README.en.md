# SignalLab Engineering

[Español](README.md) · [Downloads](#downloads) · [Capabilities](#capabilities) · [Documentation](docs/README.md)

<p align="center"><img src="docs/assets/signallab-banner.svg" alt="A continuous signal and its discrete samples on the same axis" width="1200"></p>

SignalLab Engineering is a desktop laboratory for learning and applying signal processing. It brings symbolic calculation, numerical simulation, and measurement tools together for students, educators, and engineers. You can calculate a transform, design a filter, inspect the results, and reuse them in a project or the workflow builder.

## Downloads

| Channel | What it offers | Download |
| --- | --- | --- |
| **Stable/LTS · 2.0.0** | The stable SignalLab PC edition for signals, systems, and filters. | [Installers and portable builds](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.0.0) |
| **Preview · 2.9.10** | The cumulative Engineering edition with advanced labs and more figure display options. | [Installers and portable builds](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.10) |

Both channels support **Windows x64** and **Linux x86_64** and include Python. The installer registers the application and enables updates through **Ayuda → Buscar actualizaciones**. The portable build runs from a folder. The application and linked guides use Spanish. [Installation](docs/installation.md) · [Updates](docs/installed-updates.md)

## Capabilities

| Area | What you can do |
| --- | --- |
| Signals and systems | Generate and compare signals. Measure energy and power. Analyze convolution, correlation, transfer functions, and block diagrams. [Tool catalog](docs/tools.md) |
| Fourier and spectral analysis | Calculate Fourier series, DFT, DTFT, and continuous Fourier transforms. Examine windows, power densities, and spectrograms. [Fourier manual](docs/fourier.md) |
| Filters and sampling | Design FIR and IIR filters, study phase and delay, convert sampling rates, and assess aliasing and reconstruction. [Frequency measurements](docs/frequency-measurements.md) · [Reconstruction](docs/reconstruction-studies.md) |
| Transforms, CAS, and numerical methods | Solve Laplace and Z-transform problems. Work with equations, matrices, and exact or approximate expressions. [Scientific conventions](docs/conventions.md) · [Mathematical reliability](docs/mathematical-reliability.md) |
| Probability and communications · Preview | Generate random processes, estimate parameters, and simulate digital links, channels, and symbol recovery. [Statistics](docs/engineering/phase_05/README.md) · [Communications](docs/engineering/phase_03/README.md) |
| RF, embedded DSP, and simulation · Preview | Analyze multiport networks and impedance matching, quantize filters, and investigate state models and equations. [RF](docs/engineering/phase_06/README.md) · [Embedded DSP](docs/engineering/phase_07/README.md) · [Simulation](docs/engineering/phase_08/README.md) |
| Workflows and instrumentation · Preview | Chain calculations, replay recordings, and configure compatible SDR sources or instruments. Virtual workflows run on the computer alone. [Workflows and experiments](docs/engineering/phase_10/DEMONSTRATORS.md) · [Hardware compatibility](docs/engineering/phase_10/DEVICE_QUALIFICATION.md) |

## First calculation

1. Press **Ctrl+K** to open quick access and search for **Generar ventanas**.
2. Choose a **Hann** window, set its length to **17**, center it at zero, and select **Calcular**.
3. Confirm that the report spans **−8 to 8**. Open the figure to inspect the samples, then send the window to Fourier to compare its spectral response with other windows.

Press **F1** for help on the current operation. Use **Archivo → Sesiones** to save the study with its results. [Getting started](docs/getting-started.md) · [Sessions and file formats](docs/file-formats.md)

![The SignalLab Engineering desktop with signal tools, systems, Fourier, and measurement categories](docs/assets/engineering-workbench.png)

<sub>Screenshot from Phase 12 development.</sub>

## Architecture and verification

The desktop combines inputs, computations, reports, and figures. Scientific services expose operations through Python and the CLI. The CAS preserves symbolic expressions and their conditions. Projects record the relationships between inputs and results so a study can be resumed and reproduced. [Architecture](docs/development/architecture.md) · [Python and CLI examples](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md)

The 2.9.10 Preview matrix passed **2,481 tests on each of Windows and Linux**, alongside installer and upgrade checks. The qualification report distinguishes independent mathematical references from physical hardware tests. Phase 12 is consolidating the platform for 3.0.0. [2.9.10 qualification](docs/engineering/phase_11/QUALIFICATION_2.9.10.md) · [Phase 12 plan](docs/engineering/phase_12/README.md) · [Release history](docs/releases/README.md)

## Project

[Documentation](docs/README.md) · [Report an issue](https://github.com/Tincho1286/SignalLab-PC/issues/new/choose) · [Contributing](CONTRIBUTING.md) · [Privacy](docs/privacy.md)

SignalLab is distributed under **GPL-3.0-or-later**. [License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
