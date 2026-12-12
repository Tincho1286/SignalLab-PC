"""What stored samples describe, independently of the axis used to plot them."""


def signal_kind(domain, units, metadata):
    operation=metadata.get('operation')
    if operation in ('spectral_fraction','converter_spectrum'):return 'spectral_measurement'
    if domain=='frequency' and metadata.get('distribution'):return 'spectral_lines'
    if operation=='cross_spectral_density':return 'cross_density'
    if operation in ('chirp_z','z_direct_numeric'):return 'z_samples'
    if operation=='laplace_direct_numeric':return 'laplace_samples'
    if operation=='irregular_periodogram':return 'irregular_periodogram'
    if operation in {'energy_density','spectral_density','welch','periodogram'}:return 'density'
    if domain=='discrete' and (units=='bin k' or operation=='DFT'):return 'dft_bins'
    if units=='k' or operation in {'continuous_fourier_series','discrete_fourier_series'}:return 'harmonics'
    if domain!='frequency':return 'temporal'
    if operation in {'frequency_filter','frequency_response','state_space_frequency'}:return 'frequency_response'
    if operation in {'DFT','DTFT','CTFT_rectangle','stft','zoom_fft'}:return 'spectrum'
    return 'frequency_values'


def require_temporal(source):
    if source.data_kind!='temporal':
        raise ValueError('Esta entrada requiere muestras de una señal temporal. Para usar coeficientes de Fourier, reconstruí primero la señal.')


def require_frequency_response(source):
    if source.data_kind not in {'frequency_response','frequency_values'}:
        raise ValueError('Definí H(ω) o cargá valores de una respuesta de filtro. Los espectros, densidades y líneas de Fourier describen otros resultados.')


_DISCRETE_PLOT_OPERATIONS={'DFT','discrete_fourier_series','continuous_fourier_series','stft'}


def is_discrete_plot(source):
    return (source.domain=='discrete' or bool(source.metadata.get('discrete_spectrum'))
            or source.metadata.get('operation') in _DISCRETE_PLOT_OPERATIONS)


def comparison_traits(domain, data_kind, metadata):
    """Meaning of the ordinates, independent of their grid or presentation."""
    operation=metadata.get('operation')
    phase=None
    if operation=='DFT':
        from .fourier_phase import dft_reference_for
        phase=dft_reference_for(domain,metadata) or 'invalid'
    elif operation=='DTFT':
        phase=metadata.get('dtft_phase_reference','sample_indices')
    elif operation=='stft':
        phase=metadata.get('phase_reference','local segment index starts at zero')
    density=None
    if data_kind in ('density','cross_density'):
        sidedness=metadata.get('sidedness')
        density=(operation=='energy_density',metadata.get('density_units'),
                 sidedness.split(',',1)[0] if isinstance(sidedness,str) else None)
    harmonics=None
    if data_kind=='harmonics':
        harmonics=(operation,metadata.get('period_samples'),metadata.get('period_s'))
    return (metadata.get('amplitude_units'),metadata.get('normalization'),phase,density,harmonics)
