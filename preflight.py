"""Check the bundled runtime before the app pretends to work.

The Windows build ships its own Python and wheels, but it still depends on the Microsoft
Visual C++ runtime for onnxruntime. If that is missing, the import error is cryptic, so we
say what is wrong and how to fix it in one line.
"""
import importlib
import sys

REQUIRED = [
    ('numpy', 'numpy'),
    ('PIL', 'pillow'),
    ('trimesh', 'trimesh'),
    ('torch', 'torch (CPU)'),
    ('onnxruntime', 'onnxruntime'),
]

VCREDIST = 'https://aka.ms/vs/17/release/vc_redist.x64.exe'


def check(required=None, verbose=False):
    """Returns (ok, problems). Problems are human sentences, not tracebacks."""
    problems = []
    for mod, label in (required or REQUIRED):
        try:
            m = importlib.import_module(mod)
            if verbose:
                print('ok', label, getattr(m, '__version__', '?'))
        except Exception as e:
            msg = repr(e)
            hint = ''
            if 'DLL' in msg or 'WinError 126' in msg or 'specified module' in msg.lower():
                hint = (f' This usually means the Microsoft Visual C++ runtime is missing. '
                        f'Install it once from {VCREDIST} and start MORVEX again.')
            problems.append(f'{label} failed to load: {msg}.{hint}')
    return (not problems), problems


def report(problems, stream=None):
    out = stream or sys.stderr
    for p in problems:
        print('MORVEX: ' + p, file=out)


if __name__ == '__main__':
    ok, problems = check(verbose=True)
    report(problems)
    sys.exit(0 if ok else 1)
