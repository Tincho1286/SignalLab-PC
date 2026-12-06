# Matriz de verificación del CAS

Esta matriz registra los comandos contrastados por lote. Los nombres restantes siguen en el [inventario](evidence/cas-inventory.json). Las pruebas de referencia se ejecutan desde la [hoja](../../../tests/test_cas_worksheet.py) y el [escritorio](../../../tests/test_workbench_cas_controls.py).

| Comando | Argumentos y dominio | Referencia independiente | Caso adverso | Integración |
| --- | --- | --- | --- | --- |
| `solve(expr,x)` | Ecuación o expresión e incógnita compleja | Sustituir ±i en x²+1 | Las exclusiones de la fórmula descartan soluciones fuera de su dominio | La hoja reutiliza una ecuación por su referencia. |
| `solve_real(expr,x)` | Ecuación e incógnita real | Sustituir ±√2 en x²−2 | Los supuestos restringen el conjunto | Comandos permite insertar la plantilla. |
| `solve_in(expr,x,a,b)` | Incógnita y extremos reales finitos incluidos | Ceros de seno en [0, 2π], incluidos los bordes | Extremos invertidos o conjunto condicional pendiente | Plantilla «Raíces en un intervalo real». |
| `poly_roots(expr,x)` | Polinomio exacto e incógnita | Reconstrucción del polinomio mónico a partir de raíces y multiplicidades | Polinomio nulo o expresión no polinómica | Plantilla «Raíces y multiplicidades». |
| `nsolve(expr,x,semilla)` | Ecuación, incógnita y valor inicial finito | Residuo de cos(x)−x menor que 10⁻¹³ | Semilla inválida. Una raíz local puede cambiar al cambiar la semilla. | La hoja clasifica la salida como aproximada. |
| `fourier_transform(x,t,w)` | Señal continua y frecuencia en rad/s | Integral de 3e⁻²ᵗu(t) y cuadratura independiente de exp(−t⁴) | Polo temporal o soporte sin definir | Motor de Fourier algebraica. El resultado guarda la unidad. |
| `inverse_fourier_transform(X,w,t)` | Espectro completo en rad/s | 3/(2±iω) produce exponenciales de soporte opuesto. El tren periódico conserva los bordes. | Espectro incompleto, unidad incompatible o polo sobre el eje imaginario | Motor de Fourier inversa y procedencia del espectro. |
| `dtft(x,n,w[,inicio,fin])` | Índice entero, rad/muestra y extremos incluidos | Tres muestras unitarias dan 1+2cos(ω). La sinc desplazada conserva la fase y el valor de borde. | Polo en una muestra, tramos indefinidos o límites invertidos | Motor de DTFT algebraica y extensión por continuidad. |
| `inverse_dtft(X,w,n)` | Un período completo en rad/muestra | La ortogonalidad sobre [−π, π] recupera el impulso desplazado | Unidades incompatibles o dominio incompleto | Motor de DTFT inversa y metadato de índice entero. |
| `dft(muestras[,N[,n0]])` | Vector numérico finito o registro temporal discreto, N positivo y n0 entero | Suma explícita con exponentes complejos para índices iniciales grandes, longitudes pares e impares, recorte y relleno | Registro espectral como entrada, longitud cero o índice fuera de 64 bits | Motor DFT del escritorio y CLI. El resultado conserva el orden de bins, la fase y el reloj. |
| `idft(bins)` | Lista desde k=0 o referencia a un espectro completo | Suma con exponente positivo y factor 1/N, incluso con bins etiquetados desde un k negativo | Espectro incompleto, operandos temporales o tabla editada respecto de su referencia | Motor IDFT del escritorio y CLI. La hoja y la herramienta recuperan el mismo índice inicial y reloj. |
| `z_transform(x,n,z[,inicio,fin])` | Índice entero, z complejo, límites incluidos opcionales | La suma geométrica de (1/2)ⁿu[n] y −2ⁿu[−n−1] da z/(z−1/2)+z/(z−2) en 1/2<abs(z)<2 | La sinc bilateral carece de anillo abierto y remite a DTFT. | Motor de Z directa. La ROC sobrevive a la reimportación y una factorización equivalente. |
| `inverse_z_transform(X,z,n[,ROC])` | Expresión, eje complejo, eje entero y ROC si aplica | −18/(z+1) da distintas muestras según el soporte. 1−18/z da dos impulsos. Se comprueba también un polo doble. | Radio sobre un polo, ROC distinta a la de origen o parámetros que degeneran la descomposición | Motor de Z inversa. El escritorio recupera el mismo radio en la inversa y el análisis. |

La calificación acumulativa se realiza con la matriz de Windows y Linux sobre un mismo candidato.
