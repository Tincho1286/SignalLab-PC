"""Stage the pinned, relocatable Python and SoapySDR runtime for installers."""
from concurrent.futures import ThreadPoolExecutor
from compression import zstd
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlparse
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from signallab_pc.driver_runtime import sdr_runtime_environment, sdr_runtime_python


CONDA_FORGE = 'https://conda.anaconda.org/conda-forge/'


def fetch(url, digest, *, size):
    if not url.startswith(CONDA_FORGE) or urlparse(url).netloc != 'conda.anaconda.org':
        raise ValueError(f'Unexpected SDR package origin: {url}')
    with urlopen(url, timeout=90) as stream:
        data = stream.read(size+1)
    if len(data) != size or sha256(data).hexdigest() != digest:
        raise ValueError(f'SDR package integrity check failed: {url}')
    return data


def copy_payload(prefix, destination, platform):
    """Copy regular in-prefix files and flatten aliases from conda packages."""
    def copy_file(source, target):
        actual = Path(source).resolve(strict=True)
        if not actual.is_relative_to(prefix):
            raise ValueError(f'Unexpected SDR package alias: {source}')
        try:
            os.link(actual, target)
        except OSError:
            shutil.copy2(actual, target)

    def skip(directory, names):
        return set(names).intersection({'__pycache__', 'test', 'tests', 'ensurepip', 'idlelib',
                                        'tkinter', 'pip', 'wheel', 'setuptools'})

    def stage(path):
        src, dest = prefix/path, destination/path
        if src.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            copy_file(src, dest)
        else:
            shutil.copytree(src,dest,copy_function=copy_file,ignore=skip)

    if platform == 'win':
        for path in ('python.exe', 'Lib', 'DLLs', 'Library/bin', 'Library/lib/SoapySDR'):
            stage(path)
        for path in prefix.glob('*.dll'):
            stage(path.name)
    else:
        for path in ('bin/python3.13', 'lib/python3.13', 'lib/SoapySDR'):
            stage(path)
        for path in (prefix/'lib').glob('*.so*'):
            if path.is_file():
                stage(path.relative_to(prefix))


def package_probe(root):
    root = Path(root).resolve()
    environment = dict(os.environ, **sdr_runtime_environment(root))
    command = [str(sdr_runtime_python(root)), '-I', '-B', '-c', '''
from json import dumps
import sys
sys.path.insert(0,sys.argv[1])
from native_soapy import load_api, runtime_probe
print(dumps(runtime_probe(load_api())))
''', str(ROOT/'signallab_pc/assets')]
    run = subprocess.run(command, env=environment, cwd=root, timeout=60, capture_output=True, text=True,errors='replace')
    if run.returncode:
        raise RuntimeError('The staged SDR runtime could not load:\n'+run.stdout+run.stderr)
    return json.loads(run.stdout.splitlines()[-1])


def stage_runtime(destination, *, work):
    platform = 'win' if sys.platform == 'win32' else 'linux'
    packages = json.loads((ROOT/'packaging'/f'sdr-packages-{platform}.json').read_text(encoding='utf-8'))
    destination = Path(destination).resolve()
    with tempfile.TemporaryDirectory(prefix='sdr-build-',dir=work) as temporary:
        workspace = Path(temporary)
        prefix = (workspace/'env').resolve()
        prefix.mkdir()
        notices = destination/'licenses'

        def download(package):
            path = workspace / package['url'].rsplit('/', 1)[-1]
            path.write_bytes(fetch(package['url'],package['sha256'],size=package['size']))
            return path

        def unpack(package, path):
            target = notices/package['name']
            target.mkdir(parents=True)
            def extract(stream, info):
                dest = target if info else prefix
                with tarfile.open(fileobj=stream,mode='r:*') as archive:
                    members = [item for item in archive if item.name.startswith(('info/about.json','info/licenses/','info/recipe/')) == info
                               and (not item.name.startswith('info/') or info)]
                    archive.extractall(dest,members=members,filter='data')

            if path.suffix == '.conda':
                with ZipFile(path) as parts:
                    for part in parts.namelist():
                        if part.endswith('.tar.zst') and part.startswith(('info-','pkg-')):
                            with parts.open(part) as encoded, zstd.open(encoded,'rb') as stream:
                                extract(io.BytesIO(stream.read()),part.startswith('info-'))
            else:
                with path.open('rb') as stream:
                    extract(stream,False)
                    stream.seek(0)
                    extract(stream,True)
            path.unlink()

        with ThreadPoolExecutor(max_workers=6) as pool:
            for package, path in zip(packages,pool.map(download,packages),strict=True):
                unpack(package,path)
        copy_payload(prefix,destination,platform)
        # Probe only after the build prefix and package cache are gone.
    version = package_probe(destination)
    result = {'probe': version, 'packages': packages}
    (destination/'runtime-provenance.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    import argparse
    from signallab_pc import __version__
    from signallab_pc.update_manifest import version_tuple

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination',type=Path)
    args = parser.parse_args()
    if version_tuple(__version__) >= (2,8,1):
        args.destination.parent.mkdir(parents=True,exist_ok=True)
        print(json.dumps(stage_runtime(args.destination,work=args.destination.parent)['probe']))
