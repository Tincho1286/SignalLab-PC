"""Versioned desktop sessions, separate from exports of project records."""
from pathlib import Path

from .atomic_file import write_json
from .project import Project, read_document


def save(path, project, workspace, *, before_commit=None, checkpoint=None):
    if checkpoint is not None:
        checkpoint()
    _validate_workspace(workspace)
    if Path(path).suffix.lower() == '.slproj':
        from .project_archive import save as save_archive
        save_archive(path, project, workspace, before_commit=before_commit, checkpoint=checkpoint)
        return
    document = dict(format='signallab-session', schema_version=4 if 'cas' in workspace else 3,
                    project=project.document(), workspace=workspace)
    write_json(Path(path), document, before_commit=before_commit, checkpoint=checkpoint)


def load(path, *, checkpoint=None):
    if Path(path).suffix.lower() == '.slproj':
        from .project_archive import load as load_archive
        project, workspace = load_archive(path, checkpoint=checkpoint)
        return project, _validate_workspace(workspace) if workspace is not None else empty_workspace()
    document = read_document(path, checkpoint=checkpoint)
    if isinstance(document, dict) and document.get('format') == 'signallab-project':
        return Project.from_document(document, checkpoint=checkpoint), empty_workspace()
    if (not isinstance(document, dict) or document.get('format') != 'signallab-session'
            or type(document.get('schema_version')) is not int or document['schema_version'] not in (1, 2, 3, 4)):
        raise ValueError('Formato o versión de sesión SignalLab incompatible.')
    project = Project.from_document(document.get('project'), checkpoint=checkpoint)
    return project, _validate_workspace(document.get('workspace'))


def _validate_workspace(workspace):
    keys = {'tools', 'tabs', 'active'}
    if not isinstance(workspace, dict) or set(workspace) not in (keys, keys | {'cas'}):
        raise ValueError('El archivo no contiene un escritorio válido.')
    if not isinstance(workspace['tools'], list) or not isinstance(workspace['tabs'], list):
        raise ValueError('Las herramientas y pestañas de la sesión deben ser listas.')
    active = workspace['active']
    if type(active) is not int or not -1 <= active < len(workspace['tabs']):
        raise ValueError('La pestaña activa de la sesión no existe.')
    return workspace


def empty_workspace():
    return dict(tools=[], tabs=[], active=-1)
