"""One typed file loader for local inputs and the result picker."""
from pathlib import Path
from PySide6.QtWidgets import QFileDialog,QInputDialog
from .resources import ensure_working_set


SIGMF_SUFFIXES = ('.sigmf', '.sigmf-meta', '.sigmf-data')
SIGNAL_FILES=('Señales y resultados (*.json *.csv *.tsv *.mat *.m *.slbin *.slproj *.npy *.wav *.sigmf *.sigmf-meta *.sigmf-data)'
              ';;SigMF (*.sigmf *.sigmf-meta *.sigmf-data)')
_SIGNAL_EXPORTS = {'Señal SignalLab (*.json)': '.json', 'Tabla CSV (*.csv)': '.csv',
                   'Señal binaria SignalLab (*.slbin)': '.slbin', 'Muestras NumPy sin eje, fórmula ni metadatos (*.npy)': '.npy'}
SIGNAL_EXPORTS = ';;'.join(_SIGNAL_EXPORTS)


def confirm_export_target(parent, chosen, target):
    """Qt only confirms replacement for the exact name returned by its dialog."""
    from PySide6.QtWidgets import QMessageBox
    target=Path(target)
    if Path(chosen)==target or not (target.exists() or target.is_symlink()):
        return True
    buttons=QMessageBox.StandardButton
    return QMessageBox.question(parent,'Reemplazar archivo',
        f'El formato elegido cambia el destino a un archivo existente.\n{target}\n¿Querés reemplazarlo?',
        buttons.Yes|buttons.Cancel,buttons.Cancel)==buttons.Yes


def signal_export_path(path, selected):
    path = Path(path)
    expected = _SIGNAL_EXPORTS.get(selected)
    if expected is None and selected.endswith('(*.json)'):
        expected = '.json'
    if not path.suffix:
        return path.with_suffix(expected or '.json')
    if expected and path.suffix.lower() != expected:
        raise ValueError(f'El formato seleccionado requiere la extensión {expected}. Corregí el nombre o elegí otro formato.')
    return path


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


def bind_axis_step(domain, step, *, continuous_step='0.01'):
    """Remember the editable step of each physical domain independently."""
    drafts = {'discrete': '1', 'continuous': continuous_step, 'frequency': '1'}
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
    if suffix in SIGMF_SUFFIXES:
        from .sigmf_import_dialog import import_signal
        return import_signal(parent, path, kind)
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
    from .channel_exchange import stage_results
    from .import_progress import read_with_progress
    signal_input = kind in ('signal','cas_source')
    formats = SIGNAL_FILES if signal_input else 'Proyectos y resultados SignalLab (*.json *.slproj *.slbin)'
    path,_ = QFileDialog.getOpenFileName(parent,'Importar archivo compatible','',formats)
    if not path:
        return None
    path = Path(path)
    source = None
    if signal_input and path.suffix.lower() not in ('.slbin','.slproj','.json'):
        domains = constraints.get('domains')
        domain = domains[0] if domains and len(domains)==1 else 'import'
        source = load_signal(parent,domain,str(path))
        if source is None:
            return None
    result = read_with_progress(parent, stage_results, path, kind, constraints, source,
                                title='Validando resultados compatibles…')
    if result is None:
        return None
    staged, candidates = result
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
