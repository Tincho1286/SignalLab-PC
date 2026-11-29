# Integración numérica de ecuaciones diferenciales ordinarias

En **Transformadas y cálculo → Métodos numéricos → Integración numérica de EDO**, definí un problema de valor inicial con una derivada por línea. Para una ecuación de segundo orden, escribí el sistema equivalente de primer orden. Por ejemplo, para `y″ = −y` cargá `y2` y `−y1`, con valores iniciales `1,0`. El botón **Cargar oscilador** prepara ese ejemplo. El oráculo es `y1 = cos(t)` e `y2 = −sen(t)`.

| Método | Parámetros y validez |
| --- | --- |
| Euler, Heun y RK4 | Número fijo de pasos. En problemas regulares y estables tienen órdenes globales uno, dos y cuatro. El refinamiento opcional repite la integración con medio paso y estima el error final de la malla original. |
| RK45 | Runge–Kutta adaptativo 5(4). La tolerancia relativa y la absoluta controlan el error local estimado. El paso máximo es opcional. |
| Radau y BDF | Métodos implícitos para problemas rígidos. Se pueden inspeccionar las evaluaciones de Jacobiano y factorizaciones guardadas. Radau usa estados reales. BDF complejo requiere una derivada holomorfa. |

El evento adaptativo usa una expresión escalar real de `t` y los estados. Por ejemplo, `y1−0.5` detiene la integración cuando el primer estado cruza 0,5. La dirección corresponde al orden de marcha y se interpola dentro del paso aceptado. Un paso puede cubrir varios cruces, o un contacto tangencial sin cambio de signo. La detección en esos casos exige un intervalo o un paso máximo adecuado. [SciPy, métodos y limitaciones de eventos](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html)

El resultado guarda los tiempos, toda la trayectoria, el número de evaluaciones y la causa de terminación. El Workbench muestra las curvas, el plano de fase de los primeros dos estados y el tamaño de paso. El informe distingue refinamiento de una cota de error global. Un presupuesto agotado o una solución fuera de rango interrumpe el cálculo antes de publicar registros.

## Interoperabilidad y perfil

```python
from signallab_pc.ode_application import OdeRequest, run_ode, store_ode

request = OdeRequest(("y2", "-y1"), (1, 0), (0, 6.283185307179586),
                     "rk4", (("steps", 128), ("estimate_error", True)))
execution = run_ode(request)
receipt = store_ode(project, execution)
```

`request.document()` produce el JSON de esquema 1 para ejecutar `python -m signallab_pc ode --request edo.json --output resultado.json`. La sesión conserva la misma solicitud, la trayectoria y las huellas del cálculo. Las trayectorias de paso fijo generan señales temporales por estado. Una integración hacia atrás conserva el orden en el informe y entrega la señal auxiliar con eje creciente. Las trayectorias adaptativas quedan almacenadas con la cuadrícula irregular del integrador.

El motor admite hasta 64 estados, 50.000 pasos aceptados y 500.000 evaluaciones de la derivada. Los formularios empiezan en 5.000 pasos admitidos y 100.000 evaluaciones. La frontera de aplicación limita el registro a un millón de valores de estado. La memoria se admite mediante una estimación. Las fórmulas numéricas tienen un límite de tamaño y un conjunto de operadores matemáticos explícito. La cancelación se comprueba entre evaluaciones, pasos y la publicación del registro preparado.

## Evidencia inicial en Windows

Las pruebas comparan órdenes de convergencia, error al refinar, osciladores, ecuaciones logísticas, un caso rígido de solución coseno, integración compleja hacia atrás y eventos dirigidos. El contraejemplo de Euler para `y′ = −50y` con paso 0,1 verifica que la recurrencia fuera de su región de estabilidad crece aunque la solución física decaiga. La CLI ejecuta sin Qt y reabre la sesión con señales de eje uniforme. La prueba del formulario compara diagnósticos y alternativas de gráfico. La calificación de candidato todavía requiere mediciones y matriz oficial de Windows y Linux.
