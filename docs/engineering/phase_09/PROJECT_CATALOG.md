# Organizar un proyecto científico

En **Resultados → Organizar** podés editar el nombre, el grupo, las etiquetas y la descripción del registro elegido. La búsqueda incluye estos campos. El selector de grupo aparece cuando el proyecto contiene grupos. Los nombres y metadatos de catálogo se conservan en sesiones JSON y SLPROJ.

**Archivar resultado** lo retira de las listas habituales. El panel **Recorrido** mantiene el acceso a resultados archivados cuando forman parte de un cálculo. Para restaurar un registro, abrilo desde un vínculo o activá **Mostrar archivados** y elegí **Restaurar al catálogo**. Una entrada cargada antes de archivarla conserva su referencia.

Las etiquetas de validez se muestran cuando la operación guardó evidencia suficiente. El CAS distingue resultados exactos, aproximados, condicionados e indefinidos. Una inversión numérica que queda fuera de tolerancia en parte de la grilla se marca como incompleta. Una estimación bootstrap conserva su intervalo y su semilla. La indicación de huellas registradas identifica el mecanismo de integridad del proyecto. La validez matemática depende de los diagnósticos y condiciones de la operación.

## Python y terminal

```python
project.organize(key, title="Espectro medido", group="Ensayo A",
                 tags=["Tensión"], description="Registro de referencia")
visible = project.headers(include_archived=False)
parents = project.dependencies()[key]
```

Los cambios admiten los campos opcionales `title`, `group`, `description`, `tags` y `archived`. Se aplican como una sola actualización. El registro mantiene su identificador y las huellas de su contenido científico. [Ejecutar un flujo guardado](PROJECT_WORKFLOWS.md)

```shell
python -m signallab_pc project inspect --session ensayo.slproj --query tension --group "Ensayo A" --active-only
python -m signallab_pc project organize --session ensayo.slproj --record ID --changes cambios.json --output organizado.slproj
python -m signallab_pc project remove --session organizado.slproj --record ID_SIN_VINCULOS --output depurado.slproj
```

`project remove` genera una copia sin el registro elegido únicamente si el catálogo y los borradores del escritorio permiten retirarlo. Una dependencia científica, un vínculo histórico dentro de un informe o una celda de la hoja CAS bloquean la operación. La API Python recibe el escritorio guardado mediante `project.remove_unreferenced(key, workspace=workspace)`.
