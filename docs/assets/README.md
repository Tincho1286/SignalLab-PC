# Recursos de presentación

El banner utiliza el logo propio de SignalLab PC y elementos vectoriales decorativos. Estas capturas históricas corresponden a la línea 1.1.

- `process-models.png`: modelos de procesos, 1.1.0.
- `difference-equations.png`: ecuaciones en diferencias, 1.1.1.
- `pole-zero-design.png`: carga exacta de raíces, 1.1.2.

Las capturas ilustran la interfaz de esas versiones y no constituyen una comprobación de funciones de una versión posterior.

## Capturas de Fase 12

`engineering-workbench.png`, `engineering-figure.png`, `engineering-workflow.png` y `engineering-cas.png` se tomaron de la aplicación en desarrollo con Qt offscreen en Windows, tema oscuro y escritorio de 1400×900. El código de la aplicación corresponde a `258d535`. Las imágenes provienen de `home.png`, `figure.png`, `workflow.png` y `cas-result.png` en la salida de este recorrido.

```powershell
python -B -X utf8 tools/audit_workbench_visual.py --theme navy --width 1400 --height 900 --output work/phase12-docs-visual
```

El recorrido abrió 125 herramientas y obtuvo 21 capturas. Las imágenes documentan las superficies observadas en ese entorno y se actualizarán con el candidato calificado.

## Prácticas de laboratorio

Las capturas `lab-*.png` proceden del commit `118c7fe` en Windows con Qt fuera de pantalla, sin retoque. El recorrido abre diez herramientas en un perfil temporal y calcula los ejemplos con datos sintéticos. Para reproducirlo elegí un directorio de salida vacío.

```powershell
python -B -X utf8 tools/audit_workbench_visual.py --theme navy --width 1400 --height 900 --labs --output ../phase12-labs-reviewed
```

Se seleccionaron los informes de interpolación, punto fijo, multitrayecto, RF y recepción virtual, junto con las figuras de Monte Carlo, enlace digital, ruido gaussiano, DFT y filtro FIR. La imagen de Monte Carlo muestra la curva de convergencia sin exponer la carpeta local de la campaña. Las capturas del SDR virtual documentan el uso del programa y no acreditan rendimiento de un equipo físico.
