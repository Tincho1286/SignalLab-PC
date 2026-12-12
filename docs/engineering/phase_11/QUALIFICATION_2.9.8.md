# Calificación de 2.9.8 Preview

Candidato `64306ea20c5f20b8f5fc50a7dcb8ec500a4ecbf9`. [Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.9.8) · [Matriz Windows/Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48983103279).

| Plataforma | Pruebas | Líneas | Ramas | Arranque (s) | Pico al arrancar (MiB) | Primera apertura (ms) | Reapertura (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows | 2465 | 91,91 % | 81,36 % | 0,53 | 290,34 | 265,30 | 21,96 |
| Linux | 2465 | 91,89 % | 81,35 % | 0,68 | 317,97 | 233,81 | 27,05 |

La matriz comprobó los instaladores, los portables y la actualización desde 2.9.7 Preview y 2.0.0 LTS. El manifiesto firmado coincide con las descargas públicas de Preview.

Cada perfil de escritorio verificó la creación bajo demanda y la reutilización del formulario en las 125 herramientas. Los tiempos de apertura y reapertura son medianas. Los perfiles de la matriz usan Qt offscreen.

El recorrido de escritorio nativo en Windows al 85 % y al 100 % comprobó diez herramientas de primera apertura, cuatro temas y la recuperación de un flujo maximizado después de minimizarlo. El muestreo de la ventana durante la navegación no detectó superficies blancas ni ventanas auxiliares en ese recorrido. [Evidencia nativa](evidence/2.9.8/windows-native-navigation.json).

[Controles del candidato](evidence/2.9.8/quality-gate-11.md) · [Procedencia](evidence/2.9.8/verified-build.json) · [SHA-256](evidence/2.9.8/SHA256SUMS-2.9.8.txt).
