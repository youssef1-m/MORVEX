"""Single source of truth for the app version: the VERSION file at the repo root."""
import os

_FALLBACK = '1.0.0'


def get_version():
    here = os.path.dirname(os.path.abspath(__file__))
    for rel in ('VERSION', os.path.join('..', 'VERSION')):
        p = os.path.normpath(os.path.join(here, rel))
        try:
            with open(p) as f:
                v = f.read().strip()
                if v:
                    return v
        except OSError:
            continue
    return _FALLBACK


VERSION = get_version()
