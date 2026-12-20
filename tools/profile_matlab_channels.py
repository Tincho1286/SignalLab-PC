"""Reproducible MAT v5 import, dual STFT and SLPROJ round trip, without Qt."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from scipy.io import savemat

from check_resource_limits import peak_rss
from signallab_pc import project_archive, stft_storage
from signallab_pc.experimental_time_frequency import analyze_stft, stft_view_data, synthesize_stft
from signallab_pc.matlab_channels import inspect_matlab, read_channels
from signallab_pc.project import Project
from signallab_pc.stft_profiles import plan_stft


def profile(folder):
    path=folder/'synthetic.mat'
    t=np.arange(543743)/48000
    tone=np.sin(2*np.pi*697*t)+np.sin(2*np.pi*1209*t)
    x=np.column_stack((tone,np.roll(tone,17)*.75))
    savemat(path,{'t':t,'x':x},do_compression=True)
    result={'mat_bytes':path.stat().st_size,'synthetic':True}
    baseline=peak_rss()
    start=perf_counter()
    data=inspect_matlab(path)
    inspected=perf_counter()
    info=data.suggestion
    if (info.variable,info.time,info.rows)!=('x','t',False):
        raise AssertionError(info)
    np.testing.assert_allclose(info.rate,48000,rtol=1e-12)
    group=read_channels(data,info.variable,None,'discrete',info.time,rows=info.rows,time_axis=True,project=True)
    project=Project()
    project.incorporate(group)
    del group
    loaded=perf_counter()
    result.update(inspect_s=inspected-start,import_total_s=loaded-start)
    plan=plan_stft(len(t),channels=2,rate=info.rate,profile='dtmf')
    keys=[]
    result['channels']=[]
    for row in project.headers():
        source=project.get(row['id'])
        channel=source.metadata['channel_index']
        np.testing.assert_array_equal(source.values,x[:,channel-1])
        a=perf_counter()
        transform=analyze_stft(source,plan.length,plan.overlap,plan.nfft,'hann')
        b=perf_counter()
        view=stft_view_data(transform,sides='one-sided',scale='relative_db',frequency_unit='hz')
        c=perf_counter()
        prepared=stft_storage.attach(stft_storage.pack(transform),row['id'],'STFT')
        key=project.add(prepared,operation='STFT',parents=[row['id']])
        d=perf_counter()
        keys.append((key,channel))
        result['channels'].append(dict(channel=channel,compute_s=b-a,view_data_s=c-b,
            registration_s=d-c,shape=transform['values'].shape,map_shape=view.magnitude.shape))
        del transform,view,prepared,source
    target=folder/'stereo-independent.slproj'
    a=perf_counter()
    project.save(target)
    b=perf_counter()
    restored,_=project_archive.load(target)
    c=perf_counter()
    result.update(save_s=b-a,reopen_s=c-b,project_bytes=target.stat().st_size)
    errors=[]
    for key,channel in keys:
        rebuilt=synthesize_stft(stft_storage.restore(restored,key))
        error=float(np.max(abs(rebuilt.values-x[:,channel-1])))
        np.testing.assert_allclose(rebuilt.values,x[:,channel-1],rtol=0,atol=1e-13)
        errors.append(error)
    result.update(max_error=max(errors),peak_increment_mib=(peak_rss()-baseline)/2**20)
    return result


def exercise_figure(path,project,keys,view,correlation):
    """Plot measured samples, spectral cells and lags, preserving the source arrays."""
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig=Figure(figsize=(10,6.2),dpi=135,layout='constrained',facecolor='#101927')
    FigureCanvasAgg(fig)
    time,frequency,delay=fig.subplots(3,1)
    for axis in (time,frequency,delay):
        axis.set_facecolor('#162336')
        axis.spines[:].set_visible(False)
        axis.tick_params(colors='#d4deee',length=0,pad=5)
        axis.grid(color='#a9bdd1',alpha=.12)
        axis.xaxis.label.set_color('#d4deee')
        axis.yaxis.label.set_color('#d4deee')
    for key,color,label in zip(keys,('#5fe0c3','#ffbf70'),('X · referencia','Y · salida'),strict=True):
        signal=project.get(key)
        time.plot(np.arange(240)/48,signal.values[:240].real,color=color,label=label)
    time.legend(ncol=2,loc='lower center',bbox_to_anchor=(.5,1),frameon=False,labelcolor='white')
    time.set(xlabel='Tiempo (ms)',ylabel='Amplitud',xlim=(0,5))
    frame=view.magnitude[:,view.magnitude.shape[1]//2]
    frequency.plot(view.frequencies,frame,color='#90b8ff')
    frequency.set(xlim=(400,1500),ylim=(-80,10),xlabel='Frecuencia del tramo central (Hz)',ylabel='Nivel relativo (dB)')
    for expected in (697,1209):
        i=np.argmin(abs(view.frequencies-expected))
        frequency.annotate(f'{view.frequencies[i]:g} Hz',(view.frequencies[i],frame[i]),xytext=(25,-9),
                           textcoords='offset points',color='white')
    keep=abs(correlation.axis)<=90
    delay.plot(correlation.axis[keep],abs(correlation.values[keep]),color='#5fe0c3')
    delay.axvline(17,color='#ffbf70',ls='--')
    delay.set(xlim=(-90,90),ylim=(0,1.12),xlabel='Retardo (muestras)',ylabel='|Correlación|')
    delay.annotate('17 muestras',(17,1),xytext=(20,-6),textcoords='offset points',color='#ffbf70')
    with path.open('xb') as stream:
        fig.savefig(stream,format='png')


def exercise(folder,figure=None):
    """Check the complete teaching example separately from the timed benchmark."""
    from signallab_pc.channel_exchange import save_selection,read_native
    from signallab_pc.channels import prepare_batch
    from signallab_pc.dtmf_example import create_example

    path=create_example(folder)
    data=inspect_matlab(path)
    info=data.suggestion
    if (info.variable,info.time,info.rows)!=('x','t',False) or data.entries['x']!=(543743,2):
        raise AssertionError(info)
    np.testing.assert_allclose([info.rate,info.start],[48000,0],rtol=1e-12)
    def read(domain):
        return read_channels(data,'x',None,domain,'t',time_axis=True,project=True)
    continuous=read('continuous')
    project=read('discrete')
    keys=[r['id'] for r in project.channel_headers()]
    if len(keys)!=2:
        raise AssertionError(keys)
    for row,key in zip(continuous.channel_headers(),keys,strict=True):
        source=continuous.get(row['id'])
        np.testing.assert_allclose(source.axis,np.arange(543743)/48000,rtol=1e-12)
        np.testing.assert_array_equal(source.values,project.get(key).values)
    del continuous,source
    def batch(op,**settings):
        return prepare_batch(project,keys,op,**settings).commit(project)
    def tones(hz,level,tolerance):
        found=[]
        for expected in (697,1209):
            region=np.flatnonzero(abs(hz-expected)<100)
            observed=float(hz[region[np.argmax(level[region])]])
            np.testing.assert_allclose(observed,expected,rtol=0,atol=tolerance)
            found.append(observed)
        return found
    peaks=[]
    for key in batch('dft'):
        spectrum=project.get(key)
        peaks.append(tones(spectrum.axis*48000/(2*np.pi),abs(spectrum.values),48000/543743/2))
    maps=batch('stft',profile='dtmf')
    comparison_keys=batch('compare',reference_key=keys[0])
    comparison=comparison_keys[-1]
    exported=folder/'selected.slbin'
    save_selection(exported,project,keys)
    imported=read_native(exported)
    for key,row in zip(keys,imported.channel_headers(),strict=True):
        np.testing.assert_array_equal(project.get(key).values,imported.get(row['id']).values)
    target=folder/'exercise.slproj'
    project.save(target)
    restored,_=project_archive.load(target)
    report=restored.get(comparison)['calculated_data']
    pair=report['outputs'][0]
    np.testing.assert_allclose([pair['delay_samples'],pair['delay_s']],[17,17/48000],rtol=1e-12)
    ratio=pair['measures']['rms']['value']/report['baseline']['rms']['value']
    np.testing.assert_allclose(ratio,.75,rtol=1e-12)
    map_peaks=[]
    for key,record in zip(maps,keys,strict=True):
        transform=stft_storage.restore(restored,key)
        view=stft_view_data(transform,sides='one-sided',scale='relative_db',frequency_unit='hz')
        map_peaks.append(tones(view.frequencies,view.magnitude[:,view.magnitude.shape[1]//2],48000/2048/2))
        np.testing.assert_allclose(synthesize_stft(transform).values,project.get(record).values,atol=1e-13,rtol=0)
    if figure:
        exercise_figure(figure,restored,keys,view,restored.get(comparison_keys[1]))
    return dict(synthetic=True,samples=543743,channels=2,rate_hz=info.rate,dft_hz=peaks,
                stft_hz=map_peaks,delay_samples=pair['delay_samples'],rms_ratio=ratio,
                project_bytes=target.stat().st_size,selection_bytes=exported.stat().st_size)


if __name__=='__main__':
    from argparse import ArgumentParser
    parser=ArgumentParser()
    parser.add_argument('--exercise',action='store_true',help='Verify the full two-channel example')
    parser.add_argument('--figure',type=Path,help='Write an exercise plot to a new PNG')
    args=parser.parse_args()
    if args.figure and not args.exercise:
        parser.error('--figure requires --exercise')
    with TemporaryDirectory() as temporary:
        output=exercise(Path(temporary),args.figure) if args.exercise else profile(Path(temporary))
        print(json.dumps(output,indent=2))
