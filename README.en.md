# SignalLab Engineering

[Español](README.md) · [Downloads](#downloads) · [Labs](#capabilities) · [Guided experiments](#guided-experiments) · [Manuals](docs/README.md)

<p align="center"><img src="docs/assets/signallab-banner.svg" alt="SignalLab · A continuous signal and its discrete samples on the same axis" width="1200"></p>

**A desktop lab for signals, systems and communications on Windows and Linux.** SignalLab brings mathematics, design, simulation and measurement together for engineering students, educators and practitioners.

Start with a formula, import a recording or work with live samples. Reuse results across tools to compare a model with a measurement, test a design or repeat an experiment with different parameters. The interface and most guides are in Spanish.

## Downloads

Choose **Engineering Preview** for live workflows, SDR, digital communications and RF. For the stable edition focused on signals, systems and filters, download **SignalLab PC 2.0 LTS**.

| Edition | Windows x64 | Linux x86_64 | Integrity |
| --- | --- | --- | --- |
| **[Preview 3.0.0-rc.1](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.0.0-rc.1)** | [Install](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1-setup.exe) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1.exe) | [Install](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1-linux-x86_64.run) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SignalLab-PC-3.0.0-rc.1-linux-x86_64.tar.gz) | [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/SHA256SUMS-3.0.0-rc.1.txt) |
| **[Stable/LTS 2.0.0](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.0.0)** | [Install](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0-setup.exe) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0.exe) | [Install](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0-linux-x86_64.run) · [Portable](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SignalLab-PC-2.0.0-linux-x86_64.tar.gz) | [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.0.0/SHA256SUMS-2.0.0.txt) |

From 2.9.10, install the [2.9.11 transition update](docs/releases/v2.9.11.md) from Help. Reopen SignalLab and check for updates again to install RC1.

**Moving to RC2.** When RC2 is available, users of RC1 and earlier builds will need to install it manually once because the Preview signing key changes. Download the installer from the official GitHub release, check its SHA-256, close SignalLab and install it in the existing location. Reopen SignalLab and check the version under Help.

Both editions include Python. On Windows, run the installer or open the portable executable. On Linux, run the installer with `sh` or extract the portable archive and launch `SignalLab-PC`. Installed builds can check for updates under **Ayuda → Buscar actualizaciones**.

[Requirements, installation and verification](docs/installation.md) · [Updates](docs/installed-updates.md) · [Release notes](docs/releases/README.md)

## Gallery

| Workspace | Plots and cursors |
| :---: | :---: |
| [![Workspace](docs/assets/engineering-workbench.png)](docs/assets/engineering-workbench.png) | [![Plots and cursors](docs/assets/engineering-figure.png)](docs/assets/engineering-figure.png) |
| **Algebra and equations** | **Live workflows** |
| [![Algebra and equations](docs/assets/engineering-cas.png)](docs/assets/engineering-cas.png) | [![Live workflows](docs/assets/engineering-workflow.png)](docs/assets/engineering-workflow.png) |

<details>
<summary>More lab screenshots</summary>

| DFT | FIR filter |
| :---: | :---: |
| [![DFT](docs/assets/lab-fourier-figure.png)](docs/assets/lab-fourier-figure.png) | [![FIR filter](docs/assets/lab-filters-figure.png)](docs/assets/lab-filters-figure.png) |

| Gaussian noise | Monte Carlo |
| :---: | :---: |
| [![Gaussian noise](docs/assets/lab-random-figure.png)](docs/assets/lab-random-figure.png) | [![Monte Carlo](docs/assets/lab-statistics-figure.png)](docs/assets/lab-statistics-figure.png) |

| Digital link | Multipath channel |
| :---: | :---: |
| [![Digital link](docs/assets/lab-communications-figure.png)](docs/assets/lab-communications-figure.png) | [![Multipath channel](docs/assets/lab-channels.png)](docs/assets/lab-channels.png) |

| Interpolation | Fixed point |
| :---: | :---: |
| [![Interpolation](docs/assets/lab-numerical.png)](docs/assets/lab-numerical.png) | [![Fixed point](docs/assets/lab-fixed.png)](docs/assets/lab-fixed.png) |

| Transmission lines | Virtual SDR |
| :---: | :---: |
| [![Transmission lines](docs/assets/lab-rf.png)](docs/assets/lab-rf.png) | [![Virtual SDR](docs/assets/lab-sdr.png)](docs/assets/lab-sdr.png) |

</details>

<sub>Select a screenshot to enlarge it. Images show the development build.</sub>

## Capabilities

| Lab | What you can do |
| --- | --- |
| [Signals](docs/tools.md#señales) | Generate pulses, sequences and piecewise signals. Measure the delay between two recordings using cross-correlation. |
| [Fourier and spectra](docs/fourier.md) | Break a periodic signal into harmonics. Compare the DFT and DTFT, then track frequency changes on a spectrogram. |
| [Sampling](docs/reconstruction-studies.md) | Change the sampling rate to explore aliasing and compare the reconstructed waveform with the original. |
| [Random signals](docs/statistics.md#examinar-una-realización) | Characterize measurement noise using autocorrelation and power spectral density. |
| [LTI systems](docs/tools.md#sistemas-lti) | Draw a block diagram, derive the transfer function and inspect the step response. |
| [FIR and IIR filters](docs/tools.md#diseño-y-análisis-de-filtros) | Specify bands and tolerances or place poles and zeros. Compare attenuation, phase and group delay. |
| [Laplace and Z transforms](docs/tools.md#laplace-z-y-ecuaciones) | Compute forward and inverse transforms. Explore how the region of convergence changes the time-domain response. |
| [State-space models](docs/state-studies.md) | Simulate a state-space model and compare trajectories under different initial conditions. |
| [Computer algebra (CAS)](docs/cas.md) | Solve equations, find polynomial roots and work with matrices, derivatives, integrals and series. |
| [Numerical methods](docs/numerical.md) | Interpolate measurements, fit curves and solve initial-value problems. |
| [Statistics](docs/statistics.md) | Run Monte Carlo experiments and use bootstrap resampling to estimate measurement uncertainty. |
| [Fixed-point DSP](docs/fixed.md) | Choose the number of fractional bits and measure how quantization affects a filter’s response. |
| [Digital communications](docs/communications.md) | Modulate symbols, inspect the I/Q constellation and measure bit error rates at different noise levels. |
| [Propagation channels](docs/channels.md) | Simulate multipath propagation and investigate the effect of fading on reception. |
| [RF and microwaves](docs/rf.md) | Analyze multiport networks, explore impedance matching on a Smith chart and calculate input reflection. |
| [SDR and instrumentation](docs/sdr.md) | Tune a compatible receiver and track transmissions on a live spectrum and waterfall. |
| [Workflow builder](docs/flujos.md) | Connect generators, filters and displays. Process a recording or compare the input and filtered output live. |

[Tool catalog](docs/tools.md) · [Data formats](docs/file-formats.md) · [Manuals](docs/README.md)

## Guided experiments

Pick a question and follow the guide using the example data. All four experiments run in Engineering Preview without external hardware.

| Question | Experiment |
| --- | --- |
| [What frequency is this signal?](docs/fourier.md) | Generate 64 samples of `cos(pi*n/4)` and locate the two peaks at k = ±8 in the centered DFT. |
| [What was the voltage between readings?](docs/numerical.md) | Interpolate three readings and use the piecewise equation to estimate the voltage at 2 seconds. |
| [When does a receiver confuse two symbols?](docs/communications.md) | Simulate a 4-PSK link, increase the noise and compare constellation spread with the error rate. |
| [How much signal returns to the source?](docs/rf.md) | Change the load on a 50 Ω line and track the input reflection coefficient on the Smith chart. |

Use **Ctrl+K** to find a tool and **F1** to open its guide. Save your experiment under **Archivo → Sesiones** to resume it later. [Getting started](docs/getting-started.md)

## Project

[Plot cursors](docs/cursors.md) · [Appearance](docs/appearance.md) · [Windows help](docs/windows-downloads.md) · [Linux help](docs/linux.md)

<details>
<summary>Architecture, testing and compatibility</summary>

```mermaid
flowchart LR
    UI["Desktop"] --> CAS["CAS"]
    UI --> F["Workflow builder"]
    UI --> S["Calculation services"]
    API["Python · CLI"] --> S
    F --> S
    D["SDR · Instruments"] --> F
    S --> M["Scientific engines"]
    S --> P["Project results"]
    CAS --> P
    P --> F
    P --> A["Saved sessions"]
```

RC1 passed 3,206 integral tests and three additional RF tests on each platform. The [release notes](docs/releases/v3.0.0-rc.1.md) include the coverage results and acceptance checklist.

Physical receiver performance depends on the hardware, driver and connection. Check [device compatibility](docs/engineering/phase_10/DEVICE_QUALIFICATION.md) before choosing a configuration.

[Architecture](docs/development/architecture.md) · [Python and CLI](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md) · [Mathematical conventions](docs/conventions.md)

</details>

[Report an issue](https://github.com/Tincho1286/SignalLab-PC/issues/new/choose) · [Contribute](CONTRIBUTING.md) · [Roadmap](docs/engineering/ROADMAP.md) · [Privacy](docs/privacy.md) · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
