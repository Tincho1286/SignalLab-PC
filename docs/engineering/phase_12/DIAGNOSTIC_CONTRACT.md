# Diagnóstico de la aplicación · WP04 y WP18

El comando `python -m signallab_pc --self-check informe.json` ejecuta un recorrido local del escritorio y de los motores científicos. El informe distingue la ejecución desde el código fuente de la ejecución del paquete mediante el campo `frozen`. No es necesario conectar equipos ni consultar los canales de actualización para realizar este recorrido.

## Riesgo detectado

Python elimina las instrucciones `assert` al activar la optimización. El diagnóstico utilizaba 44 de esas instrucciones para verificar resultados y algunas contenían el propio cálculo. En esas condiciones podía registrar un bloque como aprobado sin comprobar la integral, la conservación del reloj o la sesión CAS. El problema es potencial en intérpretes optimizados. No hay evidencia de que un portable histórico se haya distribuido con esa configuración.

Cada condición ahora se evalúa explícitamente. El primer error detiene el recorrido, conserva los controles anteriores y produce un código de salida distinto de cero. Los ensayos de instalación y actualización que todavía contienen aserciones rechazan el arranque con optimización.

## Criterio de aceptación

El verificador externo exige los 30 controles enumerados en `tools/diagnostic_contract.py`. Todos los resultados, incluidos los adicionales, deben ser booleanos verdaderos. La instalación actual también debe probar el entorno SDR. El ensayo de actualización comprueba que la versión informada por el proceso coincida con la versión instalada. Este contrato se aplica al candidato actual, sin recalificar la distribución LTS.

## Evidencia y límites

En Windows, con `tests` accesible desde Python, `python -m unittest test_application_diagnostic` aprobó tres pruebas. El recorrido desde el código fuente completó los controles. En otro proceso con `-O`, una integral alterada a 42 en vez de 1/2 produjo el error esperado. El verificador también rechazó informes incompletos y el texto `"false"` usado en lugar de un booleano. El análisis estático de 702 archivos pasó con `python tools/check_static.py`.

Para calificar un candidato faltan los ensayos nativos de los paquetes, los instaladores y la actualización en Windows y Linux sobre el mismo SHA. La ejecución desde los fuentes no acredita esos ensayos.
