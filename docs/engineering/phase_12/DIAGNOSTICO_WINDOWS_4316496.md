# Diagnóstico de cobertura en Windows · 4316496

El candidato `4316496b5d47d7a5dff490a0e0d499180608a468` **falló** la ejecución integral. Pasaron 3.041 de 3.042 pruebas en 3.263,056 segundos y los 150 casos preventivos. En `test_bilateral_sinc_to_frequency_analysis_and_library_reload` el punto de corte del filtro ideal valió 0 en lugar de 1/2. La corrección posterior `b5d67c0` recupera la coordenada exacta de la grilla lineal. El resultado histórico sigue siendo fallido.

Comando de medición en el checkout aislado con Qt fuera de pantalla y BLAS y OMP limitados a un hilo

```powershell
python -B -X utf8 tools/check_engineering_baseline.py --output ../phase12-baseline-4316496-b --measure-functions --keep-going
```

Los totales de `coverage.json` sirven para orientar la auditoría. La calibración con `ctrace` registró tanto la salida por excepción como la continuación válida. El cambio de trazador y las diferencias de código impiden atribuir toda la variación entre versiones a las pruebas nuevas.

| Windows | Líneas ejecutadas | Ramas recorridas |
| --- | ---: | ---: |
| [16fb45e](DIAGNOSTICO_WINDOWS_16FB45E.md) · aprobado localmente | 95.523 / 102.622 (93,08 %) | 30.682 / 36.986 (82,96 %) |
| 4316496 · diagnóstico fallido | 95.617 / 103.021 (92,81 %) | 31.146 / 37.188 (83,75 %) |

Con el segundo inventario faltaban 2.324 ramas para el 90 %. La medición excluye los cambios posteriores y queda pendiente validar un mismo candidato en Windows y Linux.

## Prueba dirigida posterior de dominios del CAS

Al simplificar una fracción, una restricción del denominador puede invalidar un intervalo entero o depender de un parámetro libre. Las comprobaciones cubren la sustitución tras recuperar el resultado de la hoja, límites laterales, ceros aislados, polinomios que pierden grado, índices enteros y productos con límites invertidos. El tratamiento de raíces paramétricas discretas se limita a denominadores afines de pendiente demostrablemente distinta de cero.

Con el mismo código y `COVERAGE_CORE=ctrace`, se midieron por separado las 13 pruebas de `test_cas_domain_reuse` y `test_cas_index_support` y las seis de `test_cas_bound_domains`. La unión de líneas y arcos de decisión de `cas_domains.py` pasó de 120 a 159 líneas y de 86 a 107 ramas. Este incremento local no se suma al total integral, ya que otras suites pueden recorrer esas rutas.
