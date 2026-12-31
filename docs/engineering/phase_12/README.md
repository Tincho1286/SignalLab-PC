# Fase 12 · Final Engineering Consolidation & Qualification

## Cierre de la Fase 12

La publicación de **3.0.0 Stable** el 31 de diciembre de 2026 cierra la fase y el mantenimiento de 2.0.x. Ambas versiones aprobaron el Quality Gate 12 y las cinco revisiones. Las pruebas de instalación conservaron la sesión y rechazaron descargas alteradas en Windows y Linux. Se comprobó el paso de RC2 a RC3 en Preview y de RC3 a 3.0.0 en Stable.

| Versión | Commit | Pruebas por sistema | Líneas en Windows | Líneas en Linux |
| --- | --- | ---: | ---: | ---: |
| [RC3](../../releases/v3.0.0-rc.3.md) | `60ab600d` | 3.785 | 101.366 / 104.328 (97,16 %) | 101.344 / 104.328 (97,14 %) |
| [3.0.0](../../releases/v3.0.0.md) | `d1e6fd2c` | 3.785 | 101.369 / 104.328 (97,16 %) | 101.343 / 104.328 (97,14 %) |

[RC3 · Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/52878496737) · [RC3 · Informe](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.3/quality-gate-12.json) · [3.0.0 · Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/52885749691) · [3.0.0 · Informe](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0/quality-gate-12.json)

## Requisito de publicación desde RC3

RC3 y 3.0.0 Stable requieren **al menos el 95 % de las líneas globales cubiertas en cada plataforma**. Se comparan los recuentos exactos de Windows y Linux sobre el mismo SHA, con idéntico inventario y conjunto de pruebas. Ramas, funciones y archivos críticos se siguen midiendo para orientar las mejoras. Se mantienen los controles acumulativos, las cinco revisiones y la comprobación de los instaladores.

## Objetivo histórico de RC2

Para publicar `3.0.0-rc.2` en Preview se exige **al menos 90 % de cobertura global de ramas en Windows y en Linux**, con el mismo SHA, inventario y conjunto de pruebas. Se mantiene el mínimo del 90 % de líneas en cada sistema. El Quality Gate y el publicador verifican los recuentos exactos por plataforma. Una cifra redondeada a 90 % o el promedio de los dos sistemas no alcanza.

Con el inventario de RC1, el objetivo equivale a cubrir 33.707 de 37.452 ramas. Desde esa medición faltaban 1.918 en Windows y 1.919 en Linux. El umbral se recalcula con el inventario del nuevo candidato.

### Resultado de RC2

El candidato `b985e3ab1723632baab141adf7746f8710dab836` aprobó 3.557 pruebas por plataforma. Windows cubrió 34.021 de 37.658 ramas (90,34 %) y Linux cubrió 34.017 (90,33 %). La cobertura de líneas fue del 95,85 % y el 95,82 %, respectivamente. El Quality Gate 12 aprobó ambas plataformas y las cinco revisiones. La instalación desde RC1 requiere una transición manual por el cambio de clave de firma. [Notas y transición](../../releases/v3.0.0-rc.2.md) · [Matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/52541158724) · [Informe de calificación](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.2/quality-gate-12.json)

### Continuidad del trabajo en main

El corte de trabajo `74e32da` reúne el código y las pruebas previas a RC2. La estimación es de **33.192 ramas cubiertas sobre 37.646 (88,17 %)** en cada plataforma. Para llegar a 33.882 faltan **690 ramas por plataforma**. El [inventario por archivo](evidence/rc2-branch-inventory.json) identifica las 4.454 ramas pendientes de comprobación en cada sistema. El [registro de pruebas](BRANCH_TRACING.md) documenta los casos, resultados y comandos.

La estimación cruza la matriz de RC1 con las pruebas dirigidas de Windows. Para los archivos modificados se trasladaron los recorridos cuyos extremos coinciden en el código actual. La proyección de Linux usa la misma evidencia local. La medición oficial exige ejecutar ambas plataformas sobre el mismo candidato limpio.

1. Partí de `main` y comprobá la revisión con `git status --short --branch` y `git rev-parse HEAD`. Consultá los [paquetes de trabajo](#paquetes-de-trabajo-y-dependencias) y la [auditoría complementaria](AUDIT.md).
2. Usá CPython 3.14.10 y un entorno virtual. Instalá las dependencias con `python -m pip install -r requirements-lock.txt -r requirements-quality.txt -r requirements-engineering.txt`.
3. Para priorizar los casos, leé `pending_by_source` en el inventario. Cada par indica línea de origen y destino. Un destino negativo representa una salida de función. Contrastá los casos con la versión actual antes de agregar pruebas. Entre las áreas pendientes están Fourier periódico, escalas verticales, SDR y navegación. El inventario es suficiente para retomar la selección sin los archivos locales de cobertura.
4. Para reproducir un lote de Windows, usá las variables de entorno del [registro de pruebas](BRANCH_TRACING.md). Los cálculos en hilos de Qt requieren el trazador de `tools/check_engineering_baseline.py`. Al preparar el candidato, ejecutá la matriz completa una vez y aplicá los [criterios de calificación](#criterios-de-calificación) y el [protocolo del candidato](#evaluar-el-candidato).

La [RC3](../../releases/v3.0.0-rc.3.md) permite la actualización de la edición instalada de RC2 a [3.0.0 Stable](../../releases/v3.0.0.md).

La calificación de RC2 incluye las pruebas acumulativas, las cinco revisiones y la verificación de los paquetes.

## Primera candidata a 3.0

Para la primera candidata en Preview el propietario autorizó un umbral del 90 % de cobertura global de líneas en cada plataforma. Esta decisión sustituye el requisito anterior de ramas para `3.0.0-rc.1`. La comparación usa los recuentos enteros de Windows y Linux por separado. Ambos informes deben corresponder al mismo commit limpio, inventario y conjunto de pruebas aprobadas. El publicador vuelve a comprobar los recuentos antes de admitir los paquetes. [Notas y guía de aceptación](../../releases/v3.0.0-rc.1.md)

Siguen vigentes las comprobaciones acumulativas, las cinco revisiones con evidencia, la integridad de los paquetes y la firma del manifiesto. El informe de RC1 conserva sus objetivos históricos. La primera candidata no cierra la Fase 12 ni reemplaza la distribución LTS.

### Evidencia de RC1

El candidato `5f0b404f83e00676095c13f418347ac182ed5e01` aprobó 3206 pruebas integrales y tres pruebas adicionales por plataforma. La matriz verificó los instaladores y portables en Windows y Linux. La aplicación de escritorio se probó con Qt fuera de pantalla. La aceptación del propietario y el ensayo físico de SDR siguen pendientes.

| Plataforma | Líneas | Ramas | Funciones |
| --- | ---: | ---: | ---: |
| Windows | 96786/103558 (93,46 %) | 31789/37452 (84,88 %) | 9417/10388 (90,65 %) |
| Linux | 96763/103558 (93,44 %) | 31788/37452 (84,88 %) | 9426/10388 (90,74 %) |

[Matriz de RC1](https://github.com/Tincho1286/SignalLab-PC/actions/runs/51990995005) · [Informe de calificación](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/quality-gate-12.json) · [Notas de RC1](../../releases/v3.0.0-rc.1.md)

El control acumulativo de RF rechazó la primera medición por 220 de 249 líneas. Las tres pruebas adicionales verificaron el barrido de adaptación de impedancia, el ruido por etapas y la sensibilidad de Bessel. La unión de ambos conjuntos cubrió 234 de 249 líneas y 110 de 120 ramas en cada sistema. La tabla anterior conserva los recuentos de la suite integral. [Linux](https://github.com/Tincho1286/SignalLab-PC/actions/runs/51997168602) · [Windows](https://github.com/Tincho1286/SignalLab-PC/actions/runs/51997527100) · [Datos de cobertura](https://github.com/Tincho1286/SignalLab-PC/releases/download/v3.0.0-rc.1/rf-evidence.zip)

La prueba de Fourier con impulsos en los extremos excedía su plazo en Linux. El motor ahora integra cada armónico sobre su intervalo y conserva los valores en resonancia. Una prueba adicional compara la expresión recuperada desde el CAS con la cuadratura independiente de dos tramos y el aporte de ambos impulsos.

Para las instalaciones existentes, el actualizador de 2.9.10 selecciona 2.9.11. La transición incorpora el orden de los candidatos. Se verificó la selección de ambos instaladores firmados desde cada versión del actualizador. [Transición](../../releases/v2.9.11.md) · [Matriz de transición](https://github.com/Tincho1286/SignalLab-PC/actions/runs/51958051804)

[Guía de canales, comparación de sistemas y espectrogramas](CHANNELS.md) · [Evidencias de la auditoría complementaria](AUDIT.md)

[Diagnóstico de Windows sobre d038042](DIAGNOSTICO_WINDOWS_D038042.md) · [Medición anterior sobre d778ecd](DIAGNOSTICO_WINDOWS_D778ECD.md)

[Comprobaciones del ejecutable y de la instalación](DIAGNOSTIC_CONTRACT.md)

[CAS · Ecuaciones e integrales especiales](CAS_VERIFICATION.md)

**Versión objetivo 3.0.0 Stable. Fase en ejecución en `main`.** La línea base incorpora la Fase 11, cerrada con 2.9.10 Preview. La calificación comprende la plataforma científica, la documentación pública y la distribución. [Línea base y matriz de consolidación](BASELINE.md) · [Compatibilidad y persistencia](PERSISTENCE.md) · [Rendimiento y recursos](PERFORMANCE.md) · [Revisión de muestreo](SAMPLING.md) · [Auditoría de la Biblioteca](LIBRARY.md) · [Interoperabilidad](INTEROPERABILITY.md) · [Recepción y Flujos en vivo](STREAMING.md) · [Roadmap](../ROADMAP.md#fase-12--consolidación-y-calificación-definitiva) · [Fase 11](../phase_11/README.md)

Cada fase resuelve sus defectos y deuda o eleva una excepción explícita. La revisión definitiva reevaluará la deuda y los riesgos residuales con evidencia vigente. Su alcance se centra en arquitectura, calidad científica, recursos, seguridad, datos, distribución y mantenimiento del producto resultante.

## Paquetes de trabajo y dependencias

El [registro de auditoría complementaria](AUDIT.md) amplía los criterios de cierre de estos paquetes e incorpora los ensayos multicanal y de registros extensos.

| Paquete | Resultado de calificación |
| --- | --- |
| WP00 · Auditoría y línea base | Inventarios actuales y matriz de componentes, riesgos y evidencia. |
| WP01 · Arquitectura | Contratos, fronteras y motores compartidos entre escritorio, Python y CLI. |
| WP02 · Motores matemáticos | Oráculos independientes, casos límite, precisión y convenciones. [Laplace y Z](TRANSFORMS.md) |
| WP03 · Álgebra y CAS | Exactitud, dominio, condiciones, aproximaciones y reutilización. |
| WP04 · Cobertura y robustez | Medición reproducible de líneas, ramas y funciones en el mismo SHA. |
| WP05 · Herramientas | Recorridos, variantes, resultados, gráficos, exportación y recuperación. |
| WP06 · Plataforma | Integración entre resultados, herramientas, CAS, Biblioteca, proyectos y Flujos. |
| WP07 · Flujos, SDR e instrumentación | Validación de flujos finitos y en vivo y expedientes físicos separados. |
| WP08 · Rendimiento y recursos | Mediciones de latencia, memoria, carga prolongada, recuperación y cancelación. |
| WP09 · Seguridad y mantenimiento | Dependencias nativas, SBOM, entradas externas y riesgos residuales. |
| WP10 · Biblioteca | Revisión de guías, controles, pasos, errores frecuentes, imágenes y ejemplos. |
| WP11 · Repositorio | Organización pública, navegación e historial reproducible. |
| WP12 · README público | Presentación en español e inglés, capacidades, descargas, arquitectura y primeros pasos con capturas reales. |
| WP13 · Manuales | Guías de usuario, disciplinas, CAS, Flujos, instalación y desarrollo, referencia científica y tutoriales. |
| WP14 · Sistema visual | Diagramas, gráficos, convenciones y recursos reproducibles. |
| WP15 · Portal documental | Índice central, navegación, búsqueda y enlaces comprobados. |
| WP16 · Colaboración | Políticas de contribución, seguridad y reporte de problemas. |
| WP17 · Compatibilidad | Proyectos históricos, atomicidad, recuperación, migraciones y formatos de intercambio. |
| WP18 · Distribución | Instaladores y portables, manifiestos, integridad, actualización y procedencia. |
| WP19 · Quality Gate 12 | Validación acumulativa en Windows y Linux sobre el mismo SHA. |
| WP20 · Dictámenes | Evaluaciones independientes técnica, científica, de distribución, documental y estratégica. |
| WP21 · Candidato y aceptación | RC calificado en Preview y protocolo de validación del propietario. |
| WP22 · Publicación estable | 3.0.0 aprobada por el propietario y verificada en sus canales de distribución. |
| WP23 · Cierre del roadmap | Expediente definitivo, deuda residual y plan de mantenimiento. |

Los paquetes de arquitectura, ciencia, recursos, seguridad, escritorio y datos pueden preparar su calificación tras fijar la línea base. Los resultados que dependan de un contrato o perfil se cierran con la versión calificada de ese insumo.

## Criterios de calificación

| Métrica | Umbral mínimo |
| --- | ---: |
| Líneas globales en cada sistema | 95 % |
| Pruebas obligatorias aprobadas | 100 % |

Fijar el universo, funciones, componentes críticos, denominadores, exclusiones justificadas y protocolo de reconciliación entre sistemas antes de medir. Cada función instrumentada requiere entradas que ejecuten su comportamiento y pruebas con resultados observables. Conservar los denominadores, exclusiones y criterios durante la calificación. La cobertura complementa la validación independiente de la exactitud científica.

La suite conserva las pruebas unitarias, de integración, de extremo a extremo, de propiedades y diferenciales. Incluye mutación cuando aporte evidencia, fuzz seguro, casos de error, recuperación y estrés prolongado. La calificación comprueba arquitectura, mantenibilidad, seguridad y dependencias, rendimiento, memoria, integridad, compatibilidad, interoperabilidad, instrucciones reproducibles y distribución. [Protocolo y criterios acumulativos](../VALIDATION_MATRIX.md#calificación-de-fase-12)

## Riesgos y definición de terminado

Los riesgos principales son una cobertura aparente por cambios de medición, diferencias científicas entre plataformas, persistencia incompatible y paquetes o actualizaciones con procedencia incompleta. Controlarlos con el inventario fijado, comparaciones por plataforma, oráculos independientes, fixtures históricos y comprobantes de distribución del mismo SHA.

El cierre requiere que el mismo candidato en Windows y Linux alcance el 95 % de líneas en cada plataforma, la suite obligatoria y el Quality Gate 12. También requiere los cinco dictámenes favorables, la validación del candidato por el propietario y una publicación estable aprobada y verificada. El canal Preview admite candidatos `3.0.0-rc.N` después de aprobar el Quality Gate. Con la publicación de 3.0.0 termina el mantenimiento de 2.0.x. [Política de entregas](../RELEASE_POLICY.md)

## Instalación y recuperación en Linux

La prueba de transición recorre 2.9.10, los candidatos 3.0.0-rc.1, rc.9 y rc.10 y la versión final en un directorio temporal. El instalador compara la versión completa del recibo con la del directorio. Antes se descartaban los sufijos de candidato al reconocer las carpetas administradas, lo que impedía actualizar o quitar un RC. Al reinstalar se cotejan también los archivos auxiliares. Una versión incompleta o alterada detiene la operación.

Si falla la activación, la recuperación del recibo y del enlace de respaldo se ejecuta aunque falle la restauración del acceso del escritorio. Las pruebas cubren el reintento, el rechazo de retrocesos y la conservación de archivos ajenos.

En Windows, las 22 pruebas de `test_linux_upgrade` utilizan archivos temporales reales y simulan las operaciones de enlaces POSIX. La medición local de `linux_installation.py` registró 235 de 235 líneas y 112 de 112 ramas. También aprobaron 17 pruebas de política de versiones y del Quality Gate. Para reproducir el lote desde la raíz del proyecto se puede ejecutar el siguiente comando.

```text
python -B -m unittest discover -s tests -p test_linux_upgrade.py
```

En Linux el mismo lote usa enlaces nativos. Sigue pendiente su ejecución en ese sistema, junto con el ensayo de los paquetes reales sobre el candidato común. Esta medición parcial no actualiza la cobertura integral.

## Evaluar el candidato

Para reproducir la calificación de RC1 se conservan los informes originales y los complementos de RF en carpetas separadas. El verificador `a5495c6` admite la opción `--rf-supplement` con un directorio por plataforma, cada uno con `rf-coverage.json` y `rf-evidence.json`. La revisión del código ejecutable debe coincidir con el SHA de los paquetes. La comparación verifica los identificadores de las pruebas, las huellas, las líneas y las ramas sin modificar las mediciones integrales.

La opción `phase_12` del workflow **Mathematics** reúne los controles acumulativos, la cobertura de líneas, ramas y funciones y la evidencia de empaquetado y actualización de Windows y Linux. Se ejecuta desde `main` con un candidato Preview `3.0.0-rc.N` o la versión Stable `3.0.0`. La matriz comprueba la actualización de RC2 a RC3 y de RC3 a 3.0.0. La matriz ensayó RC1 desde 2.9.10 Preview y RC2 desde RC1. La detección automática de RC1 requiere primero 2.9.11. Para RC2 se verifica la [instalación manual](../../development/signing.md#transición-manual-a-rc2).

El workflow emite el informe técnico. Para completar el Quality Gate, reuní sus artefactos `engineering-*` en un directorio y prepará un expediente JSON de las cinco revisiones. El expediente declara `schema: 1`, `commit` con el SHA completo, `version` con la versión del candidato y `checks` con `security`, `persistence`, `library`, `public_documentation` y `documented_examples`. Cada revisión aprobada indica `passed: true` y una lista `evidence` con la ruta relativa `path` y la huella `sha256` de cada archivo que respalda el dictamen.

Desde el checkout limpio del candidato, con la versión de Python fijada por el proyecto, ejecutá:

```console
python -B -X utf8 tools/check_quality_gate_12.py --input matriz --output quality-gate --candidate SHA_COMPLETO --version 3.0.0-rc.3 --review expediente/revisiones.json
```

`quality-gate-12.json` conserva las comprobaciones y el SHA evaluado. `quality-gate-12.md` resume el dictamen. Las pruebas con hardware físico y la aceptación funcional del propietario requieren evidencia propia.
