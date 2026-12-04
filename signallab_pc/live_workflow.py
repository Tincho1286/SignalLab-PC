"""Compile a branch of a project workflow for incremental SDR execution."""
from dataclasses import dataclass
from fractions import Fraction
import math

from .dsp_application import FIRDesignRequest, design_fir, is_causal_fir
from .experimental_dsp import MAX_FILTER_ORDER, ConversionPlan, StreamingFilter, convert_frequency
from .experimental_signal import MAX_BLOCK_SAMPLES
from .experimental_workflow import conversion_plan
from .filters import Transfer
from .multirate_stream import MAX_BLOCK, MAX_OUTPUT, MAX_PRODUCTS


LIVE_OPERATIONS = frozenset(('exp_filter','apply_fir','exp_convert'))


@dataclass(frozen=True, slots=True)
class LiveWorkflow:
    stages: tuple
    output: str
    input: str
    input_limit: int

    def process(self, block, state=None, *, execution=None):
        """Keep only the causal state for the next block of each operation."""
        states = {} if state is None or block.discontinuity != 'continuous' else state.copy()
        outputs = {self.input:block}
        for label,source,processor in self.stages:
            value = outputs[source]
            if value is not None:
                current = states.get(label) if value.discontinuity == 'continuous' else None
                if isinstance(processor, ConversionPlan):
                    value, states[label] = convert_frequency(processor,value,current,execution=execution)
                else:
                    value, states[label] = processor.process(value,current,execution=execution)
            outputs[label] = value
        return outputs[self.output], states


def compile_live_workflow(project, definition, bindings, source, output):
    steps = {step.label:step for step in definition.steps}
    if source not in definition.inputs or output != source and output not in steps:
        raise ValueError('Elegí una entrada externa y una salida del flujo para el SDR.')
    transfers = {}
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
                    raise ValueError(f'Asigná un filtro digital en Entradas del proyecto para {label}.')
                value = project.get(key)
            else:
                step = steps[label]
                if step.operation != 'design_fir':
                    raise ValueError(f'{label} debe ser un filtro del proyecto o un diseño FIR del flujo.')
                options = dict(step.options)
                if options['taps'] > MAX_FILTER_ORDER+1:
                    raise ValueError(f'El diseño {label} excede el orden máximo del filtro en vivo.')
                f1,f2 = options.pop('f1_rad'),options.pop('f2_rad')
                value = design_fir(FIRDesignRequest(**options,f1=f1/math.tau,f2=None if f2 is None else f2/math.tau)).transfer
            if not isinstance(value,Transfer):
                raise ValueError(f'{label} debe aportar una función de transferencia digital.')
            transfers[label] = value
        return transfers[label]

    def visit(label):
        nonlocal input_limit
        if label in rate:
            return
        if label in definition.inputs:
            raise ValueError(f'La salida elegida requiere el flujo de muestras de {label}. Seleccionala como entrada SDR.')
        step = steps[label]
        if step.operation not in LIVE_OPERATIONS:
            raise ValueError(f'La etapa {label} requiere un registro completo. Para RX en vivo usá filtrado causal o conversión de frecuencia y tasa.')
        previous = step.sources[0]
        visit(previous)
        rate[label], margin[label] = rate[previous], margin[previous]
        if step.operation == 'exp_convert':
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

    visit(output)
    return LiveWorkflow(tuple(stages), output, source, input_limit)
