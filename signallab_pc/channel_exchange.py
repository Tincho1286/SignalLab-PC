"""Read and publish native channel selections without restoring a desktop session."""
from pathlib import Path

from .jobs import checkpoint
from .project import Project


EXPORT_FORMATS={'Proyecto con canales (*.slproj)':'.slproj',
                'Lote binario de canales (*.slbin)':'.slbin',
                'Proyecto JSON (*.json)':'.json'}


def save_selection(path,project,keys,*,before_commit=None):
    """Snapshot exactly the chosen roots and their dependencies, never mark the source saved."""
    from . import project_archive,project_json
    path=Path(path)
    suffix=path.suffix.lower()
    if suffix not in EXPORT_FORMATS.values():
        raise ValueError('Elegí una extensión .slproj, .slbin o .json para guardar los canales.')
    checkpoint()
    subset=project.channel_selection(keys)
    if suffix=='.json':
        project_json.save(path,subset._stable_records(),before_commit=before_commit)
    else:
        project_archive.save(path,subset,channel_bundle=suffix=='.slbin',before_commit=before_commit)
    return len(subset._stable_records())


def read_native(path):
    """Return one legacy signal or a validated catalog. Never import a saved workspace."""
    from .input_files import read_json,regular_binary_file
    from .project_archive import CHANNEL_MAGIC,load
    path=Path(path)
    suffix=path.suffix.lower()
    checkpoint()
    if suffix=='.slbin':
        from .scientific_storage import load_binary_signal
        with regular_binary_file(path,'Se requiere un archivo de muestras.') as (file,_):
            bundled=file.read(len(CHANNEL_MAGIC))==CHANNEL_MAGIC
        if not bundled:
            return load_binary_signal(path)
        return load(path,channel_bundle=True)[0]
    if suffix=='.slproj':
        return load(path)[0]
    from .storage import signal_from_document
    document=read_json(path,checkpoint=checkpoint)
    if isinstance(document,dict) and document.get('format')=='signallab-project':
        return Project.from_document(document,checkpoint=checkpoint)
    return signal_from_document(document,checkpoint=checkpoint)


def stage_results(path, kind, constraints, source=None):
    """Prepare the selection without accessing the active project or Qt."""
    from .reuse_sources import source_info,compatible
    from .filters import Transfer

    path = Path(path)
    staged = Project()
    if source is not None:
        staged.add(source,operation='Importación de '+path.name)
    elif path.suffix.lower() in ('.slbin','.slproj'):
        source = read_native(path)
        if isinstance(source,Project):staged=source
        else:staged.add(source,operation='Importación de '+path.name)
    else:
        from .input_files import read_json
        document=read_json(path,live_arrays=10,checkpoint=checkpoint)
        if not isinstance(document,dict):raise ValueError('El JSON debe contener un objeto SignalLab.')
        format_=document.get('format')
        if format_=='signallab-project':staged=Project.from_document(document,checkpoint=checkpoint)
        elif format_=='signallab-signal':
            from .storage import signal_from_document
            staged.add(signal_from_document(document,checkpoint=checkpoint),operation='Importación de señal JSON')
        elif format_=='signallab-transfer':staged.add(Transfer.from_document(document),operation='Importación de sistema JSON')
        elif 'request' in document and 'result' in document:
            staged.add(document,title=path.stem,operation='Importación de expresión')
        else:raise ValueError('Formato no compatible. Usá JSON de señal, sistema, expresión o selección exportada de Resultados.')
    candidates=[]
    for record in staged.headers():
        checkpoint()
        if compatible(source_info(staged,record['id'],kind),**constraints):candidates.append(record)
    checkpoint()
    if not candidates:raise ValueError('El archivo no contiene datos compatibles con el dominio, variable y unidades de esta entrada.')
    return staged,candidates
