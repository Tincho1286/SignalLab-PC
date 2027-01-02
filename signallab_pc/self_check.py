"""Comprobación ejecutable del paquete; no equivale a la auditoría de paridad."""
import json
import math
import os
import sys
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory


def _require(condition, check):
    """Run diagnostics even when the interpreter strips assert statements."""
    if not condition:
        raise RuntimeError(f'Falló la comprobación de {check}.')


def _check_project_workflow(directory):
    import numpy as np
    from . import session
    from .model import Signal
    from .project import Project
    from .project_reporting import build_report
    from .workflow_application import WorkflowDefinition, run_workflow, workflow_definition

    project = Project()
    clock = {'sample_rate_hz': 32.0, 'time_start_s': .125, 'amplitude_units': 'V'}
    signal = project.add(Signal([1, 0, 0, 0], -1, metadata=clock))
    flow = WorkflowDefinition({'schema': 1, 'title': 'Reconstrucción de un impulso', 'inputs': ['source'],
        'steps': [{'id': 'spectrum', 'operation': 'dft', 'inputs': ['source'], 'parameters': {}},
                  {'id': 'restored', 'operation': 'idft', 'inputs': ['spectrum'], 'parameters': {}}],
        'outputs': ['spectrum', 'restored']})
    receipt = run_workflow(project, flow, {'source': signal})
    archive = directory / 'packaged-workflow.slproj'
    session.save(archive, project, session.empty_workspace())
    reopened, _ = session.load(archive)
    definition, bindings = workflow_definition(reopened, receipt.result_id)
    replay = run_workflow(reopened, definition, bindings)
    np.testing.assert_allclose(reopened.get(replay.outputs['spectrum']).values, [-1, -1j, 1, 1j], atol=1e-14)
    restored = reopened.get(replay.outputs['restored'])
    np.testing.assert_allclose(restored.values, [1, 0, 0, 0], atol=1e-14)
    _require(restored.origin == -1 and all(restored.metadata[key] == value for key, value in clock.items()), 'reloj del flujo reconstruido')
    report = build_report(reopened, replay.result_id, figures=False)
    _require(report['root'] == replay.result_id and report['omitted_records'] == 0, 'procedencia del informe')


def _check_signal_exchange(directory):
    import numpy as np
    from .model import Signal
    from .numpy_exchange import load_numpy_signal, save_numpy_signal
    from .scientific_storage import load_binary_signal, save_binary_signal

    signal = Signal([1 - 2j, -.25, 3j], -2, metadata={'sample_rate_hz': 8.0, 'time_start_s': .25})
    numpy_path = directory / 'samples.npy'
    binary_path = directory / 'samples.slbin'
    save_numpy_signal(signal, numpy_path)
    np.testing.assert_array_equal(np.load(numpy_path, allow_pickle=False), signal.values)
    external = load_numpy_signal(numpy_path, domain='continuous', origin=.25, step=.125)
    np.testing.assert_array_equal(external.values, signal.values)
    np.testing.assert_array_equal(external.axis, [.25, .375, .5])
    save_binary_signal(signal, binary_path)
    restored = load_binary_signal(binary_path)
    np.testing.assert_array_equal(restored.axis, [-2, -1, 0])
    np.testing.assert_array_equal(restored.values, signal.values)
    _require(restored.metadata == signal.metadata, 'metadatos del archivo binario')


def _check_experimental_support(directory):
    """Run the shipped wavelet extensions, DSP path and SigMF without drivers."""
    import numpy as np
    from .experimental_dsp import ConversionPlan, convert_record
    from .experimental_generation import GeneratorPlan, generate_signal
    from .experimental_time_frequency import analyze_stft, synthesize_stft
    from .experimental_wavelets import analyze_cwt, decompose_wavelet, reconstruct_wavelet
    from .iq_encoding import IQEncoding
    from .sdr_acquisition import AcquisitionOptions, acquire
    from .sdr_device import SdrConfiguration, SdrError
    from .sdr_isolation import discover_isolated_soapy
    from .sdr_virtual import VirtualSdr
    from .sigmf_storage import open_sigmf
    from .instrument_application import ScopeRequest, read_scope
    from .multirate_stream import PolyphasePlan

    source=generate_signal(GeneratorPlan('tone',64.,64,frequency_hz=8.,amplitude=.5,center_hz=100.))
    expected=.5*np.exp(2j*np.pi*np.arange(64)/8)
    np.testing.assert_allclose(source.values,expected,atol=1e-14)
    recovered=synthesize_stft(analyze_stft(source,16,8,32,'hann'))
    np.testing.assert_allclose(recovered.values,expected,atol=1e-14)
    dwt=decompose_wavelet(source,wavelet='haar',level=2)
    np.testing.assert_allclose(reconstruct_wavelet(dwt).values,expected,atol=1e-14)
    cwt=analyze_cwt(source,[4.,8.,16.])
    _require(cwt.coefficients.shape==(3,64) and np.isfinite(cwt.coefficients).all(), 'coeficientes de wavelet')
    filtered=convert_record(source,ConversionPlan('ddc',8.,PolyphasePlan(1,2,[1.])),block_size=7)
    np.testing.assert_allclose(filtered.values,.5,atol=1e-14)
    path=directory/'packaged-experiment.sigmf'
    receipt=acquire(VirtualSdr(source),SdrConfiguration(100.,64.,buffer_samples=7),
                    AcquisitionOptions(samples=64),path=path,encoding=IQEncoding('cf64_le'))
    reopened=open_sigmf(path)
    _require(receipt.reference==reopened.reference() and receipt.continuity.received_samples==64, 'continuidad de captura SigMF')
    # Verify that the exact frozen executable can own and release the local
    # RX mapping, including the multiprocessing resource tracker on POSIX.
    from multiprocessing.shared_memory import SharedMemory
    owner=SharedMemory(create=True,size=64)
    try:
        attached=SharedMemory(name=owner.name,create=False,track=False)
        try:
            owner.buf[:4]=b'IQRX'
            _require(bytes(attached.buf[:4])==b'IQRX', 'memoria compartida I/Q')
        finally:
            attached.close()
    finally:
        owner.close()
        owner.unlink()
    np.testing.assert_array_equal(reopened.read_signal().values,source.values)
    scope=read_scope(ScopeRequest())
    _require(scope.simulated, 'osciloscopio simulado')
    np.testing.assert_allclose(scope.signal.values,.125+.0025*np.array([0,100,-100,10,13,250]))
    _require(not any(module in sys.modules for module in ('SoapySDR','pyvisa','adi','iio','uhd')), 'aislamiento de controladores')
    try:
        discover_isolated_soapy(python=str(directory/'no-driver-runtime'))
    except SdrError as error:
        _require(error.code=='configuration', 'rechazo de configuración SDR')
    else:
        raise AssertionError('The unavailable external runtime was accepted.')
    assets=Path(__file__).with_name('assets')
    _require(all((assets/name).is_file() for name in ('driver_host.py','driver_wire.py','native_soapy.py','native_visa.py','native_rf.py')), 'archivos del controlador')


def _rc2_transport_key(*, bridge=False, final=False):
    """Verify the installed trust root before probing historical feeds."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from . import __version__, __release_channel__
    from .update_manifest import decode, public_key

    version = '3.0.0-rc.3' if bridge else '3.0.0-rc.2'
    expected = ('3.0.0', 'stable') if final else (version, 'preview')
    if (__version__, __release_channel__) != expected:
        raise ValueError('La comprobación de transición requiere la versión y el canal correspondientes.')
    proof = decode('+A0NDdy3DB6O8nyRMgU2gUByu9sbssuLbZwU6juoUIk8zLZ+36cgRC3uDf0xKD+IhcRnjgdd1ebvxMYpa2NdBA==', 64)
    Ed25519PublicKey.from_public_bytes(public_key()).verify(
        proof, b'SignalLab PC 3.0.0-rc.2 packaged update key check')
    return decode('7mSP8c4ZqTstuj1joFyJFt/E5stnYy/mhegAAikBzCE=', 32)


def check_update_transport(destination, *, rc2_transition=False, rc3_transition=False, final_transition=False):
    """Exercise the packaged updater against the public signed channels."""
    from time import sleep

    from . import __version__
    from .installations import platform_tag
    from .update_download import fetch_release, _signed_manifest
    from .update_manifest import UpdateError, FEED_URL, FINAL_3_0, version_tuple

    target = platform_tag()
    report = {'version': __version__, 'target': target, 'frozen': bool(getattr(sys, 'frozen', False))}
    report['passed'] = False
    probe = {}
    if rc2_transition:
        probe['key'] = _rc2_transport_key()
        report.update(rc2_key_verified=True, transport_identity='through-rc1')
    if rc3_transition:
        historical_key = _rc2_transport_key(bridge=True)
        report.update(rc2_key_verified=True, transport_identity='stable-through-rc1-preview-rc2')
    if final_transition:
        historical_key = _rc2_transport_key(final=True)
        report.update(rc2_key_verified=True, transport_identity='stable-through-rc1-preview-rc3')
    attempts = []
    report['failed_queries'] = attempts
    for channel in ('stable', 'preview'):
        for attempt in range(1, 4):
            notices = ()
            try:
                if (rc3_transition or final_transition) and channel == 'stable':
                    # The live LTS manifest predates the key change. It is
                    # audited independently and cannot select an installer.
                    release = _signed_manifest(FEED_URL, key=historical_key, expected_version='2.0.0')
                else:
                    release = fetch_release(channel=channel, target=target, **probe)
                notices = release.notices
                if rc2_transition and release.version != {'stable': '2.0.0', 'preview': '3.0.0-rc.1'}[channel]:
                    raise UpdateError('La versión pública no corresponde al ensayo de transición.')
                if rc3_transition and channel == 'preview' and release.version != '3.0.0-rc.2':
                    raise UpdateError('La Preview pública no corresponde a RC2.')
                if final_transition and channel == 'preview' and release.version != '3.0.0-rc.3':
                    raise UpdateError('La Preview pública no corresponde a RC3.')
                # Including previews selects the newest signed release across both channels.
                stable_wins = (channel == 'preview' and release.channel == 'stable'
                               and not (rc2_transition or rc3_transition or final_transition)
                               and version_tuple(__version__) > FINAL_3_0
                               and release.version == report.get('stable') and not notices)
                if not release.verified or target not in release.assets or (
                        release.channel != channel and not stable_wins):
                    raise UpdateError(f'El canal {channel} no ofreció un instalador firmado para {target}.')
            except UpdateError as error:
                attempts.append(dict(channel=channel, attempt=attempt, error=str(error), notices=notices))
                if attempt<3:
                    sleep(attempt)
            else:
                report[channel] = release.version
                if channel == 'preview':
                    report['preview_result_channel'] = release.channel
                break
        else:
            report['error'] = attempts[-1]['error']
            break
    else:
        report['passed'] = True
    Path(destination).write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    return 0 if report['passed'] else 1


def run(destination):
    with TemporaryDirectory(prefix='signallab-self-check-') as directory:
        return _run(destination, Path(directory))


def _run(destination, profile):
    from . import __version__
    report = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)),
              "migration_complete": False, "checks": {}}
    settings_format = None
    try:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        import platform
        import pyexpat
        import ssl
        report['runtime'] = dict(python=platform.python_version(), openssl=ssl.OPENSSL_VERSION,
                                 expat=pyexpat.EXPAT_VERSION)
        import numpy as np
        import scipy
        import sympy
        import matplotlib
        from PIL import features
        from PySide6.QtCore import QSettings, qVersion
        from PySide6.QtWidgets import QApplication
        from .workbench import WorkbenchWindow as ToolboxWindow
        from .workspaces import ROUTES
        from .state_space import StateModel
        from .model import Signal
        from .operations import dft, idft
        from .filters import Transfer, bilinear
        report['runtime'].update(qt=qVersion(), pillow_jpeg2000=features.check_codec('jpg_2000'))
        if report['frozen'] and report['runtime']['pillow_jpeg2000']:
            raise RuntimeError('El portable contiene el decodificador JPEG 2000.')
        x = Signal([1, 2, 3, 4])
        np.testing.assert_allclose(idft(dft(x)).values, x.values)
        report["checks"]["fft_roundtrip"] = True
        np.testing.assert_allclose(Transfer([1], [1, -.5]).excitation_response(4).values, [1, .5, .25, .125])
        report["checks"]["lti_recurrence"] = True
        np.testing.assert_allclose(bilinear(Transfer([1], [1, 1], "analog"), 1).a, [1, -1/3])
        report["checks"]["bilinear"] = True
        t = sympy.Symbol("t")
        _require(sympy.integrate(t, (t, 0, 1)) == sympy.Rational(1, 2), 'integral exacta de t entre 0 y 1')
        # CPython imports this stdlib helper from native big-integer code;
        # the explicit import is also visible to PyInstaller's dependency scan.
        if sys.version_info >= (3,12):
            import _pylong
            _require(_pylong is not None, 'soporte de enteros largos')
            _require(int(str(10**2000+123)) == 10**2000+123, 'conversión de enteros largos')
        from .symbolic_process import run_request
        tones=run_request(dict(operation='dtft_expression',expression='sin(pi*n/16+pi/6)+cos(16*pi*n/3+pi/3)+cos(32*pi*n/3+pi/4)',lower='-oo',upper='oo'))
        _require(tones['evaluated'] and tones['method']=='periodic_spectrum', 'espectro periódico')
        report['checks']['exact_fourier_runtime'] = True
        report["checks"]["symbolic_runtime"] = True
        from .update_manifest import public_key
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        _require(len(public_key()) == 32, 'longitud de clave pública')
        update_key = Ed25519PrivateKey.generate()
        update_key.public_key().verify(update_key.sign(b'packaged-update-check'), b'packaged-update-check')
        report['checks']['packaged_update_verification'] = True
        from .driver_runtime import DriverClient, managed_sdr_root, sdr_runtime_python
        from .rf_usb import discover
        report['runtime']['serial_ports'] = len(discover())
        report['checks']['packaged_rf_serial'] = True
        if (sdr_root:=managed_sdr_root()) is not None:
            with DriverClient(sdr_runtime_python(sdr_root)) as client:
                drivers,binary = client.call('soapy_runtime_probe',timeout_ms=20000)
                if binary or drivers['buffer_bytes'] != 32768:
                    raise RuntimeError('El entorno empaquetado de SDR no pudo reservar un bloque I/Q.')
            report['checks']['packaged_sdr_runtime'] = True
            report['runtime']['sdr'] = drivers
        app = QApplication.instance() or QApplication([])
        settings_format = QSettings.defaultFormat()
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(profile))
        window = ToolboxWindow(recovery_directory=profile / 'recovery')
        window.sessions.timer.stop()
        _require(window.category == 'Inicio', 'inicio del escritorio')
        item=ROUTES['state_space','simulation']
        window.open_tool(item)
        _require(window.current_operation==item, 'navegación a espacio de estados')
        panel=window.pages[tuple(item)].panel
        model=panel.read_model()
        time,output,states=model.simulate(np.ones(11),step=.1)
        np.testing.assert_allclose(output[:,0],1-np.exp(-time),atol=1e-13)
        np.testing.assert_allclose(output[:,1],(1-np.exp(-2*time))/2,atol=1e-13)
        key=window.publish(model,operation='Diagnóstico portable')
        restored=window.project.get(key)
        np.testing.assert_allclose(restored.A,model.A)
        panel.figure.clear();axis=panel.figure.add_subplot(111);axis.plot(time,output.real);panel.canvas.draw();app.processEvents()
        _require(('avif' in panel.canvas.get_supported_filetypes()) == features.check_module('avif'), 'compatibilidad AVIF')
        from io import BytesIO
        from PIL import Image
        for image_format in ('png', 'jpeg', 'tiff', 'webp'):
            with BytesIO() as output_image:
                panel.figure.savefig(output_image, format=image_format)
                output_image.seek(0)
                with Image.open(output_image) as image:
                    image.load()
                    _require(image.format == image_format.upper() and min(image.size) > 0, 'formato y tamaño de imagen')
        delay=StateModel.from_transfer(Transfer([0,1],[1]),.1)
        np.testing.assert_allclose(delay.simulate([1,2,3])[1][:,0],[0,1,2])
        np.testing.assert_allclose(delay.to_transfer().response([.2,1]),np.exp(-1j*np.array([.2,1])),atol=1e-13)
        report['checks']['state_space_simulation_and_project'] = True
        report['checks']['digital_delay_transfer_roundtrip'] = True
        report['checks']['toolbox_menu_and_matplotlib'] = True
        from scipy.io import savemat
        from .matlab_import import MatlabFile
        from .project import Project
        from . import session
        with TemporaryDirectory() as directory:
            mat = Path(directory)/'samples.mat'
            savemat(mat, {'samples': [2, 4, 6]}, do_compression=True)
            np.testing.assert_array_equal(MatlabFile(mat).load('samples'), [[2, 4, 6]])
            project = Project()
            record = project.add(x)
            archive = Path(directory)/'diagnostic.slproj'
            session.save(archive, project, session.empty_workspace())
            copy, _ = session.load(archive)
            np.testing.assert_array_equal(copy.get(record).values, x.values)
            from .cas_worksheet import prepare as prepare_worksheet
            from .symbolic_process import run_request
            entry = 'a := 2+3*i'
            answer = run_request({'operation': 'cas_worksheet', 'source': entry, 'cell': 1})
            state = answer.pop('state')
            answer['encoded_value'] = state['results']['1']
            result_id = project.add({'source': entry, 'cas_answer': answer}, operation='Resultado CAS')
            sheet = dict(version=1, state=state, entries=[
                dict(cell=1, status='done', imported=False, source=entry, result_id=result_id)],
                input='a+', commands=[entry], draft='', command_position=1,
                selected=1, math_size=17, digits='15', bindings=[['a', '2+3*i']])
            session.save(archive, project, {**session.empty_workspace(), 'cas': sheet})
            copy, saved = session.load(archive)
            restored = prepare_worksheet(saved['cas'], copy)
            _require(restored['state'] == state and restored['input'] == 'a+', 'borrador y variables CAS')
            _require(restored['entries'][0]['result_id'] == result_id, 'enlace de resultados CAS')
            from .communications_experiment import ExperimentSpec, run_experiment
            from .communications_storage import load_experiment, save_experiment
            link = run_experiment(ExperimentSpec(bit_count=120, eb_n0_db=None))
            _require(link.metrics.ber.errors == 0 and link.metrics.ber.evaluated == 120, 'BER del enlace sin ruido')
            link_path = Path(directory)/'communications.slproj'
            link_id = save_experiment(link_path, link)
            link_project, _ = session.load(link_path)
            archived = load_experiment(link_project, link_id)
            np.testing.assert_array_equal(link_project.get(archived.records['matched']).values, link.matched.values)
            from .communications_fading import FadingPath, FadingSpec, apply_fading
            from .communications_pipeline import ChannelPipelineSpec, ChannelStage

            fading = FadingSpec((FadingPath(k_linear=4, los_phase_rad=0.3),), 21, 64)
            spec = ChannelPipelineSpec((ChannelStage(fading),))
            link = run_experiment(ExperimentSpec(bit_count=120, eb_n0_db=None, channel_pipeline=spec))
            link_id = save_experiment(link_path, link)
            link_project, _ = session.load(link_path)
            archived = load_experiment(link_project, link_id)
            stage, = archived.chain['stage_records']
            coefficients = link_project.get(stage['components']['fading_1'])
            original, = apply_fading(link.transmitted, fading).realizations
            np.testing.assert_array_equal(coefficients.values, original.coefficients.values)
            at_los = math.exp(-4)/math.tau + math.sqrt(4/math.pi)*(1+math.erf(2))/2
            np.testing.assert_allclose(original.distributions().phase.theoretical[256], at_los, rtol=1e-14)
            from .probability import Distribution, distribution_value, generate_realizations, store_realizations
            law = Distribution('poisson', {'rate': 2})
            np.testing.assert_allclose(distribution_value(law, 'cdf', 1)['value'], 3 * math.exp(-2))
            records = generate_realizations(law, 64, 79, replicas=2, rate=360)
            probability_project = Project()
            _, ids = store_realizations(probability_project, law.document(), records)
            session.save(archive, probability_project, session.empty_workspace())
            reloaded, _ = session.load(archive)
            for key, expected in zip(ids, records, strict=True):
                actual = reloaded.get(key)
                np.testing.assert_array_equal(actual.values, expected.values)
                _require(actual.metadata == expected.metadata, 'metadatos recuperados')
            from .rf_application import RFRequest, run_rf, store_rf
            from .rf_storage import load_network
            from .touchstone import read_touchstone, write_touchstone
            rf_file=Path(directory)/'sample.s2p'
            rf_file.write_text('# MHz S RI R 50\n5 0 0 0.75 0 0.1 0 0 0\n',encoding='ascii')
            source=read_touchstone(rf_file)
            checked=run_rf(RFRequest('analyze'),(source,))
            np.testing.assert_array_equal(checked.data.scattering.values[0],[[0,.1],[.75,0]])
            interchanged=Path(directory)/'reopened.ts'
            write_touchstone(interchanged,source)
            np.testing.assert_array_equal(read_touchstone(interchanged).values,source.values)
            rf_project=Project()
            keys=store_rf(rf_project,checked)
            session.save(archive,rf_project,session.empty_workspace())
            reopened,_=session.load(archive)
            np.testing.assert_array_equal(load_network(reopened,keys['product_id']).values,source.values)
            zoom=run_rf(RFRequest('zoom',{'start':-1,'stop':1,'count':5}),(Signal([1,2],-1),))
            np.testing.assert_allclose(zoom.signal.values,2+np.exp(1j*zoom.signal.axis),atol=1e-14)
            report['checks']['packaged_rf_network_and_project']=True
            from fractions import Fraction
            from .embedded_exchange import bundle_from_calculation, export_embedded, import_embedded
            from .fixed_application import FixedRequest, run_fixed
            from .precision import Encoding

            word = Encoding('fixed', 3, 4, rounding='nearest_even')
            exact = run_fixed(FixedRequest('convert', word, value=Fraction(5, 32)))
            exact_path = Path(directory)/'fixed-dsp.bin'
            export_embedded(exact_path, bundle_from_calculation(exact.document()))
            _require(import_embedded(exact_path).vectors[0].codes == (2,), 'redondeo de punto fijo')
            report['checks']['packaged_embedded_dsp']=True
            from .matrix_application import MatrixRequest,run_matrix
            from .transform_numeric import inverse_laplace_numeric

            inverse=inverse_laplace_numeric(Transfer([1],[1,2],'analog'),[.1,.2])
            _require(inverse.converged.all(), 'convergencia de Laplace')
            np.testing.assert_allclose(inverse.values,np.exp(-2*np.array([.1,.2])),atol=1e-12)
            linear=run_matrix(MatrixRequest('solve',[[2,0],[0,3]],[2,6]))
            np.testing.assert_allclose(linear.study.arrays['solution'].ravel(),[1,2],atol=1e-12)
            report['checks']['packaged_numerical_engineering']=True
            _check_project_workflow(Path(directory))
            report['checks']['packaged_project_workflows']=True
            _check_signal_exchange(Path(directory))
            _check_experimental_support(Path(directory))
            report['checks']['packaged_experimental_without_drivers']=True
            report['checks']['packaged_signal_exchange']=True
        rf_item=ROUTES['rf','network']
        window.open_tool(rf_item)
        _require(window.pages[rf_item].panel.mode.findData('renormalize')>=0, 'renormalización de puertos')
        report['checks']['packaged_rf_workbench']=True
        from .library_catalog import guided_example_records
        from .library_actions import apply_example
        example=next(record for record in guided_example_records() if record['id']=='red-s-dos-puertos')
        before=window.project.headers()
        apply_example(window,example)
        rf_panel=window.pages[rf_item].panel
        grid,matrix=rf_panel.network_matrices.definition()
        np.testing.assert_array_equal(grid,[1e8])
        np.testing.assert_array_equal(matrix[0][1][0],[.8,0])
        _require(window.project.headers()==before, 'integridad del proyecto al abrir ejemplos')
        window.show_tool_help(rf_item)
        _require(window.pages['menu','Biblioteca'].guide_context.operation.key=='definir', 'guía de red RF')
        report['checks']['packaged_contextual_help_and_examples']=True
        converter_item = ROUTES['converter', 0]
        example = next(record for record in guided_example_records() if record['id']=='adc-dac-escalones')
        apply_example(window, example)
        window.show_tool_help(converter_item)
        _require(window.pages['menu','Biblioteca'].guide_context.operation.key=='adc-registro', 'guía de conversión ADC')
        report['checks']['packaged_converter_help']=True
        numeric_item=ROUTES['transform_numeric','z']
        example=next(record for record in guided_example_records() if record['id']=='z-inversa-roc-interior-numero')
        apply_example(window,example)
        window.show_tool_help(numeric_item)
        _require(window.pages['menu','Biblioteca'].guide_context.operation.key=='transform-invert', 'guía de transformada inversa')
        report['checks']['packaged_numerical_help']=True
        from .workflow_examples import HELP_ARTICLE, ROOT as study_data, definition as study_definition, sections as studies
        window.show_workflow_help()
        library = window.pages['menu','Biblioteca']
        _require(library.selected_article_id == HELP_ARTICLE, 'selección de ayuda de Flujos')
        for study in studies():
            _require(bool(study_definition(study['study']).inputs) == study['study_bindings'], 'entradas de ejemplo de Flujos')
            library.select_article(study['article_id'])
            _require(library.selected_study == study['study'], 'selección de estudio')
        _require(read_touchstone(study_data / 'rf-attenuator.s2p').nports == 2, 'red Touchstone de dos puertos')
        report['checks']['packaged_workflow_library']=True
        probability_item = ROUTES['random', 'generate']
        window.open_tool(probability_item)
        app.processEvents()
        selector = window.pages[probability_item].panel.distribution
        _require(selector.findData('poisson') >= 0 and selector.findData('complex_vector') >= 0, 'distribuciones disponibles')
        report['checks']['packaged_probability_and_project'] = True
        communications_item = ROUTES['communications', 'link']
        window.open_tool(communications_item)
        app.processEvents()
        _require(window.pages[communications_item].panel.mode == 'link', 'enlace de comunicaciones')
        report['checks']['packaged_communications_link_and_project'] = True
        report['checks']['packaged_channel_chain'] = True
        report['checks']['bounded_mat_worker_and_scientific_project'] = True
        report['checks']['packaged_cas_session'] = True
        from .sampling import sample_expression
        from .project_picker import ProjectPicker
        from .report_view import ReportView
        sampling_item=ROUTES['sampling',0]
        window.open_tool(sampling_item);window.resize(1366,768);window.show()
        page=window.pages[tuple(sampling_item)];page.panel._accept_signal(sample_expression('cos(2*pi*t)',0,100,101))
        from .plot_view import open_result_plot
        open_result_plot(page.output,window)
        app.processEvents()
        _require(page.output.canvas.isVisible() and page.output.canvas.figure.axes, 'gráfico de muestreo')
        _require(window.stack.currentWidget().active_page is page, 'página activa de muestreo')
        picker=ProjectPicker(window,'signal',domains=['discrete']);picker.search.setText('Muestrear')
        _require(len(picker.visible)==1 and picker.selected_id, 'búsqueda de resultados')
        picker.accept_selection()
        _require(picker.result()==1, 'selección de resultado')
        original='Resultado\n\n'+json.dumps({'operation':'sampling','samples':101})
        formatted=ReportView()
        formatted.setPlainText(original)
        _require(formatted.toPlainText()==original, 'texto del informe')
        report['checks']['sampling_plot_and_report_layout'] = True
        report['checks']['project_picker_search_and_selection'] = True
        report['checks']['formatted_report_preserves_text'] = True
        measure=run_request({'operation':'signal_measures_expression','expression':'exp(-abs(t))','domain':'continuous','mode':'global'})
        _require(measure['energy']['exact']=='1' and measure['mean_square']['exact']=='0', 'energía y potencia exactas')
        sampled=run_request({'operation':'signal_measures_window','expression':'1+i*n','domain':'discrete','start':'-1','stop':'2'})
        _require(sampled['energy']==10 and len(sampled['samples'])==4, 'energía de cuatro muestras')
        measure_item=ROUTES['expression_measures','global']
        window.open_tool(measure_item);app.processEvents()
        _require(window.pages[tuple(measure_item)].panel.expression.text()=='exp(-abs(t))', 'expresión de medidas')
        report['checks']['packaged_symbolic_measures_and_window'] = True
        report['checks']['expression_measure_menu'] = True
        window.hide();window.deleteLater()
        report["versions"] = {"numpy": np.__version__, "scipy": scipy.__version__,
                              "sympy": sympy.__version__, "matplotlib": matplotlib.__version__}
        report["ok"] = True
    except Exception:
        report["ok"] = False
        report["error"] = traceback.format_exc()
    finally:
        if settings_format is not None:
            QSettings.setDefaultFormat(settings_format)
    Path(destination).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["ok"] else 1
