"""Update trust boundary: independent signatures, hostile metadata and handoff."""
import base64
from datetime import datetime, timezone, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import ssl
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from signallab_pc.update_manifest import (verify_manifest, UpdateError, FEED_URL,
    FILENAMES, REPOSITORY, version_tuple, timestamp)
from signallab_pc.update_download import download, Cancelled, fetch_release
from signallab_pc import update_tls
from signallab_pc.installations import installed, receipt, MARKER, start_update


class Response(io.BytesIO):
    def __init__(self, data, url=FEED_URL, length=None):
        super().__init__(data); self.url = url; self.headers = {} if length is None else {'Content-Length': str(length)}

    def geturl(self):
        return self.url


class UpdateContracts(unittest.TestCase):
    def test_replaced_installation_invalidates_the_prepared_update(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            exe = root/'SignalLab-PC.exe'
            exe.write_bytes(b'current')
            marker = root/MARKER
            target = 'windows-x86_64'
            for version in ('1.8.0', '1.9.0'):
                marker.write_text(json.dumps(receipt(version, target, 'windows-user-v1')), encoding='utf8')
                if version == '1.8.0':
                    original = installed(executable=exe, frozen=True)
            asset = self.release().assets[target]
            path = root/asset.name
            path.write_bytes(self.data)
            launch = Mock()
            with self.assertRaisesRegex(UpdateError, 'cambió'):
                start_update(asset, path, original, launch=launch)
            launch.assert_not_called()

    def test_linux_handoff_requires_the_active_receipt_and_uses_the_same_installation(self):
        from signallab_pc import installations

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            version = root/'versions'/'1.9.0'
            version.mkdir(parents=True)
            exe = version/'SignalLab-PC'
            exe.write_bytes(b'installed')
            target = 'linux-x86_64'
            row = receipt('1.9.0', target, 'linux-user-v1')
            for path in (root, version):
                (path/MARKER).write_text(json.dumps(row), encoding='utf8')
            self.assertIsNone(installed(executable=exe, frozen=True))
            with patch.object(Path, 'resolve', autospec=True, side_effect=lambda p: (
                    version if p == root/'current' else exe if p == root/'current'/'SignalLab-PC' else p)):
                context = installed(executable=exe, frozen=True)
                self.assertEqual(context.root, root)
                asset = self.release().assets[target]
                installer = root/asset.name
                installer.write_bytes(self.data)
                launch = Mock()
                start_update(asset, installer, context, launch=launch)
                command = launch.call_args.args[0]
                self.assertEqual(command[:2], ['/bin/sh', str(installer)])
                self.assertEqual(command[-2:], ['--target', str(root)])
                self.assertTrue(launch.call_args.kwargs['start_new_session'])
            for field, value in (('schema', 0), ('install_id', ''), ('application', None)):
                (version/MARKER).write_text(json.dumps(row | {field: value}), encoding='utf8')
                self.assertIsNone(installed(executable=exe, frozen=True))
            with patch.object(installations.platform, 'machine', return_value='aarch64'):
                self.assertIsNone(installations.platform_tag())

    def test_invalid_metadata_and_stalled_transfers_fail_before_handoff(self):
        from signallab_pc import update_manifest, update_download
        from urllib.error import URLError

        for signature in ('invalid!', 'AA=='):
            envelope = json.loads(self.encoded())
            envelope['signature'] = signature
            with self.assertRaises(UpdateError):
                verify_manifest(json.dumps(envelope).encode(), key=self.public, now=self.now)
        for row in (self.payload | {'extra': 1}, self.payload | {'assets': {'windows-x86_64': {}}}):
            with self.assertRaises(UpdateError):
                verify_manifest(self.encoded(row), key=self.public, now=self.now)
        with self.assertRaises(UpdateError):
            timestamp('2026-02-30T00:00:00Z')
        with patch.object(update_manifest, 'strict_json', return_value={'algorithm': 'other'}):
            with self.assertRaises(UpdateError):
                update_manifest.public_key()
        with self.assertRaises(UpdateError):
            fetch_release(channel='invalid')
        with self.assertRaises(UpdateError):
            update_download.check_url('https://github.com:99999/file')
        with patch.object(update_download, 'MAX_MANIFEST', 1), self.assertRaisesRegex(UpdateError, 'tamaño'):
            fetch_release(opener=lambda url: Response(self.encoded(), url))
        with patch.object(update_download.time, 'monotonic', side_effect=[0, 61]):
            with self.assertRaisesRegex(UpdateError, 'tardó demasiado'):
                fetch_release(opener=lambda url: Response(self.encoded(), url))
        with tempfile.TemporaryDirectory() as folder:
            asset = self.release().assets['windows-x86_64']
            with patch.object(update_download.time, 'monotonic', side_effect=[0, 1801]):
                with self.assertRaisesRegex(UpdateError, 'tardó demasiado'):
                    download(asset, folder, opener=lambda url: Response(self.data, url))
            for error in (URLError('offline'), ssl.SSLCertVerificationError('invalid')):
                with self.assertRaises(UpdateError):
                    download(asset, folder, opener=Mock(side_effect=error))
            self.assertFalse(list(Path(folder).iterdir()))

    def test_linux_headless_installer_waits_for_exit_and_validates_arguments(self):
        from contextlib import redirect_stdout, redirect_stderr
        from signallab_pc import linux_installer_ui as ui
        from signallab_pc import __version__

        with patch.object(ui, 'default_root', return_value=Path('target')), \
                patch.object(ui, 'install', return_value='ok') as install, \
                patch.object(ui, 'uninstall') as uninstall, \
                patch.object(ui, 'sys', platform='linux'), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                ui.main(['--headless'])
            install.assert_not_called()
            self.assertEqual(ui.main(['--headless', '--source', 'bundle']), 0)
            install.assert_called_once_with(Path('bundle'), Path('target'), __version__)
            self.assertEqual(ui.main(['--headless', '--uninstall']), 0)
            uninstall.assert_called_once_with(Path('target'))
        for pid in (1, ui.os.getpid()):
            with self.assertRaises(ui.UpdateError):
                ui.wait_for_parent(pid)
        with patch.object(ui.os, 'kill', side_effect=[None, ProcessLookupError]), \
                patch.object(ui.time, 'sleep') as sleep:
            ui.wait_for_parent(999999)
            sleep.assert_called_once_with(.2)
        with patch.object(ui.os, 'kill', side_effect=PermissionError), self.assertRaises(ui.UpdateError):
            ui.wait_for_parent(999999)
        with patch.object(ui.time, 'monotonic', side_effect=[0, 121]), self.assertRaises(ui.UpdateError):
            ui.wait_for_parent(999999)

    def setUp(self):
        self.key = Ed25519PrivateKey.generate(); self.public = self.key.public_key().public_bytes_raw()
        self.now = datetime(2026, 11, 7, 12, 0, tzinfo=timezone.utc); self.data = b'installer fixture\x00\x01'
        self.payload = dict(schema=1, channel='stable', version='2.0.0',
            published_at=self.now.isoformat().replace('+00:00', 'Z'),
            expires_at=(self.now + timedelta(days=30)).isoformat().replace('+00:00', 'Z'),
            notes='Nueva versión estable.', assets={})
        for target, template in FILENAMES.items():
            name = template.format(version='2.0.0')
            self.payload['assets'][target] = dict(name=name,
                url=f'https://github.com/{REPOSITORY}/releases/download/v2.0.0/{name}',
                size=len(self.data), sha256=hashlib.sha256(self.data).hexdigest())

    def encoded(self, payload=None):
        raw = json.dumps(payload or self.payload, separators=(',', ':')).encode()
        return json.dumps(dict(payload=base64.b64encode(raw).decode(),
            signature=base64.b64encode(self.key.sign(raw)).decode())).encode()

    def release(self):
        return verify_manifest(self.encoded(), key=self.public, now=self.now)

    def test_verified_release_preserves_platforms_version_and_notes(self):
        release = self.release()
        self.assertTrue(release.newer_than('1.9.99')); self.assertFalse(release.newer_than('2.0.0'))
        self.assertFalse(release.newer_than('2.0.1')); self.assertEqual(set(release.assets), set(FILENAMES))
        self.assertEqual(release.notes, self.payload['notes'])

    def test_linux_https_context_uses_host_bundle_and_honors_explicit_overrides(self):
        with tempfile.TemporaryDirectory() as folder:
            bundle = Path(folder) / 'tls-ca-bundle.pem'
            bundle.touch()
            paths = (Path(folder) / 'missing', bundle)
            with (patch.object(update_tls.sys, 'platform', 'linux'),
                  patch.object(update_tls, 'LINUX_CA_BUNDLES', paths),
                  patch.object(update_tls.os, 'environ', {}),
                  patch.object(ssl, 'create_default_context') as default):
                update_tls.https_handler()
                default.assert_called_once_with(cafile=bundle)
                for override in ('SSL_CERT_FILE', 'SSL_CERT_DIR'):
                    default.reset_mock()
                    with patch.dict(os.environ, {override: str(bundle)}):
                        update_tls.https_handler()
                    default.assert_called_once_with(cafile=None)

    def test_tls_failure_is_reported_distinctly_and_does_not_retry_without_verification(self):
        from urllib.error import URLError

        opener = Mock(side_effect=URLError(ssl.SSLCertVerificationError('No trusted issuer')))
        with self.assertRaisesRegex(UpdateError, 'certificado de GitHub'):
            fetch_release(opener=opener)
        opener.assert_called_once_with(FEED_URL)

    def test_changed_bytes_wrong_key_and_unsigned_payload_cannot_be_used(self):
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        for value, key in [(self.encoded().replace(b'payload', b'payloaD'), self.public),
                           (self.encoded(), other), (json.dumps(self.payload).encode(), self.public)]:
            with self.subTest(value=value[:20]):
                with self.assertRaises(UpdateError): verify_manifest(value, key=key, now=self.now)
        envelope = json.loads(self.encoded()); raw = base64.b64decode(envelope['payload']).replace(b'2.0.0', b'9.0.0')
        envelope['payload'] = base64.b64encode(raw).decode()
        with self.assertRaises(UpdateError): verify_manifest(json.dumps(envelope).encode(), key=self.public, now=self.now)

    def test_even_signed_malformed_metadata_is_rejected(self):
        mutations = [('schema', True), ('channel', 'preview'), ('version', '../2.0.0'), ('version', '2.0.0-preview'),
                     ('published_at', '2026-11-07Z'), ('expires_at', '2025-01-01T00:00:00Z'),
                     ('expires_at', '2030-01-01T00:00:00Z'), ('notes', {}), ('assets', {})]
        for field, value in mutations:
            with self.subTest(field=field, value=value):
                row = json.loads(json.dumps(self.payload)); row[field] = value
                with self.assertRaises(UpdateError): verify_manifest(self.encoded(row), key=self.public, now=self.now)
        for field, value in [('url', 'https://evil.example/update.exe'), ('name', '../setup.exe'),
                             ('size', True), ('size', 2**40), ('sha256', 'f' * 63)]:
            with self.subTest(field=field):
                row = json.loads(json.dumps(self.payload)); row['assets']['windows-x86_64'][field] = value
                with self.assertRaises(UpdateError): verify_manifest(self.encoded(row), key=self.public, now=self.now)

    def test_expired_future_and_duplicate_fields_fail_closed(self):
        for now in (self.now - timedelta(hours=1), self.now + timedelta(days=31)):
            with self.assertRaises(UpdateError): verify_manifest(self.encoded(), key=self.public, now=now)
        data = self.encoded(); duplicate = data[:-1] + b',"signature":"duplicate"}'
        with self.assertRaises(UpdateError): verify_manifest(duplicate, key=self.public, now=self.now)
        for value in ('1.2', '1.2.-1', '01.2.3', '1.2.65536', '9' * 5000 + '.0.0'):
            with self.assertRaises(UpdateError): version_tuple(value)
        with self.assertRaises(UpdateError): timestamp('2026-11-07Z')

    def test_download_checks_size_hash_and_redirect_before_handoff(self):
        asset = self.release().assets['windows-x86_64']
        with tempfile.TemporaryDirectory() as folder:
            path = download(asset, folder, opener=lambda url: Response(self.data, url, len(self.data)))
            self.assertEqual(path.read_bytes(), self.data)
            for data, final, length in [(self.data + b'x', asset.url, None), (self.data[:-1], asset.url, None),
                    (b'x' * len(self.data), asset.url, None), (self.data, 'http://github.com/a', None),
                    (self.data, 'https://evil.example/a', None), (self.data, asset.url, 1)]:
                with self.subTest(final=final, length=length):
                    before = set(Path(folder).iterdir())
                    with self.assertRaises(UpdateError): download(asset, folder, opener=lambda url: Response(data, final, length))
                    self.assertEqual(set(Path(folder).iterdir()), before)

    def test_cancelled_download_is_removed_and_no_installer_is_started(self):
        asset = self.release().assets['windows-x86_64']; cancel = Event()
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(Cancelled):
                download(asset, folder, cancel=cancel, progress=lambda *_: cancel.set(), opener=lambda url: Response(self.data, url))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_slow_chunked_transfers_cancel_before_consuming_the_entire_file(self):
        cancel = Event()
        class WireChunks(Response):
            consumed = 0
            def read1(self, size):
                block = super().read(min(size, 1)); self.consumed += len(block)
                return block
        asset = self.release().assets['windows-x86_64']; stream = WireChunks(self.data, asset.url)
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(Cancelled):
                download(asset,folder,cancel=cancel,progress=lambda *_:cancel.set(),opener=lambda url:stream)
            self.assertLess(stream.consumed,len(self.data));self.assertEqual(list(Path(folder).iterdir()),[])
        stream = WireChunks(self.encoded()); cancel.clear()
        original = stream.read1
        def cancel_after_chunk(size):
            result=original(size);cancel.set();return result
        stream.read1=cancel_after_chunk
        with self.assertRaises(Cancelled):fetch_release(cancel=cancel,opener=lambda url:stream,key=self.public,now=self.now)
        self.assertEqual(stream.consumed,1)

    def test_tampering_between_download_and_installation_is_detected(self):
        asset = self.release().assets['windows-x86_64']
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); exe = root / 'SignalLab-PC.exe'; exe.write_bytes(b'current')
            (root / MARKER).write_text(json.dumps(receipt('1.7.0', 'windows-x86_64', 'windows-user-v1')))
            context = installed(executable=exe, frozen=True); self.assertIsNotNone(context)
            candidate = root / asset.name; candidate.write_bytes(b'x' * len(self.data)); launch = Mock()
            with self.assertRaises(UpdateError): start_update(asset, candidate, context, launch=launch)
            launch.assert_not_called()
            candidate.write_bytes(self.data); start_update(asset, candidate, context, launch=launch)
            self.assertEqual(launch.call_args.args[0][0], str(candidate))
            self.assertIn('/DIR=' + str(root.resolve()), launch.call_args.args[0])
            self.assertFalse(launch.call_args.kwargs.get('shell', False))

    def test_portable_and_downgrade_do_not_start_an_installer(self):
        asset = self.release().assets['windows-x86_64']; launch = Mock()
        self.assertIsNone(installed(frozen=False))
        with self.assertRaises(UpdateError): start_update(asset, 'unused', None, launch=launch)
        from signallab_pc.installations import Installation
        for version in ('2.0.0', '2.0.1'):
            context = Installation(Path('unused'), 'windows-x86_64', version, Path('unused'))
            with self.assertRaises(UpdateError): start_update(asset, 'unused', context, launch=launch)
        launch.assert_not_called()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);exe=root/'SignalLab-PC.exe';exe.write_bytes(b'current')
            marker=root/MARKER;marker.write_text(json.dumps(receipt('1.0.0','windows-x86_64','windows-user-v1')))
            context=installed(executable=exe,frozen=True)
            marker.write_text(json.dumps(receipt('3.0.0','windows-x86_64','windows-user-v1')))
            candidate=root/asset.name;candidate.write_bytes(self.data)
            with self.assertRaises(UpdateError):start_update(asset,candidate,context,launch=launch)
        launch.assert_not_called()

    def test_cache_cleanup_only_removes_registered_obsolete_update_files(self):
        from signallab_pc.update_cache import prune, MARKER
        asset = self.release().assets['windows-x86_64']
        with tempfile.TemporaryDirectory() as folder:
            path = download(asset, folder, opener=lambda url: Response(self.data, url))
            foreign = Path(folder) / 'signallab-update-my-project'; foreign.mkdir(); (foreign / 'notes.txt').write_text('keep')
            self.assertEqual(prune(folder,'1.7.0'),0); self.assertTrue(path.exists())
            self.assertEqual(prune(folder,'2.0.0'),1); self.assertFalse(path.exists())
            self.assertEqual((foreign / 'notes.txt').read_text(),'keep')
            path = download(asset, folder, opener=lambda url: Response(self.data, url))
            (path.parent / 'user-notes.txt').write_text('keep extra file')
            self.assertEqual(prune(folder,'2.0.0'),0); self.assertTrue(path.exists())

    @patch('signallab_pc.__version__', '3.0.0-rc.2')
    def test_network_check_requires_the_signed_feed(self):
        release = fetch_release(opener=lambda url: Response(self.encoded(), url), key=self.public, now=self.now)
        self.assertEqual(release.version, '2.0.0')
        from urllib.error import HTTPError
        def missing(url): raise HTTPError(url, 404, 'missing', {}, None)
        with self.assertRaisesRegex(UpdateError, 'Todavía no hay'): fetch_release(opener=missing)

    def test_signing_tool_cannot_sign_using_an_unrelated_private_key(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
        import update_signing
        from cryptography.hazmat.primitives import serialization
        private = self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        with self.assertRaisesRegex(ValueError, 'no corresponde'): update_signing.sign('2.0.0', [], private, 'Notes')

    def test_offline_signer_binds_both_native_installer_proofs(self):
        repository = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(repository / 'tools'))
        import update_signing
        from tools.distribution_receipt import source_fingerprint
        import subprocess
        from cryptography.hazmat.primitives import serialization
        private = self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); paths = []
            for tag, template in FILENAMES.items():
                path = root / template.format(version='2.0.0'); path.write_bytes(self.data); paths.append(path)
                proof = dict(version='2.0.0', filename=path.name, sha256=hashlib.sha256(self.data).hexdigest(),
                    size=len(self.data), source_fingerprint=source_fingerprint(),
                    source_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=repository,text=True).strip())
                (root / ('installer-' + tag.split('-')[0] + '.json')).write_text(json.dumps(proof))
            with patch.object(update_signing, 'public_key', return_value=self.public), patch.object(update_signing, 'APP_VERSION', '2.0.0'), patch('signallab_pc.update_manifest.public_key', return_value=self.public):
                data = update_signing.sign('2.0.0', paths, private, 'Authenticated notes', now=self.now)
                self.assertEqual(verify_manifest(data, key=self.public, now=self.now).notes, 'Authenticated notes')
                paths[0].write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError, 'no coincide'): update_signing.sign('2.0.0', paths, private, 'Notes', now=self.now)

    def test_source_digest_uses_the_same_case_sensitive_order_on_every_platform(self):
        from tools import distribution_receipt
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            names=['signallab_pc/a.py','signallab_pc/Z.py','LICENSES/z/LICENSE','LICENSES/A/NOTICE',
                   'main.py','.python-version','requirements-lock.txt','pyproject.toml','LICENSE','NOTICE.md','THIRD_PARTY_NOTICES.md']
            expected=hashlib.sha256()
            for name in names:
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'line\r\n')
            for parts in sorted(tuple(name.split('/')) for name in names):
                expected.update('/'.join(parts).encode());expected.update(b'\0line\n\0')
            with patch.object(distribution_receipt,'ROOT',root):
                self.assertEqual(distribution_receipt.source_fingerprint(),expected.hexdigest())

    def test_linux_provenance_platform_and_architecture_form_the_same_build_identity(self):
        from tools.distribution_receipt import source_fingerprint, verify_receipt
        from signallab_pc import __version__
        from signallab_pc.update_manifest import public_key
        with tempfile.TemporaryDirectory() as folder:
            binary=Path(folder)/'SignalLab-PC';binary.write_bytes(self.data)
            row=dict(version=__version__,platform='linux',architecture='x86_64',
                source_fingerprint=source_fingerprint(),features=['verified-updates-v1'],
                update_public_key=base64.b64encode(public_key()).decode(),binary_sha256=hashlib.sha256(self.data).hexdigest())
            verify_receipt(row,binary,'linux-x86_64')
            row['architecture']='aarch64'
            with self.assertRaisesRegex(ValueError,'plataforma'):verify_receipt(row,binary,'linux-x86_64')

    def test_installer_archive_cannot_escape_the_staging_directory(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
        import build_installers, tarfile
        from signallab_pc import __version__
        prefix = 'SignalLab-PC-' + __version__ + '-linux-x86_64'
        for name, link in [(prefix + '/../outside', False), ('/absolute', False),
                           (prefix + '/C:escape', False), (prefix + '/link', True)]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); archive = root / 'hostile.tar.gz'; destination = root / 'stage'; destination.mkdir()
                with tarfile.open(archive, 'w:gz') as package:
                    row = tarfile.TarInfo(name)
                    if link: row.type = tarfile.SYMTYPE; row.linkname = '../outside'
                    else: row.size = 1
                    package.addfile(row, None if link else io.BytesIO(b'x'))
                with self.assertRaises(ValueError): build_installers.extract_linux(archive, destination)
                self.assertEqual(list(destination.iterdir()), [])

    def test_handoff_uses_an_independent_runtime_without_mutating_the_parent_environment(self):
        from signallab_pc.process_handoff import launch_independent
        launch = Mock()
        parent_env = dict(os.environ, LD_LIBRARY_PATH='/old/extraction', LD_LIBRARY_PATH_ORIG='/system/libs')
        with patch('signallab_pc.process_handoff.os.environ', parent_env), patch('signallab_pc.process_handoff.sys.platform', 'linux'):
            launch_independent(['/bin/sh', '/verified/installer.run'], launch=launch)
            env = launch.call_args.kwargs['env']
            self.assertEqual(env['PYINSTALLER_RESET_ENVIRONMENT'], '1'); self.assertEqual(env['LD_LIBRARY_PATH'], '/system/libs')
            self.assertEqual(parent_env['LD_LIBRARY_PATH'], '/old/extraction')


class UpdateUiContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_portable_never_starts_an_automatic_network_check(self):
        from PySide6.QtWidgets import QMainWindow
        from PySide6.QtCore import QSettings
        from signallab_pc.update_ui import UpdateController
        with tempfile.TemporaryDirectory() as folder:
            host = QMainWindow(); host.settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat); host._workers = []
            with patch('signallab_pc.update_ui.installed', return_value=None), patch('signallab_pc.update_ui.QTimer.singleShot') as schedule:
                controller = UpdateController(host); schedule.assert_not_called()
                self.assertFalse(controller.dialog.automatic.isChecked()); self.assertFalse(controller.dialog.automatic.isEnabled())
                self.assertFalse(controller.dialog.apply.isEnabled())
            controller.dialog.close(); host.close(); host.deleteLater(); self.app.processEvents()

    def test_linux_installer_runs_manual_automatic_and_failed_operations_in_a_worker(self):
        from PySide6.QtCore import QEventLoop, QTimer
        from PySide6.QtWidgets import QDialog, QMessageBox, QPushButton
        from signallab_pc import linux_installer_ui as ui

        target = Path('installation')
        binary = target / 'SignalLab-PC'
        with patch.object(ui, 'sys', platform='linux'), \
                patch.object(ui, 'default_root', return_value=target), \
                patch.object(ui, 'wait_for_parent') as wait, \
                patch.object(ui, 'install', return_value=binary) as install, \
                patch.object(ui, 'uninstall') as uninstall, \
                patch.object(ui, 'launch_independent') as launch, \
                patch.object(QMessageBox, 'warning') as warning:
            for args in (['--source', 'payload'], ['--source', 'payload', '--update', '42'],
                         ['--uninstall'], []):
                with self.subTest(args=args):
                    loop = QEventLoop()
                    app = Mock()
                    app.quit.side_effect = loop.quit
                    timed_out = []

                    def execute():
                        dialog, = [w for w in self.app.topLevelWidgets()
                                   if isinstance(w, QDialog) and w.isVisible()
                                   and w.windowTitle().startswith('SignalLab PC · ')]
                        button = dialog.findChild(QPushButton)
                        if '--update' not in args:
                            button.click()
                        self.assertFalse(button.isEnabled())
                        timer = QTimer()
                        timer.timeout.connect(lambda: (timed_out.append(True), loop.quit()))
                        timer.start(5000)
                        result = loop.exec()
                        dialog.hide()
                        return result

                    app.exec.side_effect = execute
                    with patch('PySide6.QtWidgets.QApplication', return_value=app):
                        self.assertEqual(ui.main(args), 0)
                    self.assertFalse(timed_out)
                    app.quit.assert_called_once()
                    wait.assert_called_once_with(42 if '--update' in args else 0)
                    if '--source' in args:
                        install.assert_called_once()
                        self.assertEqual(launch.call_args.args[0], [str(binary)])
                    else:
                        launch.assert_not_called()
                        if '--uninstall' in args:
                            uninstall.assert_called_once_with(target)
                        else:
                            self.assertIn('paquete', warning.call_args.args[2])
                    for operation in (install, uninstall, launch, warning, wait):
                        operation.reset_mock()

    def test_startup_announces_compatible_release_when_window_is_visible(self):
        from PySide6.QtCore import QDeadlineTimer, QSettings
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QMainWindow
        from signallab_pc import __version__
        from signallab_pc.update_manifest import Asset, Release
        from signallab_pc.update_ui import UpdateController

        target = 'windows-x86_64'
        version = '99.0.0'
        asset = Asset(target, version, FILENAMES[target].format(version=version), FEED_URL, '0'*64, 1)
        available = Release(version, 'Cambios de la versión.', FEED_URL, {target:asset}, channel='preview')
        current = Release(__version__, '', FEED_URL, {})
        incompatible = Release(version, '', FEED_URL, {})

        def wait_for(condition):
            deadline = QDeadlineTimer(3000)
            while not condition() and not deadline.hasExpired():
                QTest.qWait(20)
            self.assertTrue(condition())

        with tempfile.TemporaryDirectory() as folder:
            host = QMainWindow()
            host.settings = QSettings(str(Path(folder)/'settings.ini'), QSettings.Format.IniFormat)
            host.settings.setValue('updates/channel','preview')
            host._workers = []
            with patch('signallab_pc.update_ui.installed', return_value=object()), \
                    patch('signallab_pc.update_cache.prune'), \
                    patch('signallab_pc.update_ui.QTimer.singleShot') as schedule:
                controller = UpdateController(host)
            try:
                schedule.assert_called_once()
                with patch('signallab_pc.update_ui.platform_tag', return_value=target), \
                        patch('signallab_pc.update_ui.fetch_release', side_effect=[available,available,current,incompatible]) as check, \
                        patch('signallab_pc.update_ui.download') as download:
                    schedule.call_args.args[1]()
                    wait_for(lambda: not controller.busy)
                    self.assertFalse(controller.dialog.isVisible())
                    host.show()
                    wait_for(controller.dialog.isVisible)
                    self.assertFalse(controller.dialog.isModal())
                    self.assertTrue(controller.dialog.apply.isEnabled())
                    self.assertIn(version,controller.dialog.status.text())
                    self.assertEqual(check.call_args.kwargs['channel'],'preview')
                    controller.dialog.close()
                    for _ in range(3):
                        controller.background_check()
                        wait_for(lambda: not controller.busy)
                        self.assertFalse(controller.dialog.isVisible())
                    check_count = check.call_count
                    controller.dialog.automatic.setChecked(False)
                    controller.background_check()
                    self.assertEqual(check.call_count,check_count)
                    download.assert_not_called()
            finally:
                if controller.busy:
                    controller.cancel()
                    wait_for(lambda: not controller.busy)
                controller.dialog.close(); host.close(); host.deleteLater(); self.app.processEvents()

    def test_help_menu_opens_updates_without_replacing_the_workspace(self):
        from signallab_pc.workbench import WorkbenchWindow
        with tempfile.TemporaryDirectory() as folder, patch('signallab_pc.update_ui.installed', return_value=None):
            from PySide6.QtCore import QSettings
            settings = QSettings(str(Path(folder) / 'settings.ini'), QSettings.Format.IniFormat)
            with patch('signallab_pc.workbench.desktop_settings', return_value=settings):
                window = WorkbenchWindow()
            actions = window.menuBar().actions()  # Keep the QAction wrappers alive while using their menus.
            menu = next(a for a in actions if a.text() == 'Ayuda').menu()
            action = next(a for a in menu.actions() if a.text() == 'Buscar actualizaciones…')
            page = window.stack.currentWidget(); action.trigger(); self.app.processEvents()
            self.assertTrue(window.updates.dialog.isVisible()); self.assertIs(window.stack.currentWidget(), page)
            window.updates.dialog.close(); window.close(); window.deleteLater(); self.app.processEvents()


if __name__ == '__main__': unittest.main()
