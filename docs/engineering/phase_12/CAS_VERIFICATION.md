# CAS · Verificaciones complementarias de Fase 12

La [matriz de Fase 11](../phase_11/CAS_VERIFICATION.md) conserva las referencias históricas. Este suplemento identifica casos adicionales. El inventario indica qué pruebas consultar. Para saber si una revisión aprueba hay que ejecutar las pruebas sobre esa revisión.

| Comando | Resultado esperado y método | Pruebas |
| --- | --- | --- |
| `fresnelc(x)` | Integral de cos(πt²/2) desde cero hasta x. Cuadratura independiente en seis puntos, paridad impar, derivada de C(2x) y límites ±1/2. | `tests/test_cas_fresnel.py` |
| `fresnels(x)` | Integral de sen(πt²/2) desde cero hasta x. Mismos controles de normalización y reutilización de la celda exacta mediante approx(ans,17). | `tests/test_cas_fresnel.py` |
| `solve_real(expr,x)` | Para 0 ≤ x < 2 la solución incluye cero y excluye dos. Se prueban intersecciones, uniones, supuestos enteros y puntos eliminados por el dominio. | `tests/test_cas_solve_contracts.py` |
| `solve(expr,x)` | La lista de condiciones para una incógnita exige soluciones comunes. La lista de incógnitas devuelve tuplas en el orden declarado. | `tests/test_cas_solve_contracts.py` |
| `linsolve(ecuaciones,variables)` | Se comprueban sistemas determinados, incompatibles y con variables libres. Un error de dimensiones no reemplaza el último resultado de la hoja. | `tests/test_cas_solve_contracts.py` |

## Sistemas con parámetros

Al resolver `a*x=b`, cualquier división por a exige distinguir el caso a = 0. Con ambos coeficientes nulos se conserva el dominio solicitado, incluido el intervalo de `solve_in`. Si a = 0 y b ≠ 0 el conjunto es vacío. La misma distinción se aplica en cada paso de eliminación de un sistema lineal.

En `tests/test_cas_solve_contracts.py` se sustituyen 25 pares de enteros en cada una de cinco familias de matrices. Para los sistemas determinados se compara con la regla de Cramer. En los singulares se comprueban los rangos de ambas matrices, la cantidad de variables libres y la igualdad original. Se ejercitan además los denominadores excluidos, el orden de las incógnitas y la cancelación sin modificar la hoja.

Si la matriz tiene más de 512 coeficientes, más de 24 incógnitas o la eliminación necesita más de 16 bifurcaciones, se conservan las ecuaciones originales como conjunto pendiente. Estos límites afectan al desarrollo explícito de casos con parámetros. No modifican los sistemas numéricos ni certifican la clasificación de sistemas no lineales.

## Reutilización de resultados simplificados

Si se define `q:=x/x` y luego `x:=y/y`, el valor almacenado de ambas expresiones es 1. La segunda asignación introduce la restricción y ≠ 0. Tanto `q` como la referencia a la primera celda deben conservarla. Las asignaciones sucesivas se resuelven en el ámbito de la celda actual. Los argumentos de una función se sustituyen simultáneamente para evitar que un parámetro capture un símbolo externo.

La prueba `tests/test_cas_domain_reuse.py` incluye la reapertura JSON y SLPROJ, cambios de supuestos, intentos de asignación circular y funciones por partes. La transferencia a Métodos numéricos comprueba los ceros y polos de restricciones racionales con numerador y denominador de grado acotado a ocho. Se conservan hasta ocho intervalos reales representables. Si la condición no puede expresarse en esos intervalos, la herramienta rechaza la transferencia.

## Reproducción

Para comprobar un cambio de grado, ingresá `solve(a*x^2+b*x+1=0,x)` en la primera celda. Con `subst(r1,{a:0,b:2})` la ecuación es lineal y la raíz es −1/2. Si ambos parámetros son cero queda 1 = 0 y el conjunto es vacío. La sustitución descarta las ramas incompatibles antes de evaluar sus cocientes. Tras dieciséis casos explícitos, cualquier grado restante se conserva con su condición.

```text
python -B -X utf8 -m unittest tests/test_cas_fresnel.py tests/test_cas_solve_contracts.py tests/test_cas_domain_reuse.py
python -B -X utf8 tools/audit_cas_commands.py --output work/cas-commands.json
```

Los extremos de la cuadratura son −3, −0,125, 0, 0,5, 1 y 2,75. La tolerancia absoluta entre la celda aproximada y la integral es 2 × 10⁻¹⁴. La comprobación exacta de la derivada distingue esta convención de la que integra cos(t²) o sen(t²).
