"""Load a validated CAS result into the existing specialized forms."""

from .workspaces import ROUTES


def open_numeric_source(window, key, destination):
    from .cas_numerical import cas_answer, matrix_input, scalar_input
    project=window.project
    snapshot=project.snapshot()
    origin=window.capture_handoff()
    matrix_slot=destination in ('matrix_a','matrix_b')

    def work():
        answer=cas_answer(snapshot,key)
        return matrix_input(answer) if matrix_slot else scalar_input(answer,allow_equation=destination=='root')

    def accept(value):
        if window.project is not project:
            return
        kind='numerical_matrix' if matrix_slot else 'numerical_methods'
        variant=0 if matrix_slot else 'roots' if destination=='root' else 'calculus'
        route=ROUTES[kind,variant]
        window.open_tool(route)
        panel=window.pages[route].panel
        field=panel.load_cas_source(value,key,destination)
        summary=('Matriz del CAS convertida a doble precisión.' if matrix_slot else
                 f'Expresión del CAS. La variable {value.variable} corresponde a x'+
                 (f' ({value.units}).' if value.units else '.'))
        window.finish_handoff(origin,summary,key,field)

    window._run_view_operation('Verificando el resultado del CAS…',work,accept)
