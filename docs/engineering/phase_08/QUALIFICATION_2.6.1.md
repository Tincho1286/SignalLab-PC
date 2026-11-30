# Calificación de la 2.6.1 Preview

Windows y Linux aprobaron el candidato `8b1043417118b9f4fee1497454fe4eee71762ff5` de `develop`. La calificación corresponde a las correcciones de interfaz y navegación de la Fase 08.

[Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.1) · [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46344553178) · [Quality Gate](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.1/quality-gate-08.json)

| Plataforma | Pruebas integrales | Casos preventivos | Líneas | Ramas |
| --- | --- | --- | --- | --- |
| windows-2022 | 1729 | 150 | 90,54 % | 78,57 % |
| ubuntu-22.04 | 1729 | 150 | 90,50 % | 78,55 % |

La comprobación local incluyó 121 pruebas de escritorio y contratos y el recorrido de 121 formularios en dos perfiles de tamaño. Las capturas se tomaron con Qt offscreen y escalado simulado. La matriz verificó instaladores y la actualización desde 2.0.0 y 2.6.0.

[Capturas](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.1/desktop-evidence-2.6.1.zip) · [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.1/SHA256SUMS-2.6.1.txt) · [Cobertura comparada con 2.6.0](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.1/coverage-attribution.json)

Una primera ejecución de la 2.6.1 se canceló después de detectar que Cascada multitasa dejaba su figura fuera de la barra de resultados. Las herramientas con formularios propios pasaron a usar esa barra compartida.

El candidato anterior falló dos veces en Linux al esperar la sugerencia de período de Fourier. La versión publicada obtiene los períodos de tonos elementales con el mismo motor algebraico al editar la fórmula. La matriz comprueba primero los flujos de escritorio y se detiene ante un error. La validación aprobada ejecutó las mismas familias completas de pruebas.

En otra ejecución, la prueba de recursos de Windows detectó un bloqueo de la carpeta temporal al cancelar el CAS. El candidato final elimina esa dependencia del directorio de ejecución y reintenta la limpieza ante bloqueos transitorios. Se comprobó el bloqueo real y la cancelación en Windows antes del nuevo empaquetado.

La auditoría de los perfiles de escritorio detectó que la prueba de canal intentaba eliminar una carpeta antes de que la aplicación terminara de cancelar un guardado de recuperación. Los perfiles comparten ahora el cierre asistido por el bucle de eventos de Qt. Se verificó un guardado activo y se ejecutaron seis perfiles en Windows antes de iniciar la matriz del candidato final.

La revisión funcional de la Preview por el propietario precede al cierre de la fase. El canal Stable/LTS ofrece 2.0.0.
