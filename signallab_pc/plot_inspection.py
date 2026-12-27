"""Inspect stored curve definitions and extrema of actual evaluated points."""
import ast
import numpy as np
from scipy.signal import find_peaks
from .resources import ensure_working_set
from .phase_display import display_phase


def system_curve(artist,system,component,*,advance=0,phase_kind='continuous'):
    artist._signallab_curve_definition=dict(system=system,component=component,advance=int(advance),phase_kind=phase_kind)


def stored_curve(artists,x,y,source,component):
    from matplotlib.container import StemContainer
    targets=[artists.markerline] if isinstance(artists,StemContainer) else artists if isinstance(artists,(tuple,list)) else [artists]
    for artist in targets:
        artist._signallab_probe_curve=(x,y)
        if source is not None:artist._signallab_curve_input=(source,component)


def coordinate_expression(expression,variable):
    """Numeric editors alias x/t/n/k/w to one coordinate; do not edit callees."""
    from .math_source import normalize
    tree=ast.parse(normalize(expression),mode='eval')
    class Coordinate(ast.NodeTransformer):
        def visit_Name(self,node):return ast.copy_location(ast.Name(id=variable,ctx=node.ctx),node) if node.id.lower() in ('x','t','n','k','w') else node
        def visit_Call(self,node):
            node.args=[self.visit(a) for a in node.args]
            for keyword in node.keywords:keyword.value=self.visit(keyword.value)
            return node
    return ast.unparse(Coordinate().visit(tree))


def values(trace):
    if getattr(trace,'cell_values',False) or getattr(trace,'spatial',True):raise ValueError('Esta operación requiere una curva de una variable. Un plano de polos/ceros o un mapa tiene otra interpretación.')
    source=getattr(trace.artist,'_signallab_probe_source',None)
    if source is not None:
        signal,component=source;x=signal.axis;z=signal.values
        with np.errstate(all='ignore'):
            y=z.real if component=='real' else z.imag if component=='imag' else np.abs(z) if component=='magnitude' else np.where(z.real>0,10*np.log10(z.real),np.nan) if component=='density_db' else display_phase(signal,z)
        return x,np.asarray(y),True
    full=getattr(trace.artist,'_signallab_probe_curve',None)
    if full is not None:
        original=getattr(trace.artist,'_signallab_scientific_y',full[1])
        return np.asarray(full[0]),np.asarray(original),True
    full=getattr(trace.artist,'_signallab_probe_values',None)
    if full is not None:
        origin,step,y=full;return origin+step*np.arange(len(y)),np.asarray(y),True
    return trace.x,trace.y,False


def extrema(trace,low=None,high=None,local=False):
    x,y,complete=values(trace);ensure_working_set(int(len(x)),live_arrays=8)
    if low is not None and high is not None and low>high:raise ValueError('El intervalo debe estar ordenado.')
    valid=np.isfinite(x)&np.isfinite(y)
    if low is not None:valid&=x>=low
    if high is not None:valid&=x<=high
    ids=np.flatnonzero(valid)
    if not len(ids):raise ValueError('No hay valores finitos de esta curva en el intervalo elegido.')
    minimum=int(ids[np.argmin(y[ids])]);maximum=int(ids[np.argmax(y[ids])]);records=[]
    coordinate=lambda index:int(x[index]) if x.dtype.kind in 'iu' else float(x[index])
    def add(index,kind,plateau=1,last=None):
        records.append(dict(kind=kind,index=int(index),x=coordinate(index),x_end=coordinate(index if last is None else last),y=float(y[index]),plateau=int(plateau)))
    # Report every occurrence, grouping only consecutive equal samples. Never
    # merge isolated peaks, bridge missing data or call close values identical.
    for extreme,kind in ([(minimum,'Máximo y mínimo (constante)')] if y[minimum]==y[maximum] else [(maximum,'Máximo del intervalo'),(minimum,'Mínimo del intervalo')]):
        matches=ids[y[ids]==y[extreme]];starts=np.r_[0,np.flatnonzero(np.diff(matches)>1)+1];ends=np.r_[starts[1:],len(matches)]
        ensure_working_set(int(len(records)+len(starts)),bytes_per_sample=400,live_arrays=3)
        for first,end in zip(starts,ends):add(int(matches[first]),kind,int(end-first),int(matches[end-1]))
    if local:
        selected=set()
        source=getattr(trace.artist,'_signallab_probe_source',None);context=getattr(trace.artist,'_signallab_curve_definition',{})
        principal=(source is not None and source[1]=='phase') or context.get('component')=='phase' and context.get('phase_kind')!='continuous'
        breaks=np.diff(ids)>1
        if principal:breaks|=abs(np.diff(y[ids]))>np.pi
        for segment in np.split(ids,np.flatnonzero(breaks)+1):
            if len(segment)<3:continue
            for sign,kind in ((1,'Máximo local'),(-1,'Mínimo local')):
                found,props=find_peaks(sign*y[segment],plateau_size=(1,None));ensure_working_set(int(len(records)+len(found)),bytes_per_sample=320,live_arrays=3)
                for index,size,left,right in zip(segment[found],props['plateau_sizes'],props['left_edges'],props['right_edges']):
                    if index not in selected and y[index] not in (y[minimum],y[maximum]):
                        add(int(segment[left]),kind,size,int(segment[right]));selected.add(int(index))
    return dict(rows=records,points=int(len(ids)),complete=complete,low=low,high=high,local=bool(local),minimum=float(y[minimum]),maximum=float(y[maximum]),first=coordinate(ids[0]),last=coordinate(ids[-1]),scope='Mayor y menor valor de los puntos finitos del intervalo. Se muestran todas sus apariciones; una meseta agrupa puntos consecutivos exactamente iguales. No se deriva la fórmula ni se garantiza un extremo entre muestras. Los picos y valles locales son interiores a cada tramo sin huecos ni saltos de fase.')


def nearest(trace,coordinate):
    x,y,_=values(trace);valid=np.flatnonzero(np.isfinite(x)&np.isfinite(y))
    if not len(valid):raise ValueError('Esta curva no tiene puntos finitos para leer.')
    ordered=x[valid];descending=len(ordered)>1 and ordered[-1]<ordered[0]
    if descending:ordered=ordered[::-1];valid=valid[::-1]
    where=int(np.searchsorted(ordered,coordinate));candidates=[i for i in (where-1,where) if 0<=i<len(valid)];index=int(valid[min(candidates,key=lambda i:abs((int(ordered[i]) if ordered.dtype.kind in 'iu' else float(ordered[i]))-coordinate))])
    return index,int(x[index]) if x.dtype.kind in 'iu' else float(x[index]),float(y[index])


def adjacent(trace,coordinate,direction):
    x,y,_=values(trace)
    index,_,_=nearest(trace,coordinate)
    valid=np.flatnonzero(np.isfinite(x)&np.isfinite(y))
    # Left/right refer to the displayed axis, even when storage runs backwards.
    descending=x[valid[-1]]<x[valid[0]]
    if descending != trace.axis.xaxis_inverted():
        direction=-direction
    position=int(np.searchsorted(valid,index))
    index=int(valid[min(max(position+direction,0),len(valid)-1)])
    return int(x[index]) if x.dtype.kind in 'iu' else float(x[index])


def definition(trace):
    from .result_summary import Summary,Section,Formula,number
    sections=[];context=getattr(trace.artist,'_signallab_curve_definition',None)
    if context is not None:
        system=context['system'];digital=system.domain=='digital'
        from .filters import Transfer
        if isinstance(system,Transfer):
            from .phase_summary import transfer_formula
            formula,compact=transfer_formula(system);sections.append(Section('Sistema que define la curva',formulas=[formula]))
            if compact:sections.append(Section('Coeficientes numéricos de las sumas',rows=[('b[k]',', '.join(number(v) for v in system.b)),('a[k]',', '.join(number(v) for v in system.a))]))
        else:
            sections.append(Section('Definición de frecuencia almacenada',formulas=[Formula('F(w) = '+system.frequency_expression,'F(w) = '+system.frequency_expression)],paragraphs=[system.interpretation,'Condición: '+system.condition]))
        extra=context.get('advance',0)
        if isinstance(system,Transfer):
            frequency='H(exp(i*w))' if digital else 'H(i*w)'
            if extra:frequency='exp(i*w*('+str(extra)+'))*('+frequency+')'
            sections.append(Section('Evaluación sobre frecuencia',formulas=[Formula('F(w) = '+frequency,'F(w) = '+frequency)]))
        from . import curve_algebra
        role=context['component']
        try:
            parts=curve_algebra.transfer_components(system,extra,derivative=role=='delay') if isinstance(system,Transfer) else curve_algebra.expression_components(system.frequency_expression,'w')
            sections.extend(curve_algebra.sections(parts,role,continuous_phase=context.get('phase_kind')=='continuous'))
        except (ValueError,TypeError,NotImplementedError,RecursionError) as exc:
            sections.append(Section('Desarrollo de la componente',paragraphs=[str(exc),'Se conserva la definición y la curva numérica; no se sustituye el desarrollo por una función simbólica sin evaluar.']))
    else:
        stored=getattr(trace.artist,'_signallab_probe_source',getattr(trace.artist,'_signallab_curve_input',None))
        if stored is not None:
            source,component=stored;expression=str(source.expression or '').strip();variable='n' if source.domain=='discrete' else 't' if source.domain=='continuous' else 'w'
            from .temporal_formula import exact_section
            from .finite_formula import sections as finite_sections, stored as finite_model
            from .distributions import dirac_terms
            if dirac_terms(source):sections.append(Section('Parte ordinaria e impulsos',paragraphs=['La curva seleccionada muestra la parte ordinaria. Las fórmulas del modelo completo pueden incluir Dirac; sus pesos se dibujan en un panel separado y no son alturas finitas de esta curva.']))
            if expression and source.metadata.get('operation')=='continuous_expression' and 'regular_expression' in source.metadata:
                sections.append(Section('Definición completa de entrada',formulas=[Formula('F(t) = '+expression,'F(t) = '+expression)]));expression=source.metadata['regular_expression']
            exact=exact_section(source)
            calculated=finite_model(source)
            if exact is not None:
                sections.append(exact);sections.append(Section('Componente de la curva',rows=[('Representación',{'real':'Parte real','imag':'Parte imaginaria','magnitude':'Módulo','phase':'Fase principal'}.get(component,component))]))
                expression=source.metadata['temporal_formula'].get('source',source.metadata['temporal_formula']['expression'])
            elif calculated is not None:
                sections.extend(finite_sections(source))
                # The model is scoped to the underlying interpolants or sequence.
                # The representation and measured values remain those of the trace.
                expression=None
                sections.append(Section('Componente de la curva',rows=[('Representación',{'real':'Parte real','imag':'Parte imaginaria','magnitude':'Módulo','phase':'Fase principal'}.get(component,component))]))
            elif expression and expression!='lista ingresada':
                sampling=source.metadata.get('operation')=='sampling'
                if source.metadata.get('operation') in (None,'generate','sampling','continuous_expression'):
                    try:expression=coordinate_expression(expression,'t' if sampling else variable)
                    except (ValueError,SyntaxError,RecursionError):pass
                if sampling:
                    sections.append(Section('Señal continua muestreada',formulas=[Formula('g(t) = '+expression,'g(t) = '+expression)]))
                    clock=source.metadata;rate=clock.get('sample_rate_hz');start=clock.get('time_start_s')
                    try:rate=float(rate);start=float(start);valid_clock=bool(np.isfinite([rate,start]).all() and rate>0)
                    except (ValueError,TypeError,OverflowError):valid_clock=False
                    if not valid_clock:
                        expression=None;sections.append(Section('Reloj no registrado',paragraphs=['Se conserva la fórmula continua de entrada, pero falta el reloj para expresar esta secuencia mediante sus índices. Se pueden consultar los datos numéricos.']))
                    else:expression='g(('+repr(start)+')+(n-('+str(source.origin)+'))/('+repr(rate)+'))'
                base='f['+variable+']' if source.domain=='discrete' else 'f('+variable+')'
                if expression:sections.append(Section('Definición almacenada',formulas=[Formula(base+' = '+expression,base+' = '+expression)]))
                if component=='delay_numeric':sections.append(Section('Retardo representado',paragraphs=['Se aproxima la derivada negativa de la fase desenrollada mediante diferencias en la rejilla. No es una derivada algebraica exacta; los ceros y cortes se omiten.']))
            else:sections.append(Section('Datos numéricos',paragraphs=['Esta curva conserva valores numéricos, pero no una fórmula algebraica que los defina. No se inventa una expresión mediante interpolación. Podés consultar sus puntos y buscar extremos.']))
            if expression and expression!='lista ingresada' and component!='delay_numeric':
                from . import curve_algebra
                try:
                    if source.metadata.get('operation')=='sampling':
                        from .symbolic import parse,T,N
                        original=parse(coordinate_expression(source.expression,'t'))
                        expression=str(original.subs(T,float(source.metadata['time_start_s'])+(N-source.origin)/float(source.metadata['sample_rate_hz'])))
                    parts=curve_algebra.expression_components(expression,variable)
                    sections.extend(curve_algebra.sections(parts,component,discrete=source.domain=='discrete'))
                except (ValueError,TypeError,KeyError,NotImplementedError,RecursionError) as exc:
                    sections.append(Section('Desarrollo de la componente',paragraphs=[str(exc)]))
            sections.append(Section('Intervalo almacenado',rows=[('Primera coordenada',str(source.axis[0])),('Última coordenada',str(source.axis[-1])),('Puntos',str(len(source.values))),('Unidad del eje',source.units)],paragraphs=['Una fórmula se presenta con el intervalo observado. El dibujo no certifica su comportamiento fuera de ese intervalo.']))
            if source.data_kind=='spectral_lines':sections.append(Section('Pesos espectrales',paragraphs=['Los puntos representan pesos de líneas ideales, no alturas de una densidad ordinaria. Los extremos comparan esos pesos.']))
            condition=source.metadata.get('source_frequency_condition',source.metadata.get('frequency_condition',source.metadata.get('source_condition','True')))
            if condition not in ('True',True,None):sections.append(Section('Condición registrada',paragraphs=[str(condition)]))
            if source.metadata.get('calculation_notes'):
                from .calculation_notes import plain_text
                sections.append(Section('Valores por continuidad',paragraphs=[plain_text(source.metadata['calculation_notes'])]))
        else:sections.append(Section('Definición no registrada',paragraphs=['Esta figura no conserva una fórmula algebraica para la traza seleccionada. Se puede consultar la representación numérica disponible; no se deduce una fórmula exacta a partir del dibujo.']))
    sections.append(Section('Qué se puede medir',paragraphs=['Los extremos corresponden a puntos evaluados de la representación dibujada. Un máximo entre muestras, un polo o una discontinuidad requieren un análisis distinto. No se interpola al colocar un cursor.']))
    return Summary(trace.label,sections)
