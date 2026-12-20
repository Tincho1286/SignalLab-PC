from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from signallab_pc.resources import _linux_memory_headroom, ensure_working_set, ResourceLimitError


class ResourceEnvelopeTests(unittest.TestCase):
    def test_diagnostic_distinguishes_available_memory_from_admission_budget(self):
        mib=1024**2
        with self.assertRaises(ResourceLimitError) as caught:
            ensure_working_set(4800,bytes_per_sample=mib,live_arrays=1,available_bytes=12000*mib)
        message=str(caught.exception)
        for amount in ('4 800,0 MiB','4 200,0 MiB','35 %','12 000,0 MiB'):
            self.assertIn(amount,message)
        with self.assertRaisesRegex(ResourceLimitError,'1 048 577 bytes.*1 048 576 bytes'):
            ensure_working_set(mib+1,bytes_per_sample=1,live_arrays=1,
                               fraction_of_available=.25,available_bytes=4*mib)

    def test_shared_budget_reports_competition_and_recovers(self):
        from signallab_pc.execution import ResourcePool
        pool=ResourcePool(80)
        with pool.reserve(50):
            with self.assertRaisesRegex(ResourceLimitError,'40 bytes.*30 bytes.*Esperá'):
                with pool.reserve(40):
                    self.fail('Unexpected admission')
        with pool.reserve(80):
            with self.assertRaisesRegex(ResourceLimitError,'81 bytes.*0 bytes.*Reducí'):
                with pool.reserve(81):
                    self.fail('Unexpected admission')

    def test_cgroup_admission_respects_shared_ancestor_headroom(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cgroup = root/'process.cgroup'
            cgroup.write_text('0::/group/worker\n', encoding='utf-8')
            hierarchy = root/'mounted'
            group = hierarchy/'group'
            leaf = group/'worker'
            leaf.mkdir(parents=True)
            for path, cap, used in ((hierarchy, 'max', 500), (group, 1000, 950), (leaf, 400, 120)):
                (path/'memory.max').write_text(str(cap), encoding='ascii')
                (path/'memory.current').write_text(str(used), encoding='ascii')
            measured = _linux_memory_headroom(cgroup, hierarchy)
            self.assertEqual(measured, 50)
            self.assertEqual(ensure_working_set(17, bytes_per_sample=1, live_arrays=1,
                                                available_bytes=measured), 17)
            with self.assertRaises(ResourceLimitError):
                ensure_working_set(18, bytes_per_sample=1, live_arrays=1, available_bytes=measured)
            (group/'memory.current').write_text('1100', encoding='ascii')
            self.assertEqual(_linux_memory_headroom(cgroup, hierarchy), 0)
