# Interpolación y ajuste

En **Métodos numéricos → Interpolación y ajuste**, cargá una fila por par `(x,y)` en las dos columnas fijas. Los nodos reales se ingresan en orden creciente. En el gráfico se conservan las observaciones y la curva evaluada. Los métodos complejos muestran ambas componentes en ejes coordinados.

Lineal, Lagrange baricéntrico, Newton por diferencias divididas, spline cúbico y PCHIP interpolan los datos. El ajuste polinómico minimiza el residuo cuadrático, en una base de Chebyshev sobre `u = (x − centro)/escala`, con regularización opcional de los coeficientes no constantes. PCHIP preserva forma monótona de datos reales. Los polinomios globales pueden oscilar cuando los nodos están mal distribuidos. Se informa la razón entre las separaciones mínima y máxima y el residuo en los nodos. [SciPy, interpolación baricéntrica](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.BarycentricInterpolator.html) · [SciPy, PCHIP](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.PchipInterpolator.html)

Los puntos fuera del intervalo se guardan como no disponibles salvo que se active la extrapolación. La extrapolación se distingue por una línea discontinua y puede amplificar los errores. El ajuste o interpolación de observaciones parte de hipótesis distintas de las de reconstrucción de señales limitadas en banda.

El **Informe** muestra `f(x)` y la coordenada `u` usada internamente. **Usar función en…** permite copiar la expresión completa en términos de `x`. **Enviar a CAS** importa la expresión con los coeficientes numéricos y el dominio del modelo. Con más de 12 tramos, el informe y el CAS trabajan sobre el tramo seleccionado y la copia completa sigue disponible.

```python
from signallab_pc.numerical_application import NumericalRequest, run_numerical

request = NumericalRequest("interpolate", "linear", (),
                           (("nodes", [0, 1]), ("samples", [[0, 0], [2, 1]]), ("count", 5)))
result = run_numerical(request).result
print(result.model.formula())
```

El JSON equivalente se ejecuta con `python -m signallab_pc numerical --request curva.json --output resultado.json`. Las muestras guardan un par real e imaginario. El resultado conserva el intervalo, las observaciones, los puntos consultados, los valores y su condición de extrapolación.

En Windows se aprobaron 17 pruebas del motor, el Workbench y sus rutas relacionadas. Los oráculos verificaron reproducción de un cúbico complejo, monotonicidad, una regresión regularizada de pendiente 0,5 y la reapertura de observaciones complejas con puntos fuera de dominio.
