"""User-selected optional interpreter, independent of projects and sessions."""

from PySide6.QtWidgets import QFileDialog, QMessageBox

from .desktop_settings import desktop_settings
from .driver_runtime import DriverError, driver_python


_KEY='hardware/driver_python'


def configured_driver_python():
    return desktop_settings().value(_KEY,'',type=str) or None


def choose_driver_python(parent):
    path,_=QFileDialog.getOpenFileName(parent,'Elegir Python de controladores',configured_driver_python() or '',
                                       'Intérprete Python (python python.exe python3 python3.*);;Todos los archivos (*)')
    if not path:
        return None
    try:
        selected=driver_python(path)
    except DriverError as error:
        QMessageBox.warning(parent,'Intérprete de controladores',str(error))
        return None
    settings=desktop_settings()
    settings.setValue(_KEY,selected)
    settings.sync()
    return selected
