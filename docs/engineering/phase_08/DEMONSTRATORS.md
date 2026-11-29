# Demostradores de Fase 08

Los casos producen informes JSON con referencia, error y tolerancia. Los proyectos de los casos B y J se guardan junto con los informes y se pueden abrir en el Workbench. El informe de calificación identifica el SHA de cada ejecución y verifica las huellas de los archivos.

| Caso | Referencia independiente | Recorrido en el Workbench |
| --- | --- | --- |
| A · Representaciones de segundo orden | `0,5 − exp(−t) + 0,5 exp(−2t)` para un escalón desde reposo. `exp(−t)` para la parte debida a `x₀=(1,−1)`. | Biblioteca → **Escalón y condición inicial en una EDO**. Compará con la herramienta de respuesta al escalón para `1/(s²+3s+2)`. En Espacio de estados usá `A=[[0,1],[-2,-3]]`, `B=[[0],[1]]`, `C=[[1,0]]`, `D=[[0]]` y el estado inicial indicado. |
| B · Interconexiones | Ecuación por índices con períodos 0,1 y 0,15 s y retardo discreto. Lazo instantáneo de un sumador con solución `y=x/2`. | Abrí `cascade.slproj` y cargá su informe desde **Simular cascada multitasa**. En el editor de realización, conectá la entrada al signo `+` y realimentá la salida al signo `−`. Con ambas entradas positivas el lazo instantáneo se vuelve singular. |
| C · Diseño de control | Recurrencias geométricas para el error de estimación y el estado real. Solución escalar de Riccati `(1+√5)/2`. | Analizá `A=[1.1], B=[1], C=[1], D=[0.25], T=0.05` y fijá `0.5` para realimentación y `0.2` para observación. El observador recibe `u` y `y`. Probá LQR con `A=B=C=1`, `D=0`, `Q=R=1` y el mismo reloj. |
| D · Álgebra lineal | Reconstrucción LU, solución de recta por ecuaciones normales, pseudoinversa de un producto exterior y condición diagonal. | Biblioteca → **Ajustar una recta con tres observaciones**. En Álgebra lineal numérica usá además `A=[[1,2],[2,4]]` para la pseudoinversa y una diagonal `1,1e-9` para estudiar el rango. |
| E · Métodos numéricos | Derivadas de un polinomio, primitiva del seno, raíz cuadrada e interpolación exacta de una cúbica. | Biblioteca → **Cuadratura de sin(x)**. Probá `x²−2` con Brent en `[1,2]`, la interpolación de `x³−2x` y el gradiente de `x³y` en `(2,3)`. |
| F · Optimización | Mínimo de la distancia cuadrática a `(2,1)` sobre la recta `x+y=1`: el punto `(1,0)` también satisface `x≥0,8`. | Optimización numérica → SLSQP. Usá objetivo `(x-2)^2+(y-1)^2`, igualdad `x+y-1`, desigualdad `x-0.8`, e iniciales `(0,0)` y `(3,−2)`. Revisá factibilidad y parada. |
| G · EDO | `y=exp(−t)`. Orden observado al reducir el paso a la mitad. | Integración numérica de EDO → `-y1`, `y1(0)=1` y `t∈[0,1]`. Compará Euler, Heun, RK4 y RK45. |
| H · EDP | Separación de variables en calor y campo armónico fabricado `x²−y²`, con rechazo de un paso que viola CFL. | Biblioteca → **Campo armónico en un cuadrado**. Compará con calor en 1D desde `sin(pi*x)` con extremos fijos y dos mallas. |
| I · Transformadas y CAS | Pares de Laplace y Z, incluyendo causalidad y caída o crecimiento por selección de la ROC. | Biblioteca → **Invertir en Z con una ROC interior**. En CAS evaluá `inverse_laplace_transform(1/(s+2)^2,s,t)`. Compará la solución de Laplace numérica con la trayectoria de `y1'=-2y1` y `y2'=y1−2y2` con estado inicial `(1,0)`. |
| J · Flujo integrado | Recurrencia `y[n]=0,25(1−0,5ⁿ)` para ocho puntos y definición directa de la DFT con origen de índice −2. | Abrí `engineering.slproj`. Incluye diseño continuo, ZOH, simulación, realización I4Q12 y DFT. Reutilizá la salida en Tabla de muestras o Fourier para inspeccionar el reloj y la fase. |

```text
python -B -X utf8 tools/numerical_engineering_demonstrators.py --output work/demostradores-08
```
