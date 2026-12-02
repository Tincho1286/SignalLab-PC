# Calificación de SignalLab PC 2.7.0 Preview

La matriz acumulativa aprobó el candidato `f7e0780122b6ad7b0a85b6d314bd4e20737111b1` de `develop` sobre Windows Server 2022 y Ubuntu 22.04. La referencia fue 2.6.3 Preview, aceptada al cerrar Fase 08. [Matriz del candidato](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46784236965) · [Referencia de Fase 08](../phase_08/QUALIFICATION_2.6.3.md)

## Dictámenes de la entrega

| Área | Dictamen y evidencia |
| --- | --- |
| Integración arquitectónica | Aprobada. Los recorridos integrados comparten contratos y servicios de aplicación entre escritorio, Python y CLI. La prueba headless de control compara huellas, topología y relojes con los resultados de escritorio. [Contratos](SCIENTIFIC_CONTRACTS.md) · [Demostrador I](DEMONSTRATORS.md#i--equivalencia-entre-escritorio-python-y-cli) |
| Calidad científica | Aprobada. Los demostradores A–J contrastan resultados con referencias independientes e incluyen tolerancias explícitas. Las pruebas acumulativas y preventivas acreditan las regresiones de fases anteriores en los dos sistemas. [Demostradores](DEMONSTRATORS.md) |
| Interoperabilidad | Aprobada para los contratos publicados. Los portables ejecutaron flujos, intercambio de señales y ejemplos de Biblioteca. Los casos dirigidos verifican los vínculos y las condiciones al pasar datos entre RF, Fourier, comunicaciones, métodos numéricos, CAS y DSP embebido. [Contratos](SCIENTIFIC_CONTRACTS.md) · [Formatos](../../file-formats.md) |
| Reproducibilidad | Aprobada. Los recibos registran definiciones, parámetros, fuentes y resultados. Las pruebas reabren un proyecto, repiten flujos y regeneran informes. El notebook se ejecuta con Python sin Qt. [Flujos](PROJECT_WORKFLOWS.md) · [Proyecto multidisciplinario](MULTIDISCIPLINARY_PROJECT.md) · [Informes y notebook](SCIENTIFIC_REPORTS.md) |
| Experiencia de usuario | Pruebas funcionales automatizadas aprobadas. Los casos recorridos incluyen F1, Biblioteca, selección de entradas, ejecución en segundo plano y reutilización desde Resultados. La aceptación en equipos del propietario queda pendiente. [Guía de aceptación](FUNCTIONAL_ACCEPTANCE.md) |
| Persistencia y recuperación | Aprobadas. Los casos verifican reapertura de JSON y SLPROJ, formatos históricos, cancelación atómica, rechazo de archivos alterados y reanudación nativa sin repetir las corridas confirmadas. [Campañas](PROJECT_CAMPAIGNS.md) · [Perfiles](RESOURCE_PROFILES.md) |
| Calidad técnica | Aprobada. Las fuentes y la suite coinciden entre plataformas. Pasaron los umbrales de cobertura, procedencia de las ruedas oficiales y perfiles de recursos. [Revisión de seguridad](SECURITY_REVIEW.md) |
| Distribución | Aprobada. GitHub publicó los paquetes e informes con sus hashes verificados. El actualizador verificó la firma y seleccionó 2.7.0 Preview para ambos instaladores. [Guía de publicación](../../development/releases.md) |

## Pruebas y cobertura

| Plataforma | Pruebas | Casos preventivos | Líneas | Ramas |
| --- | ---: | ---: | ---: | ---: |
| Windows | 1842 | 150 | 90,68 % | 79,09 % |
| Linux | 1842 | 150 | 90,65 % | 79,08 % |

Los componentes críticos cumplieron sus umbrales. Entre los once designados para Fase 09, los mínimos fueron 93,22 % de líneas y 85,37 % de ramas en ambos sistemas. El control combinado de recuperación nativa pasó con 51/51 líneas y 12/12 ramas. Frente a 2.6.3, la cobertura global ganó 0,064 puntos de líneas y 0,431 de ramas en Windows, y 0,066 y 0,429 puntos en Linux.

En ambos sistemas dejaron de observarse dos líneas y una rama históricamente cubiertas en `toolbox.py`, en la presentación genérica de un resultado como JSON. Esta ruta sigue disponible. La suite ejercita las presentaciones específicas de los resultados integrados. El desglose identifica la rama `1590 → 1591` y distingue código conservado y código editado. [Comparación de cobertura](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.0/coverage-attribution.json)

## Rendimiento y límites

| Perfil máximo probado | Windows · tiempo y RSS | Linux · tiempo y RSS |
| --- | ---: | ---: |
| Proyecto integrado, 4096 bits y 32.841 muestras de forma de onda | 2,038 s y 211,58 MiB | 1,920 s y 220,36 MiB |
| Recuperación de campaña, 128 réplicas de 4096 muestras | 0,139 s y 104,63 MiB | 0,067 s y 112,32 MiB |
| Cancelación del flujo después de la solicitud | 0,155 ms | 0,122 ms |

La cancelación conservó el archivo previo y permitió repetir el flujo. La reserva estimada del perfil de proyecto fue de 20,40 MiB. El tamaño de SLPROJ fue de 3,35 MB frente a 19,15–19,97 MB de JSON para el mismo recorrido, según la plataforma. Las cifras caracterizan los perfiles documentados con un hilo. [Perfiles y condiciones](RESOURCE_PROFILES.md)

El arranque del escritorio pasó de 0,325 a 0,545 s en Windows y de 0,328 a 0,585 s en Linux. La mediana de navegación pasó de 25,52 a 16,50 ms y de 7,59 a 7,00 ms, respectivamente. Esas mediciones se realizaron con Qt offscreen. El costo adicional de arranque queda registrado para el seguimiento de rendimiento. [Mediciones y límites](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.0/quality-gate-09.json)

## Seguridad y actualización

Los portables ejecutados en CI identificaron CPython 3.14.10, Qt 6.12.1 y OpenSSL 4.0.3 en `cryptography`. Los inventarios identifican las ruedas de QtCore y Shiboken. Linux incluyó además `libssl.so.3` y `libcrypto.so.3` provenientes de `libssl3` de Ubuntu, versión `3.0.2-0ubuntu1.30`. MAT conserva el alcance aprobado para archivos de confianza. La firma Ed25519 corresponde al manifiesto del actualizador. La confianza del sistema operativo mantiene su seguimiento independiente de E-04. [Seguridad de entradas y dependencias](SECURITY_REVIEW.md)

Las pruebas de actualización en sitio desde 2.0.0 Stable/LTS y 2.6.3 Preview verificaron la integridad del instalador, la conservación de la sesión y el rechazo de descargas alteradas en Windows y Linux. Linux comprobó también el actualizador empaquetado en Fedora. [Certificados y firma](../../development/signing.md) · [Procedencia de los paquetes](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.0/verified-build.json)

## Riesgos y deuda técnica

| Seguimiento | Condición actual |
| --- | --- |
| E-02 · MAT | La importación sigue limitada a archivos confiables. El inventario identifica la biblioteca HDF5 incluida y permite reevaluar su sustitución cuando haya ruedas compatibles. [Revisión](SECURITY_REVIEW.md) |
| E-03 · Recursos | La admisión usa reservas estimadas y la cancelación es cooperativa. Los valores de memoria y tiempo se limitan a los perfiles probados. [Perfiles](RESOURCE_PROFILES.md) |
| E-04 · Distribución | La confianza en el ejecutable a nivel del sistema operativo conserva su seguimiento propio. La comprobación del actualizador acredita la firma del manifiesto y los hashes de los instaladores. [Política de canales](../RELEASE_POLICY.md#stablelts-y-preview) |
| Rendimiento | Seguir el costo adicional de arranque observado respecto de 2.6.3 junto con la latencia de navegación y el uso de memoria. [Comparación en el informe de calificación](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.0/quality-gate-09.json) |

## Evidencia pública

La publicación `v2.7.0` de GitHub, identificador `465739722`, apunta a `f7e0780122b6ad7b0a85b6d314bd4e20737111b1` y ofrece 19 adjuntos públicos. Se cotejaron sus SHA-256 y tamaños con los archivos verificados. El cliente consultó las descargas y seleccionó 2.7.0 Preview para Windows x64 y Linux x86_64. Stable/LTS ofreció 2.0.0 y conservó los hashes, identificadores y tamaños de sus 14 adjuntos. La referencia de `main` se verificó en `519acb64666ee699d93d60e285737c76bd0d60bc`. [Publicación](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.7.0) · [Integridad](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.0/SHA256SUMS-2.7.0.txt) · [Manifiesto](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.7.0/SignalLab-updates.json)

La aceptación funcional corresponde al propietario. [Guía de aceptación](FUNCTIONAL_ACCEPTANCE.md)
