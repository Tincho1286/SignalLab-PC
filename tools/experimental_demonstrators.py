"""Reproducible scientific qualification studies A–I and L (headless, no devices)."""

import argparse
from contextlib import redirect_stdout
from dataclasses import asdict
from importlib.metadata import version
from io import StringIO
from pathlib import Path
import json
import math
import platform
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from qualify_statistics import WithoutQt
from signallab_pc import session
from signallab_pc.atomic_file import write_json
from signallab_pc.communications_data import ConstellationSpec, SymbolClock
from signallab_pc.communications_metrics import measure_quality
from signallab_pc.communications_modulation import decide_symbols, group_bits, modulate, parse_bits
from signallab_pc.comparison_application import ComparisonRequest, run_comparison, store_comparison
from signallab_pc.experimental_comparison import ExperimentAlignment
from signallab_pc.experimental_dsp import ConversionPlan, convert_record
from signallab_pc.experimental_generation import GeneratorPlan, generate_signal
from signallab_pc.experimental_measurements import measure_record
from signallab_pc.experimental_signal import ExperimentalClock, ExperimentalContext, SampleBlock
from signallab_pc.experimental_stream_analysis import StreamingSpectrumPlan
from signallab_pc.experimental_time_frequency import spectrogram, reconstruct_stft
from signallab_pc.experimental_wavelets import analyze_cwt, decompose_wavelet, reconstruct_wavelet
from signallab_pc.instrument_scope import capture_scope
from signallab_pc.instrument_virtual import VirtualInstrument
from signallab_pc.iq_encoding import IQEncoding
from signallab_pc.model import Signal
from signallab_pc.multirate_stream import PolyphasePlan
from signallab_pc.project import Project
from signallab_pc.sdr_acquisition import AcquisitionOptions, DisplayMailbox, DisplayOptions, acquire
from signallab_pc.sdr_device import SdrConfiguration
from signallab_pc.sdr_virtual import VirtualSdr
from signallab_pc.sigmf_storage import open_sigmf, save_sigmf
from signallab_pc.workflow_application import WorkflowDefinition, run_workflow, workflow_definition


def error(actual, expected, *, atol):
    np.testing.assert_allclose(actual, expected, atol=atol, rtol=0)
    return float(np.max(np.abs(np.asarray(actual)-expected)))


def capture_and_generate():
    plan = GeneratorPlan('tone', 8192., 4096, first_index=-17, start_s=.125, frequency_hz=1024.,
                         amplitude=.5, phase_rad=.3, center_hz=433e6)
    source = generate_signal(plan, block_size=71)
    oracle = .5*np.exp(1j*(.3+math.tau*np.arange(plan.samples)/8))
    mailbox = DisplayMailbox()
    settings = SdrConfiguration(433e6, 8192., buffer_samples=257)
    acquired = acquire(VirtualSdr(source), settings, AcquisitionOptions(plan.samples),
                       display=DisplayOptions(StreamingSpectrumPlan(128,64,128)),
                       mailbox=mailbox)
    received, = acquired.records
    values_error = error(received.values, oracle, atol=3e-13)
    assert received.origin == -17 and received.metadata['time_start_s'] == .125
    assert received.metadata['sample_rate_hz'] == 8192.
    assert received.metadata['experimental']['configuration']['virtual'] is True
    frame = mailbox.take()
    assert frame.measurements['peak_offset_hz'] == 1024
    assert frame.measurements['peak_rf_hz'] == 433e6+1024
    assert abs(frame.measurements['digital_power']-.25) < 1e-13
    assert acquired.continuity.received_samples == plan.samples
    return source, received, {'samples':plan.samples,'first_index':received.origin,'start_s':.125,
        'sample_rate_hz':8192.,'peak_hz':1024.,'amplitude':.5,'power':frame.measurements['digital_power'],
        'max_sample_error':values_error,'device':asdict(acquired.configuration.effective)}


def ddc():
    # The interferer becomes an alternating sequence after the mixer.
    n = np.arange(1024)
    plan = GeneratorPlan('multitone',8192.,len(n),center_hz=433e6,
                         tones=((.5,1024.,.2),(.25,-3072.,0.)))
    source = generate_signal(plan)
    taps = np.array([.25,.5,.25])
    converter = ConversionPlan('ddc',1024.,PolyphasePlan(1,2,taps))
    result = convert_record(source,converter,block_size=73)
    another = convert_record(source,converter,block_size=1024)
    independent = .5*np.exp(.2j)*np.ones(len(n))+.25*(-1.)**n
    oracle = np.convolve(independent,taps)[:len(n):2]
    maximum = error(result.values,oracle,atol=2e-13)
    partition = error(result.values,another.values,atol=2e-14)
    steady = result.values[2:]
    amplitude_error = error(steady,.5*np.exp(.2j),atol=2e-13)
    assert result.metadata['sample_rate_hz']==4096.
    assert result.metadata['center_frequency_hz']==433001024.
    residual = float(np.angle(np.vdot(steady[:-1],steady[1:]))*4096/math.tau)
    assert abs(residual)<1e-10 and abs(np.dot(taps,(-1.)**np.arange(3)))<1e-15
    return {'input_samples':len(n),'output_samples':len(result.values),'sample_rate_hz':4096.,
            'residual_hz':residual,'fir_nyquist_gain':0.,'max_sample_error':maximum,
            'max_partition_error':partition,'steady_amplitude_error':amplitude_error}


def duc():
    source = generate_signal(GeneratorPlan('tone',4096.,1024,frequency_hz=128.,amplitude=.5,center_hz=100e6))
    taps = np.array([.5,1.,.5])
    converter = ConversionPlan('duc',1024.,PolyphasePlan(2,1,taps))
    result = convert_record(source,converter,block_size=91)
    another = convert_record(source,converter,block_size=1024)
    inserted = np.zeros(2*len(source.values),dtype=complex)
    inserted[::2] = .5*np.exp(2j*np.pi*np.arange(1024)/32)
    oracle = np.convolve(inserted,taps)[:len(inserted)]*np.exp(2j*np.pi*np.arange(len(inserted))/8)
    maximum = error(result.values,oracle,atol=3e-13)
    partition = error(result.values,another.values,atol=2e-14)
    # Use an integer number of input-tone periods after the filter startup.
    steady = result.values[64:64+1024]
    true_f, image_f = 1152.,1152.-4096.
    def response(f):
        return float(abs(np.mean(steady*np.exp(-2j*np.pi*f*np.arange(len(steady))/8192))))
    wanted, image = response(true_f),response(image_f)
    # The FIR response is (1+cos Ω) with complex linear phase; interpolation contributes 1/2.
    expected = .25*(1+math.cos(2*np.pi*128/8192))
    expected_image = .25*(1-math.cos(2*np.pi*128/8192))
    assert abs(wanted-expected)<1e-12 and abs(image-expected_image)<1e-12
    assert result.metadata['sample_rate_hz']==8192.
    assert result.metadata['center_frequency_hz']==100e6-1024.
    return {'input_samples':1024,'output_samples':len(result.values),'peak_hz':true_f,'image_hz':image_f,
            'wanted_amplitude':wanted,'image_amplitude':image,'image_relative_db':20*math.log10(image/wanted),
            'max_sample_error':maximum,'max_partition_error':partition}


def time_frequency():
    plan = GeneratorPlan('chirp_linear',1024.,1024,frequency_hz=64.,end_frequency_hz=192.)
    chirp = generate_signal(plan,block_size=103)
    t = np.arange(1024)/1024
    closed = np.exp(2j*np.pi*(64*t+64*t*t))
    generation_error = error(chirp.values,closed,atol=3e-13)
    stft = spectrogram(chirp,length=128,overlap=96,nfft=512,scale='density')
    interior = (stft.coordinates>.125)&(stft.coordinates<.875)
    ridge = stft.frequencies[np.argmax(stft.magnitude[:,interior],axis=0)]
    ridge_error = float(np.max(np.abs(ridge-(64+128*stft.coordinates[interior]))))
    assert ridge_error<=4.
    scales=np.linspace(4.,18.,85)
    cwt = analyze_cwt(chirp,scales)
    interior = (t>.25)&(t<.75)
    # Energy-normalize in scale for an independent amplitude-based ridge.
    wavelet_ridge = cwt.frequencies[np.argmax(cwt.power()[:,interior]/scales[:,None],axis=0)]
    cwt_error = float(np.max(np.abs(wavelet_ridge-(64+128*t[interior]))))
    assert cwt_error < 25.
    transient = generate_signal(GeneratorPlan('gaussian',1024.,1024,representation='real',
                                              gaussian_center_s=.5,gaussian_sigma_s=.01))
    localized=analyze_cwt(transient,[4.,8.,16.,32.],wavelet='mexh')
    peak_time=float(localized.coordinates[np.unravel_index(np.argmax(localized.power()),localized.coefficients.shape)[1]])
    assert abs(peak_time-.5)<=.02
    return chirp,stft,{'chirp_samples':1024,'time_s':1.,'frequency_endpoints_hz':[64.,192.],
        'window_seconds':.125,'bin_spacing_hz':2.,'chirp_sample_error':generation_error,
        'maximum_stft_ridge_error_hz':ridge_error,'maximum_cwt_ridge_error_hz':cwt_error,
        'cwt_pulse_peak_time_s':peak_time}


def reconstruction(chirp,stft):
    inverse = reconstruct_stft(stft)
    maximum=error(inverse.values,chirp.values,atol=2e-14)
    assert inverse.metadata['experimental']==chirp.metadata['experimental']
    # Independent Haar analysis for the complex signal, not another call to DWT.
    dwt=decompose_wavelet(chirp,wavelet='haar',extension='periodization',level=1)
    oracle_a=(chirp.values[::2]+chirp.values[1::2])/math.sqrt(2)
    oracle_d=(chirp.values[::2]-chirp.values[1::2])/math.sqrt(2)
    coeff_error=max(error(dwt.approximation,oracle_a,atol=2e-15),error(dwt.details[0],oracle_d,atol=2e-15))
    inverse_dwt=reconstruct_wavelet(dwt)
    wavelet_error=error(inverse_dwt.values,chirp.values,atol=3e-15)
    assert inverse_dwt.metadata['experimental']==chirp.metadata['experimental']
    return {'stft_max_error':maximum,'dwt_coefficient_max_error':coeff_error,
            'dwt_reconstruction_max_error':wavelet_error,'source_samples':len(chirp.values)}


def sigmf_roundtrip(received,folder):
    import sigmf
    from verify_sigmf_interop import verify
    filename=folder/'received.sigmf'
    receipt=save_sigmf(received,filename,IQEncoding('cf64_le'),block_size=131)
    recording=open_sigmf(filename)
    reread=recording.read_signal()
    err=error(reread.values,received.values,atol=0.)
    assert reread.metadata['sample_rate_hz']==received.metadata['sample_rate_hz']
    assert reread.metadata['center_frequency_hz']==received.metadata['center_frequency_hz']
    external=sigmf.fromfile(filename)
    external.validate()
    # SigMF-Python's normalized complex reader may return complex64 even
    # for cf64. Contrast at its actual precision and verify the raw cf64
    # bytes independently to prevent losing precision in the writer.
    external_values=external.read_samples()
    external_error=error(external_values,received.values.astype(external_values.dtype),atol=0.)
    import tarfile
    with tarfile.open(filename,'r:') as archive:
        payload, = (item for item in archive.getmembers() if item.name.endswith('.sigmf-data'))
        with archive.extractfile(payload) as data:
            raw=np.frombuffer(data.read(),dtype='<f8').reshape(-1,2)
    np.testing.assert_array_equal(raw[:,0],received.values.real)
    np.testing.assert_array_equal(raw[:,1],received.values.imag)
    other=verify(folder)
    return reread, {'samples':len(received.values),'sample_error':err,'dataset_sha512':receipt['dataset_sha512'],
                   'reference_interoperability':other,'sample_format':'cf64_le',
                   'external_dtype':str(external_values.dtype),'external_error_at_reader_precision':external_error}


def communications():
    spec=ConstellationSpec('psk',4,'natural')
    bits=parse_bits('00011011'*32)
    labels=group_bits(bits,spec,clock=SymbolClock(4096.,center_frequency_hz=433e6))
    tx=modulate(labels,spec)
    independent=np.tile(np.array([1,1j,-1,-1j]),32)
    error(tx.values,independent,atol=2e-15)
    # A known attenuation and two deterministic quadrature rotations produce
    # two symbol errors and respectively one and two bit errors.
    observed=.8*independent
    observed[0]*=1j
    observed[1]*=1j
    observed_record=Signal(observed,metadata=dict(tx.metadata))
    acquired=acquire(VirtualSdr(observed_record),SdrConfiguration(433e6,4096.,buffer_samples=17),
                     AcquisitionOptions(len(observed)))
    rx,=acquired.records
    error(rx.values,observed,atol=0.)
    decided=decide_symbols(rx,spec)
    metrics=measure_quality(labels,decided,reference=tx,observation=rx)
    # The independent bit words were 00,01; the observations decide 01,10.
    assert metrics.ber.errors==3 and metrics.ber.evaluated==256
    assert metrics.ser.errors==2 and metrics.ser.evaluated==128
    evm=math.sqrt((126*.2**2+2*(1+.8**2))/128)
    assert abs(metrics.evm.rms-evm)<1e-14
    return {'bits':256,'symbols':128,'bit_errors':metrics.ber.errors,'symbol_errors':metrics.ser.errors,
            'ber':metrics.ber.value,'ser':metrics.ser.value,'evm_rms':metrics.evm.rms,'oracle_evm_rms':evm}


def compare(folder):
    n=np.arange(64)
    ideal=np.exp(2j*np.pi*128*n/2048)
    residual=.02+.01*(-1.)**n
    recorded=.5*(ideal+residual)*np.exp(-1j*(.4+2*np.pi*80*n/2048))
    model_context=ExperimentalContext(ExperimentalClock(2048,-8,0.,'synthetic'),center_hz=433e6,
                                      amplitude_units='V',calibrated_watts_per_unit2=4.)
    measured_context=ExperimentalContext(ExperimentalClock(2000,20,.125,'recorded',2e-6),
                                         center_hz=433e6+96,amplitude_units='count',calibrated_watts_per_unit2=16.)
    model=SampleBlock(ideal,-8,model_context).to_signal('Modelo')
    observed=SampleBlock(recorded,20,measured_context).to_signal('Registro simulado')
    path=folder/'model-measurement.sigmf'
    save_sigmf(observed,path,IQEncoding('cf64_le'))
    replay=open_sigmf(path).read_signal()
    project=Project()
    a,b=project.add(model),project.add(replay)
    alignment=ExperimentAlignment(time_shift_s=-.125,clock_ppm=24000,frequency_reference='center',
                                  frequency_shift_hz=-16,phase_rad=.4,amplitude_reference='calibrated')
    run=run_comparison(project,ComparisonRequest(a,b,alignment='experimental',experiment=alignment))
    maximum=error(run.data['trace']['error'],2*residual,atol=1e-13)
    basis=run.document['experimental_basis']
    assert basis['rate_b_aligned_hz']==2048 and basis['total_frequency_shift_hz']==80
    assert basis['record_b']['time_uncertainty_s']==2e-6
    key=store_comparison(project,run)
    session.save(folder/'comparison.slproj',project,session.empty_workspace())
    return {'error_max_vs_oracle':maximum,'residual_rms':float(np.sqrt(np.mean((2*residual)**2))),
            'aligned_fs_hz':2048,'frequency_correction_hz':80,'time_uncertainty_s':2e-6,
            'comparison_record':key,'measurement_origin':'synthetic recorded fixture'}


def instrument():
    device=VirtualInstrument(fragment_size=3)
    capture=capture_scope(device,channel='CH1')
    source=capture.signal
    expected=.125+.0025*np.array([0,100,-100,10,13,250])
    maximum=error(source.values,expected,atol=1e-15)
    measurements=measure_record(source,maximum_peaks=0)
    rms=float(np.sqrt(np.mean(expected**2)))
    assert abs(measurements['rms']['value']-rms)<1e-14
    assert source.metadata['amplitude_units']=='V' and source.metadata['sample_rate_hz']==4000.
    assert device.closed and all(cmd.endswith('?') for cmd in device.sent)
    return {'samples':len(expected),'scale_error_v':maximum,'rms_v':rms,'sample_rate_hz':4000.,
            'time_start_s':source.metadata['time_start_s'],'data_sha256':capture.data_sha256,'device':'virtual/read-only'}


def reproducible_project(source,received,replay,folder):
    from signallab_pc.__main__ import main
    definition=WorkflowDefinition({'schema':1,'title':'Recepción y comparación experimental reproducible',
        'inputs':['capture','model'],'steps':[
            {'id':'aligned','operation':'exp_convert','inputs':['capture'],'parameters':{'mode':'ddc','offset_hz':1024.}},
            {'id':'measurement','operation':'exp_measure','inputs':['aligned'],'parameters':{'maximum_peaks':0}},
            {'id':'comparison','operation':'compare','inputs':['model','capture'],'parameters':{
                'alignment':'experimental','experiment':asdict(ExperimentAlignment())}},
        ],'outputs':['aligned','measurement','comparison']})
    project=Project()
    a=project.add(source,operation='Generación experimental')
    b=project.add(received,operation='RX virtual',parents=[a])
    c=project.add(replay,operation='Reapertura de SigMF',parents=[b])
    result=run_workflow(project,definition,{'capture':c,'model':a})
    target=folder/'experiment.slproj'
    session.save(target,project,session.empty_workspace())
    restored,_=session.load(target)
    restored_definition,bindings=workflow_definition(restored,result.result_id)
    oracle=run_workflow(restored,restored_definition,bindings)
    stdout=StringIO()
    other=folder/'repeated.slproj'
    with redirect_stdout(stdout):
        rc=main(['project','workflow','--session',str(target),'--record',result.result_id,'--output',str(other)])
    assert rc==0
    command_line=json.loads(stdout.getvalue())
    loaded,_=session.load(other)
    for label in definition.outputs:
        first=project.get(result.outputs[label])
        again=restored.get(oracle.outputs[label])
        cli=loaded.get(command_line['outputs'][label])
        if isinstance(first,Signal):
            error(first.values,again.values,atol=0.)
            error(first.values,cli.values,atol=0.)
            assert first.metadata==again.metadata==cli.metadata
        else:
            assert first==again==cli
    return {'project':target.name,'repeated_project':other.name,'source_record':a,'replayed_record':c,
            'workflow_record':result.result_id,'matched_outputs':list(definition.outputs),'headless':True}


def run(folder):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    if any(folder.iterdir()):
        raise ValueError('Elegí una carpeta nueva o vacía para conservar los estudios anteriores.')
    finder=WithoutQt()
    sys.meta_path.insert(0,finder)
    try:
        source,received,a=capture_and_generate()
        b=ddc()
        c=duc()
        chirp,stft,d=time_frequency()
        e=reconstruction(chirp,stft)
        replay,f=sigmf_roundtrip(received,folder)
        g=communications()
        h=compare(folder)
        i=instrument()
        l=reproducible_project(source,received,replay,folder)
        import pywt
        report={'schema':1,'phase':'10','platform':platform.platform(),'python':platform.python_version(),
                'numpy':np.__version__,'pywavelets_distribution':version('PyWavelets'),
                'pywavelets_reported_version':pywt.__version__,
                'demonstrators':dict(zip('ABCDEFGHIL',(a,b,c,d,e,f,g,h,i,l))),
                'hardware':{'K':'pending_physical_qualification','automated_rf_emissions':False}}
        write_json(folder/'experimental-demonstrators.json',report)
        return report
    finally:
        sys.meta_path.remove(finder)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(run(args.output),indent=2,ensure_ascii=False))
