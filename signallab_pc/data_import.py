"""One typed file loader for local inputs and the result picker."""
from pathlib import Path
from PySide6.QtWidgets import QFileDialog,QInputDialog
from .resources import ensure_working_set


SIGNAL_FILES='Señales y resultados (*.json *.csv *.tsv *.mat *.m *.slbin *.slproj *.npy *.wav)'
_SIGNAL_EXPORTS = {'Señal SignalLab (*.json)': '.json', 'Tabla CSV (*.csv)': '.csv',
                   'Señal binaria SignalLab (*.slbin)': '.slbin', 'Muestras NumPy sin eje, fórmula ni metadatos (*.npy)': '.npy'}
SIGNAL_EXPORTS = ';;'.join(_SIGNAL_EXPORTS)


def signal_export_path(path, selected):
    path = Path(path)
    return path if path.suffix else path.with_suffix(_SIGNAL_EXPORTS.get(selected, '.json'))


def _import_dialog(dialog_type, path, kind, parent, **options):
    # Attach only after construction, so a failed preview cannot leak a child.
    dialog = dialog_type(path, kind, **options)
    try:
        if parent is not None:
            dialog.setParent(parent, dialog.windowFlags())
        return dialog.result_signal if dialog.exec() else None
    finally:
        dialog.result_signal = None
        dialog.deleteLater()


def bind_axis_step(domain, step):
    """Remember the editable step of each physical domain independently."""
    drafts = {'discrete': '1', 'continuous': '0.01', 'frequency': '1'}
    previous = None

    def sync():
        nonlocal previous
        if previous and previous != 'discrete':
            drafts[previous] = step.text()
        previous = domain.currentData()
        step.setText(drafts[previous])
        discrete = previous == 'discrete'
        step.setEnabled(not discrete)
        step.setToolTip('Los índices n son enteros consecutivos. El paso siempre es 1.' if discrete
                        else 'Distancia entre dos muestras consecutivas en la unidad del eje.')

    domain.currentIndexChanged.connect(sync)
    sync()


def load_signal(parent,kind='discrete',path=None,*,multiple=False):
    from .import_progress import read_with_progress
    if path is None:path,_=QFileDialog.getOpenFileName(parent,'Importar datos de entrada','',SIGNAL_FILES)
    if not path:return None
    path=Path(path)
    suffix=path.suffix.lower()
    if suffix in ('.json','.slbin','.slproj'):
        from .channel_exchange import read_native
        from .channel_selection_dialog import choose_channels
        return choose_channels(parent,read_with_progress(parent,read_native,path),kind,multiple)
    if suffix in ('.npy','.wav'):
        from .sample_file import inspect_samples
        from .numpy_import_dialog import NumpyImportDialog
        layout=read_with_progress(parent,inspect_samples,path,title='Inspeccionando canales y formato…')
        if layout is None:return None
        return _import_dialog(NumpyImportDialog, layout, kind, parent, multiple=multiple)
    if suffix in ('.csv','.tsv'):
        from .storage import load_csv, native_csv
        with path.open(encoding='utf-8-sig') as stream:own=native_csv(stream.readline(100))
        if own:return read_with_progress(parent, load_csv, path)
        from .csv_import_dialog import CsvImportDialog
        return _import_dialog(CsvImportDialog, str(path), kind, parent, multiple=multiple)
    ensure_working_set(path.stat().st_size,bytes_per_sample=1,live_arrays=8)
    if suffix in ('.mat','.m'):
        from .matlab_import_dialog import MatlabImportDialog
        from .matlab_channels import inspect_matlab
        data = read_with_progress(parent, inspect_matlab, path, title='Inspeccionando variables y reloj de MATLAB…')
        if data is None:
            return None
        data.allow_multiple=multiple
        try:
            return _import_dialog(MatlabImportDialog, data, kind, parent)
        finally:
            data._preview.clear()
            data.script=None
    from .storage import load_json
    return read_with_progress(parent, load_json, path)


def load_results(parent,kind,constraints):
    """Stage and validate before adding compatible objects to the current project."""
    from .project import Project
    from .reuse_sources import source_info,compatible
    from .model import Signal
    from .filters import Transfer
    path,_=QFileDialog.getOpenFileName(parent,'Importar archivo compatible','',SIGNAL_FILES if kind in ('signal','cas_source') else 'Resultados o expresiones SignalLab (*.json)')
    if not path:return None
    path=Path(path);staged=Project()
    if path.suffix.lower() in ('.slbin','.slproj'):
        from .channel_exchange import read_native
        from .import_progress import read_with_progress
        source=read_with_progress(parent,read_native,path)
        if source is None:return None
        if isinstance(source,Project):staged=source
        else:staged.add(source,operation='Importación de '+path.name)
    elif kind in ('signal','cas_source') and path.suffix.lower()!='.json':
        domains=constraints.get('domains');domain=domains[0] if domains and len(domains)==1 else 'import'
        value=load_signal(parent,domain,str(path))
        if value is None:return None
        staged.add(value,operation='Importación de '+path.name)
    else:
        from .input_files import read_json
        document=read_json(path,live_arrays=10)
        if not isinstance(document,dict):raise ValueError('El JSON debe contener un objeto SignalLab.')
        format_=document.get('format')
        if format_=='signallab-project':staged=Project.from_document(document)
        elif format_=='signallab-signal':
            from .storage import signal_from_document
            staged.add(signal_from_document(document),operation='Importación de señal JSON')
        elif format_=='signallab-transfer':staged.add(Transfer.from_document(document),operation='Importación de sistema JSON')
        elif 'request' in document and 'result' in document:
            staged.add(document,title=path.stem,operation='Importación de expresión')
        else:raise ValueError('Formato no compatible. Usá JSON de señal, sistema, expresión o selección exportada de Resultados.')
    candidates=[]
    for record in staged.headers():
        if compatible(source_info(staged,record['id'],kind),**constraints):candidates.append(record)
    if not candidates:raise ValueError('El archivo no contiene datos compatibles con el dominio, variable y unidades de esta entrada.')
    if len(candidates)>1:
        labels=[str(i+1)+'. '+r['title']+' · '+r['operation'] for i,r in enumerate(candidates)]
        selection,ok=QInputDialog.getItem(parent,'Datos del archivo','Elegí qué resultado importar',labels,len(labels)-1,False)
        if not ok:return None
        chosen=candidates[labels.index(selection)]
    else:chosen=candidates[0]
    window=parent.parentWidget()
    mapping = window.project.incorporate(staged, root=chosen['id'], operation_prefix='Archivo '+path.name+' · ')
    window.refresh_project()
    return mapping[chosen['id']]
