# Calificación y entrega de 2.6.0 Preview

La matriz acumulativa aprobó el candidato `16a92bdd770fd2960d4d0e8e495dca816f70c2cb` de `develop`. Los cuatro paquetes, los inventarios nativos y las sumas de integridad corresponden a ese SHA.

[Descargas](https://github.com/Tincho1286/SignalLab-PC/releases/tag/v2.6.0) · [Matriz de validación](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46316916353) · [Quality Gate](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.0/quality-gate-08.json) · [SHA-256](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.0/SHA256SUMS-2.6.0.txt)

## Resultado por plataforma

| Plataforma | Pruebas integrales | Casos preventivos | Líneas | Ramas |
| --- | --- | --- | --- | --- |
| windows-2022 | 1725 | 150 | 90,57 % | 78,60 % |
| ubuntu-22.04 | 1725 | 150 | 90,53 % | 78,58 % |

Los componentes críticos de Fase 08 cumplieron 90 % de líneas y 85 % de ramas en cada plataforma. Los diez demostradores se verificaron sin Qt. Las pruebas de paridad abarcan el intercambio de modelos, la ejecución y la reapertura de resultados persistidos.

## Comparación con 2.5.1

Se compararon los mismos archivos y se tradujeron los números de línea en los tramos de texto idénticos de los archivos editados. Las ramas se emparejaron por origen y destino. Los caminos reescritos se cuentan aparte de las rutas históricas que dejaron de observarse.

| Plataforma | Líneas antes cubiertas sin ejecución | Ramas antes cubiertas sin ejecución | Líneas nuevas o reescritas sin ejecución | Ramas nuevas o reescritas sin ejecución |
| --- | --- | --- | --- | --- |
| windows-2022 | 1 | 0 | 490 | 430 |
| ubuntu-22.04 | 1 | 1 | 490 | 430 |

[Comparación detallada](https://github.com/Tincho1286/SignalLab-PC/releases/download/v2.6.0/coverage-attribution.json)

En Linux quedó sin observar la abreviación del coeficiente −1 del editor. Una prueba dirigida confirmó las expresiones de s y z. También quedó sin observar el antiguo accesor de referencias de entrada. El recorrido de simulación obtiene la procedencia de la captura de datos del cálculo y pasó una prueba dirigida por canal.

## Recursos y cancelación

| Plataforma | Operación más larga | Mayor RSS de los perfiles | Mayor reserva estimada | Cancelación medida |
| --- | --- | --- | --- | --- |
| windows-2022 | 1.76 s | 135 MiB | 30.4 MiB | 1.48 ms |
| ubuntu-22.04 | 2.18 s | 143 MiB | 30.4 MiB | 0.48 ms |

La memoria reservada es una estimación. El ensayo de cancelación comprueba el descarte de la cascada, el rechazo por presupuesto y una ejecución posterior. La navegación automatizada usa el backend offscreen. La revisión local a 100 % y 200 % utilizó escalas de Qt simuladas.

## Incidencias durante la calificación

La primera ejecución detectó un título de Biblioteca fuera del límite y una sugerencia de período que dependía del temporizador para un tren de impulsos literal. El título se abrevió y el formulario muestra el entero declarado al editar la fórmula. Se conservaron las pruebas que detectaron ambos problemas. [Primera matriz](https://github.com/Tincho1286/SignalLab-PC/actions/runs/46311582447)

La suite de Linux del primer candidato tardó más de 41 minutos y el empaquetado quedó interrumpido por el límite del trabajo. La matriz final dispuso de 65 minutos en Linux y 80 en Windows. Los presupuestos por operación y los umbrales de prueba se conservaron.

## Distribución y aceptación

Se verificaron la instalación y la actualización desde 2.0.0 y desde 2.5.1 en entornos aislados de Windows y Linux. Las pruebas comprueban la conservación de una sesión histórica y el rechazo de una descarga alterada. GitHub sirve los cuatro paquetes y el manifiesto firmado. El actualizador reconoce 2.6.0 en Preview y 2.0.0 en Stable/LTS.

La fase queda pendiente de aceptación funcional del propietario. El candidato público proviene de `develop`. La integración en `main` depende de esa revisión.

[Recorridos de aceptación](../../releases/v2.6.0.md#para-revisar-la-preview) · [Demostradores](DEMONSTRATORS.md) · [Referencias y alcance](REFERENCE_ASSESSMENT.md)
