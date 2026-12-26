"""Exercise the installer transaction on disk. Only link primitives are modeled on Windows."""
import os
from pathlib import Path
import sys
from unittest.mock import patch

if __package__:
    from . import linux_installation_contract as native
else:
    import linux_installation_contract as native
from signallab_pc import linux_installation as installer
from signallab_pc.update_manifest import UpdateError


def model_links(case):
    # No Windows developer mode or elevation required. Paths outside the temporary
    # fixture always use the native implementation. Atomic replace stays real.
    base = case.base
    is_link, resolve, readlink = Path.is_symlink, Path.resolve, os.readlink
    targets = {}

    def link(path, target):
        case.assertTrue(path.is_relative_to(base))
        key = ('fixture-link-%d' % len(targets)).encode()
        targets[key] = str(target)
        with path.open('xb') as file:
            file.write(key)

    def target(path):
        if path.is_relative_to(base) and path.is_file() and path.stat().st_size < 64:
            return targets.get(path.read_bytes())

    def read(path):
        value = target(Path(path))
        return value if value is not None else readlink(path)

    def resolved(path, strict=False):
        if path.is_relative_to(base):
            for part in (path,*path.parents):
                value = target(part)
                if value is not None:
                    return resolved(part.parent / value / path.relative_to(part), strict)
        return resolve(path, strict=strict)

    class FileOps:
        name = 'posix'
        readlink = staticmethod(read)
        def __getattr__(self, name):
            return getattr(os,name)

    case.enterContext(patch.object(installer, 'os', FileOps()))
    case.enterContext(patch.object(Path,'symlink_to',link))
    case.enterContext(patch.object(Path,'is_symlink',lambda p: target(p) is not None or is_link(p)))
    case.enterContext(patch.object(Path,'resolve',resolved))


class UpgradeTransaction(native.LinuxInstallationContracts):
    def setUp(self):
        super().setUp()
        if os.name == 'nt':
            model_links(self)
        self.desktop = self.data / 'applications/org.signallab.PC.desktop'
        self.launcher = self.home / '.local/bin/signallab-pc'

    def remove(self):
        installer.uninstall(self.root, home=self.home, data_home=self.data)

    def test_rc_order_repair_promotion_and_repeat_uninstall(self):
        preview = self.put('2.9.10')
        rc = self.put('3.0.0-rc.1')
        self.assertEqual((self.root/'previous').resolve(),preview.parent)
        self.assertEqual(self.launcher.resolve(),rc)
        first = self.put('3.0.0-rc.9')
        last = self.put('3.0.0-rc.10')
        self.assertEqual(self.put('3.0.0-rc.10'),last)
        with self.assertRaises(UpdateError):
            self.put('3.0.0-rc.9')
        final = self.put('3.0.0')
        self.assertFalse(first.exists())
        self.assertEqual((self.root/'previous').resolve(),last.parent)
        self.assertEqual(self.launcher.resolve(),final)
        self.remove()
        self.remove()
        self.assertFalse(self.root.exists())
        self.assertTrue(self.settings.exists())

    def test_first_activation_failure_removes_only_new_files_then_retries(self):
        def fail(*_):
            raise OSError('activation')
        for preexisting in (False,True):
            if preexisting:
                self.root.mkdir(parents=True)
            with self.assertRaisesRegex(OSError,'activation'):
                self.put('3.0.0-rc.1',activate=fail)
            self.assertEqual(self.root.exists(),preexisting)
            self.assertFalse(self.desktop.exists())
            self.assertFalse(self.launcher.is_symlink())
        self.assertTrue(self.put('3.0.0-rc.1').is_file())

    def test_repair_rejects_changed_support_files(self):
        active = self.put('3.0.0-rc.1')
        (active.parent/'LICENSE').write_text('other')
        with self.assertRaises(UpdateError):
            self.put('3.0.0-rc.1')
        self.assertEqual(self.launcher.resolve(),active)
        self.assertEqual((active.parent/'LICENSE').read_text(),'other')

    def test_foreign_files_survive_conflicting_registration(self):
        for path in (self.desktop,self.launcher):
            path.parent.mkdir(parents=True,exist_ok=True)
            other = 'X-SignalLab-Managed=true\nExec="/other/SignalLab-PC"\n'
            path.write_text(other)
            with self.assertRaises(UpdateError):
                self.put('2.9.9')
            self.assertEqual(path.read_text(),other)
            self.assertFalse(self.root.exists())
            path.unlink()

    def test_non_link_backup_never_overwritten(self):
        active = self.put('2.9.9')
        backup = self.root/'previous'
        backup.write_text('saved')
        with self.assertRaises(UpdateError):
            self.put('3.0.0-rc.1')
        self.assertEqual(backup.read_text(),'saved')
        self.assertEqual(self.launcher.resolve(),active)

    def test_mismatched_receipt_preserved_during_cleanup(self):
        active = self.put('2.9.9')
        other = active.parent.parent/'3.0.0-rc.1-0123456789ab'
        other.mkdir()
        (other/installer.MARKER).write_bytes((active.parent/installer.MARKER).read_bytes())
        self.put('3.0.0')
        self.remove()
        self.assertTrue((other/installer.MARKER).is_file())

    def test_source_and_destination_validation(self):
        for payload in (None,b'not an executable'):
            if payload:
                (self.source/'SignalLab-PC').write_bytes(payload)
            with self.assertRaises(UpdateError):
                installer.install(self.source,self.root,'2.9.9',home=self.home,data_home=self.data)
        for folder in (self.home,self.base,self.home/'inside'):
            with self.assertRaises(UpdateError):
                installer.install(self.home,folder,'2.9.9',home=self.home,data_home=self.data)
        (self.source/installer.MARKER).write_text('{}')
        with self.assertRaises(UpdateError):
            self.put('2.9.9')
        self.assertFalse(self.root.exists())

    def test_desktop_quotes_and_unusable_paths(self):
        self.assertEqual(installer._entry_path('a 10% $test'),'"a 10%% \\$test"')
        with self.assertRaises(UpdateError):
            installer._entry_path('a\nb')

    def test_second_failure_during_rollback_does_not_skip_receipt(self):
        active = self.put('2.9.9')
        original = installer.atomic_text
        def write(path,text):
            if path == self.desktop and not (self.root/'previous').is_symlink():
                if attempts:
                    raise OSError('desktop rollback')
                attempts.append(path)
            original(path,text)
        attempts = []
        def fail(*_):
            raise OSError('activation')
        with patch.object(installer,'atomic_text',write), self.assertRaisesRegex(OSError,'desktop rollback'):
            self.put('3.0.0-rc.1',activate=fail)
        self.assertEqual(installer.read_receipt(self.root)['version'],'2.9.9')
        self.assertEqual(self.launcher.resolve(),active)
        self.assertFalse((self.root/'previous').is_symlink())
        self.assertEqual(list((self.root/'versions').iterdir()),[active.parent])

    def test_registration_write_failure_and_recovery(self):
        original = installer.atomic_text
        def write(path,text):
            if path == self.desktop:
                raise OSError('desktop full')
            original(path,text)
        with patch.object(installer,'atomic_text',write), self.assertRaisesRegex(OSError,'desktop full'):
            self.put('3.0.0-rc.1')
        self.assertFalse(self.launcher.is_symlink())
        self.assertFalse(self.root.exists())
        self.assertTrue(self.put('3.0.0-rc.1').exists())
        with patch.object(installer,'atomic_text',write), self.assertRaisesRegex(OSError,'desktop full'):
            self.put('3.0.0-rc.2')
        self.assertEqual(installer.read_receipt(self.root)['version'],'3.0.0-rc.1')

    def test_runtime_inventory_missing_extra_and_linked(self):
        from signallab_pc.driver_runtime import sdr_runtime_python
        runtime = sdr_runtime_python(self.source/'sdr-runtime')
        runtime.parent.mkdir(parents=True)
        runtime.write_bytes(b'interpreter')
        active = self.put('3.0.0')
        installed = active.parent/runtime.relative_to(self.source)
        if sys.platform == 'linux':
            self.assertTrue(os.access(installed,os.X_OK))
        installed.unlink()
        with self.assertRaises(UpdateError):
            self.put('3.0.0')
        installed.symlink_to(runtime)
        with self.assertRaises(UpdateError):
            self.put('3.0.0')
        installed.unlink()
        installed.write_bytes(runtime.read_bytes())
        (active.parent/'foreign').write_bytes(b'other')
        with self.assertRaises(UpdateError):
            self.put('3.0.0')

    def test_uninstall_preserves_unrelated_shortcuts_and_notes(self):
        self.put('2.9.9')
        self.launcher.unlink()
        self.desktop.write_text('X-SignalLab-Managed=true\nExec="/other"')
        (self.root/'versions'/'notes').write_text('user')
        self.remove()
        self.assertTrue(self.desktop.is_file())
        self.assertEqual((self.root/'versions'/'notes').read_text(),'user')

    def test_xdg_default_and_wrong_platform(self):
        # Restoring the entire native environment can drop empty Git settings on Windows.
        with patch.object(os,'environ',dict(os.environ,XDG_DATA_HOME=str(self.data))):
            self.assertEqual(installer.default_root(),self.root)
        self.root.mkdir(parents=True)
        import json
        row = installer.receipt('3.0.0','windows-x86_64','windows-user-v1')
        (self.root/installer.MARKER).write_text(json.dumps(row))
        with self.assertRaises(UpdateError):
            self.put('3.0.0')

    def test_version_storage_link_rejected_before_unregistering(self):
        self.put('3.0.0')
        versions = self.root/'versions'
        stored = self.root/'preserved'
        versions.rename(stored)
        versions.symlink_to(stored)
        with self.assertRaises(UpdateError):
            self.remove()
        self.assertTrue(self.launcher.is_symlink())
        self.assertTrue(self.desktop.is_file())
        (self.root/'current').unlink()
        with self.assertRaises(UpdateError):
            self.put('3.0.0')
        self.assertTrue(any(stored.iterdir()))

    def test_existing_regular_current_untouched(self):
        self.put('3.0.0')
        active = self.root/'current'
        active.unlink()
        active.write_text('private')
        with self.assertRaises(UpdateError):
            self.put('3.0.0')
        self.assertEqual(active.read_text(),'private')

    def test_incomplete_install_without_shortcuts_can_be_removed(self):
        self.put('3.0.0')
        self.desktop.unlink()
        (self.root/'versions').rename(self.root/'archived')
        self.remove()
        self.assertFalse(self.launcher.is_symlink())
        self.assertTrue((self.root/'archived').is_dir())

    def test_refuse_non_posix_and_over_budget_before_staging(self):
        from types import SimpleNamespace
        with patch.object(installer,'os',SimpleNamespace(name='nt')), self.assertRaisesRegex(UpdateError,'Linux'):
            self.put('3.0.0')
        for limit in ('MAX_BYTES','MAX_FILES'):
            with patch.object(installer,limit,2), self.assertRaisesRegex(UpdateError,'supera'):
                self.put('3.0.0')
            self.assertFalse(self.root.exists())

    def test_unavailable_link_service_leaves_no_partial_registration(self):
        with patch.object(installer,'atomic_link',side_effect=OSError('links')), self.assertRaisesRegex(OSError,'links'):
            self.put('3.0.0')
        self.assertFalse(self.root.exists())
        self.assertFalse(self.desktop.exists())
        self.assertFalse(self.launcher.is_symlink())
