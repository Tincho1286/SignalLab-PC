"""Check that the function inventory requires calls in both the parent and a worker."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from function_probe.function_inventory import report


class FunctionCoverageTests(unittest.TestCase):
    def test_parent_and_worker_distinguish_functions_on_the_same_line(self):
        probe = Path(__file__).resolve().parents[1] / 'tools' / 'function_probe'
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            package = root / 'example'
            package.mkdir()
            observations = root / 'observations'
            observations.mkdir()
            (package / 'functions.py').write_text(
                'def outer():\n'
                '    a, b = (lambda: 7), (lambda: 8)\n'
                '    return a()\n'
                'def worker():\n'
                '    yield 15\n'
                'def inactive():\n'
                '    yield 20\n', encoding='utf-8')
            env = os.environ | {
                'PYTHONPATH': os.pathsep.join((str(probe), str(root))),
                'SIGNALLAB_FUNCTION_PACKAGE': str(package),
                'SIGNALLAB_FUNCTION_OBSERVATIONS': str(observations),
            }
            source = (
                'import subprocess, sys\n'
                'assert sys.monitoring.get_tool(4) == "SignalLab function coverage"\n'
                'from example.functions import inactive, outer\n'
                'assert outer() == 7\n'
                'unused = inactive()\n'
                'subprocess.run([sys.executable, "-B", "-c", '
                '"import sys; assert sys.monitoring.get_tool(4); '
                'from example.functions import worker; assert list(worker()) == [15]"], check=True)\n'
            )
            subprocess.run([sys.executable, '-B', '-c', source], env=env, check=True, timeout=15)
            result = report(package, observations)
            self.assertEqual(result['processes'], 2)
            self.assertEqual(result['totals'], {'total': 5, 'covered': 3})
            missing = result['files']['functions.py']['missing']
            self.assertEqual([item.rsplit(':', 2)[0] for item in missing],
                             ['inactive', 'outer.<locals>.<lambda>'])
