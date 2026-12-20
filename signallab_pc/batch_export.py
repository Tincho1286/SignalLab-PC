"""Exportación de señales hermanas con preparación y reversión por lote."""
import os
from pathlib import Path
import shutil
import stat
import tempfile


def _identity(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode


def _publish_new(source, target):
    # Ambas primitivas fallan si otro proceso acaba de crear el destino.
    if os.name == 'nt':
        os.rename(source, target)
    else:
        os.link(source, target)


def export_batch(path, labels, signals, writer, resolve):
    base = Path(path)
    labels = tuple(labels)
    signals = tuple(signals)
    if not labels or len(labels) != len(signals) or len(set(labels)) != len(labels):
        raise ValueError('Cada señal necesita un nombre de salida distinto.')

    def destinations(stem):
        return tuple(base.with_name(f'{stem}_{label}{base.suffix}') for label in labels)

    targets = destinations(base.stem)
    expected = {target: _identity(target) for target in targets}
    conflicts = [target for target in targets if expected[target] is not None]
    if conflicts:
        choice = resolve(conflicts)
        if choice == 'rename':
            index = 1
            while True:
                targets = destinations(f'{base.stem} ({index})')
                if not any(os.path.lexists(target) for target in targets):
                    break
                index += 1
            expected = dict.fromkeys(targets)
        elif choice == 'replace':
            if any(not stat.S_ISREG(expected[target][-1]) for target in conflicts):
                raise ValueError('Hay carpetas o enlaces entre los destinos. Elegí renombrar el lote.')
        else:
            return ()

    staging = Path(tempfile.mkdtemp(dir=base.parent, prefix='.signallab-'))
    backups = {}
    installed = {}
    preserve = False
    try:
        originals = staging / 'originales'
        originals.mkdir()
        for target, signal in zip(targets, signals):
            writer(signal, staging / target.name)
        for target in targets:
            if _identity(target) != expected[target]:
                raise FileExistsError(f'El destino cambió durante la exportación: {target}')
            if expected[target] is not None:
                backup = originals / target.name
                os.rename(target, backup)
                backups[target] = backup
            source = staging / target.name
            identity = _identity(source)
            _publish_new(source, target)
            installed[target] = identity
    except BaseException as error:
        for target in reversed(targets):
            try:
                if target in installed and _identity(target) == installed[target]:
                    target.unlink()
                if target in backups:
                    _publish_new(backups[target], target)
            except OSError:
                preserve = True
        if preserve:
            raise OSError(f'Restauración incompleta. Revisá los originales en {originals}') from error
        raise
    finally:
        if not preserve:
            shutil.rmtree(staging)
    return targets
