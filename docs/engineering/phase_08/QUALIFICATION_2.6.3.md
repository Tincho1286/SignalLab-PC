# Calificación de la 2.6.3 Preview

Windows y Linux aprobaron el candidato `6d66f88a9bfb5bf3235155a462752da9e500e4d2` de `develop`. La calificación corresponde a las correcciones de interfaz y navegación de la Fase 08.

[Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.3) · [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46453214708) · [Quality Gate](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.3/quality-gate-08.json)

| Plataforma | Pruebas integrales | Casos preventivos | Líneas | Ramas |
| --- | --- | --- | --- | --- |
| windows-2022 | 1736 | 150 | 90,62 % | 78,66 % |
| ubuntu-22.04 | 1736 | 150 | 90,58 % | 78,65 % |

Las comprobaciones locales compararon las expresiones con las curvas de reconstrucción, DTFT y síntesis. También verificaron los límites de los núcleos, los índices de los registros y la recepción en el CAS. Las capturas se tomaron con Qt offscreen y escalado simulado. La matriz verificó instaladores y la actualización desde 2.0.0 y 2.6.2.

[Capturas](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.3/desktop-evidence-2.6.3.zip) · [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.3/SHA256SUMS-2.6.3.txt) · [Cobertura comparada con 2.6.2](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.3/coverage-attribution.json)

La revisión funcional de la Preview por el propietario precede al cierre de la fase. El canal Stable/LTS ofrece 2.0.0.
