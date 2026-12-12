# Calificación de 2.9.5 Preview

Candidato `6c57452b9fe1b3a4c1f70ef627506d48adf44ccb`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.5) · [Matriz de Windows y Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48703745803) · [Guía de revisión](OWNER_ACCEPTANCE_2.9.5.md).

| Plataforma | Pruebas aprobadas | Líneas | Ramas | Distribución |
| --- | ---: | ---: | ---: | --- |
| Windows | 2.394 | 91,43 % | 80,51 % | Aprobada |
| Linux | 2.394 | 91,40 % | 80,50 % | Aprobada |

La matriz validó los portables e instaladores de ambos sistemas y la actualización desde 2.9.4 Preview. La firma del manifiesto público y las huellas de los instaladores coinciden con los archivos publicados. El actualizador selecciona 2.9.5 en Preview y 2.0.0 en Stable/LTS.

La prueba sintética de recepción con el controlador aislado, memoria compartida, análisis y visor procesó 44,94 MS/s para CS8 y 28,00 MS/s para CS16 durante unos 33 segundos por formato, con FFT de 16.384 puntos, sin desbordamientos ni descartes en la cola. Queda pendiente reproducir la medición con el Pluto por Ethernet gigabit. [Medición sintética](evidence/2.9.5/sdr-synthetic-monitor.jsonl).

El primer candidato pasó las 2.394 pruebas integrales por plataforma. El medidor experimental rechazó un argumento nuevo en la publicación de cuadros. El candidato final conserva el contrato del observador y arma el waterfall al consumir el cuadro. La corrección pasó los 18 perfiles locales de transporte, grabación y monitoreo antes de la nueva matriz. [Primer intento](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48700726544).

[Quality Gate](evidence/2.9.5/quality-gate-11.md) · [JSON](evidence/2.9.5/quality-gate-11.json) · [Procedencia](evidence/2.9.5/verified-build.json) · [SHA-256](evidence/2.9.5/SHA256SUMS-2.9.5.txt).
