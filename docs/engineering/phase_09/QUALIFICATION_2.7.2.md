# Calificación de SignalLab Engineering 2.7.2 Preview

La matriz acumulativa aprobó Windows y Linux en el mismo commit `e795446b37631c839e3d9216a78e7815d582d35c`. También aprobó la distribución, el salto de versión en sitio desde 2.7.1 Preview y 2.0.0 Stable/LTS, y el rechazo del instalador alterado. [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46929471976) · [Quality Gate](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.2/quality-gate-09.json) · [Comprobantes](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.2/verified-build.json)

| Plataforma | Pruebas integrales | Cobertura de líneas | Cobertura de ramas |
| --- | ---: | ---: | ---: |
| Windows x64 | 1869 | 90,56 % | 79,09 % |
| Linux x86_64 | 1869 | 90,52 % | 79,08 % |

La auditoría de recorridos abrió las 121 vistas del catálogo y comprobó 338 accesos disponibles en la configuración inicial. La revisión de la barra lateral corrigió el ancho del área visible con bordes y barras de desplazamiento verticales. Su regresión cubre márgenes asimétricos y ventanas bajas. La aceptación funcional y la verificación en escritorios reales siguen a cargo del propietario. [Guía de aceptación](ACCEPTANCE_2.7.2.md)

La publicación corresponde al canal Preview. Se verificaron los tamaños y SHA-256 de los 19 adjuntos y el manifiesto firmado de los dos instaladores por su enlace directo. La búsqueda automática del canal Preview seguía sin ofrecer 2.7.2 al cierre de la verificación. Los cuatro paquetes están disponibles desde la publicación. Stable/LTS continúa en 2.0.0. [Publicación](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.7.2) · [Sumas SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.2/SHA256SUMS-2.7.2.txt) · [Manifiesto](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.2/SignalLab-updates.json)
