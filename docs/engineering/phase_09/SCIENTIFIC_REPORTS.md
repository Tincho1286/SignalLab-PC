# Informes científicos y notebooks

En **Resultados**, elegí un registro y usá **Exportar resultado… → Informe científico**. El HTML incluye la procedencia del registro, las ecuaciones disponibles, sus parámetros, las condiciones y una vista acotada de las tablas y los gráficos. Se puede buscar y abrir en un navegador local e imprimir a PDF. [Ejemplo de proyecto FIR](examples/filter-analysis.json)

El informe recupera la información que quedó guardada al calcular. En una corrida de un flujo reúne las etapas y sus entradas. En Monte Carlo muestra las estimaciones, la incertidumbre, la configuración y la cantidad de réplicas. Las expresiones, títulos y notas se tratan como texto. El HTML contiene sus gráficos y se puede abrir sin conexión.

Las tablas de señales muestran hasta 16 valores. Los gráficos muy densos usan una selección que conserva los extremos de la parte real, imaginaria y el módulo por tramo. Las muestras de secuencias discretas se dibujan con tallos. En los registros con Dirac, los pesos figuran en una sección aparte. Si hay más de 64 registros en la dependencia del resultado, el informe indica cuántos quedan en el proyecto. La sesión contiene todos los valores y permite reconstruir los cálculos.

## Desde Python o CLI

```python
from signallab_pc import session
from signallab_pc.project_reporting import export_report

project, _ = session.load("proyecto.slproj")
export_report(project, result_id, "informe.html")
```

```shell
python -m signallab_pc project report --session proyecto.slproj --record ID --output informe.html
python -m signallab_pc project report --session proyecto.slproj --record ID --output informe.json
```

El JSON conserva las secciones, tablas y coordenadas de los gráficos en un esquema legible por máquina. `--no-figures` genera solo los datos de texto y tablas. La huella del registro acredita integridad frente al contenido guardado. Una prueba matemática por separado acredita la precisión del método.

## Notebook opcional

Abrí `proyecto-fir.ipynb` desde Jupyter con un kernel que pueda importar el paquete SignalLab. El notebook carga un proyecto, ejecuta su flujo FIR, contrasta la convolución con coeficientes analíticos y grafica el resultado. Después ejecuta una campaña de Bernoulli, guarda el proyecto y regenera dos informes. Las salidas quedan en `salida-signallab`. Las celdas también se verifican como Python sin importar Qt. [Notebook reproducible](examples/proyecto-fir.ipynb)
