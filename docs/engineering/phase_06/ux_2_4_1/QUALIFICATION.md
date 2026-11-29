# Calificación y publicación de la 2.4.1 Preview

El candidato `05ae5e238908b9bfba948a27f8123835b4d01104` aprobó la matriz acumulada en ambos sistemas y quedó publicado en Preview. [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46206399723) · [Publicación](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.4.1) · [Quality Gate completo](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.4.1/quality-gate-06.json)

| Plataforma | Pruebas integrales | Casos preventivos | Líneas globales | Ramas globales |
| --- | ---: | ---: | ---: | ---: |
| Windows Server 2022 | 1518 | 150 | 90.30% | 78.43% |
| Ubuntu 22.04 | 1518 | 150 | 90.25% | 78.42% |

Los paquetes de Windows y Linux incluyen la ayuda y los ejemplos. En ambos sistemas el instalador actualizó desde la LTS, conservó la sesión y rechazó una descarga alterada. La comprobación del portable de Linux en Fedora 44 también confirmó la conexión del actualizador. El inventario nativo y el SBOM identifican los portables mediante SHA-256.

La verificación pública comprobó el manifiesto firmado, la disponibilidad de los adjuntos y sus sumas. El canal Preview entrega 2.4.1 y Stable/LTS entrega 2.0.0. El propietario probó la Preview y aprobó su aceptación funcional. [Recepción de la versión](evidence/publication.json) · [Construcción](evidence/verified-build.json) · [Decisión de aceptación](../DECISION_LOG.md#aceptación-de-241)

## Recorrido visual del candidato

[Editor](evidence/candidate/network-editor.png) · [Ayuda](evidence/candidate/network-help.png) · [Informe](evidence/candidate/network-result.png) · [Reflexión](evidence/candidate/line-reflection.png) · [VSWR](evidence/candidate/line-vswr.png) · [Carta de Smith](evidence/candidate/line-smith.png)

## Carga inicial de los formularios

El inventario compara los controles de entrada visibles al abrir cada herramienta y después de desplegar sus opciones. La línea base parte de 2.4.0 con las correcciones locales iniciales identificadas en la auditoría. [Auditoría inicial](UX_AUDIT.md)

| Herramienta | Línea base de auditoría | 2.4.1 | 2.4.1 con opciones desplegadas |
| --- | ---: | ---: | ---: |
| Líneas y adaptación | 10 | 9 | 10 |
| Enlace, ruido y dispositivos | 13 | 12 | 13 |
| Zoom FFT y Chirp-Z | 12 | 8 | 12 |
| Enlace digital | 19 | 13 | 19 |
| Barridos y comparación | 24 | 15 | 24 |
| Filtrado adaptativo | 13 | 12 | 13 |
| Monte Carlo | 9 | 8 | 15 |
| Bootstrap | 8 | 7 | 8 |

[Comparación del inventario](evidence/inventory-comparison.json)
