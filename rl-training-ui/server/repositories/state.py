"""Only this repository writes UI metadata; training directories remain read-only."""
import json
import os
import threading
from pathlib import Path

class StateRepository:

    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()

    def read(self, name, default):
        with self.lock:
            p = self.directory / (name + '.json')
            return json.loads(p.read_text()) if p.exists() else default

    def write(self, name, value):
        with self.lock:
            p = self.directory / (name + '.json')
            temporary = p.with_suffix('.pending')
            temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))
            os.replace(temporary, p)
