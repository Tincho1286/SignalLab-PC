# Fase 11 · Auditoría, línea base y estado de implementación

## Punto de partida

El cierre aprobado de Fase 10 está en `main` mediante `763184e`. Los cinco controles de integración aprobaron en Windows y Linux. La entrega 2.8.8 Preview corresponde a `890bf4e`. El plan de Fase 11 se incorporó en `253cdec` y la directiva de inicio fija 2.9.0 Preview como candidato objetivo. La opción de raíces se incorpora como comandos de la hoja CAS. La aceptación de la Preview y la integración son decisiones posteriores. [Controles del cierre de Fase 10](https://github.com/Tincho1286/SignalLab-PC/actions/runs/47581877137) · [Plan y criterios](README.md)

La arquitectura vigente usa motores compartidos e independientes de Qt, adaptadores de escritorio y trabajadores simbólicos aislados. Se reutilizan el catálogo de 125 rutas activas, las guías contextuales por operación, las 43 operaciones de Flujos y la entrega de fórmulas y gráficos de correlación y convolución de la 2.8.8. [Arquitectura](../ARCHITECTURE_TO_BE.md) · [Evidencia anterior](../phase_10/USABILITY_CONSOLIDATION.md)

## Inventario inicial

| Superficie | Evidencia obtenida | Revisión pendiente |
| --- | --- | --- |
| Workbench | 125 rutas de cálculo en 11 áreas, 569 cambios de selector observados y 199 guías asociadas a su configuración. Evidencia por ruta con campos y valores iniciales, opciones, pestañas del resultado y tiempo de apertura. | Contrastar la finalidad, clasificación de parámetros, formatos, validaciones, salidas calculadas, límites y reuso de cada operación. El montaje solo acredita el formulario observado. |
| CAS | 139 nombres registrados, incluidos alias y comandos especiales, y 51 plantillas localizables en el primer lote. La hoja registra resultados y procedencia por celda. | Acreditar cada comando por sintaxis, argumentos, dominio, error y resultado esperado con un oráculo. Inventariar y resolver las brechas del plan. |
| Presentación matemática | `Step(t)-Step(t-1)` correlacionada consigo misma devuelve una expresión exacta con `Min` y `Max` en los bordes del solapamiento. Los valores del gráfico coinciden con la triangular. | Reescribir condiciones solo si se pueden comprobar la equivalencia en cada intervalo y los valores de borde. Mantener la representación computacional reutilizable. |
| Auditoría de ayuda | El auditor antiguo fallaba al encontrar un artículo sin ruta y seguía buscando un control de navegación retirado. Después de usar la página real para resolver el contexto, las cuatro guías de series de Fourier que figuraban inaccesibles se verificaron. | Aplicar el mismo contexto en una auditoría funcional que incluya cálculo, errores y reuso. |

[Inventario inicial de formularios](evidence/workbench-inventory.json) · [Inventario del CAS](evidence/cas-inventory.json) · [Auditor de Workbench](../../../tools/audit_workbench_ux.py)

## Línea base de rendimiento en Windows

La inspección de las 125 rutas se hizo con Qt fuera de pantalla a 1280 × 850. La pasada instrumentada obtuvo 368 ms de mediana de primera apertura por ruta con módulos compartidos ya cargados según el orden del recorrido. El pico de memoria de 1,60 GiB corresponde a recorrer el catálogo completo dentro del mismo proceso. Incluye páginas abiertas durante la auditoría. No es una medida del uso de memoria al abrir una sola herramienta.

El perfil reproducible de la autocorrelación bilateral usa dos pulsos rectangulares unitarios, la ventana automática y el botón de resultados que abre el gráfico aparte. La prueba requiere el resultado triangular en las 1001 muestras. Ejecuta tres procesos de escritorio nuevos, mide cinco reaperturas por proceso y registra el mayor intervalo observado entre pulsos de eventos de 10 ms. Los valores siguientes son medianas. CPU y memoria se refieren al proceso de escritorio. El tiempo de cálculo incluye el trabajador simbólico y la entrega del resultado.

| Medida | Referencia local Windows |
| --- | ---: |
| Inicio del escritorio | 4,02 s |
| Primera apertura de la herramienta | 638 ms |
| Reapertura en la misma sesión | 10,7 ms |
| Cálculo y entrega | 2,82 s |
| CPU del escritorio durante el cálculo | 219 ms |
| Primer dibujo de la figura | 138 ms |
| Pico de RSS del escritorio | 327 MiB |
| Mayor intervalo observado entre eventos de GUI | 139 ms |

Reproducir con `python -B -X utf8 tools/audit_workbench_ux.py --output work/phase11-baseline/workbench.json` y `python -B -X utf8 tools/measure_algebraic_desktop.py --output work/phase11-baseline/algebraic-desktop.json` en el entorno fijado. El inventario incluye el SHA base y la huella de la pasada instrumentada. El perfil triangular se ejecutó con el motor y panel de correlación de la 2.8.8, antes de cambiar su cálculo. Los objetivos cuantitativos se fijarán a partir de perfiles repetidos, incluidos otros dominios, casos límite y Linux. [Mediciones y entorno](evidence/algebraic-desktop-baseline.json)

## Primer cambio de CAS

En 2.8.8 `solve` ya devolvía conjuntos exactos, pero el conjunto omitía la multiplicidad de un polinomio y no había un comando para buscar dentro de un intervalo explícito. La hoja ahora ofrece `solve`, `solve_real`, `solve_in`, `nsolve` y `poly_roots` como comandos editables. El buscador inserta la plantilla en una celda y puede usar una referencia `rN`. Se retiró la interfaz separada de raíces y se actualizaron los argumentos y ejemplos de la Biblioteca.

`solve_in` usa el solucionador simbólico común y conserva un conjunto condicionado si quedan raíces por determinar. `poly_roots` verifica que la enumeración exacta cubra el grado del polinomio antes de filtrar por dominio. Si los coeficientes impiden certificarla, informa la limitación. Los contrastes incluyen raíces conocidas de `sin(x)` en `[0, 2π]`, multiplicidades con reconstrucción del polinomio, una discontinuidad removible excluida del dominio original y una aproximación local comprobada por residuo. La regresión de escritorio verifica búsqueda de comandos, evaluación y procedencia al reutilizar una ecuación guardada.

En Windows local aprobaron las 25 pruebas dirigidas de la hoja, los supuestos y los recorridos de escritorio del CAS. También aprobó `tools/check_static.py` sobre 616 archivos Python. Estos resultados corresponden al primer lote. La calificación oficial de Windows y Linux se ejecutará sobre el candidato completo.

## Estado frente a la definición de terminado

WP00 cuenta con un primer inventario instrumental y una línea base parcial. WP03 y WP07 tienen la primera mejora de raíces y sus recorridos en la hoja. La auditoría individual de cálculos, formularios, integración, ergonomía y límites permanece abierta. También queda la calificación ampliada del CAS y de las expresiones, la medición comparativa y la matriz acumulativa oficial. La versión objetivo entra en empaquetado y distribución después de completar los paquetes y aprobar el Quality Gate. [Definición de terminado](README.md#criterios-de-aceptación-y-definición-de-terminado)
