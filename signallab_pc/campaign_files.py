"""File and single-writer rules shared by the numerical campaign engines."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import os
import re

from .operation_provenance import settings_digest


@dataclass(frozen=True, slots=True)
class CampaignCheckpoint:
    """Identity and exact verified prefix of a native campaign."""

    definition_sha256: str
    completed: int
    prefix_sha256: str

    def __post_init__(self):
        if (type(self.completed) is not int or self.completed<0
                or not all(isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value)
                           for value in (self.definition_sha256,self.prefix_sha256))):
            raise ValueError('La referencia guardada de la campaña es inválida.')

    @staticmethod
    def _digest(rows, count, checkpoint):
        digest=sha256()
        for start in range(0,count,128):
            checkpoint()
            digest.update(settings_digest(rows[start:min(start+128,count)]).encode('ascii'))
        return digest.hexdigest()

    @classmethod
    def capture(cls, definition_sha256, rows, checkpoint):
        return cls(definition_sha256,len(rows),cls._digest(rows,len(rows),checkpoint))

    def verify(self, definition_sha256, rows, checkpoint):
        checkpoint()
        if self.definition_sha256!=definition_sha256:
            raise ValueError('La campaña elegida usa otra configuración, semilla o versión numérica.')
        if len(rows)<self.completed or self._digest(rows,self.completed,checkpoint)!=self.prefix_sha256:
            raise ValueError('Las corridas guardadas no coinciden con el punto de control del proyecto.')


def safe_file(folder, name, *, operation='barrido'):
    path = folder/name
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError(f'El catálogo requiere archivos regulares dentro de la carpeta del {operation}.')
    return path


@contextmanager
def campaign_writer(folder, *, operation='barrido', filename='campaign.lock'):
    path = safe_file(folder, filename, operation=operation)
    with path.open('a+b') as handle:
        if os.name == 'nt':
            from msvcrt import LK_NBLCK, LK_UNLCK, locking
            # CRT locks may extend past EOF. Leave a new file empty so
            # simultaneous first writers cannot race on a sentinel write.
            handle.seek(0)
            lock = lambda: locking(handle.fileno(), LK_NBLCK, 1)
            unlock = lambda: locking(handle.fileno(), LK_UNLCK, 1)
        else:
            from fcntl import LOCK_EX, LOCK_NB, LOCK_UN, flock
            lock = lambda: flock(handle, LOCK_EX | LOCK_NB)
            unlock = lambda: flock(handle, LOCK_UN)
        try:
            lock()
        except OSError as exc:
            raise ValueError(f'Otro proceso está escribiendo este {operation} o la carpeta impide obtener el bloqueo.') from exc
        try:
            yield
        finally:
            unlock()
