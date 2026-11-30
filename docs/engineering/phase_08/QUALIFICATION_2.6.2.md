# Calificación de la 2.6.2 Preview

Windows y Linux aprobaron el candidato `fd4b72ce19e2d76b3eac2983a4caaa90a9eb3739` de `develop`. La calificación corresponde a las correcciones de interfaz y navegación de la Fase 08.

[Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.2) · [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46438606832) · [Quality Gate](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.2/quality-gate-08.json)

| Plataforma | Pruebas integrales | Casos preventivos | Líneas | Ramas |
| --- | --- | --- | --- | --- |
| windows-2022 | 1732 | 150 | 90,57 % | 78,63 % |
| ubuntu-22.04 | 1732 | 150 | 90,53 % | 78,61 % |

Las comprobaciones locales verificaron los botones en espacios compactos, la lectura libre del lugar de raíces, el dominio de las expresiones y la equivalencia de sus valores con las curvas. Las capturas se tomaron con Qt offscreen y escalado simulado. La matriz verificó instaladores y la actualización desde 2.0.0 y 2.6.1.

[Capturas](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.2/desktop-evidence-2.6.2.zip) · [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.2/SHA256SUMS-2.6.2.txt) · [Cobertura comparada con 2.6.1](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.2/coverage-attribution.json)

La comprobación de Sensibilidad del lazo detectó un cambio del título del informe en el candidato anterior. El candidato publicado conserva el título y verifica las nuevas expresiones de los canales. La matriz ejecuta primero los estudios de lazo e interpolación.

La revisión funcional de la Preview por el propietario precede al cierre de la fase. El canal Stable/LTS ofrece 2.0.0.
