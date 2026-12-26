"""What this machine actually is. Facts, so the engine choice rests on them.

The app is CPU-only on purpose: the open models that reach Tripo-grade detail need a CUDA GPU
with several gigabytes of memory, and most laptops (including a school laptop running a virtual
machine) have neither. This probe reports what is there so nobody has to guess, and so the
honest ceiling can be stated in numbers instead of adjectives.
"""
import os
import platform
import shutil
import subprocess


def _total_ram_gb():
    try:
        if os.name == 'nt':
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX(); st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return round(st.ullTotalPhys / (1024 ** 3), 1)
        with open('/proc/meminfo') as f:
            for line in f:
                if line.startswith('MemTotal:'):
                    return round(int(line.split()[1]) / (1024 ** 2), 1)
    except Exception:
        pass
    return None


def gpu_names():
    """Graphics adapters as the OS reports them. A name is not a usable CUDA device."""
    names = []
    try:
        if os.name == 'nt':
            out = subprocess.run(['wmic', 'path', 'win32_VideoController', 'get', 'name'],
                                 capture_output=True, text=True, timeout=20).stdout
            names = [l.strip() for l in out.splitlines()[1:] if l.strip()]
        else:
            out = subprocess.run(['sh', '-c', 'lspci 2>/dev/null | grep -i vga'],
                                 capture_output=True, text=True, timeout=10).stdout
            names = [l.split(':')[-1].strip() for l in out.splitlines() if l.strip()]
    except Exception:
        pass
    return names


def cuda_available():
    """True only when a CUDA-capable device is really usable, not merely present."""
    if shutil.which('nvidia-smi') is None:
        return False
    try:
        out = subprocess.run(['nvidia-smi', '-L'], capture_output=True, text=True, timeout=15)
        return out.returncode == 0 and 'GPU' in out.stdout
    except Exception:
        return False


def summary():
    info = {
        'os': platform.platform(terse=True),
        'cpu': platform.processor() or platform.machine(),
        'cores': os.cpu_count(),
        'ram_gb': _total_ram_gb(),
        'gpus': gpu_names(),
        'cuda': cuda_available(),
        'engine': 'local CPU (TripoSR + OpenMVS)',
    }
    return info


def line(info=None):
    i = info or summary()
    gpu = ', '.join(i['gpus']) if i['gpus'] else 'none reported'
    return ('this machine: %s, %s cores, %s GB RAM, graphics: %s, CUDA usable: %s'
            % (i['os'], i['cores'], i['ram_gb'], gpu, 'yes' if i['cuda'] else 'no'))
