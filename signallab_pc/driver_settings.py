"""User-selected optional interpreter, independent of projects and sessions."""

from PySide6.QtWidgets import QFileDialog, QMessageBox

from .desktop_settings import desktop_settings
from .driver_runtime import DriverError, driver_python, managed_sdr_root


_KEY='hardware/driver_python'
_SDR_KEY='hardware/sdr_python'


def configured_driver_python(*, sdr=False):
    settings = desktop_settings()
    if sdr:
        selected = settings.value(_SDR_KEY,'',type=str)
        if selected or managed_sdr_root() is not None:
            return selected or None
    return settings.value(_KEY,'',type=str) or None


def choose_driver_python(parent, *, sdr=False):
    path,_=QFileDialog.getOpenFileName(parent,'Elegir Python de controladores',configured_driver_python(sdr=sdr) or '',
                                       'Intérprete Python (python python.exe python3 python3.*);;Todos los archivos (*)')
    if not path:
        return None
    try:
        selected=driver_python(path)
    except DriverError as error:
        QMessageBox.warning(parent,'Intérprete de controladores',str(error))
        return None
    settings=desktop_settings()
    settings.setValue(_SDR_KEY if sdr else _KEY,selected)
    settings.sync()
    return selected


def reset_sdr_driver_python():
    settings=desktop_settings()
    settings.remove(_SDR_KEY)
    settings.sync()
