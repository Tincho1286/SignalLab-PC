"""Seven reproducible, independent scientific examples for the Phase 07 gate."""

from fractions import Fraction
from hashlib import sha256
import math
from pathlib import Path

import numpy as np

from rf_demonstrators import _check, _error
from signallab_pc import session
from signallab_pc.atomic_file import write_json
from signallab_pc.cic import CICPlan,cic_block
from signallab_pc.converter_spectrum import ConverterSpectrumRequest,analyze_converter
from signallab_pc.converters import ADCModel,ADCRequest,ConverterScale,DACModel,DACRequest,hold_dac,sample_adc
from signallab_pc.dsp_application import FIRDesignRequest,design_fir,store_fir_design
from signallab_pc.embedded_exchange import bundle_from_calculation,export_embedded,import_embedded
from signallab_pc.filters import Transfer
from signallab_pc.fixed_filter import FilterFormats,FixedFilterRequest,execute_filter,store_fixed_filter,sweep_accumulator
from signallab_pc.fixed_point import FixedWord,cast,operate
from signallab_pc.model import Signal
from signallab_pc.multirate_stream import PolyphasePlan,filter_block
from signallab_pc.oversampling import OversamplingRequest,study_oversampling
from signallab_pc.precision import Encoding
from signallab_pc.project import Project


DEMONSTRATORS=('A','B','C','D','E','F','G')


def words(folder):
    q=Encoding('fixed',2,3,'nearest_even')
    a=FixedWord.from_pattern(q,'0x1F')
    b=FixedWord(q,9)
    cases=[_check('Empate par 3/16',cast(Fraction(3,16),q).word.code,2,0),
           _check('Lectura complemento a dos',a.code,-1,0),
           _check('Suma exacta',operate('add',a,b,q).word.code,8,0),
           _check('Saturación',cast(5,q).word.code,15,0),
           _check('Wraparound',cast(5,q,'wrap').word.code,8,0)]
    wide=Encoding('fixed',80,4)
    cases.append(_check('Conservación del bit más bajo',int(FixedWord.from_pattern(wide,'0x1000000000000001').code==2**60+1),1,0))
    return cases


def fir(folder):
    design=design_fir(FIRDesignRequest('lowpass',3,.25,window='boxcar',sample_period_s=.001))
    q=Encoding('fixed',2,4,'nearest_even')
    source=Signal([1,0,0,0,0],origin=-3,metadata={'sample_rate_hz':1000,'time_start_s':.2})
    request=FixedFilterRequest(FilterFormats(q,q,q,q,accumulator=q),'direct_i')
    results=sweep_accumulator(design.transfer,source,request,[6,8])
    narrow=Encoding('fixed',2,1,'nearest_even')
    lower=execute_filter(design.transfer,source,FixedFilterRequest(FilterFormats(q,narrow,q,q)))
    grid=np.linspace(0,np.pi,103)
    expected=np.exp(-1j*grid)*(.5+(10/16)*np.cos(grid))
    counts=results[0].document()['conversions']
    return [_error('Coeficientes analíticos',design.transfer.b,[1/np.pi,.5,1/np.pi],1e-14),
            _error('Códigos de salida enteros',results[0].document()['output_codes'],[5,8,5,0,0],0),
            _error('Respuesta H(z) de los coeficientes Q',results[0].quantized_system.response(grid),expected,1e-14),
            _check('Desbordes del ensayo',sum(row['overflows'] for row in counts),0,0),
            _error('Cambio de longitud fraccionaria',lower.document()['output_codes'],[8,8,8,0,0],0),
            _check('Primer error frente a referencia',abs(results[0].output.values[0].real-results[0].reference[0]),1/np.pi-5/16,1e-15)]


def iir(folder):
    system=Transfer.from_sos([[1,0,0,1,.75,0]])
    signal=Signal([0],origin=12)
    reports=[]
    for fractional in (2,8):
        fmt=Encoding('fixed',2,fractional)
        spec=FixedFilterRequest(FilterFormats(fmt,fmt,fmt,fmt),'direct_ii',initial=(Fraction(1,4),),tail=40,trace_states=True)
        reports.append(execute_filter(system,signal,spec))
    a,b=(result.document() for result in reports)
    return [_check('Ciclo primero',a['cycle']['period'],2,0),
            _check('Ciclo con más bits',b['cycle']['period'],2,0),
            _error('Acotación al nivel de dos LSB',np.abs(b['output_codes'][-4:]),[2]*4,0),
            _error('Referencia con entrada cero',reports[0].reference[:5],.25*(-.75)**np.arange(1,6),1e-14)]


def rates(folder):
    samples=np.array([2,-1,4,7,0,9,2,-2])
    taps=[.5,.25,.25,.5]
    plan=PolyphasePlan(3,2,tuple(taps),1)
    z=np.zeros(1+(len(samples)-1)*3)
    z[::3]=samples
    reference=np.convolve(z,taps)[1::2]
    a=filter_block(plan,samples[:3])
    b=filter_block(plan,samples[3:],a.state,final=True)
    cic=CICPlan('decimate',4,2,1,phase=1)
    h=np.convolve(np.ones(4),np.ones(4))
    wanted=np.convolve(samples,h)[:len(samples)][1::4]
    batch=cic_block(cic,samples)
    split=cic_block(cic,samples[:3])
    remaining=cic_block(cic,samples[3:],split.state)
    omega=np.pi/3
    formula=abs(sum(value*np.exp(-1j*k*omega/4) for k,value in enumerate(h)))/16
    return [_error('Polifásico vs expansión y convolución',np.r_[a.values,b.values],reference,1e-13),
            _error('CIC por convolución rectangular',batch.codes,wanted,0),
            _error('CIC por particiones',split.codes+remaining.codes,batch.codes,0),
            _check('Ganancia CIC',cic.gain,16,0),_check('Crecimiento de palabra',cic.guard_bits,4,0),
            _check('Respuesta analítica CIC',cic.normalized_response(omega),formula,1e-14)]


def converters(folder):
    scale=ConverterScale(2,0.,4.)
    source=Signal([.7,1.7,2.7,3.7],metadata={'sample_rate_hz':16,'time_start_s':.2})
    base=sample_adc(source,ADCRequest(ADCModel(scale)))
    defect=sample_adc(source,ADCRequest(ADCModel(scale,(1.,0.,0.))))
    dac=hold_dac(base.codes,DACRequest(DACModel(scale),factor=2))
    n=np.arange(1024)
    y=np.cos(math.tau*73*n/1024)+.02*np.cos(math.tau*146*n/1024)+.01*np.cos(math.tau*204*n/1024)
    fft=analyze_converter(Signal(y,metadata={'sample_rate_hz':1024}),ConverterSpectrumRequest(
        73,window='hann',harmonic_order=3,full_scale_peak=1)).data
    ideal_sinad=-10*math.log10(.02**2+.01**2)
    return [_error('DNL con un código faltante',defect.report['dnl_endpoint_lsb'],[1,-1,0,0],0),
            _error('INL de las transiciones',defect.report['inl_endpoint_lsb'],[0,1,0,0,0],0),
            _error('Salida ZOH por código',dac.waveform.values,[.5,.5,1.5,1.5,2.5,2.5,3.5],0),
            _check('SNR analítica',fft['snr']['db'],40,1e-9),_check('SINAD analítica',fft['sinad']['db'],ideal_sinad,1e-9),
            _check('ENOB calculada',fft['enob_bits'],(ideal_sinad-1.76)/6.02,1e-9),
            _check('THD',fft['thd']['db'],20*math.log10(.02),1e-9),
            _check('SFDR',fft['sfdr']['db'],-20*math.log10(.02),1e-9)]


def shaped(folder):
    q=Encoding('fixed',2,3,'nearest_even')
    source=Signal([.25]*512,metadata={'sample_rate_hz':8192})
    baseline=study_oversampling(source,OversamplingRequest(encoding=q))
    dither=OversamplingRequest(osr=8,encoding=q,distribution='uniform',subtractive=True,seed=701)
    noisy=study_oversampling(source,dither)
    sigma=study_oversampling(source,OversamplingRequest('sigma_delta',osr=8,decimate=True))
    delta=np.random.default_rng(701).uniform(-1/16,1/16,512)
    return [_error('Cuantización convencional de una entrada exacta',baseline.error.values,0,0),
            _error('Dither sustractivo reproducible',noisy.error.values,-delta,1e-16),
            _check('Error integrado en banda frente al total',int(noisy.data['inband_error_power']<noisy.data['total_error_power']),1,0),
            _check('Media del flujo sigma-delta',sigma.output.values.real.mean(),.25,0),
            _check('Frecuencia de salida del decimador',sigma.decimated.metadata['sample_rate_hz'],1024,0),
            _check('NTF a Nyquist',sigma.data['linearized_ntf_samples'][-1],2,1e-15)]


def project_exchange(folder):
    source=Signal([1,1,-1,0,0],origin=-2,metadata={'sample_rate_hz':16000})
    designed=design_fir(FIRDesignRequest('lowpass',3,.25,window='boxcar',sample_period_s=1/16000))
    encoding=Encoding('fixed',2,5)
    spec=FixedFilterRequest(FilterFormats(encoding,encoding,encoding,encoding),trace_states=True)
    project=Project()
    system_key,_=store_fir_design(project,designed)
    realization=execute_filter(designed.transfer,source,spec)
    receipt=store_fixed_filter(project,designed.transfer,source,realization,system_id=system_key)
    bundle=bundle_from_calculation(realization.document(),byte_order='big')
    file=folder/'vectors.bin'
    export_embedded(file,bundle)
    archive=folder/'reproducible.slproj'
    session.save(archive,project,session.empty_workspace())
    loaded,_=session.load(archive)
    recovered=loaded.get(receipt['result_id'])
    rebuilt=import_embedded(file)
    records={'system':receipt['system_id'],'output':receipt['signal_id'],**receipt['references']}
    expected={**realization.document(),
              'calculated_data':{role:{'result_id':key} for role,key in records.items()}}
    references_preserved=set(loaded.dependencies()[receipt['result_id']])==set(records.values())
    return [_check('Documento de cálculo tras reabrir',int(recovered==expected),1,0),
            _check('Resultados referenciados tras reabrir',int(references_preserved),1,0),
            _check('Huella y enlaces del proyecto',int(loaded.headers()==project.headers()),1,0),
            _check('Palabras y formatos tras importar',int(rebuilt.document()==bundle.document()),1,0),
            _error('Códigos de la convolución a mano',rebuilt.select('output').vectors[0].codes,[10,26,16,-6,-10],0)]


def run(root: Path):
    results={}
    for label,case in zip(DEMONSTRATORS,(words,fir,iir,rates,converters,shaped,project_exchange),strict=True):
        folder=root/label
        folder.mkdir(parents=True,exist_ok=True)
        checks=case(folder)
        report=folder/'report.json'
        write_json(report,{'schema':1,'demonstrator':label,'checks':checks})
        results[label]={'passed':True,'reference_cases':len(checks),'report':report.relative_to(root).as_posix(),
                        'sha256':sha256(report.read_bytes()).hexdigest()}
    return results


if __name__=='__main__':
    import argparse

    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report=run(args.output)
    print(f'{len(report)} demostradores DSP · {sum(row["reference_cases"] for row in report.values())} comprobaciones')
