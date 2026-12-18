"""Project paths and local environment loading."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    path = ROOT / '.env'
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip())
