# Calificación matemática de transformadas

## Inversión de Laplace con varios desplazamientos

Una suma de cocientes podía fallar durante la inversión si la expansión distribuía un exponencial dentro de su denominador. Ahora el cálculo conserva cada denominador, distribuye el numerador y reúne los términos que comparten desplazamiento. La ROC se obtiene de los polos que permanecen después de comprobar las cancelaciones de la suma.

Para $X(s)=1/s+e^{-s}/(s-2)$, una línea con $\operatorname{Re}(s)=1$ produce $x(t)=u(t)-e^{2(t-1)}u(1-t)$. La ROC es $0<\operatorname{Re}(s)<2$. Se verifican tres formas de escribir la misma expresión, muestras a ambos lados de cada borde y el rechazo de las dos líneas que pasan por polos.

También se comprueban tres señales de soporte finito entre 0 y 1. Sus formas dentro del intervalo son una constante, una rampa y una exponencial. Los tres casos se pueden invertir en una línea que pasa por la singularidad removible. La rampa verifica la cancelación de un denominador con multiplicidad dos. La ROC obtenida es todo el plano finito de $s$.

CAS usa las exclusiones justificadas por los denominadores que analizó la inversa. Una forma equivalente que lleva $e^s$ al denominador conserva el resultado. La prueba también agrega una exclusión independiente en $s=3$ y verifica que el cálculo la identifique como una restricción adicional.

## Polos con coeficientes exactos no racionales

Laplace y Z comparten la resolución de raíces de una descomposición en fracciones parciales. Cuando el dominio de coeficientes no admite el aislamiento de raíces, el motor intenta una solución completa por radicales. Si sólo se pueden determinar algunos polos, se informa que el método exacto quedó incompleto.

La prueba de Laplace invierte $1/(s^3+\pi s+1)$. Usa como oráculo la exponencial de una matriz independiente que resuelve $x'''+\pi x'+x=0$ con $x(0^+)=x'(0^+)=0$ y $x''(0^+)=1$. Se comparan cuatro instantes positivos y se verifica el soporte derecho. La vista puede mostrar los coeficientes decimales y el registro conserva la expresión exacta.

La prueba de Z contrasta la inversa derecha de $1/(z^3+\pi z+1)$ con los primeros nueve coeficientes de la expansión en $z^{-1}$. El método exacto también rechaza un polinomio de grado cinco con $\pi$ para el que no consiguió una descomposición completa.

## Reproducción

Pasaron 93 pruebas dirigidas en Windows. La calificación integral de ambas plataformas corresponde al candidato final.

```powershell
$env:PYTHONPATH="$PWD/tools;$PWD/tests;$PWD"
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -B -X utf8 -m unittest test_math_laplace_cas_coverage test_symbolic_fourier test_z_inverse test_inverse_numeric_display test_cas_worksheet
```
