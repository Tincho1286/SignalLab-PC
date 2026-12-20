"""Explicit digital phase adjustments and the cascade factor of each result."""
import numpy as np
from .polynomial_roots import polynomial_roots, strictly_stable
from .filters import Transfer
from .resources import ensure_working_set
from .transfer_plane import causal_sections, effective_system


def _section(b, a):
    row = np.zeros(6)
    for offset, values in ((0, b), (3, a)):
        if np.any(values.imag):
            raise ValueError('El ajuste no conservó los coeficientes reales de la sección.')
        row[offset:offset+len(values)] = values.real
    return row


def _cascade(rows, shift, name, system, roc):
    """A positive shift delays the entire cascade, not each individual stage."""
    if shift > 0:
        ensure_working_set(shift+2*len(rows), live_arrays=14)
        rows = list(rows) + [[0, 0, 1, 1, 0, 0]]*(shift//2)
        if shift % 2:
            rows.append([0, 1, 0, 1, 0, 0])
    return Transfer([1], [1], name=name, sos=rows, advance=max(-shift, 0),
                    sample_period_s=system.sample_period_s, roc=roc)


def _input(system):
    if system.domain!='digital':raise ValueError('El ajuste de fase trabaja con H(z).')
    b=np.trim_zeros(system.b,'b');a=np.trim_zeros(system.a,'b')
    if not b.size:raise ValueError('La transferencia nula no tiene fase ni inversa definidas.')
    ensure_working_set(int(max(len(a),len(b))**2),live_arrays=14)
    return b,a


def _factor_stage(system):
    b,a=_input(system);delay=int(np.flatnonzero(b!=0)[0]);active=b[delay:]
    zeros=polynomial_roots(active);poles=polynomial_roots(a);outside=abs(zeros)>1
    reflected=zeros.copy();reflected[outside]=1/np.conj(zeros[outside])
    gain=active[0]*np.prod(abs(zeros[outside]))
    stable=strictly_stable(poles);boundary=bool(np.any(np.isclose(abs(zeros),1,rtol=1e-8,atol=1e-10)))
    strict=stable and not boundary
    minimum_b = gain*np.atleast_1d(np.poly(reflected)) if np.any(outside) else active
    minimum=Transfer(minimum_b,a,name='Fase mínima Hmin(z)' if strict else 'Factor de ceros interiores (no mínimo estricto)',sample_period_s=system.sample_period_s,roc={'mode':'right'})
    # Only exterior factors belong to the all-pass: do not introduce artificial
    # common zeros, especially 0/0 on the unit circle.
    ap_b=np.atleast_1d(np.poly(zeros[outside]))/np.prod(abs(zeros[outside]))
    ap_a=np.atleast_1d(np.poly(reflected[outside]))
    allpass=Transfer(np.r_[np.zeros(delay),ap_b],ap_a,name='Pasa todo A(z)',advance=system.advance,sample_period_s=system.sample_period_s,roc={'mode':'radius','radius':1.})
    lag=int(np.flatnonzero(allpass.b!=0)[0]);shift=lag-allpass.advance
    inverse=Transfer(np.r_[np.zeros(max(-shift,0)),allpass.a],allpass.b[lag:],name='Complemento Cmin(z) = 1/A(z)',advance=max(shift,0),sample_period_s=system.sample_period_s,roc={'mode':'radius','radius':1.})
    report='Fase mínima y pasa todo\n\nSe reflejan los ceros exteriores z₀ en 1/conj(z₀), se compensa la ganancia y se retira el desplazamiento temporal. Los polos se conservan.\n\n'+('El resultado es de fase mínima estricta bajo la interpretación causal de estos coeficientes.' if strict else 'No se afirma fase mínima estricta: hay polos no estables o ceros sobre/muy próximos al círculo unitario. Reflejar ceros no estabiliza polos ni elimina ceros del círculo.')
    return {'systems':[minimum,allpass,inverse],'signals':[],'report':report,'phase_adjustment':{'kind':'factor','strict':strict,'reflected':int(np.count_nonzero(outside)),'shift':delay-system.advance}}


def factor_phase(system):
    if system.sos is None:
        return _factor_stage(effective_system(system))
    _input(system)
    minimum, allpass, inverse = [], [], []
    shift = -system.advance
    reflected = 0
    representative = None
    for row in causal_sections(system):
        stage = _factor_stage(Transfer(row[:3], row[3:]))
        info = stage['phase_adjustment']
        if representative is None or not info['strict']:
            representative = stage
        shift += info['shift']
        reflected += info['reflected']
        h, ap, _ = stage['systems']
        minimum.append(_section(h.b, h.a))
        numerator = ap.b[info['shift']:]
        allpass.append(_section(numerator, ap.a))
        inverse.append(_section(ap.a, numerator))
    representative['phase_adjustment'].update(shift=shift, reflected=reflected)
    representative['systems'] = [
        _cascade(rows, lag, model.name, system, model.roc)
        for rows, lag, model in zip((minimum, allpass, inverse), (0, shift, -shift),
                                    representative['systems'])]
    return representative


def linear_phase(system):
    system=effective_system(system)
    b,a=_input(system);m=len(b)-1;n=len(a)-1;delay=max(m-n,0)
    sections = None if system.sos is None else causal_sections(system)
    if sections is not None:
        m = sum(len(np.trim_zeros(row[:3], 'b'))-1 for row in sections)
        n = sum(len(np.trim_zeros(row[3:], 'b'))-1 for row in sections)
        delay = max(m-n, 0)
        poles = np.concatenate([polynomial_roots(row[3:]) for row in sections])
    else:
        poles=polynomial_roots(a)
    if np.any(np.isclose(abs(poles),1,rtol=1e-8,atol=1e-10)):
        raise ValueError('Hay polos sobre o muy próximos al círculo unitario. La construcción de fase lineal no tiene una respuesta en frecuencia finita; revisá esos polos antes de continuar.')
    # Hsharp(z)=conj(H(1/conj(z))). C=z^-D Hsharp and G=H*C.
    # Account for unequal polynomial degrees AND explicit input advances.
    lag=delay+n+system.advance-m
    ensure_working_set(lag+m+n+1,live_arrays=14)
    roc={'mode':'radius','radius':1.}
    if sections is None:
        complement=Transfer(np.r_[np.zeros(lag),np.conj(b[::-1])],np.conj(a[::-1]),name='Complemento lineal C(z)',sample_period_s=system.sample_period_s,roc=roc)
        adjusted=Transfer(np.r_[np.zeros(delay+n-m),np.convolve(b,np.conj(b[::-1]))],np.convolve(a,np.conj(a[::-1])),name='Sistema de fase lineal G(z)',sample_period_s=system.sample_period_s,roc=roc)
    else:
        reverse = [_section(np.trim_zeros(row[:3], 'b')[::-1], np.trim_zeros(row[3:], 'b')[::-1])
                   for row in sections]
        complement = _cascade(reverse, lag, 'Complemento lineal C(z)', system, roc)
        adjusted = _cascade([part for pair in zip(sections, reverse) for part in pair],
                            delay+n-m, 'Sistema de fase lineal G(z)', system, roc)
    iir=n>0
    report='Construcción de fase lineal\n\nSe coloca en cascada una versión conjugada e invertida del original, con el retardo indicado. La identidad es algebraica; no es un ajuste por mínimos cuadrados.\n\nEl módulo resultante es el cuadrado del módulo original. La fase es −ωD y el retardo de grupo es D donde la respuesta no es cero.\n\n'+('El sistema es IIR: la ROC elegida incluye el círculo unitario y normalmente produce una realización bilateral no causal. Sus polos recíprocos no deben interpretarse como una realización causal estable. Ningún retardo finito convierte una cola anticausal infinita en causal.' if iir else 'El resultado es un FIR causal. Para una entrada con avance, el complemento añade el retardo necesario para compensarlo.')
    return {'systems':[adjusted,complement],'signals':[],'report':report,'phase_adjustment':{'kind':'linear','delay':delay,'iir':iir}}


def adjustment_summary(original,systems,selected,report,details):
    from .result_summary import Summary,Section,Formula,number
    from .phase_summary import transfer_formula
    linear=details['kind']=='linear';symbols=['G','C'] if linear else ['Hmin','A','Cmin']
    sections=[]
    def describe(title,value,symbol):
        if value.sos is not None:
            formulas=[]
            rows=[]
            if value.advance:
                rows.append(('Avance aplicado al producto',str(value.advance)+' muestras'))
            for index,row in enumerate(value.sos,1):
                stage=Transfer(row[:3],row[3:])
                formula,_=transfer_formula(stage, symbol+'_'+str(index), digits=17)
                formulas.append(formula)
            return Section(title, paragraphs=[
                'Para obtener '+symbol+'(z), multiplicá las siguientes secciones en orden. '
                'Conservarlas por separado evita la pérdida de precisión del polinomio expandido.'],
                rows=rows, formulas=formulas)
        formula,compact=transfer_formula(value,symbol)
        return Section(title,formulas=[formula],rows=[('b[k]',', '.join(number(v) for v in value.b)),('a[k]',', '.join(number(v) for v in value.a))] if compact else [])
    sections.append(describe('Sistema seleccionado · '+systems[selected].name,systems[selected],symbols[selected]))
    if linear:
        d=str(details['delay'])
        sections.append(Section('Cómo obtener fase lineal',paragraphs=['Conectá C en cascada con H para obtener G.'],formulas=[Formula('G(z)=H(z)*C(z)','G(z) = H(z) · C(z)'),Formula('C(z)=z^(-'+d+')*conjugate(H(1/conjugate(z)))','C(z) = z^(−'+d+') · conj(H(1/conj(z)))'),Formula('G(exp(i*w))=exp(-i*w*'+d+')*Abs(H(exp(i*w)))^2','G(e^(iω)) = exp(−iω·'+d+') · |H(e^(iω))|²')],rows=[('Retardo de grupo D',d+' muestras'),('Módulo resultante','|G| = |H|²')]))
    else:
        sections.append(Section('Cómo obtener el factor de fase mínima',paragraphs=['Conectá Cmin en cascada con H para quitar el factor pasa todo A. Cmin puede requerir una realización no causal.'],formulas=[Formula('H(z)=Hmin(z)*A(z)','H(z) = Hmin(z) · A(z)'),Formula('Hmin(z)=H(z)*Cmin(z)','Hmin(z) = H(z) · Cmin(z)'),Formula('Cmin(z)=1/A(z)','Cmin(z) = 1/A(z)')],rows=[('Ceros reflejados',str(details['reflected'])),('Desplazamiento retirado',str(details['shift'])+' muestras (positivo = retardo)'),('Fase mínima estricta','Sí, con interpretación causal' if details['strict'] else 'No')]))
    for index,value in enumerate(systems):
        if index!=selected:sections.append(describe('Resultado disponible · '+value.name,value,symbols[index]))
    sections.append(describe('Sistema original',original,'H'))
    conditions = report.split('\n\n')[-1]
    sections.append(Section('Condiciones del ajuste',paragraphs=[conditions]))
    return Summary('Ajuste de fase · sistemas y complementos',sections)
