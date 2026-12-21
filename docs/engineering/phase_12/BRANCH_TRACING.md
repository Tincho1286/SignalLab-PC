# Comprobación de la instrumentación de ramas

Se detectó una discrepancia al revisar el informe de Windows de `16fb45e`. Las diez pruebas de `test_symbolic_dispatch_contracts` pasaban, incluidas las que exigen un error para datos inválidos. Sin embargo, el trazador predeterminado no registraba varias salidas excepcionales en líneas con una guarda y un `raise`.

## Contraste sobre el mismo código

En Windows con CPython 3.14.10 y coverage 7.17.5 se ejecutaron esas diez pruebas por separado bajo cada trazador. En los tres casos se identificaron las mismas 584 líneas ejecutables y 328 ramas posibles de `symbolic.py`. Se comprobaron los arcos de salida de las líneas 131, 138, 275, 276 y 500 del archivo de esa revisión.

| Trazador | Pruebas aprobadas | Salidas excepcionales registradas de las cinco comprobadas |
| --- | ---: | ---: |
| SysMonitor | 10 | 0 |
| CTracer | 10 | 5 |
| PyTracer | 10 | 5 |

El control adicional ejecuta dos solicitudes independientes de análisis de sistemas. Con dominio analógico la ganancia debe ser 2 y solo debe recorrerse la continuación normal de la guarda. Con un dominio desconocido se exige el rechazo por dominio y solo debe observarse su salida excepcional. SysMonitor informó la continuación normal en ambos casos. CTracer y PyTracer distinguieron correctamente ambos recorridos.

## Reproducción

Desde la raíz del proyecto, en PowerShell, con el entorno de pruebas activo, ejecutá lo siguiente.

```powershell
foreach ($core in 'sysmon','pytrace','ctrace') {
    $env:COVERAGE_CORE = $core
    python -B -X utf8 tools/check_branch_tracing.py
}
Remove-Item Env:COVERAGE_CORE
```

La línea base usa CTracer y ejecuta el control antes de la suite integral. Una discrepancia impide aceptar la medición. Las observaciones de calibración se mantienen en memoria y no se combinan con los resultados. El inventario, las exclusiones, los umbrales y la medición independiente de funciones permanecen iguales.

Los informes anteriores conservan sus cifras originales. No se puede sumar el número de salidas pendientes al total cubierto ni deducir la mejora global a partir de estos cinco casos. La comparación para la RC1 exige mediciones integrales nuevas y concordantes de Windows y Linux sobre un mismo candidato.
