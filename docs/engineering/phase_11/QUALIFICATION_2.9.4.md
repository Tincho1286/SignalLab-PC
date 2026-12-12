# Calificación de 2.9.4 Preview

Candidato `7e4845d564473212f280d6b6e0c64ddfc1659f21`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.4) · [Matriz de Windows y Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48680645055) · [Guía de revisión](OWNER_ACCEPTANCE_2.9.4.md).

| Plataforma | Pruebas aprobadas | Líneas | Ramas | Distribución |
| --- | ---: | ---: | ---: | --- |
| Windows | 2.384 | 91,50 % | 80,54 % | Aprobada |
| Linux | 2.384 | 91,47 % | 80,53 % | Aprobada |

La matriz validó los portables e instaladores de ambos sistemas y la actualización desde 2.9.3 Preview. Se verificaron la firma y las huellas de los instaladores del manifiesto público, y el actualizador identificó 2.9.4 en Preview y 2.0.0 en Stable/LTS.

La revisión local recorrió 125 herramientas en tres tamaños de ventana y 199 variantes de operaciones en dos tamaños. El arranque prepara los controles y realiza un renderizado inicial fuera de pantalla. Esto traslada parte del tiempo de la primera apertura al inicio. [Revisión de formularios](UI_LAYOUT_2.9.4.md).

La simulación del receptor Pluto procesó cerca de 45 MS/s en CS8 y CS16, con cero desbordamientos y rechazos en los perfiles medidos. Falta medir el Pluto físico con sus enlaces USB y Ethernet. También queda la revisión visual en el escritorio del propietario. [Mediciones SDR](SDR_2.9.4.md).

[Quality Gate](evidence/2.9.4/quality-gate-11.md) · [JSON](evidence/2.9.4/quality-gate-11.json) · [Procedencia](evidence/2.9.4/verified-build.json) · [SHA-256](evidence/2.9.4/SHA256SUMS-2.9.4.txt).
