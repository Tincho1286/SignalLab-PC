# CAS · Verificaciones complementarias de Fase 12

La [matriz de Fase 11](../phase_11/CAS_VERIFICATION.md) conserva las referencias históricas. Este suplemento identifica casos adicionales. El inventario indica qué pruebas consultar. Para saber si una revisión aprueba hay que ejecutar las pruebas sobre esa revisión.

## Historial de ecuaciones y sustitución

El intérprete conserva las relaciones sin evaluarlas al ingresarlas. El texto de almacenamiento de SymPy omite esa decisión. Al reconstruir una celda, una expresión como `x+1=x+2` se convertía en un booleano y dejaba de estar disponible como ecuación. Ahora se conservan los dos miembros con su operador al recuperar una igualdad, una desigualdad o una comparación. Los valores booleanos explícitos siguen siendo booleanos. Una hoja que solo retenga el booleano ya evaluado carece de información para reconstruir los operandos.

En `subst(x+y,{x:2,x:7})` el segundo valor reemplazaba al primero sin aviso. El CAS ahora comprueba que las claves sean distintas después de evaluarlas, tanto al leer una expresión como al recuperar valores. La misma comprobación detecta la colisión entre 1 y 2/2. El error deja disponible la última respuesta para corregir la sustitución.

Las pruebas de `test_cas_worksheet` verifican el paso por JSON, las referencias `ans` y `r1`, ecuaciones dentro de listas, aproximación y resolución de identidades y contradicciones. Las pruebas de `test_cas_numerical_handoff` cubren la [conversión a herramientas numéricas](PERFORMANCE.md), los cambios de dominio, las referencias de proyecto, la cancelación y la independencia de las matrices recuperadas.

## Ejemplos ejecutables de la Biblioteca

`tests/test_cas_library_examples.py` lee las 77 fichas de `assets/library/cas.json` y ejecuta 131 celdas. Cada ficha comienza con una hoja vacía. Dentro de la ficha se mantiene el orden de los ejemplos para poder comprobar asignaciones, referencias al resultado anterior y liberación de variables.

La prueba recupera cada valor desde la representación que guarda la hoja y lo contrasta con referencias escritas por separado. Comprueba índices y fases en las matrices de muestras, multiplicidades, intervalos, restricciones y convenciones de las variables. Para la cúbica x³−3x+1 usa la identidad del ángulo triple con x=2 cos θ. En la forma exponencial se comprueban tanto la presentación como el valor complejo recuperado.

Dos regresiones afectan la interpretación del resultado. Una ecuación explícita como y(x)=C₁ exp(x) puede estar resuelta aunque quede libre la constante de integración. Una dependencia desconocida en el lado derecho mantiene el aviso de cálculo pendiente. En los conjuntos de soluciones, un extremo abierto infinito describe un intervalo sin cota. Un infinito que aparece como valor del resultado sigue recibiendo la clasificación de dominio extendido.

Para repetir esta revisión desde la raíz del proyecto, ejecutar `python -m unittest discover -s tests -p "test_cas_library_examples.py"`. El alcance es la colección de ejemplos de estas fichas. El inventario de alias, el resto de los artículos y la validación visual tienen comprobaciones independientes.

## Referencias por comando

| Comando | Resultado esperado y método | Pruebas |
| --- | --- | --- |
| `fresnelc(x)` | Integral de cos(πt²/2) desde cero hasta x. Cuadratura independiente en seis puntos, paridad impar, derivada de C(2x) y límites ±1/2. | `tests/test_cas_fresnel.py` |
| `fresnels(x)` | Integral de sen(πt²/2) desde cero hasta x. Mismos controles de normalización y reutilización de la celda exacta mediante approx(ans,17). | `tests/test_cas_fresnel.py` |
| `solve_real(expr,x)` | Para 0 ≤ x < 2 la solución incluye cero y excluye dos. Se prueban intersecciones, uniones, supuestos enteros y puntos eliminados por el dominio. | `tests/test_cas_solve_contracts.py` |
| `solve(expr,x)` | La lista de condiciones para una incógnita exige soluciones comunes. La lista de incógnitas devuelve tuplas en el orden declarado. | `tests/test_cas_solve_contracts.py` |
| `nsolve(expr,x,semilla)` | Se contrasta cada ecuación con su propia escala. Se prueban raíces múltiples, escalas entre 10⁻⁸⁰ y 10⁸⁰, sistemas con incógnitas reordenadas, exclusiones irracionales y funciones que solo tienden a cero en el infinito. | `tests/test_cas_local_roots.py` |
| `arg`, `atan2`, `mod` y `%` | La cancelación de dos términos iguales conserva las exclusiones del origen polar y del divisor nulo al reutilizar funciones. | `tests/test_cas_local_roots.py` |
| `linsolve(ecuaciones,variables)` | Se comprueban sistemas determinados, incompatibles y con variables libres. Un error de dimensiones no reemplaza el último resultado de la hoja. | `tests/test_cas_solve_contracts.py` |

## Sistemas con parámetros

Al resolver `a*x=b`, cualquier división por a exige distinguir el caso a = 0. Con ambos coeficientes nulos se conserva el dominio solicitado, incluido el intervalo de `solve_in`. Si a = 0 y b ≠ 0 el conjunto es vacío. La misma distinción se aplica en cada paso de eliminación de un sistema lineal.

En `tests/test_cas_solve_contracts.py` se sustituyen 25 pares de enteros en cada una de cinco familias de matrices. Para los sistemas determinados se compara con la regla de Cramer. En los singulares se comprueban los rangos de ambas matrices, la cantidad de variables libres y la igualdad original. Se ejercitan además los denominadores excluidos, el orden de las incógnitas y la cancelación sin modificar la hoja.

Si la matriz tiene más de 512 coeficientes, más de 24 incógnitas o la eliminación necesita más de 16 bifurcaciones, se conservan las ecuaciones originales como conjunto pendiente. Estos límites afectan al desarrollo explícito de casos con parámetros. No modifican los sistemas numéricos ni certifican la clasificación de sistemas no lineales.

## Reutilización de resultados simplificados

Si se define `q:=x/x` y luego `x:=y/y`, el valor almacenado de ambas expresiones es 1. La segunda asignación introduce la restricción y ≠ 0. Tanto `q` como la referencia a la primera celda deben conservarla. Las asignaciones sucesivas se resuelven en el ámbito de la celda actual. Los argumentos de una función se sustituyen simultáneamente para evitar que un parámetro capture un símbolo externo.

La prueba `tests/test_cas_domain_reuse.py` incluye la reapertura JSON y SLPROJ, cambios de supuestos, intentos de asignación circular y funciones por partes. La transferencia a Métodos numéricos comprueba los ceros y polos de restricciones racionales con numerador y denominador de grado acotado a ocho. Se conservan hasta ocho intervalos reales representables. Si la condición no puede expresarse en esos intervalos, la herramienta rechaza la transferencia.

## Restricciones de parámetros al importar sistemas

En Análisis de sistemas, ingresá `a/a/(s+1)` en el dominio continuo. La simplificación da 1/(s+1) bajo la condición a ≠ 0. Al importar en la primera celda del CAS, `subst(r1,a,2)` conserva esa transferencia y `subst(r1,a,0)` debe señalar que el valor queda fuera del dominio. La misma condición se conserva si se ingresa `a/a` como numerador y `1,1` como denominador. Mientras falte asignar un parámetro restringido, la aplicación conserva la definición simbólica sin generar coeficientes numéricos incondicionales.

En el dominio discreto, `z/(a*z+1)` admite a = 0. La transferencia se convierte en z, un avance de una muestra. En cambio, una recurrencia ingresada con numerador `1` y denominador `a,1` exige a ≠ 0 para despejar la salida actual. En `(a*z+b)/(a*z+b)` solo se anula el polinomio completo si a y b valen cero a la vez. Un cero aislado del polinomio en el plano z permite la continuación racional.

El control inspecciona divisores con parámetros antes de simplificar. Cuando el divisor depende de la coordenada, comprueba si todos los coeficientes de su numerador polinómico se anulan. Las restricciones interiores de una función por tramos no se proyectan sobre las otras ramas. La prueba cubre divisores racionales y factores escalares en expresiones trascendentes. Queda pendiente una caracterización general de las singularidades dependientes de la rama.

## Notación científica y despacho de cálculos

La hoja CAS, el lector de notación y el motor simbólico recuperan los decimales del texto original. Se estima el costo de construir el racional antes de expandir el exponente. Para `1e400` o `1e-400` como numerador y como ambos coeficientes del denominador continuo, la normalización exacta produce 1/(s+1) en ambos casos. Con denominador unitario se conserva la expresión exacta y se informa que no hay una realización numérica representable.

El ensayo de integración verifica la importación al CAS, la sustitución de parámetros, las máscaras de una gráfica condicionada y el rechazo de ejes incompatibles. Contrasta la recurrencia y[n]−y[n−1]/2=1 con su suma geométrica y la convolución causal de 1 con t con el área t²/2 para t positivo. Una operación de integración desconocida se rechaza para evitar devolver una convolución por defecto.

En Windows con Qt fuera de pantalla pasaron las 132 pruebas dirigidas del siguiente lote. La medición global de cobertura requiere una ejecución integral posterior.

```text
python -B -X utf8 -m unittest test_symbolic_dispatch_contracts test_cas_lti test_math_expression_systems test_math_contracts.ScalarContracts test_math_contracts.SystemContracts test_health_exchange test_noncausal_design test_workbench_lti_sources test_workbench_system_surfaces test_cas_domain_reuse test_signal_notation test_inverse_numeric_display test_cas_worksheet.CasWorksheetTests.test_numerical_root_and_large_exact_integer test_math_transform_workflows
```

## Raíces reales y precisión de la hoja

Con coeficientes racionales, la búsqueda real de grado tres en adelante usa aislamiento de raíces. Para las cúbicas y cuárticas en el dominio complejo se usa el conjunto aislado si la cuenta de raíces reales con multiplicidades alcanza el grado. En caso contrario se mantiene la búsqueda compleja. El criterio no depende de un umbral para descartar partes imaginarias.

La verificación de `solve_real(x^3-3*x+1,x)` compara las tres raíces con 2 cos(kπ/9) para k igual a 2, 4 y 8. En `solve(x^4-10*x^2+x+1,x)` las cuatro raíces reales antes mostraban residuos imaginarios de orden 10⁻²⁵. La prueba sustituye los valores mostrados en el polinomio. La ecuación ((x−1)²+10⁻⁶⁰)(x−3)=0 conserva también las dos soluciones complejas 1±j10⁻³⁰.

La vista aproximada distingue las raíces cercanas con hasta 64 cifras significativas y advierte si la representación aún coincide. La hoja conserva los valores exactos. Se probó además la reapertura de la ecuación de cuarto grado con término independiente 1,403×10¹². Pasaron 78 pruebas en Windows con Qt fuera de pantalla.

```text
python -B -X utf8 -m unittest test_cas_solve_contracts test_cas_worksheet test_cas_assumptions test_cas_domain_reuse test_desktop_session.DesktopSessionTests.test_cas_quartic_stays_readable_after_reopening_and_opens_the_exact_form test_phase11_cas_reference
```

## Reproducción

Para comprobar un cambio de grado, ingresá `solve(a*x^2+b*x+1=0,x)` en la primera celda. Con `subst(r1,{a:0,b:2})` la ecuación es lineal y la raíz es −1/2. Si ambos parámetros son cero queda 1 = 0 y el conjunto es vacío. La sustitución descarta las ramas incompatibles antes de evaluar sus cocientes. Tras dieciséis casos explícitos, cualquier grado restante se conserva con su condición.

```text
python -B -X utf8 -m unittest tests/test_cas_fresnel.py tests/test_cas_solve_contracts.py tests/test_cas_domain_reuse.py
python -B -X utf8 tools/audit_cas_commands.py --output work/cas-commands.json
```

Los extremos de la cuadratura son −3, −0,125, 0, 0,5, 1 y 2,75. La tolerancia absoluta entre la celda aproximada y la integral es 2 × 10⁻¹⁴. La comprobación exacta de la derivada distingue esta convención de la que integra cos(t²) o sen(t²).

## Verificación de raíces locales

Un residuo absoluto pequeño aceptaba valores espurios en `1/x` y en `1e-30*(x^2+1)` con semillas reales. La iteración ahora normaliza cada ecuación por separado y usa 50 dígitos internos. Para polinomios escalares racionales de grado acotado se eliminan las multiplicidades durante la búsqueda. Se verifica la ecuación original antes de redondear la salida a 15 dígitos.

El residuo se compara con la suma de las magnitudes de los términos y la variación local ponderada por cada coordenada, con peso máximo uno. Se exige una razón de hasta 10⁻²⁰. Si una exclusión de igualdad a cero se aproxima a menos de 10⁻³⁵ en esa escala, se rechaza el candidato por falta de separación numérica. Estas comprobaciones son locales. Una búsqueda fallida puede requerir otra semilla y las cifras internas no garantizan 15 dígitos correctos en problemas mal condicionados.

## Sistemas no lineales en la hoja CAS

El solucionador multivariable aceptaba candidatos de las ecuaciones transformadas sin comprobar siempre las ecuaciones de entrada. Por ejemplo, `solve([sqrt(x)=x-2,y=x],[x,y])` devolvía también (1, 1). La sustitución en la primera ecuación da 1 = −1. Otra prueba con `y=(x^2-1)/(x-1)` y `x^2=1` dejaba libre x aunque solo vale −1.

Cuando es posible se despejan coordenadas con coeficientes racionales constantes y se resuelve la última incógnita con el motor escalar. La reconstrucción respeta el orden solicitado. Las familias periódicas comparten el parámetro entre coordenadas. Para los conjuntos finitos se comprueban las ecuaciones originales y se conservan las exclusiones de dominio. Si la verificación queda pendiente se muestra la condición que falta resolver. La comprobación de candidatos por sí sola no certifica que un solucionador simbólico general encuentre todas las raíces.

Se contrastaron 68 sistemas de la forma `sqrt(x)=x-c`, `y=m*x+1` en el orden [y,x]. Se recorrieron los enteros c de −8 a 8 y m en {−2, −1, 1, 2}. Como referencia independiente se tomó t = (1 ± √(1 + 4c))/2, conservando las ramas con parte real positiva o con parte real nula e imaginaria no negativa. Para cada t se comparó el par (m·t² + 1, t²). Coincidieron la cantidad de soluciones y los valores, con comparación entera para cuadrados perfectos reales y tolerancia absoluta de 10⁻¹⁰ para las demás coordenadas.

Los ejemplos de radicales y fracciones de la biblioteca se ejecutan al probar la hoja. Para repetir las pruebas dirigidas con la raíz y tests en PYTHONPATH se usa

```text
python -B -X utf8 -m unittest test_cas_solve_contracts test_cas_domain_reuse test_cas_assumptions test_cas_equations test_cas_local_roots test_cas_worksheet test_cas_states test_cas_library_examples
```

## Desigualdades periódicas y por tramos

Antes de la corrección, `solve_real(sin(x)>0,x)` daba solo (0, π) como respuesta exacta. Para un período positivo identificado, el CAS toma la solución en [0, T) y le suma kT con k entero. Si el dominio es un intervalo acotado, se recortan las copias con los límites indicados. Para evitar enumeraciones grandes, cuando los índices de los períodos extremos difieren en más de 64 se conserva la familia simbólica intersectada con el dominio.

En las comparaciones por tramos se respeta la primera condición verdadera y cada rama se evalúa en su propio dominio. Por ejemplo, `solve_real(where(x<0,1/x,0)>=0,x)` incluye el cero porque allí se aplica la segunda rama.

Se contrastaron 24 desigualdades de seno y coseno con cero usando <, ≤, > y ≥. Los argumentos fueron x, 2x + π/4 y −x + π/2. Para el intervalo [−2π, 2π) se comparó la pertenencia al conjunto con la evaluación directa en iπ/16 para i de −36 a 36, tratando como cero los residuos inferiores a 10⁻¹² en esos nodos. Coincidieron los 1.752 puntos. El lote de sistemas con `test_math_laplace_cas_coverage` agregó verificaciones de dominios y cálculo simbólico. Pasaron las 123 pruebas en Windows y el control estático de 702 archivos.

Queda pendiente el costo de las combinaciones trigonométricas con varias frecuencias. Se interrumpió una consulta exploratoria al solucionador subyacente con `sin(2*x)-cos(3*x)>0`. Las mediciones anteriores cubren una sola frecuencia por desigualdad.

## Comparación de dos armónicos

La consulta anterior se resolvió convirtiendo la suma de dos senos en un producto. Los cosenos se obtienen desplazando la fase y el signo de cada factor se determina entre sus ceros. Este tratamiento incluye cruces dobles, igualdades y extremos abiertos. Se aplica a dos tonos de igual amplitud, frecuencias con cociente racional y fases que sean múltiplos racionales de π. Para más de 128 cruces potenciales por ciclo, la igualdad conserva las familias de raíces y la desigualdad queda pendiente para evitar una expansión excesiva.

La llamada local a `calculate` con `solve_real(sin(2*x)-cos(3*x)>0,x)` tardó 0,242 s la primera vez y 0,040 y 0,038 s al repetirla en el mismo proceso de Windows. Se verificaron las seis raíces del período y los límites de los tres intervalos. Pasaron 126 pruebas dirigidas y el control estático de 703 archivos.

## Dominio de sumas y productos

La comprobación de dominio ordenaba los extremos antes de verificar las exclusiones. Así rechazaba `sum(1/n,n,2,0)` por el cero, aunque el único término usado es el de índice 1 y la suma vale −1. Para una serie infinita también podía rechazar una singularidad ubicada entre dos enteros.

El CAS ahora comprueba los índices recorridos. Exige extremos finitos enteros, conserva las restricciones sobre extremos simbólicos al reabrir la hoja y evalúa las condiciones de un límite interior dentro del recorrido exterior. En `sum(n,(n,1,k/k),(k,0,2))` la división por cero impide calcular la suma. Con el recorrido exterior de 1 a 2 el resultado es 2.

`python -m unittest test_cas_index_support` contrasta 196 combinaciones de extremos, operaciones y términos con y sin singularidad mediante enteros y fracciones de Python. También comprueba series infinitas, sustituciones después de guardar la hoja y llamadas con tres índices. Cuando una restricción simbólica no admite una reducción verificable, el cálculo puede solicitar límites concretos.
