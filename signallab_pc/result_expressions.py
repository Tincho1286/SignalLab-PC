"""Mathematical expressions remain expressions in the result library."""
from dataclasses import dataclass

@dataclass(frozen=True)
class ExpressionResult:
    source:str
    variable:str|None
    conditions:tuple=()
    units:str=''
    numerical_source:str=''
    distribution:bool=False


def publish_signal_definition(window, signal, *, operation, parents, title=None):
    if not signal.full_definition:
        return None
    variable = 'n' if signal.domain == 'discrete' else 't'
    if title is None:
        title = 'Definición periódica' if signal.metadata.get('periodic_definition') else 'Definición de señal'
    payload = {'result': {'result': signal.full_definition, 'output_variable': variable, 'evaluated': True}}
    return window.publish(payload, title=title, operation=operation, parents=parents)


def distribution_source(source):
    import re
    return bool(re.search(r'\b(?:DiracDelta|Dirac|ImpulseTrain|PVCot)\s*\(',source,re.IGNORECASE))


def _transfer_coordinate(result, request, source):
    """Recover the output coordinate without inventing a discrete system."""
    import re
    if result.get('model_kind') == 'frequency':
        return 'w'
    declared = result.get('output_variable')
    if declared=='w':
        return declared
    coordinates={declared} if declared in ('s','z') else set()
    for record in (result,request):
        domain=record.get('domain')
        if domain in ('digital','analog'):
            coordinates.add('z' if domain=='digital' else 's')
    if coordinates:
        return next(iter(coordinates)) if len(coordinates)==1 else None
    # Older records can omit the request and retain just the formula.
    symbols=set(re.findall(r'\b[sz]\b', source))
    return next(iter(symbols)) if len(symbols)==1 else None

def expression_result(value):
    if not isinstance(value,dict):return None
    cas=value.get('cas_answer')
    if isinstance(cas,dict):
        from .cas_result_status import reusable_expression
        source=reusable_expression(cas);symbols=cas.get('symbols',[])
        symbols=sorted(set(symbols) | set(cas.get('domain_symbols',())))
        if not source:return None
        known=[v for v in symbols if v in ('n','k','t','tau','s','z','w')]
        variable=cas.get('coordinate_variable') if not known and cas.get('coordinate_variable') else known[0] if len(known)==1 else 'mixed' if len(known)>1 else symbols[0] if len(symbols)==1 else None
        return ExpressionResult(source,variable,tuple(dict.fromkeys([*['Supuesto '+str(k)+': '+str(v) for k,v in cas.get('assumptions',[])],*map(str,cas.get('notices',[]))])),cas.get('frequency_units',''),distribution=variable=='w' and distribution_source(source))
    result=value.get('result');request=value.get('request',{})
    if not isinstance(result,dict) or not isinstance(request,dict):return None
    if result.get('evaluated') is False:
        boundary=result.get('boundary_dtft') or result.get('boundary_fourier')
        if isinstance(boundary,str) and boundary.strip():
            units='rad/muestra' if result.get('boundary_dtft') else 'rad/s'
            notes=tuple(str(result[k]) for k in ('roc','scope','boundary_frequency_condition') if result.get(k) not in (None,'','True'))
            return ExpressionResult(boundary,'w',notes,units,distribution=bool(result.get('boundary_distribution')) or distribution_source(boundary))
        return None
    branches=result.get('branches',[])
    if not isinstance(branches,(list,tuple)) or len(branches)>1 or (branches and not isinstance(branches[0],dict)):
        return None
    source=branches[0].get('expression') if branches else result.get('transfer',result.get('result'))
    if not isinstance(source,str) or not source.strip():return None
    if result.get('display_result') and not result.get('display_numeric'):source=result['display_result']
    variable=result.get('output_variable')
    if 'transfer' in result:
        variable=_transfer_coordinate(result,request,source)
    conditions=[str(result[k]) for k in ('roc','condition','frequency_condition','convergence','scope') if result.get(k) not in (None,'True','')]
    if result.get('cas_input_domain'):conditions.append(result['cas_input_domain'])
    if result.get('mathematical_conditions'):
        details=result['mathematical_conditions']
        if not isinstance(details,dict):return None
        conditions.extend(label+': '+str(details[key]) for key,label in [('domain','Dominio'),('causality','Causalidad'),('bibo_stability','Estabilidad BIBO')] if details.get(key))
    if branches and branches[0].get('condition'):conditions.append(str(branches[0]['condition']))
    conditions.extend(str(value) for value in request.get('input_conditions',()))
    return ExpressionResult(source,variable,tuple(dict.fromkeys(conditions)),(result.get('frequency_units','') if variable=='w' else ''),result.get('display_result','') if result.get('display_numeric') else '',bool(result.get('distribution')) or variable=='w' and distribution_source(source))

def expression_destinations(expression):
    v=expression.variable;destinations=[('Copiar expresión','copy'),('Calculadora CAS','cas')]
    if v in ('n','t'):destinations += [('Crear señal '+('discreta' if v=='n' else 'continua'),'signal'),('Transformada '+('Z directa' if v=='n' else 'de Laplace directa'),'direct'),('Energía y potencia','measures')]
    if v in ('n','t'):destinations.append(('DTFT algebraica' if v=='n' else 'Fourier continua algebraica','fourier_direct'))
    if v in ('n','t'):destinations.append(('Transformar esta señal','transform_signal'))
    if v in ('n','t'):destinations.extend([('Sumar con otra señal','sum'),('Multiplicar por otra señal','product')])
    if v in ('k','tau'):destinations.append(('Crear señal '+('discreta' if v=='k' else 'continua')+' desde la correlación','signal'))
    if v=='n':destinations.append(('Enventanar como h[n] de un FIR','fir_window'))
    if v in ('s','z'):destinations += [('Transformada '+('Z inversa' if v=='z' else 'de Laplace inversa'),'inverse'),('Analizar como H('+v+')','system')]
    if v=='w' and expression.units in ('rad/s','rad/muestra') and not expression.distribution:destinations.append(('Analizar como sistema H(w)','system'))
    if v=='w' and expression.units=='rad/s':destinations.append(('Fourier continua inversa','fourier_inverse'))
    if v=='w' and expression.units in ('','rad/muestra'):
        destinations.append(('DTFT inversa algebraica','inverse_dtft'))
        if not expression.distribution:destinations.append(('DTFT inversa numérica','inverse_dtft_numeric'))
    return destinations

def signal_source(source):
    """Mathematical spelling only, without evaluating or dropping conditions."""
    from .expression_dialects import to_numeric
    return to_numeric(source)


def numerical_cas_destinations(answer):
    from .cas_result_status import result_can_be_reused
    if not isinstance(answer,dict) or not answer.get('encoded_value') or not result_can_be_reused(answer):
        return ()
    state=answer.get('state_record')
    if isinstance(state,dict) and not state.get('parameters') and not answer.get('domain_condition'):
        return (('Analizar espacio de estados','state_analysis'),
                ('Simular espacio de estados','state_simulation'))
    record=answer.get('sample_record')
    sample_destinations=()
    if isinstance(record,dict) and not answer.get('domain_condition'):
        if record.get('role')=='bins':
            sample_destinations=(('DFT inversa','idft_samples'),)
        if record.get('role')=='time':
            sample_destinations=(('DFT directa','dft_samples'),)
        if record.get('role')=='series_discrete':
            sample_destinations=(('Reconstruir serie discreta','dfs_samples'),)
        if record.get('role')=='series_continuous':
            sample_destinations=(('Reconstruir serie continua','cfs_samples'),)
    presentation=answer.get('presentation')
    symbols=set(answer.get('symbols',())) | set(answer.get('domain_symbols',()))
    if isinstance(presentation,dict) and presentation.get('kind')=='matrix':
        return sample_destinations if symbols else (*sample_destinations,('Álgebra lineal · matriz A','matrix_a'),('Álgebra lineal · lado derecho B','matrix_b'))
    if (len(symbols)>1 or symbols.intersection(('s','z','n','k')) or answer.get('coordinate_variable') in ('s','z','n','k')
            or answer.get('frequency_units')=='incompatible' or answer.get('system_context')):
        return ()
    if answer.get('expression'):
        return (('Derivación numérica','differentiate'),('Integración numérica','integrate'),
                ('Búsqueda de raíces','root'))
    if str(answer['encoded_value']).startswith('Equality('):
        return (('Búsqueda de raíces','root'),)
    return ()

def frequency_validity(record):
    if not isinstance(record,dict):return 'True'
    result=record.get('cas_answer') or record.get('result',{})
    if result.get('evaluated') is False and (result.get('boundary_dtft') or result.get('boundary_fourier')):
        return result.get('boundary_frequency_condition','True')
    return result.get('frequency_condition') or result.get('condition') or 'True'


def check_cas_destination(answer,destination):
    if destination in ('analog','digital'):
        other = 'z' if destination=='analog' else 's'
        if other in answer.get('symbols',()) or other in answer.get('domain_symbols',()) or answer.get('coordinate_variable')==other:
            raise ValueError('El dominio de la expresión no coincide con el del sistema de destino.')
    if not answer.get('domain_condition') or destination in ('copy','cas'):
        return
    from .temporal_domain import cas_coordinate
    coordinate=cas_coordinate(answer)
    if coordinate in ('n','t') and destination in ('direct','signal','continuous','discrete'):
        from .temporal_domain import lower_bound
        bound=lower_bound(coordinate,answer['domain_condition'])
        compatible=destination=='signal' or (coordinate,destination) in (('t','continuous'),('n','discrete'))
        if bound is not None and (compatible or destination=='direct' and (coordinate=='n' or bound==0)):
            return bound
    if coordinate in ('n','k','t','tau','w'):
        from .cas_context import coordinate_domain
        from .cas_engine import restore
        import sympy as sp
        condition=restore(answer['domain_condition'])
        if condition==sp.Contains(sp.Symbol(coordinate),coordinate_domain(coordinate)):return
    if destination in ('system','analog','digital','inverse') and answer.get('domain_condition_implicit'):
        return
    if destination in ('system','analog','digital','inverse'):
        system=answer.get('system_context',{})
        domain=system.get('domain')
        if system.get('preserved') and domain in ('analog','digital') and system.get('roc') and system.get('roc_condition'):
            from .cas_engine import restore
            from .cas_domains import bare,intrinsic_system_domain,remaining_domain
            import sympy as sp
            from .symbolic import S,Z

            condition=remaining_domain(restore(answer['domain_condition']),bare(restore(system['roc_condition'])))
            axis=S if domain=='analog' else Z
            if destination in ('system','inverse',domain) and (condition is sp.true or
                    intrinsic_system_domain(restore(system['expression']),condition,analysis=True,coordinate=axis)):
                return
    if destination in ('system','digital'):
        if answer.get('domain_condition_analysis'):return
        # Results saved before the analysis flag was introduced still have
        # their encoded domain condition.
        if answer.get('domain_symbols')==['z'] and answer.get('expression'):
            from .cas_engine import restore
            from .cas_domains import intrinsic_system_domain
            from .symbolic import parse
            try:
                if intrinsic_system_domain(parse(answer['expression']),restore(answer['domain_condition']),analysis=True):return
            except (SyntaxError,ValueError,TypeError):pass
    if destination in ('system','frequency','fourier_inverse','inverse_dtft','inverse_dtft_numeric') and answer.get('coordinate_variable')=='w' and answer.get('context_rewrite') is True:
        return
    raise ValueError('Este destino no aplica las condiciones de validez de la expresión. Revisá el dominio en el informe antes de reutilizarla.')


def destination_bound(record,destination):
    if isinstance(record.get('cas_answer'),dict):
        return check_cas_destination(record['cas_answer'],destination)
    from .temporal_domain import record_condition
    coordinate,encoded=record_condition(record)
    if coordinate in ('n','t') and encoded:
        return check_cas_destination({'coordinate_variable':coordinate,'domain_condition':encoded},destination)
    return None


def populate_reuse_menu(menu,window,key,*,before=None,handlers=None):
    if key is None:return
    expression=window.project.expression(key)
    if expression is None:return
    from PySide6.QtGui import QAction
    record=window.project.get(key)
    for label,destination in expression_destinations(expression):
        if destination=='cas':continue
        try:
            destination_bound(record,destination)
        except ValueError:
            continue
        title, callback = (handlers or {}).get(destination, (label, None))
        action=QAction(title,menu)
        if callback is None:
            action.triggered.connect(lambda checked=False,target=destination:reuse_expression(window,key,target))
        else:
            action.triggered.connect(callback)
        if before is None:menu.addAction(action)
        else:menu.insertAction(before,action)


def reuse_expression(window,key,destination):
    from PySide6.QtWidgets import QMessageBox
    try:
        send_expression(window,key,destination)
    except (ValueError,TypeError,SyntaxError,KeyError) as exc:
        QMessageBox.warning(window,'No se pudo reutilizar el resultado',str(exc))


def send_expression(window,key,destination):
    from PySide6.QtWidgets import QApplication
    from .workspaces import ROUTES
    record=window.project.get(key)
    expression=expression_result(record)
    if expression is None:raise ValueError('Este resultado no contiene una expresión única evaluada.')
    if expression.variable=='w' and expression.distribution and destination in ('system','inverse_dtft_numeric'):
        raise ValueError('Para reutilizar un espectro de líneas, elegí la inversa algebraica correspondiente.')
    bound=destination_bound(record,destination)
    text=expression.source;v=expression.variable
    if destination=='copy':QApplication.clipboard().setText(text);return
    if destination=='cas':
        from .cas_transfer import send_to_cas
        send_to_cas(window,key);return
    origin=window.capture_handoff() if hasattr(window,'capture_handoff') else None
    field=None
    if destination in ('direct','inverse'):
        if destination=='direct' and expression.numerical_source:text=expression.numerical_source
        route=ROUTES['transform_lab','z' if v in ('n','z') else 'laplace'];window.open_tool(route);panel=window.pages[window.current_operation].panel
        panel.mode.setCurrentIndex(1 if destination=='inverse' else 0)
        if destination=='direct' and v=='n':panel.direct_input.setCurrentIndex(0)
        panel.expression.setText(text)
        field=panel.expression
        if v=='n':panel.lower.setText(str(bound) if bound is not None else '-oo');panel.upper.setText('oo')
        if v in ('s','t'):
            stored=window.project.get(key);request=stored.get('request',{}) if isinstance(stored,dict) else {};result=stored.get('result',{}) if isinstance(stored,dict) else {}
            panel.load_laplace_context({'interpretation':'unilateral' if bound is not None else 'bilateral'} if v=='t' else request,result,inverse=v=='s')
        if destination=='inverse':panel.load_transform_context(window.project.get(key))
        panel._library_source=(text,key);panel._library_conditions=tuple(expression.conditions)
        panel.set_copy_note('Expresión cargada desde Resultados.'+(' Condiciones: '+'; '.join(expression.conditions) if expression.conditions else ''))
    elif destination=='system':
        window.open_tool(ROUTES['system_analysis',0]);panel=window.pages[window.current_operation].panel
        panel.load_expression(expression,key,window.project.get(key))
    elif destination=='transform_signal':
        window.open_tool(ROUTES['basic','shift'] if v=='n' else ROUTES['time_transform',0]);panel=window.pages[window.current_operation].panel;field=panel.source
        field.load_expression(signal_source(expression.numerical_source or text),key,conditions=expression.conditions)
    elif destination in ('sum','product','fir_window'):
        prepared=signal_source(expression.numerical_source or text)
        if destination=='fir_window':
            window.open_tool(ROUTES['fir_window',0]);field=window.pages[window.current_operation].panel.h
        else:
            window.open_tool(ROUTES['basic','sum'] if destination=='sum' else ROUTES['signal_product',0]);panel=window.pages[window.current_operation].panel;panel.domain.setCurrentIndex(0 if v=='n' else 1);field=panel.first
        field.load_expression(prepared,key,conditions=expression.conditions)
        if destination!='fir_window':panel.show_source(field)
    elif destination=='signal':
        prepared=expression.numerical_source or text
        if v in ('k','tau'):
            import re
            prepared=re.sub(r'\b'+v+r'\b','n' if v=='k' else 't',prepared)
        window.open_tool(ROUTES['basic','generate']);page=window.pages[window.current_operation];page.source_domain.setCurrentIndex(0 if v in ('n','k') else 1)
        field=page.first
        field.load_expression(signal_source(prepared),key,conditions=expression.conditions,start=bound)
    elif destination=='measures':
        window.open_tool(ROUTES['expression_measures','global']);panel=window.pages[window.current_operation].panel;panel.load_expression(expression,key)
    elif destination=='fourier_direct':
        window.open_tool(ROUTES['dtft_symbolic' if v=='n' else 'fourier_symbolic',0]);panel=window.pages[window.current_operation].panel;panel.load_expression(expression,key)
    elif destination=='fourier_inverse':
        window.open_tool(ROUTES['fourier_symbolic',1]);panel=window.pages[window.current_operation].panel;panel.load_expression(expression,key)
    elif destination=='inverse_dtft':
        window.open_tool(ROUTES['dtft_symbolic',1]);panel=window.pages[window.current_operation].panel;panel.load_expression(expression,key)
    elif destination=='inverse_dtft_numeric':
        window.open_tool(ROUTES['inverse_dtft',0]);panel=window.pages[window.current_operation].panel
        field=panel.source
        field.frequency_units.setCurrentIndex(1)
        field.load_expression(signal_source(expression.numerical_source or text),key,
                              conditions=expression.conditions,frequency_condition=frequency_validity(record))
    else:raise ValueError('Destino de expresión no disponible.')
    if hasattr(window,'finish_handoff'):
        window.finish_handoff(origin,'Expresión cargada con sus condiciones',key,field)
    else:
        window.statusBar().showMessage('Expresión cargada desde Resultados. Revisá sus condiciones y calculá en el destino.')
