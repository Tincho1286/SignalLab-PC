import sys
import unittest
from unittest.mock import patch
from pathlib import Path
import numpy as np
from scipy.signal import firwin, butter, buttord
sys.path.insert(0,str(Path.cwd()))
from signallab_pc.band_extrema import evaluate, measure
from signallab_pc.filters import Transfer

class BandReport(unittest.TestCase):
    def test_all_bands_and_units_without_remeasuring(self):
        for domain,end,unit in [('digital',np.pi,'rad/muestra'),('analog',np.inf,'rad/s')]:
            for kind,passing,stopping in [('bandpass',1,2),('bandstop',2,1)]:
                spec={'kind':kind,'wp':[.3,.7],'ws':[.2,.8] if kind=='bandpass' else [.4,.6],
                      'pass_lower':[.98]*passing,'pass_upper_bands':[1.02]*passing,'amplitudes':[1.]*passing,'stop_upper':.15}
                metrics={'passing':[dict(minimum=.99,minimum_at=.3,maximum=1.01,maximum_at=.5)]*passing,
                         'stopping':[dict(minimum=.001,minimum_at=.8,maximum=.1,maximum_at=.9)]*stopping,
                         'failed_refinements':0,'scope':'refined'}
                with patch('signallab_pc.band_extrema.measure',return_value=metrics) as measured:
                    accepted,report=evaluate(Transfer([1],[1],domain),spec)
                self.assertTrue(accepted);measured.assert_called_once()
                self.assertEqual(report.count('Mínimo |H| ='),passing+stopping)
                self.assertEqual(report.count('Máximo |H| ='),passing+stopping)
                self.assertIn('Rechazo '+str(stopping),report);self.assertIn('Paso '+str(passing),report)
                self.assertIn(unit,report);self.assertIn('amplitud lineal',report)
                if domain=='analog':self.assertIn('∞',report)

    def test_kaiser_example_reports_the_computed_extrema(self):
        spec={'kind':'lowpass','wp':[.63*np.pi],'ws':[.65*np.pi],'pass_lower':[.98],
              'pass_upper_bands':[1.02],'amplitudes':[1.],'stop_upper':.15}
        system=Transfer(firwin(183,.64,window=('kaiser',2.652339138368929),scale=False),[1],'digital')
        metrics=measure(system,spec['wp'],spec['ws'],spec['kind'])
        accepted,report=evaluate(system,spec)
        self.assertTrue(accepted)
        for band in ('passing','stopping'):
            for key in ('minimum','maximum','minimum_at','maximum_at'):
                self.assertIn(format(metrics[band][0][key],'.12g'),report)
        print(report)

    def test_expanded_iir_plateau_does_not_refine_roundoff_as_physical_ripple(self):
        from scipy.optimize import minimize_scalar
        from mpmath import mp
        from signallab_pc.course_tools import convert_system
        wp,ws=.3*np.pi,.4*np.pi
        order,cut=buttord(wp,ws,-20*np.log10(.95/1.05),-20*np.log10(.01/1.05),analog=True)
        self.assertEqual(order,19)
        b,a=butter(order,cut,analog=True)
        system=convert_system(Transfer(b,a,'analog'),1,'impulse')['systems'][0]
        with patch('signallab_pc.band_extrema.minimize_scalar',wraps=minimize_scalar) as refine:
            metrics=measure(system,[wp],[ws],'lowpass')
        self.assertLess(refine.call_count,100)
        self.assertGreater(metrics['roundoff_filtered_candidates'],0)
        with mp.workdps(65):
            def exact_response(w):
                q=mp.exp(-mp.j*mp.mpf(float(w)))
                evaluate=lambda values:mp.fsum(mp.mpc(complex(v))*q**i for i,v in enumerate(values))
                return float(abs(evaluate(system.b)/evaluate(system.a)))
            for band in ('passing','stopping'):
                row=metrics[band][0]
                for extremum in ('minimum','maximum'):
                    self.assertAlmostEqual(row[extremum],exact_response(row[extremum+'_at']),places=8)
            self.assertAlmostEqual(metrics['passing'][0]['minimum'],exact_response(wp),places=8)
            self.assertAlmostEqual(metrics['stopping'][0]['maximum'],exact_response(ws),places=8)

    def test_conditioned_extrema_still_resolve_a_narrow_physical_resonance(self):
        radius=.997;phi=.37*np.pi
        system=Transfer([1-radius**2],[1,-2*radius*np.cos(phi),radius**2])
        # Minimize the exact squared denominator as a quadratic in cos(w).
        peak=np.arccos((1+radius**2)/(2*radius)*np.cos(phi))
        expected=(1-radius**2)/abs(1-2*radius*np.cos(phi)*np.exp(-1j*peak)+radius**2*np.exp(-2j*peak))
        metrics=measure(system,[.5*np.pi],[.6*np.pi],'lowpass')['passing'][0]
        self.assertAlmostEqual(metrics['maximum_at'],peak,places=7)
        self.assertAlmostEqual(metrics['maximum'],expected,places=8)

if __name__=='__main__':unittest.main()
