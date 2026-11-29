# Ecuaciones en derivadas parciales sobre mallas regulares

El Workbench reúne cuatro ecuaciones en **Transformadas y cálculo → Métodos numéricos → Ecuaciones en derivadas parciales**. La operación determina los campos visibles. Los espacios se expresan en metros y los tiempos en segundos.

| Ecuación | Modelo y datos |
| --- | --- |
| Calor | `uₜ = αuₓₓ` en un segmento. Se ingresa el campo inicial, difusividad, paso de tiempo y contorno fijo o aislado. |
| Onda | `uₜₜ = c²uₓₓ` en un segmento. Se ingresa campo y velocidad inicial, velocidad de onda y contorno. |
| Poisson | `Δu = f` en un rectángulo. Se ingresa una fuente interior y el valor en los cuatro lados. |
| Laplace | Mismo problema rectangular con fuente cero. |

En evolución, Dirichlet fija el campo de los extremos y Neumann impone derivada espacial nula. La condición de estabilidad del calor es `αΔt/Δx² ≤ 1/2`. La condición CFL de onda es `cΔt/Δx ≤ 1`. El informe muestra la relación calculada. El registro de calor incluye la integral espacial, que se conserva en el caso aislado. Los cuadros guardados pueden ser un subconjunto de los pasos realmente ejecutados. [MIT, análisis de estabilidad](https://math.mit.edu/classes/18.300/Notes/Notes_vNSA.pdf)

Poisson y Laplace diagonalizan el operador de cinco puntos mediante una transformada seno con datos de borde incorporados al término independiente. Se conserva una matriz con filas de y y columnas de x. El residuo en los nodos interiores mide el ajuste a la ecuación discreta. Para medir el error respecto de la ecuación continua, compará soluciones en mallas sucesivas. [SciPy, transformada seno discreta](https://docs.scipy.org/doc/scipy/reference/generated/scipy.fft.dstn.html)

El mapa muestra x y t en problemas evolutivos y x e y en problemas estacionarios. El perfil espacial permite elegir cualquier cuadro guardado. La vista del mapa puede reducir su malla para dibujarse más rápido. El registro conserva todos los valores originales.

## API y CLI

```python
from signallab_pc.numerical_application import NumericalRequest, run_numerical, store_numerical

request = NumericalRequest("field", "laplace", ("x+2*y",),
                           (("width", 2), ("height", 1), ("nodes", 9), ("nodes_y", 5)))
execution = run_numerical(request)
key = store_numerical(project, execution)
```

Usá el JSON de `request.document()` con `python -m signallab_pc numerical --request campo.json --output resultado.json`. El perfil de evolución admite hasta 4.097 nodos, 50.000 pasos y dos millones de valores guardados. El perfil rectangular admite hasta 512 nodos por eje. Los solucionadores usan diferencias finitas en mallas uniformes. La memoria se admite por estimación y la cancelación se comprueba entre pasos o entre transformadas nativas.

## Evidencia inicial en Windows

Aprobaron 11 pruebas de motores, recorridos y regresiones numéricas. Los oráculos incluyen modos analíticos de calor y onda con tres refinamientos, conservación de masa con extremos aislados, una solución manufacturada de Poisson en rectángulo, un campo armónico lineal y rechazo por CFL o contorno incompatible. La CLI preservó ejes, dimensiones y procedencia sin cargar Qt. El Workbench verificó el cambio entre mapa estacionario y perfil temporal.

El perfil de rendimiento de calor usa 32 y 64 intervalos para verificar también una exactitud absoluta frente a la solución continua de `2 × 10⁻⁴`. La malla preliminar de 24 intervalos acertaba el modo discreto a precisión de redondeo, con un error de truncamiento de `2,38 × 10⁻⁴`. El protocolo mide por separado el acuerdo con el factor exacto de la malla `1 − sen²(π/(2N))` por paso y el error frente al campo continuo.
