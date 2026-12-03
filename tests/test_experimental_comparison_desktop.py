"""Open the standard comparison dialog and retain the reusable study."""

from unittest.mock import patch

import numpy as np

from signallab_pc.comparison_application import comparison_request
from signallab_pc.result_comparison import ComparisonDialog
from test_desktop_session import DesktopSessionFixture
from test_experimental_comparison import records


class ExperimentalComparisonDesktopTests(DesktopSessionFixture):
    def test_covarying_units_require_an_explicit_calibrated_basis(self):
        window=self.window()
        a,b,expected=records()
        left,right=window.project.add(a),window.project.add(b)
        dialog=ComparisonDialog(window)
        self.addCleanup(dialog.close)
        dialog.refresh()
        dialog.a.setCurrentIndex(dialog.a.findData(left))
        dialog.alignment.setCurrentIndex(dialog.alignment.findData('experimental'))
        self.assertEqual(dialog.b.count(),0)
        dialog.amplitude_reference.setCurrentIndex(dialog.amplitude_reference.findData('calibrated'))
        self.assertEqual(dialog.b.currentData(),right)
        dialog.frequency_reference.setCurrentIndex(dialog.frequency_reference.findData('center'))
        for key,value in (('time_shift_s','-.125'),('clock_ppm','24000'),('frequency_shift_hz','-16'),('phase_rad','.4')):
            dialog.corrections[key].setText(value)
        with patch('signallab_pc.runtime_diagnostics.report_error') as error:
            dialog.calculate()
            self.wait_for_calculation(window)
        self.assertFalse(error.called, error.call_args)
        self.assertIsNotNone(dialog.data)
        np.testing.assert_allclose(dialog.data['trace']['error'],expected,atol=8e-14)
        self.assertIn('Fs corregida',dialog.report.toPlainText())
        self.assertIn('(√W)',dialog.figure.axes[0].get_ylabel())
        result=next(row for row in window.project.headers('calculation') if row['parents']==[left,right])
        self.assertEqual(comparison_request(window.project,result['id']).experiment.clock_ppm,24000.)
