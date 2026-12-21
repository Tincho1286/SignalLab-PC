"""Exercise the actual program entry point before building a frozen package."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from signallab_pc import __version__
from tools.diagnostic_contract import REQUIRED_CHECKS, validate_diagnostic


class ApplicationDiagnostic(unittest.TestCase):
    def diagnostic(self, *args, status):
        with TemporaryDirectory() as directory:
            output = Path(directory) / 'diagnóstico.json'
            env = os.environ | {'QT_QPA_PLATFORM':'offscreen', 'MPLCONFIGDIR':directory,
                                'OPENBLAS_NUM_THREADS':'1', 'OMP_NUM_THREADS':'1'}
            process = subprocess.run([sys.executable, '-B', '-X', 'utf8', *args, '--self-check', str(output)],
                                     env=env, cwd=Path(__file__).resolve().parents[1], timeout=240,
                                     capture_output=True, encoding='utf-8', errors='replace')
            self.assertTrue(output.exists(), process.stderr[-2000:])
            proof = json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(process.returncode, status, proof.get('error', process.stderr[-2000:]))
            self.assertEqual(proof['version'], __version__)
            return proof

    def test_source_desktop_science_and_storage(self):
        proof = self.diagnostic('-m', 'signallab_pc', status=0)
        validate_diagnostic(proof, frozen=False)
        self.assertEqual(proof['runtime']['python'], sys.version.split()[0])
        self.assertTrue(proof['runtime']['qt'])
        self.assertNotIn('error', proof)
        with self.assertRaises(ValueError):
            validate_diagnostic(proof)

    def test_optimized_interpreter_rejects_incorrect_integral(self):
        proof = self.diagnostic('-O', '-c',
            'import sympy; from signallab_pc.__main__ import main; '
            'sympy.integrate=lambda *args: 42; raise SystemExit(main())', status=1)
        self.assertIs(proof['ok'], False)
        self.assertIn('integral exacta', proof['error'])
        self.assertIs(proof['checks']['fft_roundtrip'], True)
        self.assertNotIn('symbolic_runtime', proof['checks'])

    def test_incomplete_or_misleading_portable_reports(self):
        proof = dict(ok=True, frozen=True, checks=dict.fromkeys(REQUIRED_CHECKS, True))
        validate_diagnostic(proof)
        with self.assertRaisesRegex(ValueError, 'packaged_sdr_runtime'):
            validate_diagnostic(proof, require_sdr=True)
        proof['checks']['packaged_sdr_runtime'] = True
        validate_diagnostic(proof, require_sdr=True)
        del proof['checks']['packaged_cas_session']
        with self.assertRaisesRegex(ValueError, 'packaged_cas_session'):
            validate_diagnostic(proof)
        proof['checks']['packaged_cas_session'] = 'false'
        with self.assertRaisesRegex(ValueError, 'packaged_cas_session'):
            validate_diagnostic(proof)
        with self.assertRaises(ValueError):
            validate_diagnostic(dict(ok=True, frozen=True, checks=[]))
