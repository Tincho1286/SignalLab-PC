# Revisión visual de 2.9.4

## Causas corregidas

- El configurador general de formularios sobrescribía la política vertical solicitada por varios paneles. Se preserva esa política y se reconocen como entradas de ancho completo los editores compuestos, matrices y áreas de texto.
- Qt difería el montaje de los paneles adaptables, la geometría y el primer pintado hasta que el usuario abría un documento. La pantalla de carga adelanta esas tareas, con el escritorio fuera de pantalla. La hoja CAS y las páginas de Biblioteca y Resultados también se preparan.
- Al recuperar una sesión se destruían incluso las variantes preparadas que no habían sido utilizadas. Se conservan esas variantes, se reemplazan los borradores que corresponden a la sesión recuperada y se actualizan los selectores de registros al abrir la herramienta.
- El tiempo de cálculo estaba dentro de la superficie de resultados. Se traslada al pie del escritorio y se conserva de forma independiente por documento. El constructor de flujos tiene un pie equivalente para flujos finitos.
- El texto de una opción de evaluación fuera de la ROC imponía un ancho mínimo excesivo en Transformadas racionales. Se utiliza una leyenda corta y se mantiene su explicación.

## Revisión local

Se recorrieron las 125 rutas del catálogo en tres tamaños solicitados de ventana (1366×768, 900×640 y 650×540), con el motor Qt offscreen de Windows. Se revisaron además las 199 variantes documentadas a 1366×768 y 650×540. Los controles de aceptación geométrica observaron desplazamiento horizontal no deseado, campos activos de menos de 62 píxeles lógicos y truncamiento de leyendas sin ajuste de línea. La única incidencia detectada en el recorrido por rutas fue la leyenda de evaluación racional fuera de la ROC; se acortó y los tres tamaños se verificaron nuevamente. Las 199 variantes no presentaron incidencias en esos controles. Una captura con las fuentes de Windows y tema Vanta Black confirmó la distribución de ancho completo del filtro ideal.

Las pruebas funcionales comprueban la geometría real del editor ideal en ambos modos, la ubicación de la duración, su asociación con cada documento, la exclusión de monitoreo en vivo, la reutilización de la precarga tras recuperar una sesión y la presentación fuera de pantalla de las 125 rutas durante el arranque.

Estas son pruebas de geometría y renderizado de Qt, no una certificación del compositor nativo ni de todos los tamaños de pantalla físicos. La prueba de escritorio del propietario se describe en [la guía de revisión](OWNER_ACCEPTANCE_2.9.4.md).
