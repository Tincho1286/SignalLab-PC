# Calculadora simbólica

[Documentación](README.md) · [Convenciones matemáticas](conventions.md) · [Argumentos, comandos y referencias](engineering/phase_11/CAS_VERIFICATION.md)

El CAS trabaja con fórmulas, matrices, ecuaciones y transformadas en una hoja de cálculo simbólico. Cada evaluación deja un resultado con número propio. Podés retomarlo en otra celda, guardar la hoja o enviar un objeto compatible a una herramienta de SignalLab.

![Hoja CAS de SignalLab con la solución exacta de x al cuadrado igual a dos y su referencia r1](assets/engineering-cas.png)

## Sintaxis y referencias

- Escribí una expresión en **Expresión** y presioná **Enter** para evaluarla. **Mayús+Enter** agrega una línea. **Comandos…** permite buscar una plantilla por nombre, argumento o alias.
- Usá `*` para multiplicar, `^` para potencias, `i` para la unidad imaginaria y `pi` para π. La fracción `1/3` conserva un valor racional exacto.
- `a := 3/5` asigna una variable, y `f(x) := x^2+a` define una función. En `solve(x^2=2,x)`, el signo `=` forma una ecuación. La asignación usa `:=`.
- `r1` hace referencia al resultado de la celda 1 en la hoja. `ans` corresponde al último resultado evaluado. Si ya hay cálculos en la hoja, consultá el identificador que aparece junto a la salida y usalo en lugar de `r1`.
- Podés elegir **Ampliar fórmula** para leer expresiones extensas. La referencia conserva el objeto matemático, incluidos los supuestos, las restricciones de dominio y los metadatos disponibles.

## Obtener raíces exactas y aproximadas

En una hoja vacía, ejecutá estas dos celdas en orden.

```text
solve(x^2-2,x)
approx(r1,12)
```

La primera devuelve $\{-\sqrt{2},\sqrt{2}\}$. La segunda devuelve aproximaciones con 12 dígitos significativos. Podés comprobar ambas sustituyéndolas en $x^2-2$.

`solve_real(expr,x)` busca soluciones en los reales. `solve_in(expr,x,a,b)` restringe la búsqueda a un intervalo real cerrado. Para polinomios, `poly_roots(expr,x)` devuelve las raíces y sus multiplicidades. `nsolve(cos(x)-x,x,1)` busca una raíz local cerca de 1. En ese caso da aproximadamente 0,739085133215161. Comprobá el residuo y usá varias semillas cuando el problema pueda tener otras raíces.

Los alias `evalf` y `N` se refieren a aproximación numérica. El comando `exact` propone una forma exacta para una entrada aproximada. Esa propuesta debe contrastarse con los datos y la precisión de origen.

## Respetar condiciones y supuestos

Simplificá una fracción y volvé a evaluarla usando su referencia.

```text
cancel((x^2-1)/(x-1))
subst(r1,x,2)
subst(r1,x,1)
```

El primer resultado es $x+1$ válido para $x\ne 1$. La segunda celda da 3. La tercera señala que el punto está fuera del dominio original. Si la pregunta es por el valor límite en ese punto, resolvé el límite por separado.

`assume(a>0)` registra que $a$ es positivo. Con ese supuesto, `simplify(sqrt(a^2))` devuelve $a$ bajo la condición registrada. `purge(a)` quita el supuesto o la definición para cálculos posteriores. Revisá **Variables y supuestos…** antes de resolver una familia de ecuaciones. Una restricción de una hoja anterior puede cambiar el conjunto de soluciones.

Para llevar una fórmula temporal condicionada al generador, probá `assume(t>=1)` y luego `t+2`. Seleccioná el segundo resultado y elegí **Usar expresión en… → Señal continua**. El generador carga el inicio en 1 s y verifica que se mantenga dentro del dominio. Con paso de 0,5 s y cinco puntos, se obtienen los valores 3, 3,5, 4, 4,5 y 5. El estado de repetición de un borrador anterior se desactiva al cargar la fórmula.

## Límites de funciones por tramos

Para estudiar un salto, escribí cada comando en una celda de la versión en desarrollo.

| Comando | Qué calcula | Resultado |
| --- | --- | --- |
| `limit(where(x<0,1,3),x,0,left)` | Límite por la izquierda | 1 |
| `limit(where(x<0,1,3),x,0,right)` | Límite por la derecha | 3 |
| `subst(where(x<0,1,3),x,0)` | Valor en el punto | 3 |

El límite bilateral no existe porque los dos lados difieren. Si cambiás la condición a `x<=0`, el valor en el punto pasa a ser 1 y los límites laterales siguen iguales. En un punto finito, omitir el último argumento de `limit` equivale a elegir `right`.

Si un impulso de Dirac coincide con ese salto, el producto no determina un área única. Para modelar un impulso de área 3 en el origen, escribí directamente `3*Dirac(t)`. Si la discontinuidad está lejos de la posición del impulso, el peso se evalúa en su posición.

## Derivadas, sumas y matrices

| Operación | Entrada de ejemplo | Resultado verificable |
| --- | --- | --- |
| Derivada | `diff(sin(x),x)` | $\cos x$. |
| Integral definida | `integrate(x^2,x,0,1)` | $1/3$. |
| Límite | `limit(sin(x)/x,x,0)` | $1$. |
| Sumatoria | `sum(n,n,1,10)` | $55$. |
| Polinomio de una matriz | `charpoly(matrix([[2,1],[1,2]]),s)` | $s^2-4s+3$. |
| Autovalores | `eigenvalues(matrix([[2,1],[1,2]]))` | $1$ y $3$, de multiplicidad uno. |

`derive` es un alias de `diff` y `summation` de `sum`. Para solicitar una operación formal, `integral(x^2,(x,0,1))` deja la integral escrita. El informe distingue una solicitud formal, un término que el motor dejó pendiente y una aproximación calculada.

### Cómo se recorren los índices

En `sum` y `prod` los límites finitos deben ser enteros. Si escribís `sum(n,n,1,m)`, la hoja conserva esa condición sobre $m$ y la comprueba cuando le asignás un valor. Para una serie infinita podés usar `-oo` como límite inferior u `oo` como límite superior.

Cuando los límites están en orden creciente, el recorrido incluye ambos extremos. Al invertirlos se toman los índices estrictamente interiores y se cambia el signo de la suma o se invierte el producto.

| Cálculo | Índices usados | Resultado |
| --- | --- | --- |
| `sum(n,n,2,5)` | 2, 3, 4 y 5 | $14$ |
| `sum(n,n,5,2)` | 3 y 4 | $-(3+4)=-7$ |
| `prod(n,n,5,2)` | 3 y 4 | $1/(3·4)=1/12$ |
| `sum(1/n,n,1,0)` | Ninguno | $0$ |
| `prod(n,n,1,0)` | Ninguno | $1$ |

En una suma anidada, cada paréntesis agrupa el índice con sus dos límites. En `sum(n,(n,1,k),(k,1,3))`, el índice exterior $k$ recorre 1, 2 y 3. Las sumas interiores valen 1, 3 y 6, así que el resultado es 10.

## Transformadas y resultados reutilizables

Empezá otra hoja vacía y calculá la Z de una exponencial derecha. Recuperá la señal desde el resultado de la primera celda.

```text
z_transform((1/2)^n*step(n),n,z)
inverse_z_transform(r1,z,n)
dtft(2*impulse(n-3),n,w)
```

La transformada Z es $z/(z-1/2)$ con región de convergencia $\lvert z\rvert>1/2$. La inversa recupera $(1/2)^n u[n]$. La tercera celda da $2e^{-3j\omega}$, con $\omega$ en rad/muestra. Los comandos `fourier_transform(expr,t,w)` y `inverse_fourier_transform(expr,w,t)` usan tiempo continuo y rad/s. Revisá la región de convergencia al invertir fórmulas que podrían corresponder a más de un soporte.

Elegí una celda y abrí **Usar resultado en…** para ver los destinos compatibles. **Cargar resultado…** retoma un objeto del proyecto. La referencia a un resultado conserva datos que pueden perderse si copiás únicamente su fórmula impresa, como el reloj de las muestras o la región de una transformada. Guardá el trabajo desde **Archivo → Sesiones** para conservar la hoja, las definiciones y sus relaciones con el proyecto. [Sesiones e intercambio](file-formats.md)
