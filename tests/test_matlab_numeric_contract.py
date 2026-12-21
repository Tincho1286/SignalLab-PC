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
