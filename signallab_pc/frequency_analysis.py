"""Frequency data and local crossover estimates of a rational loop transfer."""
from dataclasses import dataclass
import math
import numpy as np
from scipy.optimize import brentq,minimize_scalar
from .jobs import checkpoint
from .resources import ensure_working_set


def frequency_grid(start,stop,count,logarithmic=False):
    if not np.isfinite([start,stop]).all() or stop<=start or int(count)!=count or count<2:
        raise ValueError('Indicá un intervalo finito creciente y al menos dos puntos.')
    if logarithmic and start<=0:
        raise ValueError('En escala logarítmica, Desde debe ser mayor que cero. Para incluir cero o frecuencias negativas usá escala lineal.')
    ensure_working_set(int(count),live_arrays=16)
    result=np.geomspace(start,stop,int(count)) if logarithmic else np.linspace(start,stop,int(count))
    if not np.isfinite(result).all() or np.any(np.diff(result)<=0):
        raise ValueError('La precisión numérica no permite distinguir todas las frecuencias de ese intervalo. Cambiá el rango o reducí los puntos.')
    return result


@dataclass
class FrequencyData:
    system:object
    omega:np.ndarray
    response:np.ndarray
    magnitude:np.ndarray
    db:np.ndarray
    phase:np.ndarray
    delay:np.ndarray
    logarithmic:bool
    advance:int=0
    margins:dict|None=None
    phase_kind:str="continuous"

    @property
    def units(self):return 'rad/muestra' if self.system.domain=='digital' else 'rad/s'


def response_magnitudes(response):
    """Compute dB even when the linear magnitude is outside float64 range."""
    with np.errstate(all='ignore'):
        magnitude = np.hypot(response.real, response.imag)
        db = 20 * np.log10(magnitude)
        overflow = np.isfinite(response) & np.isinf(magnitude)
        if np.any(overflow):
            real = response.real[overflow]
            imag = response.imag[overflow]
            scale = np.maximum(abs(real), abs(imag))
            db[overflow] = 20 * (np.log10(scale) + np.log10(np.hypot(real/scale, imag/scale)))
    return magnitude, db


def analyze_frequency(system,omega,*,advance=0,logarithmic=False,margins=False):
    from .transfer_plane import effective_system
    system=effective_system(system)
    if system.roc is not None:
        from .transfer_plane import convergence
        if convergence(system)['unit'] is not True:raise ValueError('La frontera de Fourier no pertenece a la ROC; no se interpreta su evaluación formal como respuesta en frecuencia del sistema.')
    response=system.response(omega)*np.exp(1j*omega*advance)
    magnitude, db = response_magnitudes(response)
    from .frequency_phase import rational_phase
    valid = np.isfinite(response) & (response != 0)
    phase, phase_kind = rational_phase(system, np.asarray(omega), response, advance)
    delay=system.group_delay(omega)-advance
    delay=np.where(valid&np.isfinite(delay),delay,np.nan)
    result=FrequencyData(system,omega,response,magnitude,db,phase,delay,logarithmic,int(advance+system.advance),phase_kind=phase_kind)
    if margins:result.margins=crossover_margins(system,omega,response,advance=advance)
    return result


def loop_coordinates(data, representation):
    """Convert the evaluated interval without bridging poles or inventing a contour."""
    finite = np.isfinite(data.response)
    if representation=='nyquist':
        return np.where(finite,data.response.real,np.nan),np.where(finite,data.response.imag,np.nan)
    if representation=='nichols':
        valid = finite & np.isfinite(data.phase) & np.isfinite(data.db)
        return np.where(valid,np.rad2deg(data.phase),np.nan),np.where(valid,data.db,np.nan)
    raise ValueError('Elegí Nyquist o Nichols.')


def _crossings(omega,values,function,*,eligible=None,tolerance=1e-8):
    """Bracket sign changes, refine local touches, reject poles by residual."""
    finite=np.isfinite(values);near=finite&(np.abs(values)<=tolerance)
    eligible=np.ones(omega.size,dtype=bool) if eligible is None else eligible
    # A run numerically indistinguishable from zero does not define isolated roots.
    flat=np.zeros(omega.size,dtype=bool)
    adjacent=near[:-1]&near[1:]
    flat[:-1]|=adjacent;flat[1:]|=adjacent
    nonisolated=False;roots=[];rejected=0

    def add(value):
        nonlocal rejected
        residual=function(value)
        if not np.isfinite(residual) or abs(residual)>tolerance:
            rejected+=1;return
        if value>0 and not any(math.isclose(value,old,rel_tol=1e-8,abs_tol=0) for old in roots):roots.append(float(value))

    for index in np.flatnonzero(near&~flat):add(omega[index])
    changes=np.flatnonzero(finite[:-1]&finite[1:]&~flat[:-1]&~flat[1:]&(np.signbit(values[:-1])!=np.signbit(values[1:])))
    pairs=[(index,index+1) for index in changes]
    edges=np.flatnonzero(np.diff(np.r_[False,flat,False]))
    for start,end in zip(edges[::2],edges[1::2],strict=True):
        low,high=start-1,end
        # A well resolved sign change on either side still brackets a root,
        # even when several near-zero grid values fill the center.
        if low>=0 and high<len(values) and finite[low] and finite[high] and np.signbit(values[low])!=np.signbit(values[high]):
            pairs.append((low,high))
        elif np.any(eligible[start:end]):
            nonisolated=True
    for number,(left,right) in enumerate(pairs):
        if number%32==0:checkpoint()
        lo,hi=omega[left],omega[right]
        # Normalize the solving coordinate, including very small/large frequency ranges.
        use_log=lo>0
        def coordinate(t):return math.exp((1-t)*math.log(lo)+t*math.log(hi)) if use_log else (1-t)*lo+t*hi
        try:
            root=brentq(lambda t:function(coordinate(t)),0.,1.,xtol=8*np.finfo(float).eps,rtol=8*np.finfo(float).eps,maxiter=100)
            add(coordinate(root))
        except (ValueError,RuntimeError,OverflowError):rejected+=1
    # A tangency can have no sign change. Refine sampled local minima of |f|.
    absolute=np.abs(values)
    extrema=np.flatnonzero(finite[1:-1]&finite[:-2]&finite[2:]&~flat[1:-1]&
        (absolute[1:-1]<absolute[:-2])&(absolute[1:-1]<absolute[2:]))+1
    for number,index in enumerate(extrema):
        if number%32==0:checkpoint()
        if values[index-1]*values[index+1]<=0:continue
        lo,hi=omega[index-1],omega[index+1]
        use_log=lo>0
        def coordinate(t):return math.exp((1-t)*math.log(lo)+t*math.log(hi)) if use_log else (1-t)*lo+t*hi
        try:
            minimum=minimize_scalar(lambda t:abs(function(coordinate(t))),bounds=(0.,1.),method='bounded',options={'xatol':1e-13})
            if minimum.success and minimum.fun<=tolerance:add(coordinate(minimum.x))
        except (ValueError,RuntimeError,OverflowError):rejected+=1
    return sorted(roots),nonisolated,rejected


def crossover_margins(system,omega,response,*,advance=0):
    """Finite-interval estimates; absence of crossings never implies infinity."""
    result={'available':False,'gain_crossings':[],'phase_crossings':[],
        'convention':'L se interpreta como transferencia de lazo abierto con realimentación negativa unitaria.',
        'scope':'Cruces aproximados dentro del intervalo evaluado; no se garantiza detectar todos los cruces entre puntos ni fuera de él. No certifica estabilidad del lazo cerrado.'}
    if np.any(system.b.imag) or np.any(system.a.imag):
        result['reason']='Los márgenes convencionales requieren coeficientes reales. La respuesta compleja sigue disponible.';return result
    if advance or system.advance:
        result['reason']='La fórmula contiene un avance temporal; no se interpreta como lazo causal para calcular márgenes.';return result
    selected=(omega>=0)&((omega<=np.pi) if system.domain=='digital' else True)
    w=omega[selected];h=response[selected]
    if w.size<2:
        result['reason']='Se requieren al menos dos frecuencias no negativas; en digital se usa sólo 0 ≤ ω ≤ π rad/muestra.';return result
    result.update(available=True,interval=[float(w[0]),float(w[-1])],grid_points=int(w.size),
        units='rad/muestra' if system.domain=='digital' else 'rad/s')
    with np.errstate(all='ignore'):
        magnitude=np.abs(h)
        gain=np.where(magnitude<=1,magnitude-1,1-1/magnitude)
        phase=np.imag(h)/np.maximum(1,magnitude)
    finite=np.isfinite(h)&np.isfinite(magnitude)
    gain=np.where(finite,gain,np.nan);phase=np.where(finite&(magnitude>0),phase,np.nan)

    def evaluate(frequency):return complex(system.response(np.array([frequency]))[0])
    def gain_function(frequency):
        value=evaluate(frequency)
        with np.errstate(all='ignore'):magnitude=float(np.abs(value))
        if not np.isfinite(value) or not np.isfinite(magnitude):return np.nan
        return magnitude-1 if magnitude<=1 else 1-1/magnitude
    def phase_function(frequency):
        value=evaluate(frequency)
        with np.errstate(all='ignore'):magnitude=float(np.abs(value))
        if not np.isfinite(value) or not np.isfinite(magnitude) or magnitude==0:return np.nan
        return value.imag/max(1,magnitude)

    wg,flat_gain,bad_gain=_crossings(w,gain,gain_function,tolerance=1e-10)
    wp,flat_phase,bad_phase=_crossings(w,phase,phase_function,eligible=np.real(h)<0,tolerance=1e-9)
    for frequency in wg:
        value=evaluate(frequency)
        # Signed shortest angular distance to an odd multiple of pi, in [-pi,pi).
        pm=float(np.angle(value)%(2*np.pi)-np.pi)
        delay=float((pm%(2*np.pi))/frequency)
        result['gain_crossings'].append({'frequency':frequency,'phase_margin_rad':pm,
                                         'additional_delay':delay if math.isfinite(delay) else None})
    for frequency in wp:
        value=evaluate(frequency)
        if value.real>=0:continue
        with np.errstate(all='ignore'):gm=1/float(np.abs(value))
        if not np.isfinite(gm) or gm<=0:continue
        result['phase_crossings'].append({'frequency':frequency,'gain_margin':float(gm),'gain_margin_db':20*math.log10(gm)})
    result.update(nonisolated_gain=flat_gain,nonisolated_phase=flat_phase,rejected_intervals=bad_gain+bad_phase)
    result['delay_units']='muestras' if system.domain=='digital' else 's'
    return result


def frequency_summary(exact,data):
    from .result_summary import Summary,Section,Formula,number
    sections=[Section('Función de transferencia',formulas=[Formula('H = '+exact['transfer'],'H = '+exact['transfer'])])]
    if exact.get('model_kind') in ('expression','frequency'):
        sections.append(Section('Validez de la expresión',paragraphs=[exact.get('frequency_interpretation') or exact['scope']],rows=[('Condición en frecuencia',exact.get('frequency_condition','No determinada')),('Puntos excluidos',str(exact.get('masked_frequency_samples',0)))]))
    if exact.get('cas_input_domain'):
        sections.append(Section('Dominio de la fórmula original',rows=[('Condición del CAS',exact['cas_input_domain'])]))
    original=exact.get('source_calculation',{})
    if original.get('request',{}).get('operation')=='z_expression':
        source=original['request'];calculation=original.get('result',{});branches=calculation.get('branches',[])
        sections.append(Section('Secuencia de origen',rows=[('Primer índice',str(source.get('lower','0'))),('Último índice',str(source.get('upper','oo'))),('Convergencia de Z',str(branches[0].get('condition','No determinada')) if branches else str(calculation.get('roc','No determinada')))],formulas=[Formula('h[n] = '+source['expression'],'h[n] = '+source['expression'])]))
    if exact.get('frequency_limit_extensions'):
        sections.append(Section('Valores completados por límite',rows=[(item['role']+' en frecuencia '+item['point'],item['value']) for item in exact['frequency_limit_extensions']]))
    if exact.get('factored')!=exact['transfer']:sections.append(Section('Forma factorizada',formulas=[Formula(exact['factored'],exact['factored'])]))
    if 'causal_impulse' in exact:sections.append(Section('Respuesta al impulso si el sistema es causal',formulas=[Formula('h(t) = '+exact['causal_impulse'],'h(t) = '+exact['causal_impulse'])]))
    if data is None:
        sections.append(Section('Vista numérica',paragraphs=[exact['frequency_notice']] if exact.get('frequency_notice') else ['Asigná valores a '+', '.join(exact.get('parameters',[]))+'.']))
        return Summary('Análisis del sistema',sections)
    rows=[('Intervalo',number(data.omega[0])+' a '+number(data.omega[-1])+' '+data.units),
          ('Frecuencias evaluadas',str(data.omega.size)),('Distribución','Logarítmica' if data.logarithmic else 'Lineal')]
    unavailable=int(np.count_nonzero(~np.isfinite(data.response)))
    if unavailable:rows.append(('Puntos sin respuesta (N/D)',str(unavailable)))
    if data.advance:rows.append(('Avance temporal',f'{data.advance} muestras'))
    sections.append(Section('Respuesta en frecuencia',rows=rows))
    margins=data.margins
    if margins is not None:
        if not margins['available']:sections.append(Section('Márgenes de lazo abierto',paragraphs=[margins['reason']]))
        else:
            sections.append(Section('Márgenes de lazo abierto',rows=[('Intervalo de búsqueda',number(margins['interval'][0])+' a '+number(margins['interval'][1])+' '+margins['units'])],paragraphs=['Realimentación negativa unitaria.']))
            if margins['gain_crossings']:
                rows=[]
                for row in margins['gain_crossings'][:20]:
                    phase='MF = '+number(row['phase_margin_rad'])+' rad'
                    delay=row.get('additional_delay')
                    if delay is not None:phase+=' · Retardo al cruce = '+number(delay)+' '+margins['delay_units']
                    rows.append(('ωg = '+number(row['frequency'])+' '+data.units,phase))
                sections.append(Section('Cruces de ganancia y retardo',rows=rows,paragraphs=['El retardo de cada cruce es el adicional que rota ese punto hasta −1. Se calcula dentro del intervalo evaluado y por sí solo no acredita estabilidad ni un margen global del lazo.']))
            else:sections.append(Section('Cruces de ganancia',paragraphs=['Sin cruces aislados en el intervalo.']))
            if margins['phase_crossings']:
                rows=[('ωp = '+number(row['frequency'])+' '+data.units,'MG = '+number(row['gain_margin'])+' · '+number(row['gain_margin_db'])+' dB') for row in margins['phase_crossings'][:20]]
                sections.append(Section('Cruces de fase (margen de ganancia)',rows=rows))
            else:sections.append(Section('Cruces de fase',paragraphs=['Sin cruces aislados en el intervalo.']))
            if margins['nonisolated_gain'] or margins['nonisolated_phase']:
                sections.append(Section('Cruces no aislados',paragraphs=['Hay tramos sobre el nivel buscado dentro de la precisión numérica.']))
            if margins['rejected_intervals']:sections.append(Section('Intervalos no resueltos',paragraphs=[str(margins['rejected_intervals'])+' candidatos no cumplieron la tolerancia o no pudieron resolverse; revisá singularidades y resolución.']))
            if max(len(margins['gain_crossings']),len(margins['phase_crossings']))>20:
                sections.append(Section('Lista parcial',paragraphs=['Se muestran hasta 20 cruces de cada tipo; la exportación JSON conserva todos los detectados.']))
    return Summary('Análisis del sistema',sections)


def export_frequency(data,path):
    from pathlib import Path
    from .atomic_file import atomic_text_file,write_json
    if Path(path).suffix.lower()=='.json':
        from .system_conditions import record
        def numbers(values):return [float(value) if np.isfinite(value) else None for value in values]
        write_json(path,dict(format='signallab-frequency-analysis',version=1,frequency_units=data.units,
            system=data.system.to_document(),mathematical_conditions=record(data.system),
            domain=data.system.domain,distribution='logarithmic' if data.logarithmic else 'linear',
            frequency=numbers(data.omega),response_real=numbers(data.response.real),response_imag=numbers(data.response.imag),
            magnitude=numbers(data.magnitude),magnitude_db=numbers(data.db),phase_rad=numbers(data.phase),phase_convention=data.phase_kind,group_delay=numbers(data.delay),
            undefined='null marks unavailable numeric values (poles, ill-conditioned evaluation or numerical range limits); magnitude zero implies magnitude_db = -infinity',advance=data.advance,margins=data.margins))
        return
    import csv
    unit='rad_muestra' if data.system.domain=='digital' else 'rad_s';delay='muestras' if data.system.domain=='digital' else 's'
    with atomic_text_file(path,encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(['frecuencia_'+unit,'H_real','H_imag','modulo','modulo_dB','fase_'+('continua' if data.phase_kind=='continuous' else 'principal')+'_rad','retardo_'+delay])
        for row in zip(data.omega,data.response.real,data.response.imag,data.magnitude,data.db,data.phase,data.delay):
            writer.writerow([format(float(value),'.17g') if np.isfinite(value) else '-inf' if np.isneginf(value) else '' for value in row])
