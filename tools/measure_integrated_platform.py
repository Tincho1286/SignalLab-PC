"""Measure integrated projects and campaign recovery in isolated, repeatable trials."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import file_digest
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter

from check_engineering_baseline import ROOT, clean_revision
from check_quality_gate_09 import CAMPAIGN_REPLICAS, CAMPAIGN_SAMPLES, POOL_BYTES, PROJECT_BITS
from check_resource_limits import peak_rss

import numpy as np

from signallab_pc import session
from signallab_pc.atomic_file import write_json
from signallab_pc.communications_storage import load_experiment
from signallab_pc.execution import ExecutionContext, ResourcePool
from signallab_pc.jobs import OperationCancelled
from signallab_pc.monte_carlo import CAMPAIGN_MANIFEST, CampaignSpec, Scenario, load_campaign, run_campaign
from signallab_pc.probability import Distribution
from signallab_pc.project import Project
from signallab_pc.project_campaign import prepare_campaign
from signallab_pc.project_reporting import export_report
from signallab_pc.resources import ResourceLimitError
from signallab_pc.rf_storage import store_network
from signallab_pc.touchstone import read_touchstone
from signallab_pc.workflow_application import WorkflowDefinition, prepare_workflow, run_workflow, workflow_definition
from signallab_pc.workflow_examples import ROOT as EXAMPLES


class ObservedPool(ResourcePool):
    def __init__(self):
        super().__init__(POOL_BYTES)
        self.peak_reserved_bytes = 0

    @contextmanager
    def reserve(self, amount):
        with super().reserve(amount):
            with self._lock:
                self.peak_reserved_bytes = max(self.peak_reserved_bytes, self._used)
            yield


def example(name):
    return json.loads((EXAMPLES / name).read_bytes())


def measured(times, name, function, *args, **kwargs):
    start = perf_counter()
    result = function(*args, **kwargs)
    times[name] = perf_counter() - start
    return result


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def get_iq(project, experiment, ctx):
    stored = load_experiment(project, experiment, ctx, verify_sources=True)
    identifier = stored.records['awgn']
    return identifier, project.get(identifier)


def measure_project(scale, directory, ctx):
    project, times = Project(), {}
    network = store_network(project, read_touchstone(EXAMPLES / 'rf-attenuator.s2p'))
    bits = PROJECT_BITS[scale - 1]
    definition = example('rf-digital-link.json')
    definition['steps'][-1]['parameters']['specification']['bit_count'] = bits
    linked = measured(times, 'rf_link', run_workflow, project, WorkflowDefinition(definition),
                      {'network': network}, context=ctx)
    experiment = linked.outputs['digital']
    iq_id, transferred = measured(times, 'typed_transfer', get_iq, project, experiment, ctx)
    count = bits * 8 + 73
    assert transferred.values.size == count

    fourier = WorkflowDefinition(example('link-fourier.json'))
    result = measured(times, 'fourier_workflow', run_workflow, project, fourier, {'experiment': experiment}, context=ctx)
    original, reconstructed = (project.get(result.outputs[name]) for name in ('iq', 'restored'))
    np.testing.assert_allclose(reconstructed.values, original.values, rtol=0, atol=5e-14)
    assert result.outputs['iq'] == iq_id and reconstructed.metadata['sample_rate_hz'] == 16000
    assert project.get(result.outputs['check'])['metrics']['count'] == count
    report = directory / 'report.json'
    measured(times, 'report', export_report, project, result.result_id, report, context=ctx, figures=False)
    assert json.loads(report.read_bytes())['root'] == result.result_id

    size = {}
    workspace = session.empty_workspace()
    output = result.outputs['spectrum']
    fingerprint = project.record_digest(output, ctx.checkpoint)
    for form in ('json', 'slproj'):
        path = directory / f'project.{form}'
        measured(times, f'{form}_save', session.save, path, project, workspace, checkpoint=ctx.checkpoint)
        size[form] = path.stat().st_size
        restored, restored_workspace = measured(times, f'{form}_reopen', session.load, path, checkpoint=ctx.checkpoint)
        assert restored_workspace == workspace and restored.dependencies() == project.dependencies()
        assert restored.record_digest(output, ctx.checkpoint) == fingerprint
        if form == 'slproj':
            saved_definition, bindings = workflow_definition(restored, result.result_id)
            replay = measured(times, 'replay', run_workflow, restored, saved_definition, bindings, context=ctx)
            assert restored.record_digest(replay.outputs['spectrum'], ctx.checkpoint) == fingerprint
    return {'bits': bits, 'waveform_samples': count, 'seconds': times, 'archive_bytes': size,
            'project_records': len(project.headers()), 'report_bytes': report.stat().st_size}


def measure_campaign(scale, directory, ctx):
    times, project = {}, Project()
    samples, replicas = CAMPAIGN_SAMPLES[scale - 1], CAMPAIGN_REPLICAS[scale - 1]
    batch = replicas // 4
    order = CampaignSpec((Scenario('Evento Bernoulli', Distribution('bernoulli', {'p': .3})),),
                         'probability', 20261130, samples=samples, replicas=replicas, batch=batch, low=1, high=1)
    folder = directory / 'campaign'
    path = directory / 'campaign.slproj'
    stop = Event()

    def interrupt(percentage):
        if percentage >= 50:
            stop.set()

    start = perf_counter()
    try:
        run_campaign(order, folder, ExecutionContext(cancel=stop, progress=interrupt, pool=ctx.pool))
    except OperationCancelled:
        times['write_prefix'] = perf_counter() - start
    else:
        raise AssertionError('La campaña de referencia debía interrumpirse a mitad de las réplicas.')

    previous = measured(times, 'register_prefix', prepare_campaign, project, folder / CAMPAIGN_MANIFEST, context=ctx)
    assert previous.completed == replicas // 2 and not previous.complete
    old = previous.publish(project)
    blocks = {member: digest(member) for member in folder.glob('batch-*.json')}
    assert len(blocks) == 2
    workspace = session.empty_workspace()
    session.save(path, project, workspace)
    reopened, _ = measured(times, 'reopen_catalog', session.load, path, checkpoint=ctx.checkpoint)
    finished = measured(times, 'resume', prepare_campaign, reopened, folder / CAMPAIGN_MANIFEST, prior=old, context=ctx)
    key = finished.publish(reopened)
    assert finished.complete and finished.executed == replicas // 2 and reopened.dependencies()[key] == (old,)
    assert all(digest(member) == checksum for member, checksum in blocks.items())
    reference = measured(times, 'uninterrupted', run_campaign, order, directory / 'reference', ctx)
    assert load_campaign(folder).replicas == reference.replicas
    mean = reopened.get(key)['report']['summaries'][0]['value']
    assert abs(mean - .3) < 6 * math.sqrt(.3 * .7 / (samples * replicas))
    return {'samples_per_replica': samples, 'replicas': replicas, 'prefix_replicas': previous.completed,
            'executed_replicas': finished.executed, 'seconds': times, 'archive_bytes': path.stat().st_size}


def measure_cancellation(directory, ctx):
    from signallab_pc.model import Signal

    project = Project()
    source = project.add(Signal(np.arange(32768), -3, metadata={'sample_rate_hz': 1000, 'time_start_s': 0}))
    inputs = {'signal': source}
    definition = WorkflowDefinition({'schema': 1, 'title': 'Cancelación DFT', 'inputs': ['signal'], 'steps': [
        {'id': 'spectrum', 'operation': 'dft', 'inputs': ['signal'], 'parameters': {}},
        {'id': 'restored', 'operation': 'idft', 'inputs': ['spectrum'], 'parameters': {}}], 'outputs': ['restored']})
    initial = project.headers()
    entered, stop = Event(), Event()

    def active(percentage):
        if percentage >= 50:
            entered.set()
            if not stop.wait(5):
                raise TimeoutError('El observador de cancelación no respondió.')

    with ThreadPoolExecutor(max_workers=1) as worker:
        running = worker.submit(run_workflow, project, definition, inputs,
                                context=ExecutionContext(cancel=stop, progress=active, pool=ctx.pool))
        if not entered.wait(5):
            raise TimeoutError('El flujo no alcanzó la etapa de trabajo prevista.')
        start = perf_counter()
        stop.set()
        try:
            running.result(timeout=5)
        except OperationCancelled:
            workflow_latency = perf_counter() - start
        else:
            raise AssertionError('El flujo cancelado publicó resultados.')
    assert project.headers() == initial
    try:
        prepare_workflow(project, definition, inputs, context=ExecutionContext(max_work_bytes=64, pool=ctx.pool))
    except ResourceLimitError:
        assert project.headers() == initial
    else:
        raise AssertionError('El flujo aceptó un presupuesto menor al mínimo de sus datos.')

    path = directory / 'pending.slproj'
    workspace = session.empty_workspace()
    session.save(path, project, workspace)
    previous = digest(path)
    run_workflow(project, definition, inputs, context=ctx)
    stop.clear()
    cancellation = ExecutionContext(cancel=stop)

    def before_commit():
        stop.set()
        cancellation.checkpoint()

    try:
        session.save(path, project, workspace, before_commit=before_commit)
    except OperationCancelled:
        assert digest(path) == previous and set(directory.iterdir()) == {path}
    else:
        raise AssertionError('La escritura cancelada sustituyó el archivo existente.')
    session.save(path, project, workspace)
    reopened, _ = session.load(path)
    assert reopened.dependencies() == project.dependencies()
    return {'workflow_seconds_after_request': workflow_latency, 'discarded': True,
            'archive_preserved': True, 'retry': True, 'budget_rejected': True}


PROFILES = {'project': measure_project, 'campaign': measure_campaign}


def trial(profile, scale):
    pool = ObservedPool()
    ctx = ExecutionContext(pool=pool, max_work_bytes=POOL_BYTES)
    with TemporaryDirectory(prefix='sl-integrated-profile-') as folder:
        start = perf_counter()
        if profile == 'cancellation':
            result = measure_cancellation(Path(folder), ctx)
        else:
            result = PROFILES[profile](scale, Path(folder), ctx)
        elapsed = perf_counter() - start
    qt_free = not any(name.startswith(('PySide6', 'PyQt', 'matplotlib.backends.backend_qt')) for name in sys.modules)
    if not qt_free:
        raise RuntimeError('El perfil headless importó Qt.')
    return dict(result, scale=scale, verified=True, headless=qt_free, elapsed_seconds=elapsed,
                peak_rss_bytes=peak_rss(), peak_reserved_bytes=pool.peak_reserved_bytes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--trial', choices=(*PROFILES, 'cancellation'))
    parser.add_argument('--scale', type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.trial:
        write_json(args.output, trial(args.trial, args.scale))
        return

    revision = clean_revision()
    env = os.environ | {'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'}
    with TemporaryDirectory(prefix='sl-integrated-evidence-') as folder:
        def collect(name, scale):
            destination = Path(folder) / f'{name}-{scale}.json'
            subprocess.run([sys.executable, '-B', '-X', 'utf8', __file__, '--output', str(destination),
                            '--trial', name, '--scale', str(scale)], env=env, cwd=ROOT, timeout=90, check=True)
            return json.loads(destination.read_bytes())

        report = {'schema': 1, 'phase': '09', 'commit': revision, 'clean_checkout': True,
                  'platform': platform.platform(), 'threads': 1,
                  'profiles': {name: [collect(name, 1), collect(name, 2)] for name in PROFILES},
                  'cancellation': collect('cancellation', 1)}
    if clean_revision() != revision:
        raise RuntimeError('Cambió el candidato durante las mediciones.')
    write_json(args.output, report)


if __name__ == '__main__':
    main()
