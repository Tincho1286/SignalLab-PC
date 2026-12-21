"""Compile a branch of a project workflow for incremental SDR execution."""
from dataclasses import dataclass
from fractions import Fraction
import math

import numpy as np

from .dsp_application import FIRDesignRequest, design_fir, is_causal_fir
from .experimental_dsp import MAX_FILTER_ORDER, ConversionPlan, StreamingFilter, _check_contiguous, convert_frequency
from .experimental_signal import MAX_BLOCK_SAMPLES, SampleBlock
from .experimental_stream_analysis import StreamingSpectrumPlan
from .experimental_workflow import conversion_plan
from .filters import Transfer, rc
from .system_conditions import require_causal_roc
from .multirate_stream import MAX_BLOCK, MAX_OUTPUT, MAX_PRODUCTS
from .live_processors import (LiveGain, LiveInterval, LivePair, LiveStateTrajectory, LiveTaper, StreamingFixedFilter,
                              WindowedLiveTransform, frame_input, frame_state)


from .workflow_capabilities import (LIVE_ANALYSES, LIVE_GENERATORS, LIVE_OPERATIONS,
                                    LIVE_MONITORS, LIVE_PAIRS, LIVE_PROCESSORS, LIVE_RESOURCES, REPLAY_SOURCES)
from .stream_workflow import MONITOR_VIEWS


@dataclass(frozen=True, slots=True)
class LiveDftFrame:
    first_index: int
    centered: bool
    phase_reference: str
    coefficients: np.ndarray

    @property
    def bins(self):
        n=len(self.coefficients)
        return np.arange(-(n//2),n-(n//2)) if self.centered else np.arange(n)


@dataclass(frozen=True, slots=True)
class LiveAnalysis:
    operation: str
    spectrum: StreamingSpectrumPlan | None = None
    view: str = 'radio'
    centered: bool = True
    phase_reference: str = 'record_offset'
    sample_rate_hz: float | None = None
    average_windows: int | None = None
    maximum_peaks: int = 0
    zero_component: str | None = None
    fit_options: dict | None = None

    def validate_clock(self, context):
        if self.sample_rate_hz is not None and not math.isclose(
                self.sample_rate_hz, context.clock.sample_rate_hz, rel_tol=1e-12, abs_tol=0.):
            raise ValueError('La Fs del bloque espectral no coincide con la tasa efectiva de la entrada. Dejá Fs automática.')

    def dft_coefficients(self, coefficients, first_index):
        """Recover the exact unnormalized DFT of one rectangular frame in selected bin order."""
        if self.operation != 'dft':
            raise ValueError('Solo una etapa DFT produce coeficientes DFT por ventana.')
        n = self.spectrum.nfft
        values = np.asarray(coefficients) * n
        if self.phase_reference == 'sample_indices':
            bins = np.arange(-(n//2), n-(n//2), dtype=np.int64)
            values = values*np.exp(-2j*np.pi*((bins*(first_index % n))%n)/n)
        return values if self.centered else np.fft.ifftshift(values)


def _analysis_for(step):
    op, options = step.operation, step.options
    if op == 'stat_fit':
        return LiveAnalysis(op,view='time',fit_options=options)
    if op == 'dft':
        n = options['length'] or 1024
        return LiveAnalysis(op,StreamingSpectrumPlan(n,0,n,'boxcar'),'dft',
                            options['centered'],options['phase_reference'])
    if op == 'psd':
        if options['sidedness'] != 'two-sided':
            raise ValueError('En SDR IQ la densidad espectral debe ser bilateral.')
        n = options['segment']
        return LiveAnalysis(op,StreamingSpectrumPlan(n,options['overlap'],n,options['window'],options['beta'],
                            remove_mean=options['remove_mean']),'psd',sample_rate_hz=options['rate'],
                            average_windows=1 if options['method']=='periodogram' else None)
    if op == 'exp_stft':
        if options['mode'] == 'reconstruct':
            raise ValueError('La reconstrucción STFT requiere un registro completo; elegí espectro de una ventana o densidad para SDR en vivo.')
        n = options['window_length'] or 1024
        plan = StreamingSpectrumPlan(n,options['overlap'] if options['overlap'] is not None else n//2,
                                     options['nfft'] or n,options['window'],options['beta'])
        return LiveAnalysis(op,plan,'waterfall' if options['mode']=='density' else 'fft')
    return LiveAnalysis(op,view='time',maximum_peaks=options.get('maximum_peaks',0),
                        zero_component=options.get('zero_component'))


@dataclass(frozen=True, slots=True)
class StreamingDftRoundTrip:
    """Invert adjacent DFT vectors without treating spectral bins as time samples."""
    analysis: LiveAnalysis

    @property
    def length(self):return self.analysis.spectrum.nfft

    def process(self,block,state=None,*,execution=None):
        from scipy.fft import fft,ifft
        from .execution import ExecutionContext
        ctx=execution or ExecutionContext()
        values, first, mark, loss = frame_input(block, state)
        n = self.length
        count = len(values) // n * n
        if count > MAX_BLOCK_SAMPLES:
            raise ValueError('La DFT/IDFT en vivo excede el límite de un bloque.')
        pending = frame_state(block, values, count, mark, loss)
        if not count:
            return None, pending
        with ctx.reserve(len(values) * 96):
            transformed=fft(values[:count].reshape(-1,n),axis=1)
            if self.analysis.phase_reference=='sample_indices':
                bins=np.arange(n,dtype=np.int64)
                phase=np.exp(-2j*np.pi*((bins*(first%n))%n)/n)
                transformed*=phase
            if self.analysis.centered:transformed=np.fft.fftshift(transformed,axes=1)
            ctx.checkpoint()
            if self.analysis.centered:transformed=np.fft.ifftshift(transformed,axes=1)
            if self.analysis.phase_reference=='sample_indices':transformed*=phase.conj()
            result=ifft(transformed,axis=1).reshape(-1)
            ctx.checkpoint()
            output=SampleBlock(result,first,block.context,mark,loss)
            return output, pending


@dataclass(frozen=True, slots=True)
class LiveMonitor:
    name: str
    source: str
    view: str
    spectrum: StreamingSpectrumPlan | None = None
    analysis: LiveAnalysis | None = None


@dataclass(frozen=True, slots=True)
class LiveWorkflow:
    stages: tuple
    output: str
    input: str
    input_limit: int
    analysis: LiveAnalysis | None = None
    sample_output: str | None = None
    generator: object | None = None
    monitors: tuple[LiveMonitor, ...] = ()

    def process(self, block, state=None, *, execution=None):
        outputs, states = self.process_outputs(block, state, execution=execution)
        return outputs[self.sample_output or self.output], states

    def process_outputs(self, block, state=None, *, execution=None):
        """Keep only the causal state for the next block of each operation."""
        states = {} if state is None or block.discontinuity != 'continuous' else state.copy()
        outputs = {self.input:block}
        for label,source,processor in self.stages:
            if isinstance(source,tuple):
                values=tuple(outputs[name] for name in source)
                outputs[label],states[label]=processor.process(values,states.get(label),execution=execution)
                continue
            value = outputs[source]
            if value is not None:
                current = states.get(label) if value.discontinuity == 'continuous' else None
                if isinstance(processor, ConversionPlan):
                    value, states[label] = convert_frequency(processor,value,current,execution=execution)
                else:
                    value, states[label] = processor.process(value,current,execution=execution)
            outputs[label] = value
        return outputs, states


def temporal_dependencies(step):
    """Return the inputs that carry samples; remaining inputs hold prepared resources."""
    sources = step.sources if hasattr(step, 'sources') else step['inputs']
    operation = step.operation if hasattr(step, 'operation') else step['operation']
    if operation == 'state_simulate':
        return tuple(sources[1:])
    if operation in LIVE_PAIRS:
        return tuple(sources)
    return tuple(sources[:1])


def terminal_analysis(step):
    operation = step.operation if hasattr(step, 'operation') else step['operation']
    options = step.options if hasattr(step, 'options') else step['parameters']
    return operation in LIVE_ANALYSES and not (operation == 'exp_stft' and options.get('mode','reconstruct') == 'reconstruct')


def accepts_analysis(monitor, analysis):
    return MONITOR_VIEWS.get(monitor)=='fft' and analysis in ('dft','psd','exp_stft')


def compile_live_workflow(project, definition, bindings, source, output, *, monitors=()):
    steps = {step.label:step for step in definition.steps}
    generator = None
    if source not in definition.inputs:
        generator_step = steps.get(source)
        if generator_step is None or generator_step.operation not in LIVE_GENERATORS:
            raise ValueError('Elegí una entrada externa o un generador del diagrama para el flujo en vivo.')
        if generator_step.operation == 'stream_generate':
            from .stream_generation import ContinuousGenerator
            generator = ContinuousGenerator(**generator_step.options)
        else:
            from .experimental_workflow import generation_plan
            generator = generation_plan(generator_step.options)
    if output != source and output not in steps:
        raise ValueError('Elegí una salida del flujo para observar en vivo.')
    transfers = {}
    resources = {}
    stages = []
    rate = {source:Fraction(1)}
    # Each conversion may round up the number of samples produced by a block.
    margin = {source:Fraction(0)}
    input_limit = MAX_BLOCK_SAMPLES

    def filter_for(label):
        if label not in transfers:
            if label in definition.inputs:
                key = bindings.get(label)
                if not key or label == source:
                    raise ValueError(f'Asigná un sistema en Entradas del proyecto para {label}.')
                value = project.get(key)
            else:
                step = steps[label]
                options = dict(step.options)
                if step.operation == 'design_fir':
                    if options['taps'] > MAX_FILTER_ORDER+1:
                        raise ValueError(f'El diseño {label} excede el orden máximo del filtro en vivo.')
                    f1,f2 = options.pop('f1_rad'),options.pop('f2_rad')
                    value = design_fir(FIRDesignRequest(**options,f1=f1/math.tau,f2=None if f2 is None else f2/math.tau)).transfer
                elif step.operation=='design_rc':
                    value=rc(options['kind'],options['resistance_ohm'],options['capacitance_f'],options['stages'])
                elif step.operation=='discretize_bilinear':
                    from .bilinear_mapping import convert
                    analog=filter_for(step.sources[0]);require_causal_roc(analog)
                    if analog.domain!='analog' or np.trim_zeros(analog.b,'f').size>analog.a.size:
                        raise ValueError('La bilineal requiere una H(s) propia y causal.')
                    if max(len(analog.a),len(analog.b))>MAX_FILTER_ORDER+1:
                        raise ValueError('El filtro analógico excede el orden de procesamiento disponible.')
                    value=convert(analog,options['period_s'])[0]
                else:
                    raise ValueError(f'{label} debe ser un sistema del proyecto, un diseño FIR o una discretización de un diseño analógico.')
            if not isinstance(value,Transfer):
                raise ValueError(f'{label} debe aportar una función de transferencia.')
            transfers[label] = value
        return transfers[label]

    def resource_for(label):
        if label in resources:
            return resources[label]
        if label in definition.inputs:
            if label == source or not (key := bindings.get(label)):
                raise ValueError(f'Asigná a «{label}» un resultado guardado para preparar esta etapa.')
            result = project.get(key)
        else:
            # Resolve a device-independent dependency with the same finite engine as
            # the desktop/CLI. The private project is discarded after preparation.
            from .workflow_application import WorkflowDefinition, run_workflow
            required = {label}
            for step in reversed(definition.steps):
                if step.label in required:
                    if step.operation not in LIVE_RESOURCES:
                        raise ValueError(f'«{step.label}» no prepara un recurso reutilizable para esta etapa.')
                    required.update(step.sources)
            if source in required:
                raise ValueError(f'«{label}» debe poder prepararse antes de abrir la fuente en vivo.')
            static = WorkflowDefinition({'schema': 1, 'title': definition.title,
                                         'inputs': [name for name in definition.inputs if name in required],
                                         'steps': [step.document() for step in definition.steps if step.label in required],
                                         'outputs': [label]})
            missing = [name for name in static.inputs if name not in bindings]
            if missing:
                raise ValueError('Asigná los recursos estáticos de ' + ', '.join(missing) + '.')
            prepared = project.snapshot()
            receipt = run_workflow(prepared, static, {name: bindings[name] for name in static.inputs})
            result = prepared.get(receipt.outputs[label])
        resources[label] = result
        return result

    def state_processor(step, trajectory=None):
        from .state_simulation import SimulationRequest
        from .state_space import StateModel

        if len(step.sources) != 2:
            raise ValueError('En vivo, la simulación de estados requiere un modelo de una entrada y una fuente de muestras.')
        model = resource_for(step.sources[0])
        if not isinstance(model, StateModel) or model.inputs != 1:
            raise ValueError('El bloque en vivo requiere un modelo de estados con una entrada.')
        request = SimulationRequest.from_document(step.options)
        if request.interpolation != 'hold':
            raise ValueError('Usá retención constante para simular estados en vivo.')
        if request.initial and len(request.initial) != model.states:
            raise ValueError('Indicá un valor inicial por estado del modelo.')
        family = trajectory['family'] if trajectory else 'outputs'
        channel = trajectory['channel'] - 1 if trajectory else 0
        component = trajectory['component'] if trajectory else 0
        count = {'outputs': model.outputs, 'states': model.states, 'inputs': model.inputs}[family]
        if channel >= count or component and not request.separate:
            raise ValueError('La trayectoria elegida no está disponible en el modelo y la simulación.')
        return LiveStateTrajectory(model, request, family, channel, component), step.sources[1]

    def visit(label):
        nonlocal input_limit
        if label in rate:
            return
        if label in definition.inputs:
            raise ValueError(f'La salida elegida requiere el flujo de muestras de {label}. Seleccionala como entrada SDR.')
        step = steps[label]
        if step.operation not in LIVE_PROCESSORS:
            raise ValueError(f'La etapa {label} requiere datos de otro tipo o un registro completo. Conectá los análisis espectrales y medidas como ramas finales de la señal temporal.')
        previous = temporal_dependencies(step)[0]
        processor = None
        stage_limit = MAX_BLOCK_SAMPLES
        if step.operation in LIVE_PAIRS:
            left,right=step.sources
            visit(left);visit(right)
            if rate[left]!=rate[right]:
                raise ValueError(f'Las ramas de «{label}» deben tener la misma Fs. Cambiá la tasa antes de conectarlas.')
            options=step.options
            alignment=options.get('alignment','index')
            if alignment=='experimental':
                raise ValueError('El ajuste modelo–experimento requiere dos registros completos.')
            rate[label]=rate[left]
            margin[label]=max(margin[left],margin[right])
            stages.append((label,(left,right),LivePair(step.operation,alignment)))
            return
        if step.operation=='idft':
            spectral=steps.get(previous)
            if spectral is None or spectral.operation!='dft' or not step.options['restore_origin']:
                raise ValueError(f'{label}: la IDFT en vivo requiere una DFT por ventanas inmediatamente anterior y restaurar los índices.')
            analysis=_analysis_for(spectral)
            previous=spectral.sources[0]
        elif step.operation == 'state_simulate':
            processor, previous = state_processor(step)
        elif step.operation == 'state_trajectory':
            simulation = steps.get(previous)
            if simulation is None or simulation.operation != 'state_simulate':
                raise ValueError('Conectá el bloque a una simulación de estados del flujo en vivo.')
            processor, previous = state_processor(simulation, step.options)
        elif step.operation in ('fixed_realize', 'fixed_signal'):
            realization = step if step.operation == 'fixed_realize' else steps.get(previous)
            if realization is None or realization.operation != 'fixed_realize':
                raise ValueError('Conectá una realización de punto fijo del flujo en vivo.')
            from .fixed_filter import FixedFilterRequest
            processor = StreamingFixedFilter(filter_for(realization.sources[1]), FixedFilterRequest.from_document(realization.options),
                                             step.options.get('role','output'))
            previous = realization.sources[0]
            stage_limit = processor.limit
        visit(previous)
        rate[label], margin[label] = rate[previous], margin[previous]
        if processor is not None:
            pass
        elif step.operation=='idft':
            processor=StreamingDftRoundTrip(analysis)
            margin[label]+=processor.length-1
            stage_limit=MAX_BLOCK_SAMPLES
        elif step.operation == 'exp_convert':
            options = step.options
            if options['flush']:
                raise ValueError(f'Desactivá el vaciado de cola en {label} para procesar en vivo.')
            processor = conversion_plan(options)
            input_limit = min(input_limit, math.floor((MAX_BLOCK-margin[previous])/rate[previous]))
            ratio = Fraction(processor.rate_plan.up,processor.rate_plan.down)
            rate[label] *= ratio
            margin[label] = margin[label]*ratio + 1
            taps_per_phase = math.ceil(len(processor.rate_plan.taps)/processor.rate_plan.up)
            stage_limit = min(MAX_BLOCK_SAMPLES,MAX_OUTPUT,MAX_PRODUCTS//taps_per_phase)
        elif step.operation == 'exp_interval':
            processor = LiveInterval(step.options['first_sample'], step.options['stop_sample'])
        elif step.operation == 'signal_gain':
            processor = LiveGain(complex(*step.options['factor']), complex(*step.options['offset']))
        elif step.operation == 'signal_taper':
            processor = LiveTaper(resource_for(step.sources[1]), step.options['repeat'])
        elif step.operation=='spectral_filter':
            from .spectral_filter_workflow import StreamingSpectralFilter
            processor=StreamingSpectralFilter.prepare(resource_for(step.sources[1]),step.options['window_length'])
            margin[label]+=step.options['window_length']-1
        elif step.operation in ('exp_normalize', 'exp_wavelet', 'exp_stft'):
            if step.operation == 'exp_wavelet' and len(step.sources) != 1:
                raise ValueError('En vivo, la reconstrucción wavelet opera por ventanas sin registro de referencia.')
            options = step.options
            length = max(4096, options.get('window_length') or 0) if step.operation == 'exp_stft' else 4096
            if length > MAX_BLOCK_SAMPLES // 2:
                raise ValueError('Reducí la longitud de la ventana para procesar en vivo.')
            processor = WindowedLiveTransform(step.operation, options, length)
            margin[label] += length - 1
        else:
            transfer = filter_for(step.sources[1])
            if step.operation == 'apply_fir' and (step.options['mode'] != 'same'
                    or not is_causal_fir(transfer)):
                raise ValueError(f'La etapa {label} requiere un FIR causal con longitud de salida igual a la entrada.')
            processor = StreamingFilter(transfer)
            stage_limit = MAX_BLOCK_SAMPLES
        input_limit = min(input_limit, math.floor((stage_limit-margin[label])/rate[label]))
        if input_limit < 1:
            raise ValueError(f'La conversión acumulada hasta {label} genera demasiadas muestras por bloque.')
        stages.append((label,previous,processor))

    names = tuple(monitors) or ((output,) if output in steps and steps[output].operation in LIVE_MONITORS else ())
    if len(set(names)) != len(names) or any(name not in steps or steps[name].operation not in LIVE_MONITORS for name in names):
        raise ValueError('Los visores deben ser bloques distintos del diagrama.')
    live_monitors = []
    for name in names:
        step = steps[name]
        view = MONITOR_VIEWS[step.operation]
        previous, = step.sources
        analysis = None
        if previous in steps and terminal_analysis(steps[previous]):
            if not accepts_analysis(step.operation,steps[previous].operation):
                raise ValueError(f'El visor {name} requiere muestras temporales en su entrada.')
            analysis = _analysis_for(steps[previous])
            previous = steps[previous].sources[0]
        visit(previous)
        length = step.options.get('length')
        if analysis is not None:
            spectrum, view = analysis.spectrum, analysis.view
        else:
            spectrum = StreamingSpectrumPlan(length, length//2, length, 'hann') if length is not None else None
        live_monitors.append(LiveMonitor(name, previous, view, spectrum, analysis))
    if live_monitors:
        return LiveWorkflow(tuple(stages), output, source, input_limit,
                            sample_output=live_monitors[0].source, generator=generator, monitors=tuple(live_monitors))
    analysis = None
    sample_output = output
    if output in steps and terminal_analysis(steps[output]):
        analysis = _analysis_for(steps[output])
        sample_output = steps[output].sources[0]
    elif output in steps and steps[output].operation=='compare':
        analysis = LiveAnalysis('measure',view='time')
    visit(sample_output)
    return LiveWorkflow(tuple(stages), output, source, input_limit, analysis, sample_output, generator)
