# Calificación de 2.9.9 Preview

Candidato `1f85dbdbcfc521cebcef22a0ed594ad562fba5d9`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.9) · [Matriz Windows/Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48990303312).

| Plataforma | Pruebas | Líneas | Ramas | Arranque (s) | Pico al arrancar (MiB) | Primera apertura (ms) | Reapertura (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows | 2474 | 91,94 % | 81,40 % | 0,49 | 290,38 | 235,45 | 27,75 |
| Linux | 2474 | 91,91 % | 81,39 % | 0,85 | 317,25 | 301,32 | 28,56 |

La matriz comprobó los instaladores, los portables y la actualización desde 2.9.8 Preview y 2.0.0 LTS. El manifiesto firmado coincide con las descargas públicas de Preview.

Cada perfil de escritorio verificó la creación bajo demanda y la reutilización del formulario en las 125 herramientas. Los tiempos de apertura y reapertura son medianas. Los perfiles de la matriz usan Qt offscreen.

El recorrido de escritorio nativo en Windows al 85 % y al 100 % comprobó diez herramientas de primera apertura, cuatro temas y la recuperación de un flujo maximizado después de minimizarlo. El muestreo de la ventana durante la navegación no detectó superficies blancas ni ventanas auxiliares en ese recorrido. [Evidencia nativa](evidence/2.9.9/windows-native-navigation.json).

[Controles del candidato](evidence/2.9.9/quality-gate-11.md) · [Procedencia](evidence/2.9.9/verified-build.json) · [SHA-256](evidence/2.9.9/SHA256SUMS-2.9.9.txt).
