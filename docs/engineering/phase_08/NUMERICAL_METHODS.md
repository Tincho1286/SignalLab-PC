# Derivación, integración y ecuaciones numéricas

Las herramientas están en **Transformadas y cálculo → Métodos numéricos**. Los métodos se eligen dentro de cada problema y la biblioteca abre la ayuda de la variante activa. La CLI y el Workbench comparten el evaluador de fórmulas, los diagnósticos y el formato del resultado.

## Cálculo diferencial e integral

Para derivar, cargá un punto real y una fórmula en `x`, `y` o `x1, x2, …`. El Jacobiano admite una componente por línea. La derivada direccional mide el cambio de `f(p + εv)` respecto de `ε`. El vector puede tener norma distinta de uno. Las diferencias centrales y Richardson comparan pasos sucesivos. Sus indicadores presuponen regularidad de la función y pueden verse afectados por el redondeo.

Para integrar, cargá uno o dos intervalos. Trapecio, Simpson y Gauss–Legendre aceptan un rectángulo finito y comparan dos resoluciones. Simpson requiere un número par de subdivisiones. La cuadratura adaptativa acepta un intervalo y extremos infinitos. Dividí el intervalo en singularidades o discontinuidades conocidas para tratar sus tramos por separado. Un resultado finito sólo acredita la aproximación que informa el método. La existencia de una integral impropia se establece con sus hipótesis matemáticas. Las rutas simbólicas siguen disponibles desde el CAS. [SciPy, QUADPACK](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.quad.html) · [SciPy, Gauss–Legendre](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.roots_legendre.html)

Los ejemplos contrastan el gradiente `(15,10)` y el Hessiano de filas `(6,4)` y `(4,2)` para `x²y+y²+3x` en `(2,3)`, la integral doble de un polinomio complejo y la integral de `exp(−x)` en `(0,∞)`. Un integral con un polo interior declarado se verifica como insuficiente, incluso cuando una cancelación simétrica podría sugerir un valor principal.

## Ecuaciones no lineales

Brent y bisección requieren un intervalo y una función continua. Secante requiere dos valores iniciales. Newton usa una derivada ingresada o una aproximación central. Para iteración de punto fijo ingresá la función `g` de `x = g(x)`. El método híbrido para sistemas admite una estimación por incógnita y un Jacobiano opcional, con hasta 32 variables reales. Se conservan el candidato, los residuos, la causa de parada y todas las evaluaciones. Un punto se acepta sólo si su residuo está dentro de tolerancia. La convergencia local no establece unicidad. [SciPy, método de Brent](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.brentq.html) · [SciPy, método híbrido](https://docs.scipy.org/doc/scipy/reference/optimize.root-hybr.html)

## API, CLI y evidencia

```python
from signallab_pc.numerical_application import NumericalRequest, run_numerical, store_numerical

request = NumericalRequest("root", "brent", ("x^2-2",), (("interval", (0, 2)),))
execution = run_numerical(request)
assert execution.result.converged
key = store_numerical(project, execution)
```

Volcá `request.document()` como JSON para ejecutar `python -m signallab_pc numerical --request calculo.json --output resultado.json`. El registro conserva la solicitud, el resultado, el informe y la huella verificada. Los límites infinitos se escriben como textos `"-inf"` e `"inf"`.

El lote inicial en Windows aprobó 13 pruebas de cálculo, ecuaciones e interoperabilidad. Se comprobaron oráculos polinómicos, mejora al refinar, integrales convergentes y divergentes, raíces múltiples, pérdida de cambio de signo, parada por discontinuidad, problemas sin solución y cancelación. La interfaz seleccionó la ayuda y el informe de la operación activa. La prueba CLI reabrió el resultado sin importar Qt. Calificación acumulativa y perfiles finales de Linux pendientes.
