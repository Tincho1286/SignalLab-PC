# Plan y protocolo científico

Los motores nuevos reciben parámetros y modelos validados sin importar Qt. El adaptador de cada herramienta debe compartir la misma operación con la API de Python y la CLI. Cuando una operación agregue productos al proyecto, los resultados se publican juntos tras comprobar cancelación y procedencia. Se conservan los datos fuente y los esquemas anteriores.

| Paquetes | Orden de trabajo | Criterio científico |
| --- | --- | --- |
| 01–05 | Simulación, grafos, análisis LTI, control y MIMO sobre los modelos existentes. | Comparar estados, salidas, polos y relojes. Rechazar lazos incompatibles o no acreditados. Verificar Riccati y retroalimentación con oráculos independientes. |
| 06–10 | Factorizaciones, cálculo, ecuaciones, interpolación y optimización. | Informar residuos, regularidad del problema, límites y motivo de terminación según el método. |
| 11–14 | EDO, EDP, transformadas y CAS. | Comparar refinamiento, estabilidad y convergencia. Verificar hipótesis y conservar dominios simbólicos. |
| 15–18, 22 | Intercambio con laboratorios, Workbench, ayuda contextual, demostradores y persistencia. | Reproducir los recorridos con Qt y sin Qt. Conservar dimensiones, unidades, estado, reloj y parámetros. |
| 19–21, 23–24 | Validación independiente, recursos, robustez, expediente y calificación acumulativa. | Verificar el mismo SHA en Windows y Linux y registrar resultados, regresiones y límites. |

## Oráculos y tolerancias

- **Control y álgebra lineal.** Usar modos diagonales y bloques de Jordan con rangos conocidos, balances analíticos, identidades de factorización y residuos normalizados. En modelos bien condicionados, comparar valores con `rtol 1e-10` y `atol 1e-12`. Para estabilizabilidad y detectabilidad, usar el criterio PBH en los modos fuera del dominio estrictamente estable, incluidos los limítrofes. La tolerancia de rango por defecto es `max(m,n)·eps·σmax` después de reescalar la matriz. Los modos cuya clasificación dependa de la tolerancia se informan explícitamente. [Criterio PBH y oráculos de estado](STATE_MODELS.md)
- **Simulación y EDO.** Contrastar sistemas escalares y osciladores con solución analítica, y problemas no lineales con soluciones fabricadas. Para orden medido, comparar al menos tres refinamientos en el régimen asintótico y fijar la banda de aceptación por método antes del ensayo. Separar tolerancia del integrador y error global.
- **EDP.** Comparar condiciones de contorno, residuos y tasas de refinamiento con soluciones fabricadas. Probar el umbral de estabilidad para métodos explícitos y los problemas elípticos con consistencia o unicidad condicionadas.
- **Métodos numéricos.** Usar polinomios, integrales y raíces de valor conocido, funciones no suaves y problemas sin solución acreditada. Para optimización, medir restricciones y estacionariedad por separado y comprobar el objetivo contra un óptimo conocido cuando lo haya.
- **Transformadas.** Usar pares exactos, polos repetidos y ejemplos bilaterales con ROCs distintas sobre la misma expresión. Comparar valores con precisión extendida en regiones válidas y comprobar el diagnóstico fuera de ellas.
- **Recursos.** Estimar antes de admitir datos densos. Medir memoria, tiempo, escalas y latencia de cancelación por perfil. Los agrupamientos cooperativos tienen puntos de comprobación entre llamadas nativas y las reservas representan estimaciones.

NumPy, SciPy y SymPy ya son dependencias acreditadas. Se evaluará mpmath como comparador de precisión extendida, python-control y GNU Octave como contrastes independientes, Slycot como referencia para reducción balanceada y OpenModelica y FMPy como referencias arquitectónicas y de intercambio. Una incorporación como dependencia requiere evidencia científica y validación de distribución.

### Perfil inicial de LQR

El problema nominal de horizonte infinito usa costes hermíticos con Q semidefinida positiva y R definida positiva, sin término cruzado. El motor exige estabilizabilidad de `(A,B)` y detectabilidad respecto de un factor de Q. El perfil limita la dimensión inicial a 64 estados y 64 actuadores y usa una reserva estimada basada en el tamaño del lápiz matricial. Se acepta un residuo normalizado de Riccati de hasta `1e-10`, con una prueba separada de estabilidad del modelo obtenido. Los oráculos escalares son las soluciones positivas de las ecuaciones cuadráticas de continuo y discreto. El oráculo MIMO usa sistemas diagonales analíticos trasladados a coordenadas complejas unitarias. [CARE](https://docs.scipy.org/doc/scipy/reference/generated/scipy.linalg.solve_continuous_are.html) · [DARE](https://docs.scipy.org/doc/scipy/reference/generated/scipy.linalg.solve_discrete_are.html)

### Perfil inicial de álgebra lineal numérica

Se admiten matrices densas reales o complejas de hasta 512 filas y 512 columnas, con un presupuesto estimado en función de las dimensiones y del número de lados derechos. Los resultados identifican el rango numérico mediante `σᵢ/σ₁ > rcond`. Se usa `max(m,n)·eps` por defecto. Los resultados de factorización conservan la escala de entrada por separado. Las pruebas de aceptación reconstruyen la matriz, verifican ortogonalidad, comprueban las cuatro identidades de Moore–Penrose y comparan soluciones y espacios nulos conocidos. Se mide el residuo relativo al lado derecho y el error normwise hacia atrás. El error hacia adelante requiere un oráculo o una cota que considere el condicionamiento.

### Perfil inicial de problemas de valor inicial

Se verifica la evolución de hasta 64 estados desde un tiempo inicial explícito. El perfil inicial limita a 50.000 pasos y 500.000 evaluaciones de la derivada. Los métodos de paso fijo deben mostrar órdenes medidos dentro de ±0,2 de 1, 2 y 4 contra la solución exponencial. El error final estimado por refinamiento se acepta como indicación cuando la evolución es regular y entra en el régimen asintótico. Los métodos adaptativos comparan osciladores, problemas rígidos y eventos con oráculos independientes y conservan el historial de pasos aceptados. Las tolerancias controlan el error local. La cancelación se comprueba entre evaluaciones de la derivada y entre pasos. [SciPy, problemas de valor inicial](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html)

### Perfil inicial de derivación e integración

Los oráculos de gradiente, Jacobiano, Hessiano y derivadas direccionales se obtienen de polinomios y funciones trigonométricas. Deben coincidir dentro de `rtol 1e-6` y `atol 1e-8` en escalas moderadas. El perfil de derivación es de hasta 32 variables. La cuadratura compara polinomios, integrales impropias con antiderivada conocida e integrales complejas. Los casos regulares de Simpson, Gauss y cuadratura adaptativa deben alcanzar `rtol 1e-8` y `atol 1e-10` con el tamaño declarado en la prueba. Para el trapecio se verifica el orden dos. Las cuadraturas impropias se dividen donde se declaren singularidades, y los avisos de convergencia impiden acreditar un valor. La evaluación numérica por sí sola sólo estima la integral. [SciPy, QUADPACK](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.quad.html) · [SciPy, nodos de Gauss–Legendre](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.roots_legendre.html)

### Perfil inicial de búsqueda de raíces

La aceptación numérica requiere un residuo explícito. El ancho del intervalo, el tamaño del paso y el estado del algoritmo se registran por separado. Se comprueban casos polinómicos y no lineales con raíz conocida, raíces múltiples, iteraciones que se estancan, cambios de signo debidos a discontinuidades y sistemas sin solución. Para oráculos bien condicionados se usa `rtol 1e-8` y `atol 1e-10`. Bisección y Brent requieren continuidad y un intervalo con cambio de signo o un extremo que satisfaga la tolerancia de residuo. El método híbrido para sistemas se limita inicialmente a 32 variables reales.

### Compilación inicial de diagramas lineales

La realización SISO histórica se compila a un único `StateModel` que conserva los estados de todos los bloques. El perfil admite hasta 128 bloques y 128 estados con un dominio y un reloj comunes. Se valida el orden topológico de dependencias instantáneas. Los lazos lineales se resuelven como `(I−DP)v = Cx+DQ·u` cuando el recíproco del condicionamiento supera `1e-10`. Un circuito singular o demasiado condicionado se informa por separado. Los oráculos incluyen una realimentación instantánea de ganancia cerrada conocida, una interconexión dinámica de primer orden y un estado autónomo ausente de la transferencia de estado cero. El perfil multitasa se valida en un incremento posterior.

### Perfil inicial de ecuaciones en derivadas parciales

Calor y ondas en una dimensión usan una malla espacial uniforme y paso temporal fijo. Se acepta calor explícito con `αΔt/Δx² ≤ 1/2` y onda explícita con `cΔt/Δx ≤ 1`. Los experimentos con modos seno y coseno verifican errores de orden dos bajo refinamiento compatible y conservación de masa en calor aislado. Poisson se restringe a rectángulos regulares bidimensionales con borde Dirichlet. La solución fabricada verifica orientación de los ejes, contorno y residuo del operador discreto. Se comparan al menos tres mallas para convergencia, con un orden aceptable entre 1,8 y 2,2. [MIT, estabilidad por von Neumann](https://math.mit.edu/classes/18.300/Notes/Notes_vNSA.pdf) · [SciPy, transformada seno discreta](https://docs.scipy.org/doc/scipy/reference/generated/scipy.fft.dstn.html)

### Perfil inicial de interpolación y aproximación

Se usan nodos estrictamente crecientes. Se distinguen los puntos interpolados, los extrapolados y los que quedan fuera de alcance. Las familias locales admiten hasta 4.096 observaciones. Para los polinomios globales se limita el perfil a 128 nodos y se mide la separación relativa. Se comprueba la reproducción de polinomios con oráculos de grado conocido, la forma monótona en PCHIP, el residuo de mínimos cuadrados contra el producto normal y una regularización lineal con solución independiente. Para escalas moderadas se usa `rtol 1e-8` y `atol 1e-10`. [SciPy, Lagrange baricéntrico](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.BarycentricInterpolator.html) · [SciPy, PCHIP](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.PchipInterpolator.html)

### Perfil inicial de optimización

Se trabajan funciones reales de hasta 32 variables. Los oráculos incluyen cuadráticas convexas, un óptimo en un límite, mínimos cuadrados con residuo no nulo, restricciones de igualdad y desigualdad activas y un dominio infactible. Se comprueba factibilidad con un máximo de violación explícito. Cuando hay derivadas o multiplicadores se calcula un residuo independiente de estacionariedad. Se informa terminación local y se conserva la estimación incluso si la factibilidad o la convergencia quedan sin acreditar. [SciPy, minimización](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.minimize.html)

### Perfil inicial de transformadas numéricas

La evaluación compleja distingue un valor algebraico de un punto acreditado en la ROC. La inversión Z usa un contorno circular en una ROC explícita y compara dos refinamientos, conservando el indicador de redondeo. Los oráculos incluyen colas causales, anticausales, sumas bilaterales y retardos o avances finitos. En Laplace se admite inversión numérica para racionales reales estrictamente propias y causales en tiempos positivos. Se comparan dos órdenes de de Hoog con oráculos de polo simple, polo repetido, oscilación y crecimiento. En los perfiles acreditados se usa `rtol 1e-7` y `atol 1e-10`. [mpmath, métodos de inversión de Laplace](https://mpmath.org/doc/current/calculus/inverselaplace.html) · [NumPy, convención de la FFT inversa](https://numpy.org/doc/stable/reference/generated/numpy.fft.ifft.html)
