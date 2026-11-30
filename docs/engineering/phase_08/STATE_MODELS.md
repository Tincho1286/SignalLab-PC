# Análisis y discretización de modelos de estado

`StateModel` conserva matrices complejas, orientación salida × entrada, estado inicial y reloj. El tiempo de un modelo discreto se expresa mediante su período en segundos. El análisis describe la dinámica interna. Una transferencia reducida puede conservar la respuesta de un canal y ocultar modos internos.

## Cobertura de los modos que no decaen

El criterio PBH mide el rango por modo de `[λI−A, B]` y de `[(λI−A)ᵀ, Cᵀ]`. Un rango completo en todos los modos no decrecientes permite estabilizar mediante realimentación o construir un observador convergente, respectivamente. En continuo la frontera es Re λ = 0 y en discreto es |λ| = 1. Los modos estrictamente estables pueden quedar fuera del alcance de las entradas o salidas.

La clasificación es numérica. Se reescala la matriz de cada prueba y se compara su menor valor singular con `max(m,n)·eps·σmax`. Los casos cercanos al umbral se marcan como indeterminados. Una deficiencia sobre un polo cercano a la frontera con signo numérico incierto tampoco acredita la clasificación. El perfil preliminar de PBH admite hasta 64 estados. En modelos de mayor orden se conservan los diagnósticos históricos junto con el aviso. [Stanford EE 363, subespacios invariantes y criterio PBH](https://ee363.stanford.edu/archive/lectures/inv-sub.pdf)

## Retención de primer orden

FOH modela una entrada lineal entre cada par de muestras. Si `Γ₀` y `Γ₁` son los pesos matriciales de los extremos de un intervalo, el estado físico evoluciona como `x[k+1] = Ad x[k] + Γ₀u[k] + Γ₁u[k+1]`. La realización discreta usa `q[k] = x[k] − Γ₁u[k]`, con `Bd = Γ₀ + AdΓ₁` y `Dd = D + CΓ₁`. Aquí `Γ₁ = ∫₀ᵀ exp(A(T−τ)) B τ/T dτ`. Para un integrador `Γ₁ = BT/2`. La comparación de estados iniciales requiere esa transformación. [SciPy, métodos de discretización](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.cont2discrete.html)

## API y CLI

```python
from signallab_pc.state_application import StateRequest, run_state, store_state

request = StateRequest("discretize", period_s=0.125, method="foh")
execution = run_state(model, request)
receipt = store_state(project, execution)
discrete_model = project.get(receipt["result_id"])
```

Para el análisis se usa `StateRequest("analysis")`. Las operaciones aceptan un `ExecutionContext` para memoria estimada, plazo y cancelación. El proyecto agrega los productos en una transacción e identifica valores y parámetros mediante huellas. La procedencia y el reloj se comprueban al reabrir una sesión.

La solicitud equivalente para la CLI es `{"schema": 1, "operation": "discretize", "period_s": 0.125, "method": "foh"}`. Guardala como `request.json` y usá el ID del modelo dentro de una sesión.

```text
python -m signallab_pc state --session entrada.json --record ID --request request.json --output resultado.json
```

## Regulador LQR

En el Workbench, analizá el modelo de estados y elegí **Regulador LQR** en **Control y observación**. Las matrices iniciales Q y R son identidad en sus espacios respectivos. Q pesa los estados y R pesa las entradas. Deben ser hermíticas, con Q semidefinida positiva y R definida positiva. La simulación posterior utiliza el sistema original con `u = v − Kx`. El modelo en lazo cerrado conserva el reloj y acepta una entrada externa v. Para estudiar la regulación a partir de un estado inicial, cargá ese estado y usá v = 0.

Desde Python se llama a `run_state(model, StateRequest("lqr", q=Q, r=R))`. El resultado contiene K, la matriz P del coste óptimo, los polos, la mínima distancia a la frontera de estabilidad y el residuo normalizado de Riccati. Para la CLI, el JSON usa `{"schema": 1, "operation": "lqr", "q": [[[1, 0]]], "r": [[[1, 0]]]}` en el caso escalar. Cada elemento de Q y R se expresa como un par real e imaginario. El proyecto conserva ese coste junto con el modelo resultante.

En continuo se resuelve la ecuación algebraica de Riccati para minimizar la integral de `xᴴQx + uᴴRu`. En discreto se minimiza la suma de esas contribuciones por muestra. Se verifica estabilizabilidad, detectabilidad respecto del coste Q, residuo y estabilidad del lazo cerrado. Un resultado próximo a los límites de precisión queda sin acreditar. El alcance es nominal, de horizonte infinito y con estado disponible. La estimación de estados desde las salidas corresponde a un observador o al filtro de Kalman. [Riccati continua](https://docs.scipy.org/doc/scipy/reference/generated/scipy.linalg.solve_continuous_are.html) · [Riccati discreta](https://docs.scipy.org/doc/scipy/reference/generated/scipy.linalg.solve_discrete_are.html)

## Asignación de polos y observador

**Control y observación** ofrece dos diseños nominales para modelos reales continuos y discretos de hasta 32 estados. La realimentación usa `u = v − Kx`. Se asignan los polos de `A − BK` y el modelo conserva la salida `y = (C − DK)x + Dv`. En el observador de orden completo, los polos de `A − LC` controlan la dinámica del error `e = x − x̂`. El modelo de estimación usa `u` y `y` en ese orden y entrega `x̂`. La actualización usa `L(y − Cx̂ − Du)`, con compensación del paso directo. Ambas realizaciones mantienen el período en discreto.

La asignación completa necesita rango suficiente. Se revisa el espectro obtenido sobre la matriz guardada y se presenta el error de polos normalizado junto con la relación singular de alcance y el margen firmado. El método de Yang–Tits admite pares conjugados y aplica cotas de multiplicidad ligadas al rango de entradas. Para polos exactamente repetidos de una sola entrada efectiva en el problema original o dual se usa evaluación de polinomio de Ackermann con un sistema lineal. Un modelo mal condicionado o con error por encima del perfil se rechaza. Estas comprobaciones describen el modelo nominal. [SciPy, asignación de polos y algoritmo de Yang–Tits](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.place_poles.html)

En Python se usa `StateRequest("place", poles=(-1+2j, -1-2j))` o `StateRequest("observer", poles=(0.2, 0.3))`. La solicitud de CLI usa pares `[real, imaginaria]` en `poles`, por ejemplo `{"schema": 1, "operation": "observer", "poles": [[0.2, 0], [0.3, 0]]}`. El informe y la realización quedan en Resultados con la procedencia del modelo de entrada. Los oráculos de Windows verificaron traza y determinante de polos repetidos y complejos, caída geométrica del error de estimación con paso directo no nulo, comprobación de rango, cancelación e intercambio con el Workbench.

## Simulación MIMO con entradas registradas

En **Simular estados y salidas**, cargá una señal temporal por entrada. Todas deben compartir origen y cuadrícula. El modelo discreto conserva su período y exige una muestra por actualización. En continuo elegí **Constante entre muestras (ZOH)** o **Lineal entre muestras (FOH)**. Se conserva el estado físico `x` en las trayectorias. El visor paso a paso de FOH muestra las contribuciones de las dos muestras que delimitan el intervalo. El reloj se conserva incluso con un origen distinto de cero.

```python
from signallab_pc.state_simulation import SimulationRequest, run_state_simulation, store_state_simulation

request = SimulationRequest(initial=(2,), interpolation="linear", separate=True)
execution = run_state_simulation(model, (source,), request)
receipt = store_state_simulation(project, execution)
```

En la CLI, guardá `request.document()` como JSON. La sesión de entrada debe contener el modelo y los registros de señal. Pasá una opción `--input` por canal en orden.

```text
python -m signallab_pc state --session entrada.json --record ID_MODELO --input ID_ENTRADA --request simular.json --output resultado.json
```

El grupo preparado guarda modelos, entradas, estado inicial, interpolación, relojes, trayectorias y un informe que las vincula. La simulación descarta el grupo completo si se cancela o si la procedencia de una entrada referenciada cambió. En FOH se conservan ambos pesos físicos junto con la realización discreta de estado desplazado. El oráculo integra una rampa con origen no nulo y comprueba estado, salida, contribuciones y reloj por separado.

## Valores singulares de la respuesta MIMO

El análisis frecuencial ofrece una figura de valores singulares en la misma cuadrícula que la matriz de respuesta. `σ₁(ω)` es la máxima ganancia de amplitud de salida para una entrada de norma unitaria a esa frecuencia. Los valores se ordenan de mayor a menor por frecuencia. Si un canal es singular, el conjunto de valores singulares de esa matriz queda sin dato, aunque otros canales sigan visibles. El escritorio y la CLI usan `run_state_frequency(model, StateFrequencyRequest(start, stop, count, normalized=...))`. El parámetro `normalized=True` usa rad/muestra para modelos discretos. Con `False` se usan rad/s. Guardá la solicitud de esquema 1 con `operation: frequency` y usá el mismo comando `state` de discretización. Se guardan el modelo, los canales y el informe de forma atómica. Se verificó una transferencia diagonal con un canal singular, la invariancia de la ganancia al rotar unitariamente las entradas y la reapertura de un resultado calculado sin Qt.

## Reducción balanceada

En **Reducción**, elegí cuántos estados conservar del último modelo analizado. El método resuelve las ecuaciones de Lyapunov de controlabilidad y observabilidad. Sus factores de Cholesky permiten calcular los valores singulares de Hankel. Una proyección balanceada retiene las direcciones con mayor acoplamiento entre entrada y salida. Se conservan D, el reloj y las dimensiones de entradas y salidas. El informe incluye residuos de Lyapunov, residuo de proyección y la cota teórica `2·Σ σ descartados` para el error entrada–salida desde reposo. [Moore, realizaciones balanceadas](https://algos.inesc-id.pt/projects/mor4less/Moore_81.pdf) · [Glover, cotas del error](https://doi.org/10.1080/00207178408933239)

Las matrices de puertos se normalizan antes de formar los términos cuadráticos de Lyapunov. La escala se recupera en los factores y se comprueba si los valores de Hankel y la cota se pueden representar. Con `A=diag(−1,−2)`, `B=10²⁰⁰ I` y `C=I`, el caso diagonal se verifica contra los valores de Hankel `10²⁰⁰/2` y `10²⁰⁰/4`. Ciertos modelos cuyo factor, valores singulares o cota exceden el rango de coma flotante se rechazan con un diagnóstico específico.

El perfil requiere un modelo internamente estable, con 2 a 32 estados y gramians numéricamente definidos positivos. Los cortes dentro de un grupo de valores de Hankel indistinguibles se rechazan. La respuesta con estados iniciales arbitrarios se estudia usando la proyección explícita y queda fuera de la cota de entrada–salida. Desde Python usá `StateRequest("reduce", order=1)`; en la CLI la solicitud equivalente es `{"schema":1,"operation":"reduce","order":1}`. Los oráculos continuos y discretos comparan con gramians escalares conocidos y verifican directamente la respuesta del modo eliminado, el paso directo y el período.

## Primera evidencia

En Windows se ejecutó `python -B -X utf8 -m unittest discover -s tests -p 'test_state*.py'` con 36 pruebas aprobadas. El oráculo de FOH integra una entrada lineal compleja en un modelo MIMO. Los oráculos de PBH incluyen modos diagonales estables e inestables, un bloque de Jordan y un polo casi sobre la frontera. La prueba de la CLI confirma que ejecuta sin importar Qt. También se verifica la reapertura, el rechazo por presupuesto y la cancelación antes del commit. Aprobó el lote de 37 regresiones de `test_toolbox` y `test_math_lti_workflows`. Este incremento todavía requiere la matriz acumulativa de candidato.

Tras incorporar LQR, el mismo comando aprobó 43 pruebas en Windows. Se verificaron los dos casos escalares de Riccati, la respuesta en lazo cerrado con paso directo, el oráculo MIMO complejo, el rechazo de hipótesis no satisfechas, la cancelación cooperativa y la publicación del modelo reutilizable desde el Workbench.

La simulación FOH añadió el oráculo de una rampa sobre un integrador y una prueba de lectura de resultados desde la CLI sin Qt. Se comprueban la separación de respuestas, los pesos del paso, el origen y los fallos de procedencia sin publicación parcial.
