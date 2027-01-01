"""Signed preview selection and practical controls added in 1.8.3."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import base64,csv,hashlib,io,json,tempfile,unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
from threading import Event
from unittest.mock import Mock,patch
from urllib.error import HTTPError
import numpy as np
from numpy.testing import assert_allclose
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from signallab_pc.update_manifest import REPOSITORY,FILENAMES,FEED_URL,verify_manifest,UpdateError
from signallab_pc.update_download import fetch_release,Cancelled
from signallab_pc.update_channels import page_url,PER_PAGE


class Wire(io.BytesIO):
    def __init__(self,data,url):super().__init__(data);self.url=url;self.headers={}
    def geturl(self):return self.url


class PreviewContracts(unittest.TestCase):
    def test_manifest_size_and_type_are_checked_before_parsing(self):
        from signallab_pc.update_manifest import MAX_MANIFEST

        with patch('signallab_pc.update_manifest.strict_json') as parse:
            for data in ('{}', b' ' * (MAX_MANIFEST + 1)):
                with self.assertRaisesRegex(UpdateError, 'tamaño permitido'):
                    verify_manifest(data)
            parse.assert_not_called()

    def test_manifest_rejects_nonfinite_values_and_transport_checks_every_redirect(self):
        from urllib.request import Request
        from signallab_pc.update_download import Redirect, open_url
        from signallab_pc.update_manifest import strict_json

        for token in ('NaN', 'Infinity', '-Infinity', '1e999', '-1e999'):
            with self.subTest(token=token), self.assertRaisesRegex(UpdateError, 'finito'):
                strict_json('{"size":' + token + '}')
        self.assertEqual(strict_json('{"value":0.125}'), {'value': 0.125})
        with patch('signallab_pc.update_download.urllib.request.build_opener') as builder:
            open_url(FEED_URL)
            opener = builder.return_value
            request = opener.open.call_args.args[0]
            self.assertIsInstance(request, Request)
            self.assertEqual(request.full_url, FEED_URL)
            self.assertEqual(opener.open.call_args.kwargs['timeout'], 15)
            handler = builder.call_args.args[0]
            self.assertIsInstance(handler, Redirect)
            url = 'https://release-assets.githubusercontent.com/asset'
            redirected = handler.redirect_request(request, None, 302, 'Found', {}, url)
            self.assertEqual(redirected.full_url, url)
            for invalid in ('http://github.com/file', 'https://github.com.example.org/file',
                            'https://github.com:8443/file', 'https://github.com:bad/file'):
                with self.subTest(url=invalid), self.assertRaises(UpdateError):
                    handler.redirect_request(request, None, 302, 'Found', {}, invalid)
                with self.assertRaises(UpdateError):
                    open_url(invalid)
            opener.open.assert_called_once()

    def test_platform_selection_rejects_unsupported_architectures_and_systems(self):
        from signallab_pc.installations import platform_tag

        for machine, system, expected in (('AMD64', 'win32', 'windows-x86_64'),
                                          ('x86_64', 'linux', 'linux-x86_64'),
                                          ('arm64', 'win32', None), ('x86_64', 'darwin', None)):
            with patch('signallab_pc.installations.platform.machine', return_value=machine), \
                    patch('signallab_pc.installations.sys.platform', system):
                self.assertEqual(platform_tag(), expected)

    def test_rc3_fedora_probe_uses_historical_key_for_lts_only(self):
        from signallab_pc.__main__ import main
        from tools.check_stable_upgrade import RC1_PUBLIC_KEY

        historical = verify_manifest(self.manifests[FEED_URL], key=self.public, now=self.now)
        previous = self.query({page_url(1): [self.preview('3.0.0-rc.2')]})
        with (patch('signallab_pc.__version__', '3.0.0-rc.3'),
              patch('signallab_pc.__release_channel__', 'preview'),
              patch('signallab_pc.installations.platform_tag', return_value='linux-x86_64'),
              patch('signallab_pc.update_download._signed_manifest', return_value=historical) as stable,
              patch('signallab_pc.update_download.fetch_release', return_value=previous) as preview,
              tempfile.TemporaryDirectory() as folder):
            path = Path(folder)/'report.json'
            self.assertEqual(main(['--self-check-rc3-transition', str(path)]), 0)
            stable.assert_called_once_with(FEED_URL, key=RC1_PUBLIC_KEY, expected_version='2.0.0')
            preview.assert_called_once_with(channel='preview', target='linux-x86_64')
            report = json.loads(path.read_bytes())
            self.assertEqual((report['stable'], report['preview']), ('2.0.0', '3.0.0-rc.2'))
            self.assertTrue(report['rc2_key_verified'])
            preview.return_value = historical
            with patch('time.sleep'):
                self.assertEqual(main(['--self-check-rc3-transition', str(path)]), 1)
            self.assertFalse(json.loads(path.read_bytes())['passed'])

    def test_rc2_to_preview_to_stable_preserves_the_signed_channel_choice(self):
        previous = self.preview('3.0.0-rc.2')
        bridge = self.preview('3.0.0-rc.3')
        catalog = {page_url(1): [bridge, previous]}
        with patch('signallab_pc.__version__', '3.0.0-rc.2'):
            self.assertEqual(self.query(catalog).version, '3.0.0-rc.3')
        self.manifests[FEED_URL] = self.envelope('3.0.0', 'stable')
        for target in FILENAMES:
            with self.subTest(target=target), patch('signallab_pc.__version__', '3.0.0-rc.3'):
                stable = fetch_release(opener=lambda url: Wire(self.manifests[url], url),
                                       key=self.public, now=self.now, target=target)
                self.assertEqual(stable.version, '3.0.0')
                self.assertTrue(stable.newer_than('3.0.0-rc.3'))
                self.assertEqual(stable.assets[target].name, FILENAMES[target].format(version='3.0.0'))
                self.assertEqual(self.query(catalog, target=target).version, stable.version)
        with patch('signallab_pc.__version__', '3.0.0-rc.2'), self.assertRaises(UpdateError):
            fetch_release(opener=lambda url: Wire(self.manifests[url], url), key=self.public, now=self.now)

    def test_newer_signed_versions_are_selected_without_a_version_allowlist(self):
        with patch('signallab_pc.__version__', '3.0.1'):
            for version in ('3.0.2', '3.1.0', '4.0.0', '12.4.10'):
                with self.subTest(version=version):
                    self.manifests[FEED_URL] = self.envelope(version, 'stable')
                    release = fetch_release(opener=lambda url: Wire(self.manifests[url], url),
                                            key=self.public, now=self.now)
                    self.assertTrue(release.newer_than('3.0.1'))
                    self.assertEqual(release.version, version)
            rows = [self.preview('12.4.11-rc.2'), self.preview('12.4.11-rc.10')]
            self.assertEqual(self.query({page_url(1): rows}).version, '12.4.11-rc.10')
            self.assertFalse(release.newer_than('12.4.11'))

    def test_301_offers_signed_studio_preview_only_with_opt_in(self):
        with patch('signallab_pc.__version__', '3.0.1'):
            pages = {page_url(1): [self.preview('3.1.0-rc.1')]}
            for target in ('windows-x86_64', 'linux-x86_64'):
                with self.subTest(target=target):
                    preview = self.query(pages, target=target)
                    self.assertEqual((preview.version, preview.channel), ('3.1.0-rc.1', 'preview'))
                    self.assertTrue(preview.newer_than('3.0.1'))
                    self.manifests[FEED_URL] = self.envelope('3.0.1', 'stable')
                    stable = fetch_release(opener=lambda url: Wire(self.manifests[url], url),
                                           key=self.public, now=self.now, target=target)
                    self.assertEqual((stable.version, stable.channel), ('3.0.1', 'stable'))

    def test_transition_preview_ignores_old_channels_and_rejects_wrong_final_signatures(self):
        old = self.preview('2.9.11')
        bridge = self.preview('3.0.0-rc.3')
        with patch('signallab_pc.__version__', '3.0.0-rc.3'):
            for version, channel in (('2.0.0', 'stable'), ('3.0.1-rc.1', 'stable'), ('3.0.0', 'preview')):
                self.manifests[FEED_URL] = self.envelope(version, channel)
                with self.subTest(version=version, channel=channel), self.assertRaises(UpdateError):
                    self.query({page_url(1): [old]})
            self.manifests[FEED_URL] = self.envelope('3.0.0', 'stable')
            with self.assertRaisesRegex(UpdateError, 'firma'):
                fetch_release(opener=lambda url: Wire(self.manifests[url], url),
                              key=Ed25519PrivateKey.generate().public_key().public_bytes_raw(), now=self.now)
            self.manifests[FEED_URL] = self.envelope('2.0.0', 'stable')
            self.assertEqual(self.query({page_url(1): [old, bridge]}).version, '3.0.0-rc.3')

    def test_transition_probe_checks_packaged_key_and_exact_public_versions(self):
        from cryptography.exceptions import InvalidSignature
        from signallab_pc.__main__ import main
        from signallab_pc.self_check import _rc2_transport_key
        from tools.check_stable_upgrade import RC1_PUBLIC_KEY

        with patch('signallab_pc.__version__', '3.0.0-rc.3'), self.assertRaises(ValueError):
            _rc2_transport_key()
        with (patch('signallab_pc.__version__', '3.0.0-rc.2'),
              patch('signallab_pc.__release_channel__', 'preview'), tempfile.TemporaryDirectory() as folder):
            with patch('signallab_pc.update_manifest.public_key', return_value=RC1_PUBLIC_KEY):
                with self.assertRaises(InvalidSignature):
                    _rc2_transport_key()
            self.assertEqual(_rc2_transport_key(), RC1_PUBLIC_KEY)
            stable = verify_manifest(self.manifests[FEED_URL], key=self.public, now=self.now)
            previous = self.query({page_url(1): [self.preview('3.0.0-rc.1')]})
            wrong = self.query({page_url(1): [self.preview('3.0.0-rc.2')]})
            destination = Path(folder)/'transport.json'
            for response, expected in ((previous, 0), (wrong, 1)):
                with (patch('signallab_pc.update_download.fetch_release', side_effect=[stable]+[response]*3) as fetch,
                      patch('signallab_pc.installations.platform_tag', return_value='linux-x86_64'),
                      patch('time.sleep')):
                    self.assertEqual(main(['--self-check-rc2-transition', str(destination)]), expected)
                    self.assertTrue(all(call.kwargs['key'] == RC1_PUBLIC_KEY for call in fetch.call_args_list))
                    report = json.loads(destination.read_text(encoding='utf8'))
                    self.assertTrue(report['rc2_key_verified'])
                    self.assertIs(report['passed'], expected == 0)

    def test_preview_metadata_limits_redirects_and_deadlines(self):
        from signallab_pc import update_channels as channels

        url = page_url(1)
        with self.assertRaises(UpdateError):
            channels.open_metadata(url+'&other=1')
        self.assertIsNone(channels.NoRedirect().redirect_request())
        for data, target, reason in ((b'[]', url+'0', 'redirigió'), (b'{}', url, 'lista'),
                                     (b'[0]', url, 'tamaño')):
            with patch.object(channels, 'MAX_METADATA', 2), self.assertRaisesRegex(UpdateError, reason):
                channels.read_page(url, lambda _: Wire(data, target), None, float('inf'))
        for times in ([2], [0, 2]):
            with patch('time.monotonic', side_effect=times), self.assertRaisesRegex(UpdateError, 'demasiado'):
                channels.read_page(url, lambda _: Wire(b'[]', url), None, 1)
        with self.assertRaisesRegex(UpdateError, 'demasiado'):
            channels._retry(self.fail, None, 0)
        action = Mock(side_effect=[TimeoutError(), TimeoutError(), 42])
        with patch('time.sleep') as sleep:
            self.assertEqual(channels._retry(action, None, float('inf')), 42)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [.25, .5])

    def test_malformed_or_older_rows_do_not_trigger_manifest_downloads(self):
        rows = [self.preview('3.0.0-rc.1') | changes for changes in
                ({'tag_name': None}, {'assets': {}}, {'tag_name': 'v1.0.0'})]
        self.assertEqual(self.query({page_url(1): rows}).version, '2.0.0')

    def setUp(self):
        # The legacy feed fixtures model the RC2 client unless overridden by the test.
        self.enterContext(patch('signallab_pc.__version__', '3.0.0-rc.2'))
        self.key=Ed25519PrivateKey.generate();self.public=self.key.public_key().public_bytes_raw();self.now=datetime.now(timezone.utc);self.manifests={}
        self.manifests[FEED_URL]=self.envelope('2.0.0','stable')

    def envelope(self,version,channel,targets=None):
        assets={}
        for tag in targets or FILENAMES:
            name=FILENAMES[tag].format(version=version)
            assets[tag]=dict(name=name,url=f'https://github.com/{REPOSITORY}/releases/download/v{version}/{name}',size=1,sha256=hashlib.sha256(b'x').hexdigest())
        payload=dict(schema=1,channel=channel,version=version,published_at=self.now.isoformat().replace('+00:00','Z'),expires_at=(self.now+timedelta(days=30)).isoformat().replace('+00:00','Z'),notes=version+' '+channel,assets=assets)
        raw=json.dumps(payload).encode();return json.dumps(dict(payload=base64.b64encode(raw).decode(),signature=base64.b64encode(self.key.sign(raw)).decode())).encode()

    def preview(self,version,*,signed=True,targets=None):
        if signed:self.manifests[f'https://github.com/{REPOSITORY}/releases/download/v{version}/SignalLab-updates.json']=self.envelope(version,'preview',targets)
        return dict(tag_name='v'+version,draft=False,prerelease=True,assets=[{'name':'SignalLab-updates.json','state':'uploaded'}] if signed else [])

    def query(self,pages,**options):
        def metadata(url):return Wire(json.dumps(pages[url]).encode(),url)
        return fetch_release(channel='preview',key=self.public,now=self.now,opener=lambda url:Wire(self.manifests[url],url),metadata_opener=metadata,**options)

    def test_preview_requires_opt_in_and_selects_highest_version_not_list_order(self):
        rows=[self.preview('2.0.1'),self.preview('2.0.3'),self.preview('2.0.2')]
        release=self.query({page_url(1):rows});self.assertEqual(release.version,'2.0.3');self.assertEqual(release.channel,'preview')
        raw=self.manifests[f'https://github.com/{REPOSITORY}/releases/download/v2.0.3/SignalLab-updates.json']
        with self.assertRaises(UpdateError):verify_manifest(raw,key=self.public,now=self.now)
        with self.assertRaises(UpdateError):verify_manifest(raw,key=self.public,now=self.now,expected_channel='preview',expected_version='2.0.4')

    def test_rc1_manifest_is_trusted_only_by_the_historical_installer_check(self):
        from tools.check_stable_upgrade import verify_fixture
        from signallab_pc.update_manifest import MAX_MANIFEST

        envelope = (Path(__file__).parent / 'fixtures' / 'updates-3.0.0-rc.1.json').read_bytes()
        release = verify_fixture(envelope, '3.0.0-rc.1', 'preview')
        self.assertEqual(set(release.assets), set(FILENAMES))
        with self.assertRaisesRegex(UpdateError, 'firma'):
            verify_manifest(envelope, expected_channel='preview')
        with self.assertRaisesRegex(UpdateError, 'firma'):
            verify_fixture(envelope, '3.0.0-rc.2', 'preview')
        with self.assertRaisesRegex(UpdateError, 'versión'):
            verify_fixture(envelope, '2.9.11', 'preview')
        with self.assertRaisesRegex(UpdateError, 'tamaño'):
            verify_fixture(b'x'*(MAX_MANIFEST+1), '3.0.0-rc.1', 'preview')

    def test_preview_rotation_selects_new_signature_despite_old_stable_and_rc1(self):
        from tools.check_stable_upgrade import RC1_PUBLIC_KEY, verify_fixture

        old = self.preview('3.0.0-rc.1')
        new = self.preview('3.0.0-rc.2')
        self.manifests[FEED_URL] = b'{}'
        root = f'https://github.com/{REPOSITORY}/releases/download'
        self.manifests[f'{root}/v3.0.0-rc.1/SignalLab-updates.json'] = (
            Path(__file__).parent / 'fixtures' / 'updates-3.0.0-rc.1.json').read_bytes()
        envelope = self.manifests[f'{root}/v3.0.0-rc.2/SignalLab-updates.json']
        with self.assertRaisesRegex(UpdateError, 'firma'):
            verify_manifest(envelope, key=RC1_PUBLIC_KEY, expected_channel='preview')
        with patch('signallab_pc.update_manifest.public_key', return_value=self.public):
            self.assertEqual(verify_fixture(envelope, '3.0.0-rc.2', 'preview').version, '3.0.0-rc.2')
        self.assertEqual(self.query({page_url(1): [old, new]}).version, '3.0.0-rc.2')

    def test_phase12_rcs_are_ordered_numerically_and_only_in_preview(self):
        second = self.preview('3.0.0-rc.2')
        tenth = self.preview('3.0.0-rc.10')
        previous = self.preview('2.9.10')
        final_with_wrong_channel = self.preview('3.0.0')
        # An old page can report the newer RC, and an unauthorized final preview must not hide it.
        pages = {page_url(1): [second, previous, *([{}] * (PER_PAGE-2))],
                 page_url(2): [final_with_wrong_channel, tenth]}
        selected = self.query(pages,target='windows-x86_64')
        self.assertEqual(selected.version,'3.0.0-rc.10')
        self.assertTrue(selected.newer_than('3.0.0-rc.9'))
        self.assertFalse(selected.newer_than('3.0.0'))
        with self.assertRaisesRegex(UpdateError,'Preview'):
            verify_manifest(self.envelope('3.0.0-rc.10','stable'),key=self.public,now=self.now)
        stable = fetch_release(opener=lambda url:Wire(self.manifests[url],url),
                               key=self.public,now=self.now)
        self.assertEqual((stable.channel,stable.version),('stable','2.0.0'))

    def test_missing_invalid_and_incompatible_previews_leave_verified_choices(self):
        unsigned=self.preview('2.0.8',signed=False);wrong=self.preview('2.0.7');windows=self.preview('2.0.6',targets=['windows-x86_64']);good=self.preview('2.0.5')
        self.manifests[f'https://github.com/{REPOSITORY}/releases/download/v2.0.7/SignalLab-updates.json']=b'unsigned'
        release=self.query({page_url(1):[unsigned,wrong,windows,good]},target='linux-x86_64')
        self.assertEqual(release.version,'2.0.5');self.assertGreaterEqual(len(release.notices),2)

    def test_pagination_and_official_urls_are_used(self):
        rows=[dict(draft=False,prerelease=False,tag_name='v1.0.0') for _ in range(PER_PAGE)]
        candidate=self.preview('2.0.1');candidate['assets'][0]['browser_download_url']='https://evil.example/installer'
        release=self.query({page_url(1):rows,page_url(2):[candidate]});self.assertEqual(release.version,'2.0.1')

    def test_later_catalog_failure_retains_the_preview_already_verified(self):
        candidate = self.preview('2.8.7')
        first = [candidate, *([{}] * (PER_PAGE - 1))]

        def metadata(url):
            if url == page_url(1):
                return Wire(json.dumps(first).encode(), url)
            raise HTTPError(url, 503, 'temporarily unavailable', None, None)

        with patch('signallab_pc.update_channels.time.sleep') as backoff:
            release = fetch_release(channel='preview', key=self.public, now=self.now,
                                    opener=lambda url: Wire(self.manifests[url], url), metadata_opener=metadata,
                                    target='linux-x86_64')
        self.assertEqual((release.channel, release.version), ('preview', '2.8.7'))
        self.assertIn('linux-x86_64', release.assets)
        self.assertTrue(release.notices)
        self.assertEqual(backoff.call_count, 2)

    def test_transient_catalog_and_manifest_errors_recover_and_later_page_can_upgrade(self):
        older, newest = self.preview('2.8.6'), self.preview('2.8.7')
        rows = {page_url(1): [older, *([{}] * (PER_PAGE - 1))], page_url(2): [newest]}
        attempts = {}

        def respond(url, data):
            attempts[url] = attempts.get(url, 0) + 1
            if attempts[url] == 1 and (url == page_url(1) or '/v2.8.7/' in url):
                raise HTTPError(url, 503, 'temporarily unavailable', None, None)
            return Wire(data, url)

        with patch('signallab_pc.update_channels.time.sleep'):
            release = fetch_release(channel='preview', key=self.public, now=self.now,
                                    opener=lambda url: respond(url, self.manifests[url]),
                                    metadata_opener=lambda url: respond(url, json.dumps(rows[url]).encode()))
        self.assertEqual(release.version, '2.8.7')
        self.assertEqual(attempts[page_url(1)], 2)
        self.assertEqual(attempts[f'https://github.com/{REPOSITORY}/releases/download/v2.8.7/SignalLab-updates.json'], 2)

    def test_packaged_probe_accepts_a_newer_stable_only_after_a_complete_preview_query(self):
        from signallab_pc.self_check import check_update_transport

        self.manifests[FEED_URL] = self.envelope('3.0.0', 'stable')
        with (patch('signallab_pc.__version__', '3.0.1'), tempfile.TemporaryDirectory() as folder,
              patch('signallab_pc.installations.platform_tag', return_value='linux-x86_64'),
              patch('time.sleep')):
            stable = self.query({page_url(1): [self.preview('3.0.0-rc.3')]})
            destination = Path(folder) / 'fedora-updates.json'
            with patch('signallab_pc.update_download.fetch_release', return_value=stable):
                self.assertEqual(check_update_transport(destination), 0)
            report = json.loads(destination.read_text(encoding='utf-8'))
            self.assertEqual(report['preview_result_channel'], 'stable')
            self.assertEqual(report['preview'], '3.0.0')
            incomplete = self.query({page_url(1): {'message': 'API unavailable'}})
            self.assertTrue(incomplete.notices)
            with patch('signallab_pc.update_download.fetch_release', return_value=incomplete):
                self.assertEqual(check_update_transport(destination), 1)

    def test_packaged_probe_retries_fallback_and_requires_both_signed_channels(self):
        from signallab_pc.self_check import check_update_transport

        stable = verify_manifest(self.manifests[FEED_URL], key=self.public, now=self.now)
        preview = self.query({page_url(1): [self.preview('2.8.7')]})
        for answers, expected in (([stable, stable, preview], 0), ([stable] * 4, 1)):
            with (self.subTest(expected=expected), tempfile.TemporaryDirectory() as folder,
                  patch('signallab_pc.update_download.fetch_release', side_effect=answers),
                  patch('signallab_pc.installations.platform_tag', return_value='linux-x86_64'),
                  patch('time.sleep')):
                destination = Path(folder) / 'fedora-updates.json'
                self.assertEqual(check_update_transport(destination), expected)
                report = json.loads(destination.read_text(encoding='utf-8'))
                self.assertIs(report['passed'], expected == 0)
                self.assertEqual(report['stable'], '2.0.0')
                self.assertEqual(len(report['failed_queries']), 1 if expected == 0 else 3)
                if expected == 0:
                    self.assertEqual(report['preview'], '2.8.7')
                else:
                    self.assertNotIn('preview', report)

    def test_metadata_failure_retains_stable_and_cancellation_is_not_swallowed(self):
        def denied(url):raise OSError('offline')
        release=fetch_release(channel='preview',key=self.public,now=self.now,opener=lambda url:Wire(self.manifests[url],url),metadata_opener=denied)
        self.assertEqual(release.version,'2.0.0');self.assertTrue(release.notices)
        cancel=Event();cancel.set()
        with self.assertRaises(Cancelled):self.query({page_url(1):[]},cancel=cancel)

    def test_release_publisher_refuses_unsigned_or_wrong_channel_installers_before_network(self):
        from tools.github_release import GitHub
        publisher=GitHub.__new__(GitHub);publisher.require_repository=Mock()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);installer=root/'SignalLab-PC-2.0.0-setup.exe';installer.write_bytes(b'x')
            with self.assertRaisesRegex(ValueError,'manifiesto'):publisher.publish('v2.0.0','Title','Notes',[installer],'commit',allow_public=True)
            manifest=root/'SignalLab-updates.json';manifest.write_bytes(self.envelope('2.0.0','stable',targets=['windows-x86_64']))
            with patch('signallab_pc.update_manifest.public_key',return_value=self.public),self.assertRaises(UpdateError):
                publisher.publish('v2.0.0','Title','Notes',[installer,manifest],'commit',prerelease=True,allow_public=True)
            publisher.require_repository.assert_not_called()


class ResamplingContracts(unittest.TestCase):
    def test_requested_rate_and_actual_intermediate_filter_match_the_sum_definition(self):
        from scipy.signal import firwin
        from signallab_pc.model import Signal
        from signallab_pc.resampling_tools import convert,rate_ratio
        self.assertEqual(rate_ratio(48000,'44.1e3'),(147,160));self.assertEqual(rate_ratio(48000,'44100,0'),(147,160))
        source=Signal([1,2,-1],-4,metadata={'sample_rate_hz':12.,'time_start_s':2.})
        data=convert(source,2,3,half_width=2,beta=5);system=data['filter'];out=data['signal'];kernel=2*firwin(13,1/3,window=('kaiser',5))
        assert_allclose(system.b,kernel);self.assertAlmostEqual(system.sample_period_s,1/24)
        expected=[sum(source.values[k]*kernel[j*3-k*2+6] for k in range(3) if 0<=j*3-k*2+6<len(kernel)) for j in range(2)]
        assert_allclose(out.values,expected,atol=1e-14);self.assertEqual(out.metadata['sample_rate_hz'],8)

    def test_identity_and_clock_reinterpretation_keep_their_meaning(self):
        from signallab_pc.model import Signal
        from signallab_pc.resampling_tools import convert,rate_ratio
        source=Signal([1,2,3],metadata={'sample_rate_hz':48000.,'time_start_s':0.})
        data=convert(source,1,1,target='48000');assert_allclose(data['signal'].values,source.values);assert_allclose(data['filter'].b,[1])
        self.assertEqual(data['signal'].metadata['up'],1)
        with self.assertRaises(ValueError):rate_ratio(48000,'pi')
        with self.assertRaises(ValueError):convert(source,1,1,rate=32000,start=0)


class PracticalUi(unittest.TestCase):
    def test_transition_dialog_names_the_new_stable_channel(self):
        with tempfile.TemporaryDirectory() as folder, patch('signallab_pc.update_ui.__version__', '3.0.0-rc.3'):
            controller = self.controller(folder)
            self.assertEqual(controller.dialog.channel.currentText(), 'Versiones estables')
            self.assertEqual(controller.dialog.channel.currentData(), 'stable')

    def test_channel_and_install_controls_respect_inflight_operations_and_decline(self):
        from PySide6.QtWidgets import QMessageBox

        with tempfile.TemporaryDirectory() as folder:
            controller = self.controller(folder)
            controller.installation = object()
            controller.asset = Mock(version='3.0.0-rc.2')
            controller.job = Mock()
            controller.dialog.channel.setCurrentIndex(1)
            self.assertEqual(controller.dialog.channel.currentData(), 'stable')
            self.assertFalse(controller.prepare_close())
            controller.job.cancel.set.assert_called_once()
            controller.close_when_done = False
            controller.job = None
            with patch.object(controller, '_start') as start:
                controller.install_pending = True
                controller.check()
                controller.apply()
                start.assert_not_called()
                controller.install_pending = False
                controller.apply()
                start.assert_called_once()
                self.assertTrue(controller.manual)
            controller._downloaded(Path(folder)/'installer')
            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
                controller.apply()
            self.assertFalse(controller.install_pending)
            controller.window._workers = [object()]
            controller.window._cancel_operations = Mock()
            with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
                controller.apply()
            self.assertTrue(controller.install_pending)
            self.assertTrue(controller._install_wait.isActive())
            controller._close_when_idle()
            controller.window._cancel_operations.assert_called_once()
            controller._install_wait.stop()
            controller.window._workers.clear()
            with patch('signallab_pc.update_ui.start_update', side_effect=OSError), \
                    patch.object(QMessageBox, 'warning'):
                self.assertFalse(controller.launch_install())
            self.assertFalse(controller.install_pending)
            self.assertTrue(controller.dialog.apply.isEnabled())

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):self.widgets=[]
    def tearDown(self):
        for widget in self.widgets:widget.close();widget.deleteLater()
        self.app.processEvents()

    def controller(self,folder):
        from PySide6.QtWidgets import QMainWindow
        from PySide6.QtCore import QSettings
        from signallab_pc.update_ui import UpdateController
        host=QMainWindow();host._workers=[];host.settings=QSettings(str(Path(folder)/'settings.ini'),QSettings.Format.IniFormat);self.widgets.append(host)
        with patch('signallab_pc.update_ui.installed',return_value=None):controller=UpdateController(host)
        return controller

    def test_channel_choice_persists_and_invalidates_a_prepared_installer(self):
        with tempfile.TemporaryDirectory() as folder:
            controller=self.controller(folder);controller.path=Path('old');controller.asset=object();controller.dialog.apply.setEnabled(True)
            controller.dialog.channel.setCurrentIndex(1)
            self.assertEqual(controller.channel,'preview');self.assertIsNone(controller.path);self.assertIsNone(controller.asset);self.assertFalse(controller.dialog.apply.isEnabled())
            other=self.controller(folder);self.assertEqual(other.dialog.channel.currentData(),'preview')

    def test_cancellation_after_worker_finished_does_not_accept_a_queued_result(self):
        with tempfile.TemporaryDirectory() as folder:
            controller=self.controller(folder);accept=Mock();controller._start(lambda *_:'finished',accept);job=controller.job
            self.assertTrue(job.wait(3000));controller.cancel();self.app.processEvents()
            accept.assert_not_called();self.assertIsNone(controller.job);self.assertTrue(controller.dialog.channel.isEnabled())

    def test_target_rate_ignores_hidden_factors_and_exposes_the_filter(self):
        from test_workflow_contracts import Host
        from signallab_pc.rational_resampling_panel import RationalResamplingPanel
        host=Host();self.widgets.append(host.bar);panel=RationalResamplingPanel(host);self.widgets.append(panel)
        panel.source.mode.setCurrentIndex(1);panel.source.samples.setText('1, 2, 3');panel.rate.setText('12');panel.mode.setCurrentIndex(1);panel.target.setText('8')
        panel.up.setText('invalid hidden field');panel.down.setText('invalid hidden field');panel.width.setText('2')
        with patch('PySide6.QtWidgets.QMessageBox.warning') as warning:panel.calculate_button.click();warning.assert_not_called()
        self.assertIsNotNone(panel.filter_actions.system);self.assertTrue(panel.result.views.isTabVisible(panel.filter_index))
        self.assertIn('2/3',panel.result.text.toPlainText());self.assertAlmostEqual(panel.filter_actions.system.sample_period_s,1/24)

    def test_cas_operations_use_selected_reference_keep_draft_and_choose_its_variable(self):
        from test_workflow_contracts import Host
        from signallab_pc.cas_panel import CasWorksheet
        host=Host();self.widgets.append(host.bar);sheet=CasWorksheet(host);self.widgets.append(sheet)
        sheet.input.setPlainText('(z+1)/(z-2)');sheet.calculate();sheet.input.setPlainText('draft + 1')
        sheet.operate_result('apart');self.assertEqual(sheet.input.toPlainText(),'draft + 1');self.assertEqual(sheet.entries[-1]['source'],'apart(r1,z)');self.assertEqual(sheet.entries[-1]['status'],'done')
        sheet.result_digits.setText('30');sheet.operate_result('approx');self.assertEqual(sheet.entries[-1]['source'],'approx(r2,30)');self.assertEqual(sheet.entries[-1]['status'],'done')
        sheet.input.clear();sheet.insert_template('diff(expr,x)');self.assertEqual(sheet.input.toPlainText(),'diff(r3,z)')

    def test_plot_button_reserves_a_separate_menu_zone_and_opens_the_chosen_figure(self):
        from PySide6.QtWidgets import QWidget,QVBoxLayout,QStyleOptionToolButton,QStyle
        from PySide6.QtCore import Qt,QTimer,QPoint
        from PySide6.QtTest import QSignalSpy,QTest
        from signallab_pc.plot_actions import PlotLauncher
        from signallab_pc.desktop_theme import desktop_style
        host=QWidget();self.widgets.append(host);host.setStyleSheet(desktop_style());layout=QVBoxLayout(host);button=PlotLauncher(host);layout.addWidget(button)
        canvases=[QWidget(),QWidget()]
        for canvas in canvases:self.widgets.append(canvas);canvas._signallab_has_plot_result=True;button.register(canvas,[],'Figura')
        host.show();self.app.processEvents();option=QStyleOptionToolButton();button.initStyleOption(option)
        menu=button.style().subControlRect(QStyle.ComplexControl.CC_ToolButton,option,QStyle.SubControl.SC_ToolButtonMenu,button)
        self.assertGreaterEqual(menu.width(),28);self.assertGreater(menu.left(),button.fontMetrics().horizontalAdvance(button.text())+10)
        with patch.object(button,'open_entry') as opened:
            QTest.mouseClick(button,Qt.MouseButton.LeftButton,pos=button.rect().topLeft()+QPoint(12,button.height()//2));self.assertEqual(opened.call_count,1)
            opened.reset_mock()
            def select():button.menu.actions()[1].trigger();button.menu.close()
            selected=QSignalSpy(button.menu.triggered)
            QTimer.singleShot(50,select);QTest.mouseClick(button,Qt.MouseButton.LeftButton,pos=menu.center())
            if not selected.count():self.assertTrue(selected.wait(1500))
            self.assertEqual(opened.call_count,1);self.assertIs(opened.call_args.args[0][0](),canvases[1])

    def test_checkbox_indicator_distinguishes_states_in_dark_and_light_themes(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QCheckBox,QStyle,QStyleOptionButton
        from PySide6.QtTest import QTest
        from signallab_pc import theme_assets,theme_presets
        from signallab_pc.desktop_theme import desktop_style
        from signallab_pc.theme_tokens import COLORS

        check=QCheckBox('Repetir un período en todo el eje');self.widgets.append(check)
        current=theme_presets.CURRENT
        def indicator_pixels():
            option=QStyleOptionButton();check.initStyleOption(option)
            box=check.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator,option,check)
            self.assertGreaterEqual(box.width(),18)
            frame=check.grab().toImage()
            ratio=frame.devicePixelRatio()
            return {frame.pixelColor(round(x*ratio),round(y*ratio)).name()
                    for x in range(box.left(),box.right()+1) for y in range(box.top(),box.bottom()+1)}
        try:
            with tempfile.TemporaryDirectory() as folder, patch.object(theme_assets.QStandardPaths,'writableLocation',return_value=folder):
                for theme in ('vanta','white'):
                    with self.subTest(theme=theme):
                        theme_presets.select(theme);check.setStyleSheet(desktop_style())
                        check.setChecked(False);check.resize(320,35);check.show();check.setFocus();self.app.processEvents()
                        self.assertTrue({COLORS['muted'],COLORS['accent']}&indicator_pixels())
                        QTest.keyClick(check,Qt.Key.Key_Space)
                        self.assertTrue(check.isChecked())
                        self.assertTrue({COLORS['primary'],COLORS['on_primary']}<=indicator_pixels())
        finally:
            theme_presets.select(current)


if __name__=='__main__':unittest.main()
