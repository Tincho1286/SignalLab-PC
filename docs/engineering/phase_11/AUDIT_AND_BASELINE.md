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

El inventario de configuraciones de la implementación actual y las primeras verificaciones por operación se registran en la [matriz de seguimiento](OPERATION_VERIFICATION.md). Allí se distingue el montaje de formularios del cálculo, la recuperación y la entrega a proyecto y CAS.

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

WP00 cuenta con un primer inventario instrumental y una línea base parcial. WP03 y WP07 tienen la primera mejora de raíces y sus recorridos en la hoja. El segundo lote aporta evidencia a WP01, WP02, WP04, WP05, WP06 y WP07 sobre convolución y correlación algebraicas. La auditoría individual de cálculos, formularios, integración, ergonomía y límites permanece abierta. También quedan la calificación ampliada del CAS y de las expresiones, los perfiles adicionales de rendimiento y la matriz acumulativa oficial. La versión objetivo entra en empaquetado y distribución después de completar los paquetes y aprobar el Quality Gate. [Definición de terminado](README.md#criterios-de-aceptación-y-definición-de-terminado)

## Solapamientos por intervalos y desarrollo diferido

El motor de presentación obtiene los cruces exactos de los límites afines racionales de una variable real. Esos cruces determinan los intervalos donde se puede elegir cada rama de `Min` y `Max`. Los valores en los bordes se comprueban por separado, incluidos puntos aislados. Se conserva la forma original en el registro y se usa la expresión equivalente en el informe, el gráfico y el envío al CAS. Las condiciones paramétricas o que queden fuera del criterio de equivalencia conservan su forma matemática.

Los extremos manuales de tiempo o retardo están en **Opciones avanzadas**. El rango automático sigue disponible con los dos campos vacíos. Si falta un extremo, la validación abre la sección y señala el dato requerido. Este comportamiento usa la marca de relevancia de la clase compartida `AdvancedOptions`. El resultado exacto se muestra en Informe y la definición integral se puede consultar en Desarrollo. Los informes de Desarrollo conservan su texto desde que se calculan y preparan la vista vectorial al abrir o exportar el informe con formato.

Las 63 pruebas dirigidas de Windows verifican equivalencia en intervalos completos, discontinuidades, puntos aislados, conjugación, reuso en CAS, gráfico, formulario y exportación del informe antes de abrir la pestaña. El control estático aprobó sobre 617 archivos. También se comprobó que Fourier angular de `3*exp(-2*t)*Step(t)` obtiene `3/(2+i*w)` y que el desplazamiento temporal conserva su factor exponencial. Estos son contrastes dirigidos. La calificación integral de 2.9.0 aún está pendiente.

El perfil triangular se repitió con el mismo Python, Qt y tamaño de ventana. El primer candidato por intervalos renderizaba también la integral al preparar el resultado. El segundo carga Desarrollo cuando se consulta. Cada columna es la mediana de tres procesos distintos.

| Medida | Línea base `253cdec` | Informe inicial `d72a20c` | Desarrollo diferido `1fd5c16` |
| --- | ---: | ---: | ---: |
| Cálculo y entrega | 2,82 s | 3,05 s | 2,84 s |
| CPU del escritorio durante el cálculo | 219 ms | 266 ms | 188 ms |
| Mayor intervalo observado entre eventos de GUI | 139 ms | 163 ms | 140 ms |
| Primer dibujo de la figura | 138 ms | 122 ms | 122 ms |
| Pico de RSS del escritorio | 327 MiB | 327 MiB | 327 MiB |

El tiempo total volvió cerca de la línea base y el costo observado de CPU del escritorio bajó en este recorrido. La comparación corresponde a un único perfil de Windows fuera de pantalla. Los objetivos generales de rendimiento requieren mediciones comparables de otros dominios y de Linux. [Mediciones por intento](evidence/algebraic-desktop-intervals.json)

## Fourier y DTFT en el CAS

El inventario registra 143 nombres ejecutables y 56 plantillas. Los cuatro comandos nuevos llaman al servicio simbólico de las herramientas de Fourier. Los espectros conservan rad/s o rad/muestra y las inversas comprueban la unidad y la cobertura del dominio. Las referencias a espectros periódicos conservan su definición de origen mientras la expresión coincide con el espectro certificado. Si falta una forma cerrada compatible con la hoja, la salida conserva la integral o suma como cálculo pendiente.

La evaluación del CAS simplificaba prematuramente el seno de un múltiplo entero de π. En una sinc eso borraba una muestra cuyo denominador se anula. El comando completa primero las indeterminaciones en el índice real auxiliar y sólo entonces impone que el índice sea entero. Una muestra ausente se completa si existe un límite bilateral finito verificable. También se incorporó al motor compartido una vía para invertir espectros racionales mediante la misma selección de soporte que usa Laplace bilateral. La línea Re(s)=0 debe quedar dentro de la región de convergencia.

Durante el lote aprobaron 147 pruebas locales de Windows de CAS, Fourier, Laplace e intercambio de resultados. Tras ajustar la conservación de muestras y añadir las comprobaciones de persistencia y cancelación, se volvieron a ejecutar las 22 pruebas de la hoja. Incluyen pares independientes, desplazamientos, valores de borde, procedencia al guardar y recuperar, polos y soporte incompleto. La evaluación de la transformada y su inversa encadenadas funcionó sin cargar Qt. El control estático abarcó 618 archivos Python. Los comandos se pueden reproducir en la [guía del CAS](../../../signallab_pc/assets/library/cas.json). La calificación acumulativa de 2.9.0 queda pendiente.

## Transformada Z y reutilización de su ROC

El CAS llama a los motores Z directa e inversa. Se registran el soporte de la suma, la expresión exacta y su condición de convergencia. Los resultados guardados conservan un selector de ROC cuando se puede reconstruir con evidencia. Para un anillo bilateral numérico se elige un radio interior y se verifica también la representación decimal que usa el escritorio. El usuario puede emplear una referencia de ese resultado al invertir o cargarlo desde Resultados para analizar el sistema.

La inversa de una fórmula nueva con polos exige especificar la ROC. En los polinomios de Laurent se reconoce directamente el soporte finito. Las descomposiciones simbólicas también conservan las condiciones sobre parámetros que cambian los polos o el grado. Cuando una expresión bilateral carece de anillo abierto y se conoce su DTFT, el mensaje dirige a ese cálculo.

Durante el lote aprobaron 153 pruebas locales de Windows. La comprobación final reunió 44 pruebas de la hoja, referencias algebraicas y reutilización de la ROC en el escritorio. El recorrido encadenado de Z se ejecutó sin cargar Qt. El inventario registra 145 nombres y 62 plantillas. La [matriz de comandos](CAS_VERIFICATION.md) detalla los oráculos, las condiciones y los casos adversos verificados.

## DFT e IDFT de registros finitos

El CAS usa las fronteras de aplicación de DFT e IDFT. Una lista admite longitud y origen explícitos. Una referencia a un resultado conserva el eje, la fase, las unidades y el reloj del registro. La huella vincula esa información con la tabla que se guardó. Al editar la tabla se necesita una nueva definición del orden de sus valores. En el escritorio, el comando de reutilización reconstruye el registro en el trabajador del CAS y lo vincula al resultado de origen.

La DFT muestra cuántas muestras se observan, si se recorta el registro y cuántos ceros agrega N, tanto para fórmulas como para listas y registros cargados. En la inversa, la opción de restaurar el índice aparece cuando cambia el inicio de la salida. El motor rechaza espectros registrados con bins faltantes. Para un registro de coeficientes con eje k explícito, aplica el orden cíclico de ese eje.

El perfil sin Qt compara la misma ida y vuelta compleja con las fronteras DSP y con la hoja. Cada número es la mediana de tres repeticiones después de una de calentamiento. La conversión de matrices en la hoja dejó de reordenar sumas para serializarlas. También se reutiliza la serialización disponible al verificar las huellas y se convierten las componentes numéricas directamente.

| Muestras | Primera integración del CAS | CAS optimizado | Frontera DSP en la pasada final |
| --- | ---: | ---: | ---: |
| 16 | 65 ms | 54 ms | 0,95 ms |
| 128 | 502 ms | 331 ms | 1,00 ms |
| 512 | 2,27 s | 1,39 s | 1,14 ms |

El pico de memoria del proceso pasó de 155 a 153 MiB en esas pasadas. La hoja sigue incluyendo el costo de persistir números y construir el texto y la vista matemática. Este perfil local no mide el gráfico, la apertura de la aplicación ni el comportamiento en Linux. Se reproduce con `python -B -X utf8 tools/measure_cas_dft.py`. [Mediciones por intento](evidence/cas-dft-profile.json)

En Windows aprobaron 89 pruebas dirigidas durante el lote y 35 en la repetición posterior a la optimización. Una última pasada de cinco pruebas comprobó sesiones CAS y las rutas de bins y formulario modificadas. Se contrastaron fases por sumas independientes, origen, reloj, sesiones históricas de DFT, selección de campos, reutilización en escritorio y errores por bins faltantes. El inventario registra 147 nombres y 66 plantillas. La validación acumulativa y los paquetes de 2.9.0 permanecen pendientes.

## Series continuas y discretas de Fourier

La Serie continua abre en modo algebraico y ofrece cuadratura numérica en el mismo formulario. Las celdas de integración sólo aparecen cuando se usan. El resultado algebraico presenta c[k] y la reconstrucción para el rango solicitado, con enlaces para usar ambas expresiones desde Resultados y el CAS. Se conserva T y la fase referida a t=0. Los impulsos de orden cero se cuentan en un único período semiabierto. Las integrales pendientes permanecen explícitas.

El cálculo simbólico comprueba los polos detectables en el intervalo y reevalúa el armónico de una forma cerrada cuando su denominador pierde un valor removible. Por ejemplo, el cálculo genérico de 1/√t sobre [0, 1) excluía k=0 de la expresión cerrada. La integral original aporta c[0]=2. La prueba compara también el primer armónico con una cuadratura que elimina la singularidad mediante t=u².

`dfs` e `idfs` llaman al motor de series discretas, con 1/N aplicado durante el análisis. Los desplazamientos de eje se aplican como permutaciones cíclicas. La síntesis comprueba que estén presentes los N coeficientes y que su dominio corresponda a la operación. La reutilización de armónicos llevaba a un contenedor de desplazamiento en vez de la página científica. El destino común ahora localiza la página activa y selecciona Reconstruir al cargar los coeficientes.

Aprobaron 106 pruebas matemáticas, 4 recorridos de escritorio y 15 pruebas de Biblioteca en Windows. Se contrastaron el pulso periódico, el tren de impulsos con fase y bordes, el valor medio de una singularidad integrable, el origen discreto y la entrega de coeficientes entre herramientas. La hoja calculó c[k] del tren de impulsos sin cargar Qt. El inventario reúne 151 nombres y 71 plantillas. [Casos y oráculos](CAS_VERIFICATION.md)

## Laplace en el CAS

`laplace` e `inverse_laplace` usan el motor compartido con el escritorio. La directa guarda la expresión y los límites exactos de su región de convergencia. La inversa usa esa región al recuperar una referencia. Cuando se carga en el escritorio una franja entre polos, la parte real de la línea continúa como expresión exacta. El comando histórico `laplace_transform` conserva la tupla que esperan las hojas que ya lo usaban.

En Windows aprobaron 136 pruebas dirigidas y el control estático sobre 623 archivos Python. Las pruebas contrastan la integral de dos exponenciales por cuadratura independiente, el área del impulso en el origen, la singularidad integrable 1/√t y la divergencia de 1/t. También verifican el soporte al invertir, las condiciones sobre parámetros que hacen coincidir polos, el rechazo de una línea incompatible y la dependencia del resultado cuando se reutiliza en el escritorio. El par bilateral se comprobó sin cargar Qt. El inventario reúne 153 nombres y 75 plantillas. [Casos y oráculos](CAS_VERIFICATION.md)

## Convolución y correlación en el CAS

`convolve` y `correlate` usan el mismo cálculo continuo que el escritorio. El CAS recibe la expresión exacta con los intervalos verificados y conserva τ como variable de retardo en la correlación. Las entradas causales respetan el recorte en t=0 y los impulsos conservan su posición y área. Una correlación periódica rechaza un período declarado cuando se demuestra que una señal cambia al desplazarla. Las integrales de trenes periódicos que el motor no resuelve permanecen pendientes.

`convolve_samples` y `correlate_samples` trabajan sobre registros discretos en doble precisión. Conservan los índices iniciales y la referencia de reloj cuando se cargan resultados compatibles. Cada argumento conserva su propio origen incluso si las dos tablas tienen los mismos valores. El resultado mantiene su registro para enviarlo a DFT directa. La Biblioteca describe los cuatro comandos y el buscador prioriza los que coinciden con el nombre de la operación. El inventario reúne 157 nombres y 81 plantillas. [Casos y oráculos](CAS_VERIFICATION.md)

En Windows aprobaron 118 pruebas dirigidas de motores matemáticos, hoja CAS e intercambio y 27 recorridos de escritorio y Biblioteca. La repetición de 34 pruebas cubrió el ajuste final de períodos y la ayuda. Se verificaron expresiones por intervalos completos, cuadratura independiente, sumas directas de registros complejos, una correlación que se abre como señal continua y el rechazo de relojes incompatibles. Los cálculos se comprobaron sin cargar Qt. El control estático aprobó sobre 624 archivos Python.

## Sistemas LTI en el CAS

`tf` usa el mismo constructor de polinomios que Análisis LTI y la importación de transferencias. Las listas se interpretan en potencias descendentes de s o desde z⁰ en potencias de z⁻¹. El resultado analógico o digital puede abrirse en la herramienta de sistemas. El envío de una H(z) con avance conserva ahora la expresión original exacta y evita tomar la fórmula auxiliar de la simulación como definición del sistema.

`poles` y `zeros_of` usan el solucionador con multiplicidades sobre la fracción racional reducida. `bibo` comprueba la estabilidad entrada–salida a partir de la ROC, incluida la condición de que H(s) sea propia. En Z se seleccionan las cotas con módulos exactos de los polos. Las aproximaciones de las raíces siguen disponibles para la vista.

`impulse_response` invierte la transferencia con su región registrada o elegida. `step_response` intersecta esa región con la del escalón y reutiliza la inversa correspondiente. Una intersección vacía impide el cálculo de la convolución bilateral con el escalón. En sistemas discretos de orden bajo, las fracciones parciales se calculan en z⁻¹ para agrupar las secuencias elementales bajo un mismo escalón cuando corresponde. El inventario reúne 163 nombres y 88 plantillas. [Casos y oráculos](CAS_VERIFICATION.md)

En Windows aprobaron 111 pruebas dirigidas de motores, CAS e intercambio y 16 pruebas de escritorio y Biblioteca. La repetición final de nueve pruebas comprobó el acceso directo de `tf` al cálculo algebraico y el recorrido desde la hoja hasta Análisis LTI. Se ejecutó el par de transferencia y escalón sin cargar Qt. El control estático abarcó 626 archivos Python.

Se midió `symbolic.execute` con `operation='system_analysis'` y `domain='digital'`. Para un vector de longitud L se usaron b[i]=(i mod 7)−2 y a[i]=(i mod 5)−2, con a[0]=1. Tras obtener la expresión de referencia se alternaron 12 ejecuciones por modo en el mismo proceso con OpenBLAS y OpenMP limitados a un hilo. El modo algebraico omite la factorización para el informe y la conversión a doble precisión. En cada repetición, ambos modos devolvieron la misma expresión codificada.

| Coeficientes por vector | Cálculo con informe y coeficientes numéricos | Cálculo algebraico |
| --- | ---: | ---: |
| 4 | 6,36 ms | 2,76 ms |
| 16 | 30,79 ms | 10,40 ms |
| 32 | 68,89 ms | 20,91 ms |

## Ecuaciones iniciales y dominio temporal

`ode_solve` y `recurrence` usan los motores de ecuaciones del escritorio. La solución conserva los datos de arranque, el dominio temporal y las restricciones de parámetros que afectan el orden o la multiplicidad. Al enviar una solución al generador o a Z directa se propone el primer índice válido y se rechaza un inicio anterior. Laplace directo utiliza la interpretación unilateral cuando la expresión se obtuvo desde t=0.

Cuando la vía de Laplace queda pendiente, la EDO puede invertir sólo el operador e integrar la entrada sobre [0,t]. Se contrastaron el crecimiento exp(t²) y la entrada 1/(1+t) por cuadratura independiente. El informe conserva la distinción entre condiciones en 0− y el límite en 0+. En diferencias, se unen tramos sólo cuando los valores exactos coinciden en todas las muestras que se incorporan. Una suma de convolución pendiente se conserva con su dominio y puede abrirse en el CAS. El inventario reúne 166 nombres y 90 plantillas. [Casos y oráculos](CAS_VERIFICATION.md)

En Windows aprobaron 183 pruebas dirigidas de cálculo e intercambio y 18 recorridos de escritorio y Biblioteca. Otras 17 pruebas comprobaron la transferencia final, incluida la procedencia de la entrada de EDO. La recurrencia se ejecutó sin cargar Qt y el control estático abarcó 628 archivos Python.

Se midió `symbolic.execute` con `operation='difference_equation'`, coeficientes [1,−1/2], f[n]=1, n₀=4 y y[3]=4. Se alternaron diez ejecuciones por modalidad en el mismo proceso con OpenBLAS y OpenMP limitados a un hilo. La fórmula codificada coincidió en cada ejecución.

| Tamaño del registro | Fórmula y registro de escritorio | Fórmula solicitada desde CAS |
| --- | ---: | ---: |
| 64 muestras | 90,79 ms | 87,46 ms |
| 1024 muestras | 144,99 ms | 88,20 ms |

## Espacio de estados y autovectores en el CAS

`ss` registra las matrices A, B, C y D junto con el dominio y el período discreto. La referencia permite recuperar cualquier matriz por separado. El vínculo con el reloj se conserva al reutilizar el modelo guardado. Si se editan las matrices, `ss` permite declarar el dominio y el período de la definición nueva.

`ss2tf` usa el cálculo de polinomios de la respuesta por canal del escritorio. En modelos MIMO se eligen la entrada y la salida con índices desde 1. `tf2ss` usa la forma canónica causal y conserva el período registrado al convertir. Calcula la realización desde los coeficientes, incluso cuando el motor no puede expresar por separado todos los polos simbólicos. Los modelos con coeficientes asignados pueden abrirse en Análisis y Simulación de estados. `eigenvectors` entrega cada autovalor, su multiplicidad algebraica y una base del autoespacio. Así pueden examinarse modos internos que se cancelan en la transferencia de un canal.

En Windows aprobaron 111 pruebas de estados, CAS e intercambio y 17 recorridos de escritorio y Biblioteca. Las verificaciones incluyen cofactores de dos canales, comparación con la respuesta numérica en rad/s, reconstrucción de un retardo, rechazo de una ROC anticausal, un bloque de Jordan y la transferencia de matrices y reloj al escritorio. El recorrido de ida y vuelta funcionó sin cargar Qt. El control estático abarcó 631 archivos Python. El inventario reúne 170 nombres y 96 plantillas. [Casos y oráculos](CAS_VERIFICATION.md)

## Preparación del candidato 2.9.0

La auditoría de escritorio ejecutó las 125 rutas y las 199 variantes declaradas, 197 con registros o cálculos ordinarios y dos con fuentes instrumentales simuladas. Las pasadas incluyen la recuperación de los modos que inicialmente exigían una entrada válida, la verificación de figuras cuando la operación las ofrece y la procedencia de los registros. [Resultados y evidencias por variante](OPERATION_VERIFICATION.md).

La preparación incorpora los controles específicos de Fase 11 al workflow acumulativo existente. La validación automática no depende de un porcentaje de avance: se exige que la suite integral descubierta apruebe, que se alcancen las coberturas globales y críticas y que los artefactos de ambos sistemas procedan del mismo SHA. Los perfiles repetidos de navegación y correlación algebraica comprueban resultados independientes durante la medición. La prueba del ejecutable verifica el trabajador simbólico de Fourier y la presencia de `_pylong`. Los informes y descargas de la 2.8.8 se conservan hasta que la nueva Preview esté efectivamente publicada.

La primera ejecución integral local del candidato `cc3d44e` detectó una regresión en el banco de escritorio: una prueba del inspector accedía al cursor antes de abrir la figura, cuando la inicialización diferida de Fase 11 está diseñada precisamente para no crear controles de una figura oculta. La prueba ahora abre la figura real y conserva sus verificaciones de accesibilidad del inspector, búsqueda de extremos, lectura y comando principal del escritorio. La repetición dirigida aprobó. Para el diagnóstico local se habilitó `--keep-going`, que recoge todos los fallos y la cobertura de una ejecución íntegra sin transformar un resultado fallido en aprobado. La matriz remota mantiene su criterio de detenerse ante el primer fallo de la suite integral.

### Diagnóstico integral local previo a la matriz oficial

Sobre el SHA limpio `2d667a5`, Windows ejecutó las **2.351 pruebas descubiertas** y los 150 casos matemáticos preventivos. Aprobaron 2.345 pruebas; hubo cinco fallos y un error, sin omisiones. La ejecución se conserva como diagnóstico **no aprobado**. La cobertura observada fue 82.467/90.327 líneas (91,30 %) y 25.876/32.196 ramas (80,37 %); en los componentes nuevos, `series_algebra.py` alcanzó 247/265 líneas y 108/114 ramas, y `spectral_filter_workflow.py` 83/84 y 21/22. Las verificaciones de los umbrales de Fase 02C, 10 y 11 no identificaron brechas en ese diagnóstico.

Las causas de rechazo se aislaron: cuatro recorridos CAS y Z seguían esperando el proceso simbólico instrumentado al cumplirse el plazo de 5 s del fixture de escritorio (no el presupuesto científico de ejecución); el mock de entorno del banco de controladores podía eliminar valores de entorno vacíos heredados por Git al restaurar `os.environ` en Windows; y la prueba de fase CIC escribía en los campos ocultos del FIR polifásico tras separar los borradores de los dos métodos. Se conserva el watchdog funcional con 12 s, ya usado en otras rutas simbólicas, sin cambiar presupuestos ni perfiles de latencia de producción. Las pruebas de entorno usan un mapa Python temporal sin borrar el entorno nativo, y el caso CIC comprueba explícitamente que los campos ocultos no se interpreten como los visibles, conservando el oráculo original y el reloj.

Las nueve pruebas dirigidas con instrumentación de cobertura (las seis rechazadas y los tres contratos de entorno relacionados) aprobaron en Windows en 69,55 s. No se atribuye la cobertura anterior a una aprobación del candidato posterior; no se modificaron los motores de producción en esta corrección de fixtures. La matriz oficial única sobre el SHA final debe repetir el descubrimiento completo, la cobertura y la distribución en ambas plataformas. [Evidencia diagnóstica y huellas](evidence/local-preflight-2d667a5.json).

### Preparación de 2.9.1 Preview

Sobre los cambios acumulativos de período/origen de Fourier, soporte bilateral, repintado DPI y correlación por armónicos, el diagnóstico dirigido de Windows ejecutó 62 pruebas con cobertura, incluidos motores, recorridos reales de escritorio, CAS, repintado en una aplicación Qt aislada por escala y contratos de publicación. Aprobaron las 62 en 205,35 s. Sin utilizar pruebas ajenas al diagnóstico, los dos módulos críticos de Fase 11 alcanzaron 252/273 líneas y 106/118 ramas en series (92,31 % y 89,83 %) y 83/84 líneas y 21/22 ramas en filtrado espectral (98,81 % y 95,45 %). Son evidencias parciales de preflight, no un Quality Gate. El control de origen confirma versión 2.9.1 Preview, títulos de Biblioteca y transición desde 2.9.0. La calificación oficial requiere la matriz única acumulativa con el candidato limpio de Windows y Linux.
