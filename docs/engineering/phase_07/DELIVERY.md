# Entrega de SignalLab PC 2.5.0 Preview

SHA calificado `69043ebc5a0ef941d2384164ce1ab83913090f65` en `develop`.

Windows y Linux aprobaron la misma revisión. Se verificaron el portable, el instalador y su actualización en sitio desde 2.0.0 y 2.4.1, con preservación de una sesión histórica.

Cada plataforma aprobó 1.586 pruebas integrales, 150 casos preventivos y los siete demostradores ejecutados sin Qt. Se verificaron los inventarios nativos y los SBOM, la firma del manifiesto Preview y las sumas SHA-256 publicadas. El actualizador empaquetado también aprobó la prueba de conexión en Fedora.

| Plataforma | Líneas | Ramas | Casos de referencia de Fase 07 |
| --- | --- | --- | --- |
| windows-2022 | 90.26 % | 78.29 % | 40 |
| ubuntu-22.04 | 90.22 % | 78.27 % | 40 |

## Comparación con 2.4.1

| Plataforma | Δ líneas (pp) | Δ ramas (pp) | Líneas históricas que dejaron de ejecutarse | Ramas históricas que dejaron de ejecutarse |
| --- | --- | --- | --- | --- |
| windows-2022 | -0.041 | -0.142 | 0 | 0 |
| ubuntu-22.04 | -0.033 | -0.146 | 0 | 0 |

Se alinearon líneas fuente idénticas y ramas con ambos extremos comparables en el mismo archivo. La cobertura global conserva todos sus denominadores. La comparación separa los puntos que cambiaron de ejecución sobre código conservado del efecto del código nuevo o modificado.

## Rendimiento de los perfiles de Fase 07

| Plataforma | Ejecución más larga | Pico RSS numérico | Navegación mediana en Qt offscreen | Cancelación medida |
| --- | --- | --- | --- | --- |
| windows-2022 | 0.620 s | 105 MiB | 16 ms | 0.1 ms |
| ubuntu-22.04 | 1.088 s | 114 MiB | 8 ms | 0.3 ms |

[Matriz de GitHub Actions](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46267874533) · [Quality Gate](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.5.0/quality-gate-07.json) · [Procedencia](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.5.0/verified-build.json) · [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.5.0) · [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt)

La inspección posterior comprobó el manifiesto del actualizador Preview y la continuidad del canal Stable/LTS 2.0.0. La aceptación funcional del propietario permanece pendiente.
