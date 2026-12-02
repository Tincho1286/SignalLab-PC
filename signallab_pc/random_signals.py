"""Realizaciones pseudoaleatorias y estadísticas de registros finitos."""
import math
import numpy as np
from .model import Signal
from .resources import ensure_working_set
from .spectral_scaling import bounded, centered_bounded, range_status, restore_scalar

def generate(kind,count,mean,std,probability,seed,origin=0):
    if count<1:raise ValueError('La cantidad de muestras debe ser positiva.')
    ensure_working_set(count,live_arrays=6)
    if seed<0:raise ValueError('La semilla debe ser un entero no negativo.')
    rng=np.random.Generator(np.random.PCG64(seed))
    if kind=='bernoulli':
        if not np.isfinite(probability) or not 0<=probability<=1:raise ValueError('La probabilidad debe estar entre 0 y 1.')
        values=rng.binomial(1,probability,count);expected_mean=probability;expected_variance=probability*(1-probability)
    else:
        if not np.isfinite([mean,std]).all() or std<0:raise ValueError('La media debe ser finita y la desviación estándar no negativa.')
        with np.errstate(over='ignore',invalid='ignore'):
            values=mean+std*(rng.standard_normal(count) if kind=='gaussian' else rng.uniform(-np.sqrt(3),np.sqrt(3),count))
            expected_mean=mean;expected_variance=std*std
        if not np.isfinite(expected_variance):raise ValueError('La varianza teórica excede la precisión numérica disponible.')
    if not np.isfinite(values).all():raise ValueError('Las amplitudes exceden la precisión numérica disponible.')
    return Signal(values,origin,1,'n',{'gaussian':'Ruido gaussiano','uniform':'Ruido uniforme','bernoulli':'Secuencia Bernoulli'}[kind],'discrete','',
        {'operation':'random_generation','distribution':kind,'seed':seed,'generator':'PCG64','numpy_version':np.__version__,'theoretical_mean':expected_mean,'theoretical_variance':expected_variance,'scope':'Una realización finita de muestras pseudoaleatorias independientes; no prueba estacionariedad ni ergodicidad.'})

def statistics(source,component,bins,*,histogram_notice=None):
    values=source.values;n=len(values)
    ensure_working_set(n,live_arrays=10)
    scaled, exponent = bounded(values, normalize=True)
    from .record_measurements import _average
    average = _average(values, True)
    centered, centered_exponent = centered_bounded(values)
    variance_normalized = float(np.sum(centered.real**2 + centered.imag**2))
    power_normalized = float(np.mean(scaled.real**2 + scaled.imag**2))
    result = {'samples': n, 'mean_real': average.real, 'mean_imag': average.imag}
    statuses = {}
    for key, value, shift in (
        ('variance_N', variance_normalized/n, 2*centered_exponent),
        ('variance_N_minus_1', variance_normalized/(n-1) if n > 1 else None, 2*centered_exponent),
        ('mean_square', power_normalized, 2*exponent),
        ('rms', math.sqrt(power_normalized), exponent),
    ):
        magnitude = restore_scalar(value, shift) if value is not None else None
        status = range_status(magnitude, value) if value is not None else 'undefined'
        result[key] = magnitude if status != 'overflow' else None
        statuses[key] = status
    from .auxiliary import optional
    def histogram():
        if histogram_notice:raise ValueError(histogram_notice)
        if isinstance(bins,bool) or not isinstance(bins,(int,np.integer)) or bins<1:
            raise ValueError('La cantidad de intervalos del histograma debe ser un entero positivo.')
        ensure_working_set(n+int(bins),live_arrays=10)
        from .descriptive_statistics import project_samples
        data,_=project_samples(source,component)
        with np.errstate(all='ignore'):
            counts,edges=np.histogram(data,bins=bins)
            density=counts/np.diff(edges)/counts.sum()
        if not np.isfinite(density).all() or not np.isfinite(edges).all():
            raise ValueError('El histograma no es representable con esta escala de amplitudes.')
        return density,edges,counts
    histogram_data,notice=optional('Histograma',histogram)
    density,edges,counts=histogram_data if histogram_data is not None else (np.array([]),np.array([]),np.array([],dtype=int))
    return {**result,'range_status':statuses,
        'histogram_notice':notice,'histogram_component':component,'histogram_edges':edges.tolist(),
        'histogram_density':density.tolist(),'histogram_counts':counts.tolist(),
        'scope':'Estadísticas del registro: varianza = promedio de |x−media|². N−1 es la corrección habitual bajo hipótesis de muestras independientes e idénticamente distribuidas; no demuestra esas hipótesis.'}


def autocorrelation(source,max_lag=None,remove_mean=False,denominator='N',normalize=False,*,method='fft',execution=None):
    from .stochastic_covariance import estimate_correlation
    return estimate_correlation(source, max_lag=max_lag, remove_mean=remove_mean,
                                denominator=denominator, normalize=normalize, method=method, execution=execution)
