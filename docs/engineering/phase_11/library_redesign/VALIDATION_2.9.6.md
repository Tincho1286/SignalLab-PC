# Validación de la Biblioteca y la precarga · 2.9.6

Candidato `ba909082df9136fdbacc1d01515ca8299a3331d8`. [Auditoría inicial](INITIAL_AUDIT.md) · [Revisión por área](IMPLEMENTATION_LOG.md) · [Calificación](../QUALIFICATION_2.9.6.md).

| Área | Herramientas | Variantes con ejemplo | Campos observados |
| --- | ---: | ---: | ---: |
| Señales | 26 | 64 | 1.278 |
| Sistemas | 9 | 41 | 605 |
| Filtros | 13 | 59 | 1.291 |
| Fourier y espectro | 20 | 43 | 1.352 |
| Muestreo y conversión | 10 | 53 | 1.127 |
| Transformadas | 7 | 16 | 233 |
| Métodos numéricos | 7 | 56 | 760 |
| Señales aleatorias | 11 | 184 | 3.366 |
| Comunicaciones | 15 | 22 | 1.127 |
| RF y microondas | 3 | 26 | 351 |
| Ingeniería experimental | 4 | 21 | 486 |
| **Total** | **125** | **585** | **11.976** |

## Evidencia por guía y campo

El recorrido documental se ejecutó sobre `1462407`. Los archivos de aplicación y las guías se conservaron en el candidato publicado.

La matriz registra configuraciones visitadas, rótulos, tooltips, foco de F1, diagramas y ejemplos. Las 11.976 apariciones observadas tienen nombre y ayuda contextual. Un parámetro se cuenta en cada configuración observada que lo presenta. Ciertas tablas y editores compuestos usan en F1 el nombre del parámetro padre, como la matriz A en espacio de estados.

Se inspeccionaron los enlaces internos y se renderizaron 1.639 inclusiones de figuras. El registro por área documenta la revisión de diagramas en Qt nativo y las referencias independientes de los casos. La matriz automática identifica las revisiones editoriales pendientes de registro individual.

El catálogo incluye 656 ejemplos. El recorrido de escritorio probó la carga de 649 formularios. Las pruebas de Flujos comprobaron sus estudios integrados. Las pruebas por área verifican los resultados esperados contra referencias independientes. Los 179 comandos y alias del CAS tienen forma documentada. Los 48 bloques de Flujos registran 746 apariciones de parámetros con correspondencia en su esquema real.

[Matriz de Biblioteca comprimida](../evidence/2.9.6/library-traceability.json.gz) · [Inventario CAS](../evidence/2.9.6/cas-1462407.json) · [Carga de ejemplos](../evidence/2.9.6/loads-1462407.json).

## Tamaño del código

El candidato tiene **118.542 líneas físicas de Python de aplicación** y **181.759 líneas físicas de Python versionado** contando pruebas y herramientas. El conteo usa `git ls-files` e incluye comentarios y líneas en blanco. [Conteo reproducible](../evidence/2.9.6/source-lines-ba90908.json).
