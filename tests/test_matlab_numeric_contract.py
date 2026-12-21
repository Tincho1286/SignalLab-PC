from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from numpy.testing import assert_allclose, assert_array_equal

from signallab_pc.matlab_import import MatlabFile, expression, make_signal, vector


class MatlabNumericContract(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'iq.m'

    def load(self, script):
        self.path.write_text(script, encoding='utf-8')
        return MatlabFile(self.path)

    def test_integer_ranges_keep_exact_index_count_and_origin(self):
        for start in (2**53+1, -2**63, 2**63-3):
            with self.subTest(start=start):
                data=self.load(f'a={start}; b={start+2}; n=a:b; x=[1 2 3]; rev=b:-1:a;')
                signal=make_signal(data,'x',0,'discrete','n')
                self.assertEqual(signal.origin,start)
                self.assertEqual(signal.axis.tolist(),list(range(start,start+3)))
                self.assertEqual(data.load('rev').tolist(),[list(range(start+2,start-1,-1))])
        data=self.load('n=-9223372036854775808:18446744073709551615:9223372036854775807;')
        self.assertEqual(data.load('n').tolist(),[[-2**63,2**63-1]])
        self.assertEqual(expression('5:-4:5',{}).tolist(),[[5]])
        self.assertEqual(expression('7:-2:0',{}).tolist(),[[7,5,3,1]])
        with self.assertRaisesRegex(ValueError,'64 bits'):
            self.load('n=9223372036854775807:9223372036854775808;')

    def test_imaginary_suffix_survives_overwritten_script_variables(self):
        data=self.load('i=7; j=-5; z=[2+3i, -4-2j, 1e-3i]; explicit=[3*i, 2*j];')
        assert_array_equal(data.load('z'),[[2+3j,-4-2j,.001j]])
        assert_array_equal(data.load('explicit'),[[21,-10]])

    def test_absolute_value_cannot_wrap_to_negative_at_signed_minimum(self):
        data=self.load('n=[-9223372036854775808 -3 0 9007199254740993]; a=abs(n); p=abs(-9223372036854775808);')
        self.assertEqual(data.load('a').tolist(),[[2**63,3,0,2**53+1]])
        self.assertEqual(data.load('p').item(),2**63)
        self.assertEqual(data.load('n')[0,0],-2**63)

    def test_invalid_script_tokens_and_empty_calls_report_the_variable(self):
        for source in ('sin()', '3$4', '1e999', '0.0:0.0:2.0', '[1 2 3'):
            with self.subTest(source=source),self.assertRaisesRegex(ValueError, 'samples'):
                self.load('samples='+source+';')

    def test_single_sample_axis_uses_explicit_spacing_and_units(self):
        data=self.load('t=[-3]; x=[2+4j];')
        signal=make_signal(data,'x',0,'continuous','t',step=.125)
        self.assertEqual((signal.origin,signal.step,signal.units),(-3,.125,'s'))
        assert_array_equal(signal.values,[2+4j])
        with self.assertRaisesRegex(ValueError,'64 bits'):
            make_signal(self.load('x=[1 2]; n=[9223372036854775807 9223372036854775807];'),
                        'x',0,'discrete','n')

    def test_matrix_separator_does_not_discard_an_unknown_sample(self):
        for text in ('[1,,3]', '[1, ,3]', '[,1]', '[1,]'):
            with self.subTest(text=text),self.assertRaisesRegex(ValueError,'Falta un valor'):
                self.load('x='+text+';')
        data=self.load('x=[linspace(0, 1, 3), abs(-3)]; n=-1.0:2.0;')
        signal=make_signal(data,'x',0,'discrete','n')
        assert_array_equal(signal.axis,[-1,0,1,2])
        assert_array_equal(signal.values,[0,.5,1,3])
        self.assertEqual(expression('3.0:1.0',{}).shape,(1,0))

    def test_hdf_links_and_unknown_filter_are_rejected_before_reading_samples(self):
        import h5py
        from signallab_pc.matlab_import import _local_dataset

        with h5py.File(self.path.with_suffix('.mat'),'w') as f:
            f.create_dataset('capture/x',data=[1.,2.])
            f['alias']=h5py.SoftLink('/capture')
            f['other']=h5py.ExternalLink('missing.mat','/x')
            f.create_dataset('custom',shape=(4,),dtype='f8',chunks=(4,),
                             compression=32758,allow_unknown_filter=True)
            for name in ('alias/x','other','custom'):
                with self.subTest(name=name),self.assertRaisesRegex(ValueError,'variable MAT'):
                    _local_dataset(f,name,h5py)
            assert_array_equal(_local_dataset(f,'capture/x',h5py)[:],[1.,2.])

    def test_masks_and_amplitudes(self):
        data = self.load('clc; x=[-1 0 1]; a=x>=0; b=x<=0; y=a+b; z=a-b; '
                         'u=[4000000000 5000000000]; p=u.*u; q=p./u; r=-a;')
        assert_array_equal(data.load('y'), [[1,2,1]])
        assert_array_equal(data.load('z'), [[-1,0,1]])
        assert_array_equal(data.load('r'), [[0,-1,-1]])
        assert_array_equal(data.load('p'), [[1.6e19,2.5e19]])
        assert_array_equal(data.load('q'), data.load('u'))

    def test_iq_time_and_frequency(self):
        data = self.load("f=linspace(-1,1,3); x=linspace(1+2i,3+4i,3); y=[x.' x']; "
                         "p=complex(real(x),imag(x)); t=linspace(-1,7,1);")
        assert_array_equal(data.load('t'), [[7]])
        for col, sign in enumerate((1,-1)):
            s = make_signal(data,'y',col,'frequency','f',units='Hz')
            assert_array_equal(s.values, [1+2j*sign,2+3j*sign,3+4j*sign])
            assert_array_equal(s.axis, [-1,0,1])
            self.assertEqual(s.metadata['column'],col+1)
            self.assertEqual(s.units,'Hz')
        assert_array_equal(data.load('p'), data.load('x'))

    def test_invalid_script_then_reopen(self):
        for source in ('x=[1;2 3]', 'x=[[1;2] 3]', 'x=[1 2]*[1 2]',
                       'x=1/[1 2]', 'x=[1 2]^2', 'x=1:0:4', 'x=1:1e-300:1e300',
                       'x=unknown', 'x=1 2', 'x=complex(1i,1)', 'x=zeros(2.5)',
                       'x=ones(3,-1)', 'x=linspace(1,4,2.5)', 'x=[]', 'x=3:1',
                       'x=3; clear all', 'plot(t)', 'x=rand(3)', 'x=()', 'x=exp('):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.load(source)
        data = self.load('x=ones(2); clear; y=zeros(1,3); z=[-1 -4].^0.5;')
        self.assertEqual(set(data.entries), {'y','z'})
        assert_allclose(data.load('z'), [[1j,2j]])
        assert_array_equal(data.load('y'), [[0,0,0]])

    def test_channel_and_coordinate_errors_do_not_change_data(self):
        data = self.load('x=[1 2]; n=[-9007199254740993 -9007199254740992]; '
                         'm=ones(2); a=[1 2i]; b=[1 3]; c=[0.5 1.5];')
        for opts in (dict(domain='other'),dict(domain='continuous',step=0),
                     dict(domain='discrete',step=2),
                     *(dict(domain='discrete',axis_name=k) for k in 'mabc')):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                make_signal(data,'x',0,**opts)
        for array,col in (([],0),(np.zeros((2,2,2)),0),([1,2],1),(np.eye(2),2)):
            with self.assertRaises(ValueError):
                vector(array,col)
        s=make_signal(data,'x',0,'discrete','n')
        assert_array_equal(s.axis,[-9007199254740993,-9007199254740992])
        assert_array_equal(s.values,[1,2])

    def test_broadcast_checked_before_allocation(self):
        variables={'x':np.ones((200,1)), 'y':np.ones((1,300))}
        for source in ('x<y','complex(x,y)','x+y'):
            with self.subTest(source=source), patch(
                'signallab_pc.matlab_import.ensure_working_set',side_effect=MemoryError
            ) as guard:
                with self.assertRaises(MemoryError):
                    expression(source,variables)
                guard.assert_called_once_with(60000,live_arrays=8)

    def test_mat73_only_local_numeric_channels(self):
        import h5py
        from signallab_pc.matlab_import import _local_dataset

        with h5py.File(self.path.with_suffix('.mat'),'w') as f:
            f.create_group('group')
            f.create_dataset('empty',shape=(0,),dtype='f8')
            f.create_dataset('external',shape=(3,),dtype='f8',external=[('unused.raw',0,24)])
            f.create_dataset('text',data=[65,66]).attrs['MATLAB_class']=np.bytes_('char')
            f.create_dataset('samples',data=[1.,2.],compression='gzip').attrs['MATLAB_class']=np.bytes_('double')
            f.create_dataset('pair',shape=(2,),dtype=[('real','f8'),('imag','f8')])
            f.create_dataset('unknown',shape=(2,),dtype=[('a','f8'),('b','f8')])
            for name in ('group','empty','external','text','unknown'):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    _local_dataset(f,name,h5py)
            for name in ('samples','pair'):
                self.assertEqual(_local_dataset(f,name,h5py).shape,(2,))
