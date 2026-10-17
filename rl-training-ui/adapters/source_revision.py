"""Fast cache identity for selected source and immutable shared dependency versions."""
import hashlib
from pathlib import Path

CACHE_VERSION = 'catalog-cache-v1'

def source_revision(repo_path):
    repo = Path(repo_path)
    files = list((repo / 'src').rglob('*.py'))
    files += [repo / 'pyproject.toml', Path(__file__).with_name('catalog_probe.py'),
              Path(__file__).with_name('environment_description.py'), Path(__file__).with_name('run_config.py')]
    shared = Path('/home/renatus/mjlab/.venv')
    files.append(shared / 'pyvenv.cfg')
    for site in shared.glob('lib/python*/site-packages'):
        for package in ('mjlab', 'mjlab_microduck', 'rsl_rl', 'torch', 'mujoco'):
            files.extend(site.glob(package + '-*.dist-info/METADATA'))
    digest = hashlib.sha256((CACHE_VERSION + str(repo.resolve())).encode())
    for file in sorted(files):
        try:
            stat = file.stat()
        except OSError:
            continue
        digest.update(str(file).encode())
        digest.update(f'{stat.st_size}:{stat.st_mtime_ns}:{stat.st_ctime_ns}'.encode())
    return digest.hexdigest()
