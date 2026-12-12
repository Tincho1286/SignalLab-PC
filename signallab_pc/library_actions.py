"""Load a library example through existing tools; never calculate automatically."""


def fill_example(owner, values, *, use_loader=True):
    from PySide6.QtWidgets import QComboBox, QCheckBox, QLineEdit, QPlainTextEdit
    from .band_edges import BandEdgesEditor
    from .coefficient_editor import CoefficientEditor
    from .expression_editor import ExpressionEditor
    from .history_editor import HistoryEditor
    from .matrix_editor import MatrixEditor
    from .operation_guides import panel_fields
    from .rf_matrix_editor import RFMatrixEditor
    from .spectral_measurements_panel import BandEditor
    from .communications_pipeline_editor import ChannelPipelineEditor
    from .toolbox import LocalInput

    typed_loader=getattr(getattr(owner,'panel',owner),'load_example_form',None) if use_loader else None
    if typed_loader is not None and typed_loader(values) is not False:
        return
    if not values.keys() <= panel_fields(owner).keys():
        raise ValueError('El ejemplo contiene campos que la herramienta no reconoce.')
    for name, value in values.items():
        # A mode selector can replace the inputs used by later fields in the
        # same example. Resolve them against the currently active form.
        control = panel_fields(owner)[name]
        if isinstance(control, QComboBox):
            index = control.findData(value)
            if index < 0 and type(value) is int and 0 <= value < control.count() and control.itemData(value) is None:
                index = value
            if index < 0:
                raise ValueError(f'La opción del ejemplo no está disponible en {name}.')
            control.setCurrentIndex(index)
        elif isinstance(control, QCheckBox) and type(value) is bool:
            control.setChecked(value)
        elif isinstance(control, RFMatrixEditor) and isinstance(value, dict):
            control.restore_draft(value)
        elif isinstance(control,BandEditor) and isinstance(value,list):
            control.set_rows(value)
        elif isinstance(control,ChannelPipelineEditor) and isinstance(value,dict):
            from .communications_pipeline import decode_pipeline_spec
            control.set_specification(decode_pipeline_spec(value))
        elif isinstance(control, BandEdgesEditor) and isinstance(value, dict):
            from .session_fields import restore

            if set(value) != {'kind','values'} or not isinstance(value['kind'],str):
                raise ValueError('El ejemplo requiere el tipo y los bordes del filtro.')
            kind = value['kind']
            restore(control, {'kind':kind, 'values':{**control.saved, kind:value['values']}}, None)
        elif isinstance(control, LocalInput) and isinstance(value, dict):
            if 'clocked_samples' in value:
                from .communications_data import SymbolClock,iq_signal
                from .systems_panel import parse_list

                if set(value) != {'clocked_samples','symbol_rate_hz','samples_per_symbol','origin'}:
                    raise ValueError('El registro de demostración requiere valores, reloj e índice inicial.')
                source=iq_signal(parse_list(value['clocked_samples']),
                                 SymbolClock(value['symbol_rate_hz'],value['samples_per_symbol']),
                                 origin=value['origin'],name='Registro I/Q de demostración')
                control.set_source(source)
                continue
            view=value.get('view',0)
            if type(view) is not int or view not in (0,1):
                raise ValueError('Elegí fórmula o lista de muestras para la entrada del ejemplo.')
            control.entry_modes.select(view)
            fill_example(control,{key:item for key,item in value.items() if key!='view'})
        elif isinstance(control, HistoryEditor) and isinstance(value, str):
            from .coefficient_editor import split_coefficients
            from PySide6.QtCore import Qt
            entries = split_coefficients(value) if value.strip() else []
            if len(entries) != control.model.count:
                raise ValueError(f'El historial del ejemplo debe tener {control.model.count} valores.')
            for row, entry in enumerate(entries):
                control.model.setData(control.model.index(row, 1), entry, Qt.ItemDataRole.EditRole)
        elif isinstance(control, (QLineEdit, MatrixEditor, ExpressionEditor, CoefficientEditor)) and isinstance(value, str):
            control.setText(value)
        elif isinstance(control, QPlainTextEdit) and isinstance(value, str):
            control.setPlainText(value)
        else:
            raise ValueError(f'Los datos del ejemplo no corresponden al campo {name}.')


def apply_example(window,example):
    from .workspaces import ROUTES
    route=ROUTES[tuple(example['tool'])]
    if 'form' in example:
        window.open_tool(route)
        fill_example(window.pages[route], example['form'])
        window.statusBar().showMessage('Datos de demostración cargados. Revisá las entradas y presioná Calcular.')
        return
    request=example['request']
    if 'system' in example:
        from .filters import Transfer
        window.send_system(Transfer(**example['system']),None,route)
        return
    window.open_tool(route);panel=window.pages[route].panel;operation=request['operation']
    if operation=='ode':
        panel.operation.setCurrentIndex(4);panel.coefficients.setText(', '.join(request['coefficients']));panel.initial.setText(', '.join(request['initial']))
    elif operation=='difference_equation':
        panel.coefficients.setText(', '.join(request['coefficients']));panel.rest.setChecked(request.get('rest',True));panel.initial.setText(', '.join(request.get('initial',[])));panel.start.setText(str(request.get('start',0)));panel.count.setText(str(request.get('count',24)))
    elif route[1]=='transform_lab':
        inverse=operation in ('z_inverse_expression','inverse_laplace')
        panel.mode.setCurrentIndex(int(inverse))
        if route[2]=='laplace':panel.load_laplace_context(request)
        elif inverse:
            panel.roc.setCurrentIndex({'right':0,'left':1,'radius':2}[request.get('roc','right')])
            panel.radius.setText(str(request.get('radius',1)))
            panel.include_samples.setChecked(request.get('include_samples',False))
            panel.sample_scope.setCurrentIndex(int(request.get('complete_finite',False)))
            panel.start.setText(str(request.get('start',-16)))
            panel.count.setText(str(request.get('count',65)))
        else:
            panel.direct_input.setCurrentIndex(0)
            panel.lower.setText(str(request.get('lower','0')))
            panel.upper.setText(str(request.get('upper','oo')))
    panel.expression.setText(request['expression'])
    window.statusBar().showMessage('Datos del ejemplo cargados. Revisá las entradas y presioná Calcular.')
