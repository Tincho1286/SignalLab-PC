"""Atomic Linux per-user installations. User settings live outside this tree."""
from contextlib import ExitStack
from pathlib import Path
import json
import os
import re
import shutil
import tempfile
import uuid
from .installations import MARKER, receipt, read_receipt
from .update_manifest import UpdateError, version_order, version_tuple
from .update_download import file_hash

MAX_FILES = 10000
MAX_BYTES = 2 * 1024**3


def default_root():
    return Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / 'SignalLab-PC'


def checked_root(root, home=None):
    home = Path(home or Path.home()).resolve()
    root = Path(root).absolute()
    if any(value.is_symlink() for value in (root, *root.parents)) or not root.resolve().is_relative_to(home) or root.resolve() == home:
        raise UpdateError('La instalación debe estar en una carpeta propia del usuario, sin enlaces simbólicos en su ruta.')
    if root.exists() and any(root.iterdir()):
        row = read_receipt(root)
        if row.get('layout') != 'linux-user-v1' or row.get('platform') != 'linux-x86_64':
            raise UpdateError('La carpeta pertenece a otra instalación.')
    return root


def atomic_text(path, content):
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('x', encoding='utf-8') as target:
            target.write(content); target.flush(); os.fsync(target.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_link(path, target):
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.symlink_to(target)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _managed_version(path, root):
    version, _, digest = path.name.rpartition('-')
    if path.is_symlink() or path.parent != root / 'versions' or not re.fullmatch(r'[a-f0-9]{12}', digest):
        raise UpdateError('Ruta de versión no administrada por SignalLab.')
    row = read_receipt(path)
    # read_receipt validates the entire version, including the RC suffix.
    if (row.get('layout') != 'linux-user-v1' or row.get('platform') != 'linux-x86_64'
            or row['version'] != version):
        raise UpdateError('Carpeta de versión no reconocida.')
    return row


def _entry_path(path):
    # Desktop Entry Exec is not a shell command. Percent signs are field codes.
    value = str(path)
    if any(ord(c) < 32 for c in value):
        raise UpdateError('La ruta de instalación contiene caracteres no admitidos.')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$').replace('%', '%%') + '"'


def _owns_entry(text, binary):
    lines = text.splitlines()
    return 'X-SignalLab-Managed=true' in lines and 'Exec=' + _entry_path(binary) in lines


def integrate(root, *, home=None, data_home=None):
    home = Path(home or Path.home())
    data = Path(data_home or os.environ.get('XDG_DATA_HOME', str(home / '.local/share')))
    applications = data / 'applications'; applications.mkdir(parents=True, exist_ok=True)
    binary = root / 'current' / 'SignalLab-PC'
    launcher = home / '.local/bin/signallab-pc'; launcher.parent.mkdir(parents=True, exist_ok=True)
    if launcher.exists() or launcher.is_symlink():
        if not launcher.is_symlink() or os.readlink(launcher) != str(binary):
            raise UpdateError('Ya existe otro archivo en ~/.local/bin/signallab-pc. No se reemplazó.')
    desktop = applications / 'org.signallab.PC.desktop'
    if desktop.is_symlink() or (desktop.exists() and not _owns_entry(desktop.read_text(encoding='utf-8'), binary)):
        raise UpdateError('El acceso del menú pertenece a otra instalación.')
    previous_launcher = os.readlink(launcher) if launcher.is_symlink() else None
    previous_desktop = desktop.read_text(encoding='utf-8') if desktop.is_file() else None
    content = '[Desktop Entry]\nType=Application\nName=SignalLab PC\nComment=Laboratorio de señales y sistemas\n'
    content += 'Exec=' + _entry_path(binary) + '\nIcon=' + str(root / 'current' / 'signallab.svg') + '\n'
    content += 'Terminal=false\nCategories=Education;Science;Math;\nStartupNotify=true\nX-SignalLab-Managed=true\nActions=Uninstall;\n'
    content += '\n[Desktop Action Uninstall]\nName=Desinstalar SignalLab PC\nExec=' + _entry_path(binary) + ' --install-linux --uninstall --target ' + _entry_path(root) + '\n'

    def undo():
        if previous_launcher is None:
            if launcher.is_symlink() and os.readlink(launcher) == str(binary):
                launcher.unlink()
        else:
            atomic_link(launcher, previous_launcher)
        if previous_desktop is None:
            if desktop.is_file() and _owns_entry(desktop.read_text(encoding='utf-8'), binary):
                desktop.unlink()
        else:
            atomic_text(desktop, previous_desktop)
    try:
        atomic_link(launcher, binary); atomic_text(desktop, content)
    except Exception:
        try:
            undo()
        except OSError:
            pass
        raise
    return undo


def install(source, root, version, *, home=None, data_home=None, activate=None):
    """Stage a complete version before atomically changing the active link."""
    if os.name != 'posix':
        raise UpdateError('Este instalador corresponde a Linux.')
    source = Path(source).resolve(); root = checked_root(root, home)
    if source == root.resolve() or source.is_relative_to(root.resolve()) or root.resolve().is_relative_to(source):
        raise UpdateError('La carpeta de origen y la instalación deben estar separadas.')
    version_tuple(version)
    previous_marker = (root / MARKER).read_text(encoding='utf-8') if (root / MARKER).is_file() else None
    previous_link = os.readlink(root / 'previous') if (root / 'previous').is_symlink() else None
    if previous_link is None and (root / 'previous').exists():
        raise UpdateError('La ruta de respaldo no es un enlace administrado.')
    if previous_link is not None:
        _managed_version((root / 'previous').resolve(), root)
    binary = source / 'SignalLab-PC'
    if binary.is_symlink() or not binary.is_file():
        raise UpdateError('Falta el ejecutable Linux del paquete.')
    with binary.open('rb') as stream:
        header = stream.read(20)
    if len(header) < 20 or header[:6] != b'\x7fELF\x02\x01' or int.from_bytes(header[18:20], 'little') != 62:
        raise UpdateError('El paquete no contiene un ejecutable Linux x86_64.')
    old = None
    if (root / 'current').is_symlink():
        old = (root / 'current').resolve(); row = _managed_version(old, root)
        if version_order(version) < version_order(row['version']):
            raise UpdateError('No se permite instalar una versión anterior sobre la actual.')
    elif (root / 'current').exists():
        raise UpdateError('La ruta activa no es un enlace administrado.')
    files = []
    size = 0
    for path in source.rglob('*'):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise UpdateError('El paquete contiene enlaces o archivos especiales no permitidos.')
        if path.is_file():
            if path.name == MARKER:
                raise UpdateError('El paquete contiene datos de instalación inesperados.')
            size += path.stat().st_size
            if len(files) >= MAX_FILES or size > MAX_BYTES:
                raise UpdateError('El paquete supera los límites de instalación.')
            files.append(path)
    # Validate the desktop path before activating a version.
    _entry_path(root)
    versions = root / 'versions'
    created_root = not root.exists()
    created_versions = not versions.exists()
    if versions.is_symlink():
        raise UpdateError('La carpeta de versiones no puede ser un enlace.')
    name = version + '-' + file_hash(binary)[:12]; destination = versions / name
    versions.mkdir(parents=True, exist_ok=True)
    pending = None
    created_destination = False
    activated = False
    try:
        pending = Path(tempfile.mkdtemp(prefix='.pending-', dir=versions))
        for path in files:
            target = pending / path.relative_to(source); target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        (pending / 'SignalLab-PC').chmod(0o755)
        from .driver_runtime import sdr_runtime_python
        sdr_python = sdr_runtime_python(pending / 'sdr-runtime')
        if sdr_python.is_file():
            sdr_python.chmod(0o755)
        marker = receipt(version, 'linux-x86_64', 'linux-user-v1')
        atomic_text(pending / MARKER, json.dumps(marker, indent=2) + '\n')
        if destination.exists() or destination.is_symlink():
            _managed_version(destination, root)
            expected = {path.relative_to(source) for path in files}
            for item in destination.rglob('*'):
                if item.is_symlink() or not (item.is_file() or item.is_dir()):
                    raise UpdateError('La instalación contiene un enlace o archivo especial.')
                if item.is_file() and item != destination / MARKER:
                    rel = item.relative_to(destination)
                    if rel not in expected or file_hash(item) != file_hash(pending / rel):
                        raise UpdateError('La carpeta de destino contiene otra compilación.')
                    expected.remove(rel)
            if expected:
                raise UpdateError('La carpeta de destino contiene otra compilación.')
        else:
            pending.replace(destination)
            created_destination = True
        # Independent callbacks let the receipt recover even if a desktop
        # integration or backup link cannot be restored.
        with ExitStack() as rollback:
            atomic_text(root / MARKER, json.dumps(marker, indent=2) + '\n')
            if previous_marker is not None:
                rollback.callback(atomic_text, root / MARKER, previous_marker)
            else:
                rollback.callback((root / MARKER).unlink, missing_ok=True)
            rollback.callback(integrate(root, home=home, data_home=data_home))
            if old is not None and old != destination:
                atomic_link(root / 'previous', old.relative_to(root))
                if previous_link is not None:
                    rollback.callback(atomic_link, root / 'previous', previous_link)
                else:
                    rollback.callback((root / 'previous').unlink, missing_ok=True)
            (activate or atomic_link)(root / 'current', destination.relative_to(root))
            activated = True
            rollback.pop_all()
        previous = (root / 'previous').resolve() if (root / 'previous').is_symlink() else None
        for path in versions.iterdir():
            if path in (destination, old, previous):
                continue
            try:
                _managed_version(path, root)
                shutil.rmtree(path)
            except (OSError, UpdateError):
                pass  # Cleanup cannot invalidate a successfully activated release.
        return destination / 'SignalLab-PC'
    finally:
        # Only this invocation's private staging directory can be removed.
        if pending is not None and pending.exists() and pending.parent.resolve() == versions.resolve() and pending.name.startswith('.pending-') and not pending.is_symlink():
            shutil.rmtree(pending)
        if not activated:
            if created_destination and (root / 'current').resolve() != destination:
                _managed_version(destination, root)
                shutil.rmtree(destination)
            if created_versions and not any(versions.iterdir()):
                versions.rmdir()
            if created_root and not any(root.iterdir()):
                root.rmdir()


def uninstall(root, *, home=None, data_home=None):
    root = checked_root(root, home)
    if not root.exists() or not any(root.iterdir()):
        return
    versions = root / 'versions'
    if versions.is_symlink():
        raise UpdateError('Carpeta de versiones inválida.')
    home = Path(home or Path.home())
    data = Path(data_home or os.environ.get('XDG_DATA_HOME', str(home / '.local/share')))
    launcher = home / '.local/bin/signallab-pc'
    if launcher.is_symlink() and os.readlink(launcher) == str(root / 'current/SignalLab-PC'):
        launcher.unlink()
    desktop = data / 'applications/org.signallab.PC.desktop'
    if desktop.is_file() and not desktop.is_symlink():
        text = desktop.read_text(encoding='utf-8')
        if _owns_entry(text, root / 'current/SignalLab-PC'):
            desktop.unlink()
    if versions.is_dir():
        for path in versions.iterdir():
            try:
                _managed_version(path, root)
            except UpdateError:
                continue
            shutil.rmtree(path)
        if not any(versions.iterdir()):
            versions.rmdir()
    for name in ('current', 'previous'):
        path = root / name
        if path.is_symlink():
            path.unlink()
    if set(p.name for p in root.iterdir()) <= {MARKER}:
        (root / MARKER).unlink()
    # Preserve any user-created, unrecognized files rather than delete them.
    if not any(root.iterdir()):
        root.rmdir()
