"""Bounded HTTPS transport. Downloaded programs are never run by this module."""
from pathlib import Path
import hashlib
import http.client
import hmac
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from .release_policy import LTS_FAMILY, supports_final_release
from .update_manifest import FEED_URL, FINAL_3_0, MAX_MANIFEST, UpdateError, verify_manifest, version_tuple
from .update_tls import certificate_error, https_handler

HOSTS = {'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


class Cancelled(UpdateError):
    pass


def check_url(url):
    value = urllib.parse.urlsplit(url)
    try:
        valid = value.scheme == 'https' and value.hostname in HOSTS and value.port in (None, 443) and not value.username and not value.password
    except ValueError:
        valid = False
    if not valid:
        raise UpdateError('Se rechazó una dirección de actualización no autorizada.')


class Redirect(urllib.request.HTTPRedirectHandler):
    max_redirections = 3
    max_repeats = 2
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_url(url):
    check_url(url)
    from . import __version__
    request = urllib.request.Request(url, headers={'User-Agent': 'SignalLab-PC/' + __version__, 'Accept': 'application/octet-stream'})
    return urllib.request.build_opener(Redirect(), https_handler()).open(request, timeout=15)


def checkpoint(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled('Actualización cancelada.')


def fetch_release(*, cancel=None, opener=open_url, key=None, now=None, channel='stable', target=None, metadata_opener=None):
    if channel=='preview':
        from .update_channels import fetch_including_previews
        return fetch_including_previews(cancel=cancel,opener=opener,key=key,now=now,target=target,metadata_opener=metadata_opener)
    if channel!='stable':raise UpdateError('Elegí un canal de actualización disponible.')
    return _fetch_manifest(FEED_URL,cancel=cancel,opener=opener,key=key,now=now)


def _fetch_manifest(url, *, cancel=None, opener=open_url, key=None, now=None, expected_channel='stable',expected_version=None,deadline=None):
    release = _signed_manifest(url, cancel=cancel, opener=opener, key=key, now=now,
                               expected_channel=expected_channel, expected_version=expected_version, deadline=deadline)
    if expected_channel == 'stable':
        from . import __version__
        if supports_final_release(__version__):
            if version_tuple(release.version) < FINAL_3_0:
                raise UpdateError('Esta instalación requiere una versión estable de SignalLab desde 3.0.0.')
        elif version_tuple(release.version)[:2] != LTS_FAMILY:
            raise UpdateError('El canal estable requiere una actualización de la familia LTS 2.0.x.')
    return release


def _signed_manifest(url, *, cancel=None, opener=open_url, key=None, now=None,
                     expected_channel='stable', expected_version=None, deadline=None):
    """Verify the transport and signature before applying the installed client's policy."""
    checkpoint(cancel)
    try:
        begin = time.monotonic()
        with opener(url) as response:
            check_url(response.geturl()); data = bytearray()
            reader = getattr(response, 'read1', response.read)
            while True:
                checkpoint(cancel)
                if time.monotonic() - begin > 60 or deadline is not None and time.monotonic()>=deadline:
                    raise UpdateError('La consulta tardó demasiado. Volvé a intentarlo.')
                block = reader(min(8192, MAX_MANIFEST - len(data) + 1))
                if not block:
                    break
                data.extend(block)
                if len(data) > MAX_MANIFEST:
                    raise UpdateError('El manifiesto supera el tamaño permitido.')
            data = bytes(data)
        checkpoint(cancel)
        return verify_manifest(data, key=key, now=now, expected_channel=expected_channel,
                               expected_version=expected_version)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError('Todavía no hay un canal de actualizaciones firmado publicado. Podés consultar las versiones en GitHub.') from exc
        raise UpdateError('GitHub no pudo entregar la actualización. Intentá nuevamente más tarde.') from exc
    except (TimeoutError, OSError, http.client.HTTPException) as exc:
        if certificate_error(exc):
            raise UpdateError('No se pudo verificar el certificado de GitHub con los certificados de confianza del sistema.') from exc
        raise UpdateError('No se pudo conectar con GitHub. Revisá la conexión e intentá nuevamente.') from exc


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(1024**2), b''):
            digest.update(block)
    return digest.hexdigest()


def verify_file(path, asset):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != asset.size or not hmac.compare_digest(file_hash(path), asset.sha256):
        raise UpdateError('La descarga está incompleta o fue modificada. No se ejecutará.')


def download(asset, cache, *, cancel=None, progress=None, opener=open_url):
    """Private temporary directory; clean only files created by this request."""
    checkpoint(cancel); check_url(asset.url)
    cache = Path(cache); cache.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='signallab-update-', dir=cache))
    from .update_cache import register, MARKER
    register(folder, asset)
    partial = folder / 'download.partial'; target = folder / asset.name
    begin = time.monotonic(); count = 0; digest = hashlib.sha256(); previous_percent = -1
    try:
        with opener(asset.url) as response, partial.open('xb') as output:
            check_url(response.geturl())
            length = response.headers.get('Content-Length')
            if length is not None and (not length.isdecimal() or int(length) != asset.size):
                raise UpdateError('El servidor entregó un tamaño distinto del instalador firmado.')
            reader = getattr(response, 'read1', response.read)
            while True:
                checkpoint(cancel)
                if time.monotonic() - begin > 1800:
                    raise UpdateError('La descarga tardó demasiado. Volvé a intentarlo.')
                block = reader(min(1024**2, asset.size - count + 1))
                if not block:
                    break
                count += len(block)
                if count > asset.size:
                    raise UpdateError('La descarga supera el tamaño firmado.')
                output.write(block); digest.update(block)
                percent = int(count * 100 / asset.size)
                if progress is not None and percent != previous_percent:
                    progress(count, asset.size); previous_percent = percent
            output.flush(); os.fsync(output.fileno())
        checkpoint(cancel)
        if count != asset.size or not hmac.compare_digest(digest.hexdigest(), asset.sha256):
            raise UpdateError('La descarga no coincide con la actualización firmada. No se ejecutará.')
        partial.replace(target)
        return target
    except Exception as exc:
        partial.unlink(missing_ok=True)
        (folder / MARKER).unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass
        if certificate_error(exc):
            raise UpdateError('No se pudo verificar el certificado del servidor de descarga con los certificados del sistema.') from exc
        if isinstance(exc, (urllib.error.URLError, TimeoutError, http.client.HTTPException)):
            raise UpdateError('No se pudo completar la descarga. Revisá la conexión e intentá nuevamente.') from exc
        raise
