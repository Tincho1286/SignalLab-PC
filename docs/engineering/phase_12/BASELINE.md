# Línea base de Fase 12

La revisión inicial de `main` es `70888ab1287fad9933d071562357310f7c82e344`. El candidato calificado de Fase 11 fue `fc82e6404cb778bd4eaca04dea4cb3571b52d995` (2.9.10 Preview). El diff entre ambos contiene únicamente documentación y evidencias. La distribución pública de mantenimiento parte de `v2.0.0`. [Candidato de Fase 11](../phase_11/QUALIFICATION_2.9.10.md) · [Matriz del candidato](https://github.com/Tincho1286/SignalLab-PC/actions/runs/48996138054)

## Datos observados

| Métrica de 2.9.10 Preview | Windows 2022 | Ubuntu 22.04 |
| --- | ---: | ---: |
| Pruebas integrales aprobadas | 2.481 | 2.481 |
| Líneas globales cubiertas | 87.647 / 95.274 (91,99 %) | 87.621 / 95.274 (91,97 %) |
| Ramas globales cubiertas | 27.586 / 33.868 (81,45 %) | 27.583 / 33.868 (81,44 %) |
| Líneas adicionales para 99 % con este denominador | 6.675 | 6.701 |
| Ramas adicionales para 99 % con este denominador | 5.944 | 5.947 |
| Funciones cubiertas | Sin medición | Sin medición |

Las diferencias de cobertura de plataforma se conservan. Para cuantificar las brechas, el número mínimo de unidades cubiertas se calcula redondeando hacia arriba el 99 % del denominador. Las cifras anteriores son históricas y deben actualizarse cuando cambie el código productivo. [Cobertura por plataforma](../phase_11/evidence/2.9.10/quality-gate-11.json) · [Conteos y artefactos](../phase_11/evidence/2.9.10/verified-build.json)

La primera corrida diagnóstica de Fase 12 en Windows midió también las funciones. El expediente conserva los resultados, el único fallo encontrado y la corrección focalizada, junto con las brechas para el 99 % en las seis métricas. [Diagnóstico de Windows](DIAGNOSTICO_WINDOWS_0549ED7.md)

El árbol inicial contiene 671 módulos Python bajo `signallab_pc/`, 239 archivos Python bajo `tests/` y 69 archivos JSON bajo `signallab_pc/assets/library/`. El inventario por función, herramienta, variante y guía requiere enumerar sus registros y puntos de entrada. Los conteos de archivos sirven para comprobar el alcance del inventario.

```powershell
git diff --name-only fc82e640..70888ab1
(git ls-files 'signallab_pc/*.py' | Measure-Object).Count
(git ls-files 'tests/*.py' | Measure-Object).Count
(git ls-files 'signallab_pc/assets/library/*.json' | Measure-Object).Count
python -B -X utf8 tools/check_engineering_baseline.py --output work/baseline-12 --measure-functions
```

La última instrucción genera evidencia nueva sobre un checkout limpio con el Python fijado por el proyecto. La medición de líneas y ramas usa `tools/engineering.coveragerc` con sus denominadores vigentes, procesos hijos y el directorio `signallab_pc` como origen.

La medición de funciones compila el mismo directorio para inventariar los objetos de código ejecutables con ámbito de función. Registra eventos reales de entrada en funciones Python, incluidas funciones anidadas, métodos, lambdas y cuerpos generadores, durante la misma suite. El identificador incorpora el nombre calificado, la primera línea y las posiciones de código que distinguen dos funciones en una línea. Los cuerpos de módulos y clases quedan fuera del denominador de funciones y su ejecución sigue reflejada en líneas y ramas.

La evidencia combina el proceso principal y los hijos que escribieron sus observaciones al salir. Las entradas de procesos terminados a la fuerza no se estiman. `function-coverage.json` conserva el SHA, los totales y cada función pendiente por archivo. El inventario preliminar detectó 9.716 funciones. La prueba con nueve recorridos de figuras observó 1.456 entradas distintas en dos procesos y ejecutó simultáneamente la medición de líneas y ramas. Es un diagnóstico de la instrumentación. El inventario crítico completo y la medición de la suite integral en las dos plataformas siguen pendientes.

El control de Fase 12 conserva los componentes anteriormente designados como críticos y agrega los puntos de entrada científicos, de datos y de actualización que participan en la calificación definitiva. Su inventario inicial comprende 160 archivos. Compara cada componente por separado y el conjunto crítico. La reconciliación de líneas, ramas y funciones incluye módulos de espacios de nombres, como los scripts nativos de `assets/` sin `__init__.py`. El diagnóstico posterior al arreglo de DTFT encontró los mismos 671 archivos en los dos informes, con 95.313 líneas, 33.872 ramas y 9.717 funciones. Esos denominadores corresponden a esa revisión, que incluye código nuevo y el descubrimiento de archivos del espacio de nombres.

El verificador exige Windows y Linux sobre el SHA limpio del candidato, la misma suite aprobada, el mismo inventario y denominadores por archivo, y las huellas de cada informe de entrada. Se puede evaluar este control de forma independiente del resto del Quality Gate.

```text
python -B -X utf8 tools/check_phase12_coverage.py --candidate <sha> --windows <evidencia-windows> --linux <evidencia-linux> --output <informe.json>
```

## Matriz inicial de consolidación

| Componente | Evidencia de partida y dependencia | Riesgo a comprobar | Evidencia para aceptación |
| --- | --- | --- | --- |
| Arquitectura y contratos (WP01) | Aplicaciones DFT y DSP, contratos de ejecución, procedencia y CLI | Diferencias de validación, resultados y cancelación entre interfaces | Contratos inventariados y pruebas de equivalencia con la misma operación y entradas |
| Motores científicos (WP02) | Oráculos acumulativos de Fourier, muestreo, LTI, RF, comunicaciones, numérico y experimental | Signo, normalización, fase, unidades, ROC y límites singulares | Pruebas independientes por convención, caso límite y familia, con errores cuantificados |
| Álgebra y CAS (WP03) | Regresiones de transformadas, series y transferencia de resultados | Dominios, límites, representaciones, equivalencias, aproximaciones y reuso | Expresiones evaluadas dentro del dominio y conservación de condiciones al reutilizarlas |
| Medición y regresión (WP04) | Suite integral y evidencia histórica de líneas y ramas | Funciones sin medir y diferencia entre plataformas | Denominadores trazables, seis métricas al 99 % y suite obligatoria completa por plataforma |
| Herramientas y figuras (WP05) | Contratos de 2.9.10 y acciones de representación ya compartidas en varias familias | Controles duplicados o en ubicaciones diferentes, desbordes y variantes inaccesibles | Inventario por herramienta y operación, recorridos observables y controles comunes |
| Integración (WP06) | Biblioteca de resultados, reuso entre herramientas, CAS, Flujos y proyectos | Pérdida de reloj, tipo de datos, condiciones, metadatos o procedencia | Pruebas de ida y vuelta con proyectos reales y resultados comparables |
| Flujos, SDR e instrumentación (WP07) | Flujos finitos y en vivo, perfiles virtuales e instrumentos simulados | Saturación, reconexión, cancelación y pérdida no informada | Perfiles y pruebas reproducibles; informes físicos independientes por equipo |
| Rendimiento (WP08) | Perfiles de navegación, álgebra y flujo de Fase 11 | Costos ocultos de importadores, datos largos y operaciones nativas | Comparación homogénea de CPU, memoria, latencia, carga prolongada y recuperación |
| Seguridad y mantenimiento (WP09) | Bloqueos de dependencias, SBOM y decisiones previas sobre MAT | Desactualización y exposición a archivos externos o dependencias nativas | Versiones efectivas por artefacto, avisos reconciliados y disposición trazable de riesgos |
| Biblioteca (WP10) | Guías, entradas y ejemplos almacenados en JSON | Explicaciones incompletas, rutas o etiquetas que ya cambiaron | Inventario y revisión editorial con controles, imágenes y ejemplos ejecutables |
| Experiencia pública (WP11–WP16) | README actual, historial y sitio documental | Documentos dispersos, enlaces rotos, capturas obsoletas y pasos incompletos | README ES/EN, manuales, portal indexado, diagramas fieles y ejemplos reproducibles |
| Datos (WP17) | JSON, proyectos, archivos científicos y proyectos de fases anteriores | Pérdida de datos, reversibilidad, atomicidad y compatibilidad con LTS | Corpus histórico y pruebas de recuperación, migración e intercambio |
| Distribución (WP18) | Instaladores y portables 2.9.10, canales separados y origen firmado | Actualización entre líneas, integridad y procedencia del candidato | Ensayos aislados desde versiones soportadas con checksums y manifiestos del SHA acreditado |
| Calificación y cierre (WP19–WP23) | Gates acumulativos hasta Fase 11 | Aprobación con evidencia incompleta o publicación fuera del canal | Quality Gate 12, cinco dictámenes, RC, aceptación, autorización y verificación de la estable |

## Primer lote de interfaz

La figura ofrecía dos vías de configuración. Algunos selectores se incorporaban a la barra de Matplotlib o al formulario de opciones. Otros actualizaban el menú del encabezado. Ahora cada selector de representación comparte su modelo con el botón del encabezado. El mismo botón se usa en el monitor de Flujos y en la vista previa de señales. La escala vertical manual y las acciones de edición del gráfico conservan sus controles.

El normalizador del escritorio aplicaba ajuste de línea al rótulo «Coordenadas del plano». Ahora se trata como rótulo de parámetro y conserva su ancho de una línea, con el selector en el espacio restante.

La primera verificación local en Windows ejecutó 51 pruebas focalizadas con Qt offscreen. Incluyó cambios de representación en LTI, polos y ceros, DFT, FIR, espectrograma y SDR, controles en el monitor en vivo y regresiones de inspección y RF. La validación integral de Fase 12 permanece pendiente.

## Seguimiento de la interfaz de figuras

El segundo recorrido detectó cinco vistas donde la elección del registro seguía dependiendo del panel de resultados. La cabecera de la figura permite ahora elegir la salida del convertidor, el método de reconstrucción ya calculado, la componente del registro, la configuración del filtro adaptativo y el segmento de recepción SDR. La selección conserva los identificadores de los resultados reutilizables.

Al cambiar una configuración adaptativa y cerrar la ventana antes del repintado, el botón de apertura podía quedar deshabilitado. Ahora la figura confirma que tiene datos antes de encolar el dibujo. La prueba vuelve a abrir el gráfico inmediatamente y comprueba que la acción de reutilización apunta al filtro elegido.

En Windows con Qt sin pantalla física pasaron 101 pruebas en 58,092 s. Se usaron registros sintéticos para comprobar el cambio de segmento SDR. Esta ejecución no califica equipos físicos. Matplotlib emitió avisos sobre una opción de Qt obsoleta y el ajuste de límites de ejes de aspecto fijo.

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:QT_QPA_PLATFORM='offscreen'
python -m unittest test_figure_representations test_estimation_desktop test_converter_models test_reconstruction_studies test_channel_figures test_plot_inspection test_sdr_desktop test_workbench_plot_controls
```

## Auditoría científica de Fourier

En la DTFT de un registro, el motor verificaba el rango de la suma con referencia al primer dato antes de rotarla al índice real. Cerca del límite de `float64`, esa suma podía exceder el rango aunque las dos componentes finales fueran representables. La corrección conserva la escala interna hasta aplicar la fase de origen.

La DTFT numérica de una expresión multiplicaba los índices absolutos por la frecuencia en `float64`. Un registro que comenzaba en `2**53 - 3` daba fases diferentes según cómo se hubiese ingresado. Las dos rutas ahora comparten la suma y la reducción de fase. Se verificaron con una suma directa de dos términos y una grilla de múltiplos de `π/4`, usando aritmética entera para reducir el índice en la referencia. También se verificó que un desbordamiento en el resultado final siga dando un error. Pasaron las 39 pruebas de muestreo, Fourier y espectros ejecutadas localmente para este lote.

La cuadratura inversa continua aplicaba medio peso a los extremos antes de escalar las muestras. Una muestra de amplitud mínima podía redondearse a cero aunque el paso de integración produjera una contribución representable. La inversa de Fourier y el filtrado continuo en frecuencia comparten ahora la ponderación dentro de la suma escalada. El caso reproducido usa un solo extremo no nulo y el valor analítico `2**−1074 · Δω/(4π)`. La prueba comprueba la amplitud y que los datos de entrada se conservan. Pasaron 88 pruebas focalizadas de Fourier, intercambio y regresiones matemáticas.

En la DTFT inversa algebraica, integrar primero sobre un intervalo que cruza una singularidad podía devolver un valor principal como si fuera la integral ordinaria. También se obtuvieron ramas complejas incorrectas para un espectro real par y una expresión indefinida en el índice que cancela la fase. La ruta de integración comprueba los polos por los límites laterales activos. Separa las singularidades integrables, usa una coordenada real de distancia a cada extremo y calcula los armónicos de signo fijo y el armónico de fase nula. La serie de Fourier y la inversa comparten la comprobación de polos identificados y el tratamiento de índices excepcionales. Las regresiones contrastan la fórmula y las muestras que se grafican con integrales independientes, incluido un espectro con fase lineal y una singularidad integrable.

## Regiones de convergencia de Laplace y Z

La integración de tramos acotados podía aceptar el valor principal de un polo como transformada ordinaria. En otros casos elegía una rama compleja incorrecta para una singularidad integrable y omitía el valor de continua. La integración acotada de Laplace y Fourier comparte ahora la verificación de polos laterales, la separación de extremos singulares y la evaluación directa en parámetros excepcionales. Se conservan como pendientes las integrales que el motor deja abiertas o expresa con continuaciones complejas sin una rama transferible. Se contrastaron fórmulas de ventanas con singularidades integrables por cuadratura independiente en puntos reales, complejos y sobre el eje imaginario.

En Z, la comprobación del origen sólo se hacía para fracciones racionales. Al combinar una cola izquierda recíproca con una muestra positiva, el informe podía incluir $z=0$ aunque la expresión contuviera $1/z$. Ahora se comprueba también el límite de la expresión no racional cuando la condición inicial incluye el origen. Las pruebas usan series de polilogaritmo y Lerch, comparan la fórmula con la suma del registro y verifican la inclusión de $z=0$ según el soporte efectivo.

Pasaron 75 pruebas focalizadas de Laplace, Z, Fourier, restricciones del CAS y soporte. El alcance de esa ejecución local es diagnóstico.

## Compatibilidad de versiones para distribución

El esquema firmado de manifiestos conserva los campos vigentes. El cliente reconoce el sufijo `3.0.0-rc.N` en Preview y compara el número de candidato de forma numérica. Las comprobaciones de artefactos requieren el mismo nombre y versión en el archivo, el manifiesto y el comprobante de compilación. En Windows el portable y el instalador usan el cuarto componente de su versión binaria para ordenar los RC. Linux aplica el mismo orden al comparar el recibo de la instalación actual.

En la infraestructura de construcción, los candidatos ahora corresponden a `main` y el publicador exige un Quality Gate de Fase 12. Se probaron localmente 52 casos del actualizador y la publicación, con manifiestos firmados por claves descartables. Falta calificar los empaquetados reales y el salto desde los artefactos históricos en ambas plataformas. El primer RC requerirá instalación manual desde 2.9.10 porque su actualizador sólo acepta tres componentes numéricos. La transición posterior al canal Stable requiere calificar la ruta de mantenimiento de 2.0.x. Los clientes históricos consultan `releases/latest/download/SignalLab-updates.json`.

## Referencia del CAS

El inventario sobre el registro activo identificó 179 nombres, incluidos alias. Todos remiten a una explicación en la Biblioteca y a una plantilla directa o heredada de su comando canónico. Las referencias técnicas existentes cubren variantes concretas y sirven para orientar la auditoría restante. El [manual público](../../cas.md) incorpora ejemplos reproducidos de soluciones exactas y aproximadas, exclusiones del dominio, matrices y una ida y vuelta en Z con la región de convergencia guardada. Pasaron las 53 pruebas locales de hoja, supuestos y referencias matemáticas del CAS.

## Preparación de la calificación de Fase 12

El commit `080a89c` integra los controles acumulativos, los seis umbrales de cobertura y cinco revisiones verificadas por SHA y huella de sus evidencias. El workflow comprueba los enlaces locales antes del empaquetado. La auditoría recorrió 177 páginas y 869 enlaces sin roturas. Las 40 pruebas focalizadas de calificación y canales aprobaron y la sintaxis del workflow se comprobó con Actionlint. En Windows aprobaron también 405 recorridos de escritorio con Qt offscreen. Esas corridas son diagnósticas. La evidencia de calificación se generará desde un candidato limpio en ambos sistemas.
