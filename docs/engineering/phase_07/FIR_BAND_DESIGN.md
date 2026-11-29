# Diseño FIR por bandas

**Diseño FIR** conserva el enventanado por corte e incorpora el diseño sobre intervalos. La tabla acepta bordes angulares en rad/muestra. Cada fila especifica una ganancia y un peso, y el intervalo sin fila entre dos bandas queda libre. Mínimos cuadrados admite una rampa en cada fila.

El diseño equiripple usa Remez con ponderación del error. El diseño por mínimos cuadrados minimiza la integral ponderada del cuadrado del error. Ambos resultados se miden sobre la misma malla de 4097 frecuencias por banda y con el retardo lineal retirado. La medición incluye los bordes y localiza el mayor error observado. Los valores de malla describen el resultado calculado.

Hilbert adopta la respuesta −j para una ganancia unitaria a frecuencias positivas. El diferenciador usa jGω, donde G es la pendiente ingresada. El retardo de la realización es `(L−1)/2` muestras. La herramienta valida los ceros inevitables de DC o Nyquist de las clases lineales antes de diseñar. Para half-band se especifica el fin del paso y se deriva el inicio de rechazo con `π − fin de paso`. La mitad de los coeficientes alternos se anula según su posición respecto del centro y el coeficiente central vale 1/2.

```python
from math import pi
from signallab_pc.dsp_application import design_fir, store_fir_design
from signallab_pc.fir_band_design import FIRBand, FIRBandDesignRequest
from signallab_pc.project import Project

request = FIRBandDesignRequest('equiripple', 61, (
    FIRBand(0, .2*pi, 1),
    FIRBand(.3*pi, .55*pi, 0, 4),
    FIRBand(.65*pi, pi, .5),
))
result = design_fir(request)
project = Project()
transfer_id, report_id = store_fir_design(project, result)
```

El comando `python -m signallab_pc dsp fir-bands --request bandas.json --output filtro.slproj` acepta los campos `method`, `taps`, `bands` y el opcional `sample_period_s`. Cada banda es un objeto con `start`, `stop`, `gain`, `weight` opcional y `end_gain` opcional para mínimos cuadrados. El filtro y el informe quedan enlazados en el proyecto.

La envolvente inicial admite hasta 12 bandas y 513 coeficientes por diseño. Remez limita las iteraciones a 48. La cancelación es cooperativa antes y después de la llamada nativa y entre mediciones de banda. El límite de memoria solicitado verifica una estimación del área de trabajo.
