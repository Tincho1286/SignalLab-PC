"""Scientific context, representation, finite-resource and malformed-input contracts."""

from dataclasses import replace
import math
from threading import Event
from unittest import TestCase

import numpy as np

from signallab_pc.execution import ExecutionContext,ResourcePool
from signallab_pc.experimental_comparison import ExperimentAlignment,compare_records
from signallab_pc.experimental_editing import (apply_gain,concatenate_records,edit_clocked_record,envelope_record,
                                               relabel_clock,select_interval)
from signallab_pc.experimental_generation import GeneratorPlan,generate_signal
from signallab_pc.experimental_measurements import normalize_record
from signallab_pc.experimental_signal import ExperimentalClock,ExperimentalContext,SampleBlock
from signallab_pc.experimental_time_frequency import (analyze_stft,spectrogram,stft_frame_signal,stft_layout,stft_view_data)
from signallab_pc.jobs import OperationCancelled
from signallab_pc.model import Signal
from signallab_pc.resources import ResourceLimitError
from signallab_pc.wavelet_study import WaveletRequest,scalogram_scales,study_scalogram,study_wavelet


def record(values,*,origin=0,fs=8.,time=0.,representation='iq',units='V',center=None,calibration=None,bandwidth=None):
    clock=ExperimentalClock(fs,origin,time,'recorded')
    context=ExperimentalContext(clock,representation,center_hz=center,bandwidth_hz=bandwidth,
                                amplitude_units=units,calibrated_watts_per_unit2=calibration)
    return SampleBlock(values,origin,context).to_signal()


class ComparisonBoundaryTests(TestCase):
    def test_native_real_power_and_frequency_alignment_have_explicit_references(self):
        left=record([1.,2.,3.],representation='real')
        right=record([.5,1.,1.5],representation='real')
        result=compare_records(left,right,ExperimentAlignment(gain=2.))
        np.testing.assert_array_equal(result['trace']['error'],0.)
        self.assertAlmostEqual(result['experimental_basis']['powers']['a']['value'],14/3)
        self.assertEqual(result['experimental_basis']['power_units'],'V²')
        for correction in (ExperimentAlignment(phase_rad=.1),ExperimentAlignment(frequency_shift_hz=1.)):
            with self.assertRaisesRegex(ValueError,'dos registros I/Q'):
                compare_records(left,right,correction)
        complex_record=record([1j,2j,3j])
        with self.assertRaises(ValueError):
            compare_records(left,complex_record,ExperimentAlignment())
        with self.assertRaises(ValueError):
            compare_records(left,Signal([0,1,2]),ExperimentAlignment())
        raw=record([1,2,3])
        shifted=record([1,2j,-3])
        # Shift the known quarter-rate carrier back to DC for all samples.
        result=compare_records(raw,shifted,ExperimentAlignment(frequency_shift_hz=-2.))
        np.testing.assert_allclose(result['trace']['error'],0,atol=1e-15)
        self.assertTrue(result['experimental_basis']['unknown_band_after_mixing'])

    def test_rejects_conflicting_metadata_invalid_alignment_and_gain_overflow(self):
        base=record([1.,1.],calibration=4.)
        for kwargs in ({'frequency_reference':'guess'},{'amplitude_reference':'guess'},{'gain':0}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):ExperimentAlignment(**kwargs)
        for document in ([],{'unknown':0}):
            with self.assertRaises(ValueError):ExperimentAlignment.from_document(document)
        self.assertEqual(ExperimentAlignment.from_document({'gain':2.}).gain,2.)
        with self.assertRaises(TypeError):compare_records(base,base,{})
        contradictory=base.copy_with(metadata=dict(base.metadata,amplitude_units='A'))
        with self.assertRaisesRegex(ValueError,r'unidad(?:es)? de amplitud'):
            compare_records(base,contradictory,ExperimentAlignment())
        with self.assertRaises(ValueError):
            compare_records(base,record([1.,1.]),ExperimentAlignment(amplitude_reference='calibrated'))
        with self.assertRaisesRegex(ValueError,'ganancia combinada'):
            compare_records(base,base,ExperimentAlignment(gain=1e308,amplitude_reference='calibrated'))
        with self.assertRaisesRegex(ValueError,'fuera del rango'):
            compare_records(base,record([2.,2.]),ExperimentAlignment(gain=1e308))
        band=record([1.,1.],bandwidth=4.)
        with self.assertRaisesRegex(ValueError,'Nyquist'):
            compare_records(base,band,ExperimentAlignment(frequency_shift_hz=3.))
        huge_left=record([-1e308,-1e308])
        huge_right=record([1e308,1e308])
        result=compare_records(huge_left,huge_right,ExperimentAlignment())
        self.assertEqual(result['trace']['overflow_count'],2)
        self.assertIsNone(result['experimental_basis']['powers']['residual_centered'])

    def test_comparison_public_api_reserves_work_and_recovers_after_rejection(self):
        source=record([1,2,3,4])
        with self.assertRaises(ResourceLimitError):
            compare_records(source,source,ExperimentAlignment(),context=ExecutionContext(max_work_bytes=1))
        pool=ResourcePool(100)
        with self.assertRaises(ResourceLimitError):
            compare_records(source,source,ExperimentAlignment(),context=ExecutionContext(pool=pool))
        cancelled=Event();cancelled.set()
        with self.assertRaises(OperationCancelled):
            compare_records(source,source,ExperimentAlignment(),context=ExecutionContext(cancel=cancelled))
        result=compare_records(source,source,ExperimentAlignment(),context=ExecutionContext(max_work_bytes=8192))
        self.assertEqual(result['metrics']['rms'],0)


class RecordEditingBoundaryTests(TestCase):
    def test_unknown_clock_continuity_and_single_sample_selection(self):
        first=record([1,2],origin=-2,time=None)
        second=record([3,4],origin=0,time=None)
        combined=concatenate_records([first,second])
        self.assertNotIn('time_start_s',combined.metadata)
        np.testing.assert_array_equal(combined.values,[1,2,3,4])
        with self.assertRaisesRegex(ValueError,'contiguos'):
            concatenate_records([first,record([3,4],origin=0,time=.25)])
        normalized=normalize_record(combined)
        selection=select_interval(normalized,1)
        self.assertEqual(selection.origin,-1)
        self.assertEqual(selection.metadata['normalization'],normalized.metadata['normalization'])
        np.testing.assert_array_equal(selection.values,normalized.values[1:])
        for start,stop in ((-1,0),(0,0),(0,5),(0,True)):
            with self.assertRaises(ValueError):select_interval(combined,start,stop)

    def test_complex_manual_edit_relabels_clock_and_drops_real_calibration(self):
        source=record([1.,2.],origin=-2,time=.125,representation='real',calibration=.5)
        edited=source.copy_with(values=[1+1j,2.])
        metadata=relabel_clock(edited,-2,values_changed=True)
        self.assertEqual(metadata['experimental']['representation'],'iq')
        self.assertIsNone(metadata['experimental']['calibrated_watts_per_unit2'])
        self.assertEqual(metadata['time_start_s'],.125)
        remapped=relabel_clock(source,5)
        self.assertEqual(remapped['experimental']['clock']['anchor_index'],5)
        self.assertEqual(remapped['time_start_s'],.125)
        self.assertEqual(remapped['experimental']['calibrated_watts_per_unit2'],.5)

    def test_envelope_clock_units_and_edit_dispatch_reject_implicit_conversion(self):
        source=record([1,2,3,4],origin=-2,time=.25)
        good=record([.5,0,1,2],origin=-2,time=.25,units='1')
        result=envelope_record(source,good)
        np.testing.assert_array_equal(result.values,[.5,0,3,8])
        self.assertEqual(result.metadata['time_start_s'],.25)
        for invalid in (
                good.copy_with(origin=0),record([.5,0,1,2],origin=-2,time=.25,units='A'),
                record([.5,0,1,2],origin=-2,time=.25,fs=16.,units='1'),
                record([.5,0,1,2],origin=-2,time=.5,units='1')):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                envelope_record(source,invalid)
        with self.assertRaises(ValueError):apply_gain(source,-1.)
        with self.assertRaises(FloatingPointError):apply_gain(source,1e308)
        for operation,other,settings in (('wrong',None,{}),('envelope',None,{}),
                                         ('gain',good,{}),('envelope',good,{'gain':3.})):
            with self.assertRaises(ValueError):
                edit_clocked_record(operation,source,other=other,**settings)
        envelope=edit_clocked_record('envelope',source,other=good)
        np.testing.assert_array_equal(envelope.values,result.values)
        appended=edit_clocked_record('concatenate',source,other=source,placement='append')
        np.testing.assert_array_equal(appended.values,np.tile(source.values,2))
        np.testing.assert_array_equal(edit_clocked_record('gain',source,amplitude=2.).values,2*source.values)


class WaveletStudyBoundaryTests(TestCase):
    def test_request_rejects_invalid_modes_levels_threshold_and_reference_mismatch(self):
        for options in ({'mode':'bad'},{'wavelet':'bad'},{'extension':'bad'},{'level':0},
                        {'mode':'denoise','selection':'approximation'},{'detail':0},
                        {'selection':'detail','level':1,'detail':2},{'threshold_mode':'bad'},
                        {'threshold':-1}):
            with self.subTest(options=options),self.assertRaises(ValueError):
                WaveletRequest(**options)
        source=record([1,3,2,6],calibration=1.)
        with self.assertRaises(TypeError):study_wavelet(source,{})
        for reference in (record([1,3,2,6],fs=16.,calibration=1.),
                          record([1,3,2,6],calibration=2.),
                          record([1,3,2,6],representation='real',calibration=1.)):
            with self.assertRaisesRegex(ValueError,'referencia limpia'):
                study_wavelet(source,WaveletRequest(wavelet='haar'),reference=reference)

    def test_haar_approximation_detail_and_selected_denoising_are_mathematically_consistent(self):
        source=record([1,3,2,6],calibration=1.)
        base=dict(wavelet='haar',level=1,extension='periodization')
        detail=study_wavelet(source,WaveletRequest(selection='detail',**base))
        coarse=study_wavelet(source,WaveletRequest(selection='approximation',**base))
        np.testing.assert_allclose(detail.signal.values,[-1,1,-2,2],atol=1e-14)
        np.testing.assert_allclose(coarse.signal.values,[2,2,4,4],atol=1e-14)
        self.assertIsNone(detail.reference_errors)
        threshold=math.sqrt(2)
        cleaned=study_wavelet(source,WaveletRequest(mode='denoise',selection='detail',
                              threshold_mode='soft',threshold=threshold,**base),reference=coarse.signal)
        np.testing.assert_allclose(cleaned.signal.values,[2,2,3,5],atol=1e-14)
        self.assertAlmostEqual(cleaned.reference_errors['output']['rms'],math.sqrt(.5))
        np.testing.assert_array_equal(cleaned.signal.metadata['experimental'],source.metadata['experimental'])

    def test_scale_grid_bounds_and_scientific_units(self):
        for wavelet,low,high,count in (('bad',2,4,2),('morl',2,4,0),('morl',4,2,2),
                                      ('morl',2,2,3),('morl',2,32769,4)):
            with self.assertRaises(ValueError):scalogram_scales(wavelet,low,high,count)
        np.testing.assert_array_equal(scalogram_scales('morl',4,4,1),[4.])
        source=generate_signal(GeneratorPlan('tone',256.,128,frequency_hz=32.))
        surface,db=study_scalogram(source,low=4.,high=16.,count=3)
        np.testing.assert_allclose(surface.frequencies,[64,32,16])
        self.assertEqual(db.shape,(3,128))


class StftBoundaryTests(TestCase):
    def test_frame_angular_and_hz_share_complex_phase_and_density_integral(self):
        n=np.arange(8)
        source=record(np.exp(2j*np.pi*n/4),origin=-4,time=.125)
        transform=analyze_stft(source,4,0,4,'boxcar',boundary='tail')
        angular=stft_frame_signal(transform,0,physical=True)
        hertz=stft_frame_signal(transform,0,physical=True,hz=True)
        np.testing.assert_array_equal(angular.values,hertz.values)
        expected=np.array([sum(source.values[:4]*np.exp(-2j*np.pi*f*(.125+np.arange(4)/8)))/4
                           for f in hertz.axis])
        np.testing.assert_allclose(hertz.values,expected,atol=2e-15)
        density=stft_frame_signal(transform,0,physical=True,hz=True,density=True)
        self.assertAlmostEqual(float(np.sum(density.values.real)*density.step),1.)
        with self.assertRaises(ValueError):stft_frame_signal(transform,0,hz=True,physical=False)
        with self.assertRaises(ValueError):stft_layout(4,length=5)
        with self.assertRaises(ValueError):
            stft_view_data(transform,frequency_unit='bad')
        unclocked=stft_view_data(transform,physical=False,frequency_unit='rad',scale='power')
        np.testing.assert_allclose(unclocked.magnitude.sum(axis=0),[1,1])

    def test_relative_db_and_power_db_have_null_and_peak_conventions(self):
        source=Signal(np.ones(8),metadata={'sample_rate_hz':8.})
        result=spectrogram(source,length=4,overlap=0,nfft=4,window='boxcar',boundary='tail',scale='relative_db')
        self.assertEqual(result.magnitude.max(),0.)
        zeros=spectrogram(source.copy_with(values=np.zeros(8)),length=4,overlap=0,nfft=4,
                          window='boxcar',boundary='tail',scale='relative_db')
        self.assertTrue(np.isneginf(zeros.magnitude).all())
        power=spectrogram(source,length=4,overlap=0,nfft=4,window='boxcar',boundary='tail',
                          scale='power_db',frequency_unit='rad')
        self.assertAlmostEqual(power.magnitude.max(),0.)
