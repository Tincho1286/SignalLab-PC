"""Register or continue a native campaign through the project result browser."""

from PySide6.QtWidgets import QFileDialog

def open_campaign(window, prior=None):
    label='Elegir el manifiesto para reanudar' if prior is not None else 'Incorporar una campaña'
    path,_=QFileDialog.getOpenFileName(window,label,'','Catálogo de campaña (monte-carlo.json campaign.json)')
    if not path:
        return
    from .project_campaign import prepare_campaign
    project=window.project

    def accept(prepared):
        if window.project is project:
            key=prepared.publish(project)
            window.refresh_project()
            window.focus_result(key)

    message='Reanudando corridas pendientes…' if prior is not None else 'Verificando el catálogo de la campaña…'
    window._run_view_operation(message,lambda:prepare_campaign(project,path,prior=prior),accept)
