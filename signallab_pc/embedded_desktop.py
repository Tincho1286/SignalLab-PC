"""Export the same code vectors from the precision tool or a saved result."""

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from .embedded_exchange import EmbeddedBundle, export_embedded
from .execution import ExecutionContext


FORMATS = {'Binario SignalLab (*.bin)': '.bin', 'Encabezado C (*.h)': '.h',
           'Tabla de palabras (*.csv)': '.csv', 'Memoria hexadecimal (*.hex)': '.hex',
           'Documento de palabras (*.json)': '.json'}


def export_from_desktop(window, build_bundle, *, path=None, chosen=None):
    if path is None:
        path,chosen=QFileDialog.getSaveFileName(window,'Exportar vectores embebidos','vectores',';;'.join(FORMATS))
    if not path:
        return
    from .data_import import confirm_export_target
    chosen_path=path
    if not Path(path).suffix:
        path=str(path)+FORMATS.get(chosen,'.bin')
    suffix=Path(path).suffix.lower()
    if chosen in FORMATS and suffix!=FORMATS[chosen]:
        QMessageBox.warning(window,'Revisá el formato','El formato seleccionado requiere la extensión '+FORMATS[chosen]+'.')
        return
    if not confirm_export_target(window,chosen_path,path):
        return
    byte_order='little'
    if suffix in ('.bin','.h'):
        value,accepted=QInputDialog.getItem(window,'Orden de bytes','Guardar cada palabra en',
                                           ['Little-endian','Big-endian'],0,False)
        if not accepted:
            return
        byte_order='big' if value=='Big-endian' else 'little'

    def save(bundle,context):
        if bundle.byte_order!=byte_order:
            bundle=EmbeddedBundle(bundle.vectors,bundle.metadata,byte_order=byte_order)
        export_embedded(path,bundle,context=context)

    try:
        if suffix=='.hex':
            bundle=build_bundle(ExecutionContext())
            if len(bundle.vectors)>1:
                vector,accepted=QInputDialog.getItem(window,'Vector de memoria','Seleccioná el vector',
                                                    [row.name for row in bundle.vectors],0,False)
                if not accepted:
                    return
                bundle=bundle.select(vector)
            def run():
                save(bundle,ExecutionContext())
        else:
            def run():
                context=ExecutionContext()
                save(build_bundle(context),context)
        runner=getattr(window,'_run_view_operation',window._run_operation)
        return runner('Exportando las palabras exactas…',run,
                      lambda _:window.statusBar().showMessage('Vectores guardados en '+path))
    except (OSError,ValueError,TypeError,MemoryError,KeyError) as exc:
        QMessageBox.warning(window,'No se pudieron exportar los vectores',str(exc))
