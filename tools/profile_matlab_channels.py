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


if __name__=='__main__':
    with TemporaryDirectory() as temporary:
        print(json.dumps(profile(Path(temporary)),indent=2))
