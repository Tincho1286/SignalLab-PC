# CAS · Verificaciones complementarias de Fase 12

La [matriz de Fase 11](../phase_11/CAS_VERIFICATION.md) conserva las referencias históricas. Este suplemento identifica casos adicionales. El inventario indica qué pruebas consultar. Para saber si una revisión aprueba hay que ejecutar las pruebas sobre esa revisión.

| Comando | Resultado esperado y método | Pruebas |
| --- | --- | --- |
| `fresnelc(x)` | Integral de cos(πt²/2) desde cero hasta x. Cuadratura independiente en seis puntos, paridad impar, derivada de C(2x) y límites ±1/2. | `tests/test_cas_fresnel.py` |
| `fresnels(x)` | Integral de sen(πt²/2) desde cero hasta x. Mismos controles de normalización y reutilización de la celda exacta mediante approx(ans,17). | `tests/test_cas_fresnel.py` |
| `solve_real(expr,x)` | Para 0 ≤ x < 2 la solución incluye cero y excluye dos. Se prueban intersecciones, uniones, supuestos enteros y puntos eliminados por el dominio. | `tests/test_cas_solve_contracts.py` |
| `solve(expr,x)` | La lista de condiciones para una incógnita exige soluciones comunes. La lista de incógnitas devuelve tuplas en el orden declarado. | `tests/test_cas_solve_contracts.py` |
| `linsolve(ecuaciones,variables)` | Se comprueban sistemas determinados, incompatibles y con variables libres. Un error de dimensiones no reemplaza el último resultado de la hoja. | `tests/test_cas_solve_contracts.py` |

## Reproducción

```text
python -B -X utf8 -m unittest tests/test_cas_fresnel.py tests/test_cas_solve_contracts.py
python -B -X utf8 tools/audit_cas_commands.py --output work/cas-commands.json
```

Los extremos de la cuadratura son −3, −0,125, 0, 0,5, 1 y 2,75. La tolerancia absoluta entre la celda aproximada y la integral es 2 × 10⁻¹⁴. La comprobación exacta de la derivada distingue esta convención de la que integra cos(t²) o sen(t²).
