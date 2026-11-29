"""Keep the Preview UX checks attached to discovered and packaged evidence."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.check_quality_gate_06 import UX_TESTS, ux_checks


class PreviewUXGateTests(unittest.TestCase):
    def test_missing_or_failed_regression_and_package_checks_are_rejected(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            records = [{'id': test, 'passed': True} for test in UX_TESTS]
            report = root / 'integral-checks.json'
            package = {'packaged_contextual_help_and_examples': True}

            def evaluate(rows):
                report.write_text(json.dumps({'passed': True, 'records': rows}), encoding='utf-8')
                return ux_checks([root], package)

            self.assertTrue(all(evaluate(records).values()))
            self.assertFalse(evaluate(records[:-1])['ux_integral_regressions'])
            self.assertFalse(evaluate([*records[:-1], {**records[-1], 'passed': False}])['ux_integral_regressions'])
            package.clear()
            self.assertFalse(evaluate(records)['packaged_contextual_help_and_examples'])
