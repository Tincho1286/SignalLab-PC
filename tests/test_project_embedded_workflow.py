from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np

from signallab_pc import session
from signallab_pc.embedded_exchange import bundle_from_project, import_embedded
from signallab_pc.execution import ExecutionContext
from signallab_pc.filters import Transfer
from signallab_pc.fixed_filter import FilterFormats, FixedFilterRequest, execute_filter, store_fixed_filter
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.precision import Encoding
from signallab_pc.project import Project
from signallab_pc.resources import ResourceLimitError
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition


DEFINITION = Path(__file__).resolve().parents[1] / 'docs/engineering/phase_09/examples/embedded-filter.json'


def embedded_input(project, *, rate=2):
    return project.add(Signal([1, -.5, .25, 0], origin=-2, units='n', name='Entrada de referencia',
                              metadata={'sample_rate_hz': rate, 'time_start_s': .25, 'amplitude_units': 'V'}))


def embedded_definition():
    return WorkflowDefinition(json.loads(DEFINITION.read_text(encoding='utf-8')))


def fixed_definition(**options):
    request = embedded_definition().steps[2].options | options
    return {'schema': 1, 'title': 'Realización de un filtro guardado', 'inputs': ['source', 'filter'],
            'steps': [{'id': 'codes', 'operation': 'fixed_realize', 'inputs': ['source', 'filter'],
                       'parameters': request}], 'outputs': ['codes']}


def reference_samples(b, pole, *, quantize):
    """Independent first-order recurrence over rational coefficients and samples."""
    x = (Fraction(0), Fraction(1), -Fraction(1, 2), Fraction(1, 4), Fraction(0), Fraction(0), Fraction(0))
    y = [Fraction(0)]
    for previous, current in zip(x[:-1], x[1:], strict=True):
        value = b * (current + previous) + pole * y[-1]
        y.append(Fraction(round(8 * value), 8) if quantize else value)
    return y[1:]


class ProjectEmbeddedWorkflowTests(unittest.TestCase):
    def test_invalid_embedded_settings_are_rejected_when_loading_a_workflow(self):
        prototype = {'kind': 'lowpass', 'resistance_ohm': 1, 'capacitance_f': 1}
        for operation, sources, settings, message in (
            ('design_rc', [], {'kind': 'lowpass'}, 'resistencia'),
            ('design_rc', [], {**prototype, 'kind': 'bandpass'}, 'lowpass o highpass'),
            ('discretize_bilinear', ['plant'], {'period_rad': .25}, 'período de la bilineal en segundos'),
            ('fixed_signal', ['run'], {'role':'original'}, 'output, reference o storage_reference'),
        ):
            document = {'schema':1, 'title':'DSP embebido', 'inputs':sources, 'outputs':['output'],
                        'steps':[{'id':'output', 'operation':operation, 'inputs':sources, 'parameters':settings}]}
            with self.subTest(operation=operation, settings=settings), self.assertRaisesRegex(ValueError, message):
                WorkflowDefinition(document)

    def test_generated_real_signal_keeps_its_clock_through_an_exact_fixed_gain(self):
        from signallab_pc.workflow_application import validate_workflow

        project = Project()
        identifier = project.add(Transfer([.5], [1], sample_period_s=.125))
        document = fixed_definition(tail=0)
        document['inputs'] = ['filter']
        document['steps'].insert(0, {
            'id': 'source', 'operation': 'random_iid', 'inputs': [],
            'parameters': {'family': 'bernoulli', 'parameters': {'p': 1.}, 'count': 8,
                           'seed': 1941, 'origin': -4, 'rate_hz': 8.},
        })
        document['steps'].append({'id':'out', 'operation':'fixed_signal', 'inputs':['codes'],
                                  'parameters':{'role':'output'}})
        document['outputs'].append('out')
        definition = WorkflowDefinition(document)
        prior = project.document()
        bindings = {'filter': identifier}
        self.assertEqual(validate_workflow(project, definition, bindings)['status'], 'preflight_validated')
        self.assertEqual(project.document(), prior)
        receipt = run_workflow(project, definition, bindings)
        output = project.get(receipt.outputs['out'])
        codes = project.describe(receipt.outputs['codes'])
        self.assertTrue(codes['embedded_codes'])
        self.assertEqual(codes['signals']['output']['count'], len(output.values))
        np.testing.assert_array_equal(output.values, np.full(8,.5))
        self.assertEqual(output.origin, -4)
        self.assertEqual(output.metadata['sample_rate_hz'], 8.)
        self.assertEqual(output.metadata['time_start_s'], 0.)

    def test_fixed_workflow_checks_exact_resource_shape_before_running(self):
        project = Project()
        short = project.add(Signal([1]))
        long = project.add(Signal(np.zeros(9000)))
        max_input = project.add(Signal(np.zeros(65536)))
        gain = project.add(Transfer([1], [1]))
        direct = project.add(Transfer([1]*66, [1]))
        term_limit = project.add(Transfer([1]*65, [1, *([.125]*64)]))
        trace_limit = project.add(Transfer([1]*16, [1, *([.125]*15)]))
        sections = project.add(Transfer([1], [1], sos=[[1,0,0,1,0,0]]*33))
        before = project.headers()
        for source, system, options, message in (
            (max_input, gain, {}, 'hasta 65536 muestras'),
            (short, direct, {}, 'orden directo'),
            (short, sections, {'keep_sections': True}, 'secciones'),
            (long, term_limit, {'trace_states': False}, 'operaciones'),
            (long, trace_limit, {}, 'estados almacenados'),
        ):
            progress = []
            definition = WorkflowDefinition(fixed_definition(**options))
            with self.subTest(message=message), self.assertRaisesRegex(ResourceLimitError, 'Etapa codes.*'+message):
                run_workflow(project, definition, {'source': source, 'filter': system},
                             context=ExecutionContext(progress=progress.append))
            self.assertEqual(progress, [])
            self.assertEqual(project.headers(), before)

        definition = WorkflowDefinition(fixed_definition(tail=0, keep_sections=True, structure='direct_ii'))
        cascade = project.add(Transfer([1], [1], sos=[[.5,.25,0,1,0,0],[1,.5,0,1,0,0]]))
        source = project.add(Signal([1,0,0,0]))
        receipt = run_workflow(project, definition, {'source': source, 'filter': cascade})
        report = project.get(receipt.outputs['codes'])
        self.assertEqual(report['output_codes'], [4,4,1,0])
        self.assertIn(source,project.dependencies()[report['calculated_data']['output']['result_id']])

    def test_highpass_mapping_and_improper_source_are_distinguished(self):
        project = Project()
        specification = {'schema': 1, 'title': 'Prototipo RC pasa altos', 'inputs': [],
            'steps': [
                {'id': 'prototype', 'operation': 'design_rc', 'inputs': [],
                 'parameters': {'kind': 'highpass', 'resistance_ohm': 1, 'capacitance_f': 1, 'stages': 2}},
                {'id': 'bilinear', 'operation': 'discretize_bilinear', 'inputs': ['prototype'],
                 'parameters': {'period_s': .5}},
            ], 'outputs': ['prototype','bilinear']}
        receipt = run_workflow(project, WorkflowDefinition(specification), {})
        prototype = project.get(receipt.outputs['prototype'])
        digital = project.get(receipt.outputs['bilinear'])
        np.testing.assert_allclose(prototype.b, [1,0,0], rtol=0, atol=1e-15)
        np.testing.assert_allclose(digital.response([0, 2*math.atan(.25), math.pi]),
                                   [0, .5j, 1], rtol=0, atol=2e-15)
        specification['inputs'] = ['prototype']
        specification['steps'] = specification['steps'][1:]
        specification['outputs'] = ['bilinear']
        definition = WorkflowDefinition(specification)
        improper = project.add(Transfer([1,0],[1],domain='analog'))
        before = project.headers()
        with self.assertRaisesRegex(ValueError, 'Etapa bilinear.*propia'):
            run_workflow(project, definition, {'prototype': improper})
        self.assertEqual(project.headers(), before)

    def test_unavailable_float_reference_and_overflow_remain_atomic(self):
        project = Project()
        source = project.add(Signal([8,8,8]))
        system = project.add(Transfer([1e308],[1]))
        document = fixed_definition()
        document['steps'].append({'id': 'reference', 'operation': 'fixed_signal', 'inputs': ['codes'],
                                  'parameters': {'role': 'reference'}})
        document['outputs'] = ['reference']
        bindings = {'source': source, 'filter': system}
        before = project.headers()
        with np.errstate(over='ignore'), self.assertRaisesRegex(ValueError, 'Etapa reference.*no está disponible'):
            run_workflow(project, WorkflowDefinition(document), bindings)
        self.assertEqual(project.headers(), before)
        with self.assertRaisesRegex(ValueError, 'Etapa codes.*Sección 1'):
            run_workflow(project, WorkflowDefinition(fixed_definition(overflow='error')), bindings)
        self.assertEqual(project.headers(), before)

    def test_rc_discretization_quantization_temporal_comparison_and_exact_codes(self):
        project = Project()
        key = embedded_input(project)
        result = run_workflow(project, embedded_definition(), {'original': key})
        digital, fixed, reference, output, comparison = (result.outputs[label] for label in (
            'digital', 'codes', 'reference', 'output', 'error'))
        coefficients = project.get(digital)
        np.testing.assert_allclose(coefficients.b, [1/5, 1/5], rtol=0, atol=2e-16)
        np.testing.assert_allclose(coefficients.a, [1, -3/5], rtol=0, atol=2e-16)
        self.assertEqual(coefficients.sample_period_s, .5)
        y_fixed = reference_samples(Fraction(1, 4), Fraction(5, 8), quantize=True)
        y_float = reference_samples(Fraction(1, 5), Fraction(3, 5), quantize=False)
        np.testing.assert_array_equal(project.get(output).values, list(map(float, y_fixed)))
        np.testing.assert_allclose(project.get(reference).values, list(map(float, y_float)), rtol=0, atol=2e-16)
        differences = [x-y for x, y in zip(y_fixed, y_float, strict=True)]
        metrics = project.get(comparison)['metrics']
        self.assertEqual(metrics['count'], 6)
        self.assertAlmostEqual(metrics['absolute_max'], float(max(map(abs, differences))), delta=2e-16)
        self.assertAlmostEqual(metrics['rms'], math.sqrt(float(sum(x*x for x in differences)/6)), delta=2e-16)
        report = project.get(fixed)
        self.assertEqual(report['coefficients'], [{'b_codes': [2, 2], 'a_codes': [-5], 'a0_implicit': 1}])
        self.assertEqual(report['output_codes'], [int(x*8) for x in y_fixed])
        self.assertEqual(report['cycle']['period'], 1)
        self.assertEqual(report['origin'], -2)
        self.assertEqual(report['clock']['time_start_s'], .25)
        self.assertEqual(report['clock']['sample_rate_hz'], 2)
        self.assertEqual(report['amplitude_units'], 'V')
        self.assertEqual(project.get(reference).metadata['amplitude_units'], 'V')
        self.assertEqual(project.dependencies()[comparison], (reference, output))
        self.assertIn(digital, project.dependencies()[output])

    def test_reopen_and_incorporate_preserve_exportable_words_and_role_selection(self):
        project = Project()
        key = embedded_input(project)
        result = run_workflow(project, embedded_definition(), {'original': key})
        expected = bundle_from_project(project, result.outputs['codes'], byte_order='big')
        with TemporaryDirectory() as folder:
            source, destination = (Path(folder) / name for name in ('embedded.slproj', 'vectors.bin'))
            session.save(source, project, session.empty_workspace())
            command = ("import sys; from signallab_pc.__main__ import main; result=main(sys.argv[1:]); "
                       "assert not any(name.startswith(('PySide6','PyQt')) for name in sys.modules); "
                       "raise SystemExit(result)")
            run = subprocess.run([sys.executable, '-X', 'utf8', '-c', command, 'embedded', '--session', str(source),
                                  '--record', result.outputs['codes'], '--byte-order', 'big', '--output', str(destination)],
                                 capture_output=True, text=True, encoding='utf-8', timeout=35)
            self.assertEqual(run.returncode, 0, run.stderr)
            imported = import_embedded(destination)
            reopened, _ = session.load(source)
        self.assertEqual(imported.document(), expected.document())
        self.assertEqual(imported.select('input').vectors[0].codes, (8, -4, 2, 0, 0, 0))
        self.assertEqual(imported.metadata['amplitude_units'], 'V')
        adopted = Project()
        mapping = adopted.incorporate(reopened, root=result.result_id)
        adopted = Project.from_document(adopted.document())
        definition, bindings = workflow_definition(adopted, mapping[result.result_id])
        again = run_workflow(adopted, definition, bindings)
        self.assertEqual(bundle_from_project(adopted, again.outputs['codes'], byte_order='big').document(),
                         expected.document())
        isolated = {'schema': 1, 'title': 'Reutilizar una referencia', 'inputs': ['run'], 'steps': [
            {'id': 'reference', 'operation': 'fixed_signal', 'inputs': ['run'],
             'parameters': {'role': 'storage_reference'}}], 'outputs': ['reference']}
        isolated = WorkflowDefinition(isolated)
        links = {'run': mapping[result.outputs['codes']]}
        self.assertTrue(isolated.accepts_input('run', adopted.describe(links['run'])))
        reference = run_workflow(adopted, isolated, links).outputs['reference']
        expected_float = reference_samples(Fraction(1, 4), Fraction(5, 8), quantize=False)
        np.testing.assert_allclose(adopted.get(reference).values, list(map(float, expected_float)), atol=2e-16)

    def test_wrong_clock_and_cancellation_after_realization_keep_previous_catalog(self):
        project = Project()
        wrong = embedded_input(project, rate=4)
        correct = embedded_input(project)
        definition = embedded_definition()
        before = project.headers()
        with self.assertRaisesRegex(ValueError, 'Etapa codes.*período T'):
            run_workflow(project, definition, {'original': wrong})
        self.assertEqual(project.headers(), before)
        stop = Event()

        def cancel_at_first_extraction(progress):
            if progress >= 64:
                stop.set()

        with self.assertRaises(OperationCancelled):
            run_workflow(project, definition, {'original': correct},
                         context=ExecutionContext(cancel=stop, progress=cancel_at_first_extraction))
        self.assertEqual(project.headers(), before)

    def test_changed_reference_is_rejected_and_nonfinite_reference_remains_a_diagnostic(self):
        project = Project()
        profile = Encoding('fixed', 3, 3)
        request = FixedFilterRequest(FilterFormats(profile,profile,profile,profile))
        system, source = Transfer([.25, .25],[1, -.5]), Signal([1,0,0])
        result = execute_filter(system, source, request)
        result.reference[0] = 3
        with self.assertRaisesRegex(ValueError, 'cambió'):
            store_fixed_filter(project,system,source,result)
        self.assertEqual(project.headers(), [])
        system, source = Transfer([1e308],[1]), Signal([8,8,8])
        result = execute_filter(system, source, request)
        stored = store_fixed_filter(project, system, source, result)
        self.assertNotIn('reference', stored['references'])
        self.assertIn('storage_reference', stored['references'])
        self.assertEqual(project.get(stored['result_id'])['total_error']['compared'], 0)
        self.assertTrue(bundle_from_project(project, stored['result_id']).select('output').vectors[0].codes)

    def test_tail_must_fit_the_physical_clock_even_when_the_input_is_one_sample(self):
        from dataclasses import replace

        profile = Encoding('fixed', 3, 3)
        request = FixedFilterRequest(FilterFormats(profile,profile,profile,profile))
        system = Transfer([1],[1],sample_period_s=1)
        source = Signal([1],metadata={'time_start_s': float(2**53), 'sample_rate_hz': 1})
        self.assertEqual(execute_filter(system,source,request).output.values.size, 1)
        with self.assertRaisesRegex(ValueError, 'resolución'):
            execute_filter(system,source,replace(request,tail=1))
