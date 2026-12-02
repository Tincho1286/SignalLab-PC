# WP-00 · Auditoría y línea base experimental

## Estado inicial y evidencia

Se inició desde `a50a5e168d42c571f2111941812eba4e44742a92`, común a `main` y `develop` remotos. `v2.7.4` identifica el candidato `588c7ca9035fc0a2c5debbd82a243fe9e2015bdb`: 1.876 pruebas integrales por plataforma y la matriz acumulativa aprobada. La referencia estable sigue siendo `v2.0.0` (`adfad5c093a236b0565f00f5e97845acf040ec96`). [Cierre de Fase 09](../phase_09/PHASE_09_INTEGRATION.md) · [Calificación](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.4/quality-gate-09.json) · [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46964888825)

| Plataforma | Líneas | Ramas | Pruebas integrales |
| --- | ---: | ---: | ---: |
| Windows 2022 | 67.547/74.593 (90,55 %) | 21.005/26.568 (79,06 %) | 1.876 |
| Ubuntu 22.04 | 67.518/74.593 (90,52 %) | 21.000/26.568 (79,04 %) | 1.876 |

Las cifras proceden de los informes `coverage.json` de los artefactos `engineering-baseline-*` de la matriz indicada; no son mediciones nuevas de Fase 10. Conservamos los denominadores, los universos críticos, los casos preventivos y el procedimiento de calificación. Los perfiles de rendimiento de proyectos de 2.7.4 son referencias históricas; no acreditan adquisición SDR continua.

La comprobación local usa CPython 3.14.10, NumPy 2.5.5 y SciPy 1.18.1. El lock publicado conserva Qt 6.12.1, SymPy, HDF5, Matplotlib y el resto de dependencias nativas auditadas. No se encontraron los módulos `SoapySDR`, `adi`, `iio`, `uhd`, `pyvisa`, `serial`, `pywt` ni `sigmf` en el entorno de desarrollo; la enumeración local de dispositivos presentes por nombre no identificó un equipo representativo. No se prueba físicamente ningún dispositivo con esta auditoría. La existencia de equipos con identificadores genéricos o de otros ordenadores no se puede descartar. [Seguridad precedente](../phase_09/SECURITY_REVIEW.md) · [Política de distribución](../RELEASE_POLICY.md)

## Inventario y decisión de reutilización

| Capacidad | Implementación vigente | Decisión |
| --- | --- | --- |
| Registros, reloj, I/Q | `model`, `system_clock`, `communications_data`, `signal_semantics` | Mantener `Signal`; extender metadatos por contrato experimental versionado. Un bloque es transporte, no una entidad científica rival. |
| Señales y composición | `engine`, `window_signals`, `signal_combinations`, `signal_transformations`, `signal_segment`, `operations`, `communications_modulation`, `communications_pulses` | Reutilizar muestras, selección, ajuste y modulación; agregar generadores paramétricos y operaciones experimentales no cubiertas. |
| Fourier, densidad, correlación | `operations`, `fourier`, `advanced_fourier`, `spectral_measurements`, `statistical_spectra` | Conservar convenciones DFT/DTFT y métodos de PSD; ampliar los recorridos calibrados y el procesamiento de ventanas incremental. |
| STFT e inversa | `stft_tools`, `stft_view` | Mantener análisis/síntesis, ganancias, densidades, borde, reloj y reconstrucción; ampliar streaming y vistas. |
| Wavelets | Sin frontera común acreditada | Incorporar CWT, DWT multinivel y reconstrucción/umbralización con oráculos; evaluar PyWavelets antes de elegir el proveedor. |
| Filtros y tasas | `dsp_application`, `filters`, `operations`, `multirate_stream`, `multirate_application`, `dsp_pipeline` | Extender estados continuos y reutilizar plan polifásico; no reiniciar FIR/IIR ni duplicar diseño. |
| Comunicaciones y canales | `communications_*`, `link_workflow`, `rf_communications` | Usar símbolos, referencias y reloj existentes; no presentar BER sin bits válidos. |
| Mediciones y estadística | `record_measurements`, `operations.finite_measures`, `spectral_measurements`, `descriptive_statistics`, `statistics_workflow` | Agregar contexto físico, PAPR y cresta, alcance del registro y acumulación incremental. Conservar distinción energía/potencia. |
| RF y simulación | `rf_application`, `rf_line`, `rf_network`, `state_workflow`, `embedded_workflow` | Reusar modelos y resultados tipados al comparar con registros; no asumir calibración física. |
| Proyecto, integridad y recuperación | `Project`, `session`, `scientific_storage`, `project_archive`, `campaign_files`, `operation_provenance` | Conservar SLPROJ/SLBIN y sus lectores históricos. Incorporar grabación externa incremental y SigMF verificable. |
| Flujos e interfaces | `workflow_application`, `workflow_operation_catalog`, `workflow_builder`, `project_cli`, `workbench` | Extender catálogo con operaciones finitas y reproducibles; adquisición física y TX fuera de la reproducción automática de flujos. |
| Recursos y cancelación | `execution`, `resources`, `jobs`, `native_job_limit` | Compartir admisión y cancelación; límites de bloques, colas y grabación independientes de estimación global. |
| Adquisición, hardware y SCPI | Sin adaptadores acreditados | Fronteras independientes y opcionales, adaptador virtual, dispositivos reales pendientes de pruebas, lecturas instrumentales limitadas. |

## Evaluación de tecnologías

La selección privilegia precisión, mantenimiento y una sola frontera matemática. Dependencias que ya forman parte del lock conservan su licencia, inventario y verificación. Los posibles controladores de terceros se consideran **externos y opcionales**: no se copiará código ni se distribuirá un binario de un driver sin revisar versión, licencia, binarios nativos, soporte de Python, superficie de red y SBOM. No se presume que las combinaciones Windows/Linux estén disponibles para el Python embebido.

| Tecnología | Clasificación y razón |
| --- | --- |
| [NumPy](https://numpy.org/doc/stable/) | Dependencia directa existente (BSD). Vectores, representación compleja, tiempos, DMA/archivos; `dtype` y endianness explícitos. |
| [SciPy](https://docs.scipy.org/doc/scipy/reference/signal.html) | Dependencia directa existente (BSD). Ventanas, FFT, filtros, PRBS/MLS y oráculos; no agregar otro backend de DSP sin medición. |
| [GNU Radio](https://www.gnuradio.org/doc/doxygen/page_stream_tags.html) | Referencia arquitectónica: etiquetas, relojes, pérdidas, backpressure. No añadir runtime GPL ni scheduler paralelo como dependencia de la plataforma. |
| [liquid-dsp](https://liquidsdr.org/) | Referencia matemática/implementación externa para contraste; motor nativo adicional sólo si existe una brecha acreditada. |
| [SoapySDR](https://github.com/pothosware/SoapySDR) | Adaptador opcional prioritario, licencia Boost. API de capacidades y streaming; exige módulo del fabricante, versiones y permisos evaluados separadamente. |
| [libiio](https://github.com/analogdevicesinc/libiio) / [pyadi-iio](https://analogdevicesinc.github.io/pyadi-iio/) | Adaptador opcional Pluto; pyadi-iio presta configuración y buffers del AD936x. Evaluar bloqueo de llamadas y transporte; preferir API común con timeout acreditable, no inventar tiempo físico. |
| [librtlsdr](https://github.com/steve-m/librtlsdr) | Adaptador por plugin de SoapySDR o referencia externa. RX solamente; fuente GPL v2 o posterior según archivo. No empaquetar otra binding específica sin ventaja frente a Soapy. |
| [UHD](https://files.ettus.com/manual/page_general.html) | Adaptador opcional mediante SoapySDR/UHD. Respetar metadata de overflow, tiempo y errores; no tratar saturaciones como muestras cero. |
| [SigMF](https://sigmf.org/) | Interoperabilidad por archivos. Implementar subset explícito conforme al Core, con endianness, I/Q, capturas, anotaciones y SHA-512; contrastar con biblioteca oficial externa, no depender de ella para leer. |
| [PyWavelets](https://pywavelets.readthedocs.io/en/stable/) | Candidato directo para wavelets (MIT). Evaluar ruedas CPython/ambas plataformas y costo nativo. La CWT no es una PSD; la elección escala-frecuencia, borde y reconstrucción se verificará. |
| [PyVISA](https://pyvisa.readthedocs.io/en/latest/) | Adaptador opcional instrumental (MIT); el backend VISA puede ser propietario o depender de software separado. Timeouts finitos y perfil de lectura, sin comandos arbitrarios automáticos. |
| [PySerial](https://pyserial.readthedocs.io/en/latest/pyserial_api.html) | Adaptador opcional para instrumentos con protocolo/puerto documentado, no descubrimiento mediante escritura indiscriminada. |
| [PySDR](https://pysdr.org/) | Referencia matemática y didáctica, sin dependencia. |
| [SDR++](https://github.com/AlexandreRouma/SDRPlusPlus) | Referencia de interacción de recepción y espectro, no replicar su interfaz ni adoptar su runtime. |
| [Inspectrum](https://github.com/miek/inspectrum) | Referencia de análisis de registros y medición visual; interoperabilidad por formatos, sin integración obligatoria. |
| [Universal Radio Hacker](https://github.com/jopohl/urh) | Referencia de análisis de señales, no incorporar su entorno ni sus funciones fuera de alcance. |
| [IQEngine](https://github.com/iqengine/iqengine) | Referencia de interoperabilidad SigMF e inspección de capturas; no agregar servicios web ni transferencia externa automática. |

## Riesgos iniciales

- **Reloj experimental:** diferenciar reloj sintético, dispositivo, host y origen desconocido. Una pérdida no cuantificable invalida la extrapolación de un reloj físico anterior. Mantener segmentos contiguos y metadatos de discontinuidad.
- **Recursos:** dimensionar almacenamiento y memoria por bloque, perfil y duración. La tasa anunciada por un driver no demuestra throughput sostenido. Las colas tienen límites reales de payload, mientras `ExecutionContext` conserva presupuestos estimados para trabajo nativo.
- **Hardware:** sin evidencia física disponible al inicio; la matriz virtual y las dobles de driver son de carácter lógico. Transmisión y generación física permanecen desactivadas salvo acción explícita y condiciones autorizadas.
- **Archivos externos:** tamaños y rutas no confiables; SigMF sin hash requiere informar ausencia de verificación. Los registros incompletos no se promocionan y las referencias externas deben verificarse antes del uso.
- **Distribución:** no incorporar drivers de sistema a los portables; revisar SBOM y arranque sin drivers. Se mantienen las aprobaciones y limitaciones históricas MAT, escritorio y E-04.

La planificación y la calificación por requisito figuran en [PLAN_AND_VALIDATION.md](PLAN_AND_VALIDATION.md). Las decisiones se actualizan según evidencia, no por disponibilidad teórica de drivers.
