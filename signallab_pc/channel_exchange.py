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
    return signal_from_document(document)
