# Diagnóstico de Windows · d778ecd

El commit `d778ecdb41d38d282a0179b2109a3675656e87c0` pasó la validación local en Windows 11 con CPython 3.14.10 y Qt sin pantalla física. El árbol estaba limpio antes y después. Los controles estáticos, las 2.612 pruebas integrales sin omisiones y los 150 casos matemáticos preventivos aprobaron. Las pruebas integrales duraron 2.485,621 s con instrumentación. Las semillas de la campaña matemática fueron 20261103 y 2424187404.

## Cobertura

Se verificaron las huellas de los tres informes, los identificadores de prueba y los totales de 686 archivos contra el inventario compilado desde el archivo Git del commit. Coverage.py combinó 531 archivos de datos, incluidos 407 con ejecución del proceso simbólico. El conjunto crítico de esta revisión incluye 162 archivos.

| Alcance | Métrica | Cubiertas / total | Cobertura | Faltantes para 99 % |
| --- | --- | ---: | ---: | ---: |
| Global | Líneas | 90.859 / 98.668 | 92,09 % | 6.823 |
| Global | Ramas | 28.650 / 35.122 | 81,57 % | 6.121 |
| Global | Funciones | 8.921 / 10.004 | 89,17 % | 983 |
| Crítico | Líneas | 28.765 / 29.983 | 95,94 % | 919 |
| Crítico | Ramas | 10.076 / 11.344 | 88,82 % | 1.155 |
| Crítico | Funciones | 2.765 / 2.995 | 92,32 % | 201 |

La mayor brecha global de ramas está en el despacho de herramientas (131), la interfaz (114) y el constructor de Flujos (107). Entre los archivos críticos destacan la instalación Linux (96), el motor simbólico (74), el CAS (70) y filtros (39). La calificación sigue pendiente. Requiere verificar cada archivo crítico y ambas plataformas sobre el mismo candidato. Los totales de esta tabla corresponden exclusivamente a esta revisión.

## Reproducción

Desde un checkout limpio del commit con las dependencias fijadas, usar una carpeta de salida nueva.

```text
python -B -X utf8 tools/check_engineering_baseline.py --output ../phase12-baseline-d778ecd --measure-functions --keep-going
```

| Informe local | SHA-256 |
| --- | --- |
| integral-checks.json | `0eeb2c1b7b601122e67b0848659d01e88cee76cfe214dea745e5ed3716ea31e8` |
| coverage.json | `470182bb974291703632fa8a167048a2bbc9a92324462bc27642cf2ebc3dcf34` |
| function-coverage.json | `09b88a6f0650e0f1df438a8f38857c80e9c9d3c9b3324cc6fdc61b5f1a69d0f6` |

## Regresiones posteriores a la medición

- `8030fb8` conserva zoom y escala global al recorrer los canales. En un ensayo de ocho señales, las etiquetas se superponían en los siete intervalos entre ejes. Las pruebas posteriores comprobaron la separación en ventanas estrechas, el último grupo de una selección de trece, la referencia de color y la exportación SVG. Aprobaron doce pruebas de canales y dos pruebas gráficas adicionales por escala simulada (85, 150 y 200 %). Falta la validación en escritorio físico.
- `9abb8b0` conserva los ceros iniciales del numerador en potencias ascendentes de z⁻¹. Se reprodujo la pérdida de una muestra con la sección [0, 1, 0, 1, −0,5, 0]. La convolución mantiene los retardos y comprueba que los extremos del producto no desaparezcan por falta de rango. Al leer documentos antiguos, la única omisión de retardos admitida exige que el vector guardado sea exactamente el numerador sin sus ceros iniciales y que el denominador sea compatible. La recuperación toma la temporización de las secciones. La prueba con tres retardos verifica también la fase, el historial y la cancelación de dos avances. Aprobaron 96 pruebas dirigidas de filtros, sistemas y escritorio.

Estas pruebas específicas no actualizan la cobertura integral de la tabla.
