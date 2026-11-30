# Optimización numérica

En **Transformadas y cálculo → Métodos numéricos → Optimización numérica**, ingresá una función objetivo real del punto `x, y, …` o una expresión de residuo por línea si elegís mínimos cuadrados. Usá una estimación inicial por variable. El método escalar se define mediante un intervalo finito y compara los extremos.

| Método | Alcance |
| --- | --- |
| Gradiente | Descenso con búsqueda lineal. Proyecta sobre límites y admite un gradiente escrito o estimado. |
| Newton | Modelo cuadrático de región de confianza. Requiere gradiente y Hessiano. Una dirección de curvatura negativa descarta el diagnóstico de mínimo local. |
| BFGS y L-BFGS-B | Cuasi-Newton. L-BFGS-B admite límites por variable. |
| SLSQP | Límites, igualdades `h(x)=0` y desigualdades `g(x)≥0`. Verifica factibilidad y, cuando hay multiplicadores, estacionariedad, signo y complementariedad. |
| Mínimos cuadrados | Minimiza `½Σrᵢ²` con límites opcionales. Conserva el vector de residuos. |

El informe conserva el candidato y la causa de parada. La factibilidad y el residuo de estacionariedad se miden por separado. La gráfica muestra iteraciones aceptadas cuando el método las expone y evaluaciones del objetivo en escalar o mínimos cuadrados. Verificá la forma de la función, cambiá el punto inicial y compará soluciones cuando el problema sea no convexo. El perfil admite hasta 32 variables y operaciones en float64. [SciPy, métodos de minimización](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.minimize.html)

```python
from signallab_pc.numerical_application import NumericalRequest, run_numerical

request = NumericalRequest("optimize", "slsqp", ("x^2+y^2",), (
    ("initial", (0.5, 0.5)), ("constraints", (("eq", "x+y-1"), ("ineq", "x-0.8"))),
))
result = run_numerical(request).result
```

`request.document()` genera el JSON para `python -m signallab_pc numerical --request objetivo.json --output resultado.json`. Se conserva el historial y el vector candidato.

En Windows se aprobaron 19 pruebas de optimización y regresiones de los métodos numéricos. Los oráculos cubren mínimos interiores y en los límites, un punto estacionario con curvatura negativa, restricciones simultáneamente activas, un problema infactible, mínimos cuadrados con residuo y cancelación. El recorrido del Workbench comparó el informe y el registro del ejemplo con el óptimo `(0,8;0,2)` y valor `0,68`.
