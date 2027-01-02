# SignalLab PC

[Español](README.md) · [Downloads](#downloads) · [First calculation](#first-calculation) · [Workflows](#workflows) · [Labs](#labs) · [Gallery](#gallery) · [Manuals in Spanish](docs/README.md)

<p align="center"><img src="docs/assets/signallab-banner-en.svg" alt="SignalLab PC · A continuous waveform and its discrete samples on a shared axis" width="1200"></p>

**A desktop lab for signals, systems and communications on Windows and Linux.** Enter a formula, paste measured samples or connect a receiver. Follow a signal from the time domain to its spectrum, design a filter and see how the output changes.

SignalLab PC is built for students, instructors and practicing engineers. **The interface and manuals are in Spanish.** This guide gives the Spanish names of the controls so you can follow along. All the experiments below use synthetic data and run without external hardware.

[![SignalLab PC desktop showing the tool catalog and open documents](docs/assets/engineering-workbench.png)](docs/assets/engineering-workbench.png)

## Downloads

**Version 3.0.0 brings all 12 phases of the SignalLab Engineering development plan together** in a single stable release. [What's included](docs/releases/v3.0.0.md)

**3.1 Preview** · Import SigMF recordings for I/Q analysis, replay selected intervals at the recorded sample rate and calculate antenna dimensions. Enable **Incluir preliminares** (Include previews) under **Ayuda → Buscar actualizaciones** (Help → Check for updates). [Download 3.1.0-rc.2](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.1.0-rc.2) · [Desktop screenshots](docs/engineering/studio/README.md)

**[SignalLab PC 3.0.1 · Stable release](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v3.0.1)** · [SHA-256 checksums](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SHA256SUMS-3.0.1.txt) · [Release notes](docs/releases/v3.0.1.md)

| Platform | Installer | Portable |
| --- | --- | --- |
| Windows x64 | [Download installer (.exe)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1-setup.exe) | [Download executable (.exe)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1.exe) |
| Linux x86_64 | [Download installer (.run)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1-linux-x86_64.run) | [Download archive (.tar.gz)](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SignalLab-PC-3.0.1-linux-x86_64.tar.gz) |

Both formats include Python and the lab's dependencies. Choose the **installer** for an application menu shortcut and in-app updates. Choose the **portable** build to run SignalLab from a folder and update it by downloading a fresh copy.

- **Windows** · Open the file ending in `-setup.exe` to install SignalLab for your user account. Run the portable executable directly. [Windows download alerts](docs/windows-downloads.md)
- **Linux** · You'll need a graphical desktop and glibc 2.35 or later. Run `sh ./SignalLab-PC-3.0.1-linux-x86_64.run` from your download folder. For the portable build, extract the archive and run `./SignalLab-PC` from the extracted folder. [Graphics requirements and compatibility](docs/linux.md#compatibilidad-y-escritorio)

<details>
<summary>Verify the download and upgrade from a previous version</summary>

Compare the hash of your download with the entry for the same filename in [SHA256SUMS-3.0.1.txt](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/SHA256SUMS-3.0.1.txt). For the Windows installer, use PowerShell.

```powershell
Get-FileHash -Algorithm SHA256 .\SignalLab-PC-3.0.1-setup.exe
```

For the Linux installer, use a terminal.

```sh
sha256sum SignalLab-PC-3.0.1-linux-x86_64.run
```

Discard the download if the hashes differ. Save your full session before upgrading.

If you have 3.0.0 or an older version, verify the 3.0.1 installer and run it in the same installation folder. Starting with 3.0.1, **Ayuda → Buscar actualizaciones** lets you upgrade directly to a newer signed release. Choose **Incluir preliminares** to include release candidates.

[Installation](docs/installation.md) · [Updates](docs/installed-updates.md) · [Release history](docs/releases/README.md)

</details>

## First calculation

### Where do the spectral peaks appear?

Try a cosine with a period of eight samples. The discrete Fourier transform (DFT) lets you check its frequency and see how the amplitude is distributed across the spectrum.

1. Press **Ctrl+K**, search for **DFT** and select the forward transform.
2. Select **Expresión** and enter `cos(pi*n/4)`. Start at index **0** and use **64 samples**.
3. Under **Observación y resolución**, set **L = 64**, **N = 64** and select the **Rectangular** window. Click **Calcular** or press **Ctrl+Enter**.
4. Open the plot and select **Índice k centrado**. Use the cursors to read the magnitude and phase at both peaks.

**Expected result.** The record spans eight complete periods. The peaks at **k = −8 and k = 8** have magnitude **32** and phase **0**. They correspond to angular frequencies of ±π/4 rad per sample. All other bins have zero magnitude up to rounding error.

[![Centered DFT with magnitude 32 at bins −8 and 8](docs/assets/lab-fourier-figure.png)](docs/assets/lab-fourier-figure.png)

Keep the 64 observed samples and change only **N to 256**. Zero padding gives you a denser frequency grid. The peaks move to k = ±32 while the tone's frequency stays the same. To distinguish two closely spaced tones, try observing more samples of the signal.

[Getting started](docs/getting-started.md) · [Fourier and spectral analysis](docs/fourier.md) · [Plot measurements](docs/cursors.md)

## Workflows

### What does a filter do to a 6 kHz tone?

Open **Flujos → Ejemplos** and choose **Tono filtrado en vivo**. The generator produces complex I/Q data at 48,000 samples per second. One branch displays the input spectrum. The other applies a 63-tap FIR filter and displays the output in the time and frequency domains.

[![Live tone workflow showing the generator, FIR design, monitors and block properties](docs/assets/engineering-workflow.png)](docs/assets/engineering-workflow.png)

Click **Validar**, then **Iniciar flujo en vivo**. Compare the 6 kHz peak in the two spectra. Stop the monitor, select the FIR design and change the first cutoff from **0.4 to 1 rad/sample**. Run the experiment again. The output tone should be stronger. Its angular frequency of π/4 rad/sample, about 0.785, now falls inside the passband.

To build your own workflow, connect compatible ports and select the outputs you want to keep. Press **F1** for help with the selected block. The guides for all **48 blocks** describe the inputs, parameters and outputs. A missing connection or invalid parameter highlights the affected block and row in amber.

[Workflow guide](docs/flujos.md) · [Experimental examples](docs/engineering/phase_10/DEMONSTRATORS.md)

## Labs

Choose a lab based on the question you want to answer. Each link opens a tool guide or an experiment with sample data.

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

| Question | What to try and what to expect |
| --- | --- |
| [What was the voltage between readings?](docs/numerical.md) | In **Interpolación y ajuste**, choose **Lineal por tramos**. Enter (0 s, 0 V), (1 s, 2 V) and (3 s, 1 V). Linear interpolation gives **1.5 V** at 2 s. |
| [How does noise affect a constellation?](docs/communications.md) | In **Enlace digital**, simulate 4,096 bits with seed 2026, 4-PSK and Gray mapping. Keep the same RRC pulse and compare $E_b/N_0$ at 6 and 12 dB. Watch how the clusters and bit error rate (BER) change. |
| [How much of the signal returns to the source?](docs/rf.md) | In **Líneas y adaptación**, use the ideal 50 Ω line from the guide. With a 100 Ω load, the reflection magnitude is **1/3** and the voltage standing wave ratio (VSWR) is **2**. |
| [How do I capture a band without a receiver?](docs/sdr.md#primera-captura-sin-receptor) | In **Recepción SDR y grabación**, select **SDR virtual · ruido I/Q**. Request 65,536 samples at 48,000 samples/s and save them to **Proyecto**. The report should show a record of about **1.365 s**. |

## Data and projects

Tools with compatible inputs let you combine an imported record with a generated signal. For example, add a CSV measurement to a generated sequence and send the result to Fourier analysis with **Usar señal en…**. To reuse a system, select **Usar filtro en…**.

| Task | Formats and options |
| --- | --- |
| Import samples | Paste a table or open a CSV, TSV, JSON, NumPy `.npy` or SignalLab `.slbin` file. Check the origin, spacing and units before calculating. |
| Exchange laboratory data | Select compatible numeric variables from MATLAB `.mat` files or import a Touchstone `.sNp` or `.ts` network in the RF lab. |
| Share a result | Export data from the tool or save selected items from **Resultados** as JSON with their dependencies. |
| Resume a study | Open **Archivo → Sesiones → Guardar sesión completa**. Choose `.slproj` or JSON to preserve results, links, open tools and compatible drafts. |

**Ctrl+K** searches tools and results. **F1** opens contextual help. **Vista → Tema** changes the desktop and plot colors. If an input prevents a calculation, **Ir al campo** takes you to the field that needs attention.

Calculations run locally. SignalLab requires no user account, and you can turn off update checks. [Privacy](docs/privacy.md) · [File formats](docs/file-formats.md) · [Sample editing](docs/basic-usability.md) · [Appearance](docs/appearance.md)

## Gallery

Select a screenshot to enlarge it. These images show the Spanish interface and experiments from the development of the 3.0 series. [Screenshot details](docs/assets/README.md)

| Plots and cursors | Algebra and equations |
| :---: | :---: |
| [![Plots and cursors](docs/assets/engineering-figure.png)](docs/assets/engineering-figure.png) | [![Algebra and equations](docs/assets/engineering-cas.png)](docs/assets/engineering-cas.png) |

<details>
<summary>More lab screenshots</summary>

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

## Project and source code

SignalLab PC is free software under GPL-3.0-or-later. With a Python environment set up in the repository, you can compute the DFT of a NumPy vector and save the study for use in the desktop app.

```sh
python -m signallab_pc dft --signal muestras.npy --output estudio.slproj
```

The command returns a `result_id` you can use to retrieve the spectrum. See the [Python and CLI examples](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md) and the [developer guide](docs/development/README.md).

**3.0.1 validation.** The same revision passed 3,789 tests on each platform. Line coverage reached 97.16% on Windows and 97.14% on Linux. [Test matrix](https://github.com/Tincho1286/SignalLab-PC/actions/runs/52966279408) · [Coverage report](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.1/quality-gate-12.json)

<details>
<summary>Architecture and device compatibility</summary>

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

Physical receiver performance depends on the hardware, driver and connection. Check [device compatibility](docs/engineering/phase_10/DEVICE_QUALIFICATION.md) before choosing a configuration.

[Architecture](docs/development/architecture.md) · [Python and CLI](docs/engineering/phase_02b/ENGINEERING_CORE_EXAMPLES.md) · [Mathematical conventions](docs/conventions.md)

</details>

[Report an issue](https://github.com/Tincho1286/SignalLab-PC/issues/new/choose) · [Contribute](CONTRIBUTING.md) · [Roadmap](docs/engineering/ROADMAP.md) · [Privacy](docs/privacy.md) · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
