"""Model cache identity includes MJCF/mesh changes, not only Python source."""
import hashlib
from pathlib import Path
from adapters.source_revision import source_revision

def model_revision(repo_path):
    digest=hashlib.sha256(source_revision(repo_path).encode())
    extensions={'.xml','.json','.stl','.obj','.msh','.png','.jpg','.jpeg','.bmp','.tga','.exr'}
    files=[p for p in (Path(repo_path)/'src').rglob('*') if p.is_file() and p.suffix.lower() in extensions]
    files.extend([Path(__file__).with_name('model_probe.py'),Path(__file__).with_name('model_tools.py'),Path(__file__)])
    for path in sorted(files):
        stat=path.stat();digest.update(str(path).encode());digest.update(f'{stat.st_size}:{stat.st_mtime_ns}:{stat.st_ctime_ns}'.encode())
    return digest.hexdigest()
