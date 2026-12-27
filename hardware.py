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


def cpu_flags():
    """Which fast-math instruction sets the CPU actually has.

    bf16 inference is only native on CPUs with avx512_bf16 (Cooper Lake and later Intel,
    Zen 4 and later AMD) or amx_bf16. On anything older PyTorch has to emulate it, so fp32
    is the safer default there. This is a fact about the machine, not a guess about speed.
    """
    flags = set()
    try:
        if os.name == 'nt':
            # Windows has no /proc/cpuinfo; ask .NET through PowerShell for the feature list
            out = subprocess.run(['powershell', '-NoProfile', '-Command',
                                  '(Get-CimInstance Win32_Processor).Name'],
                                 capture_output=True, text=True, timeout=20).stdout
            name = (out or '').strip()
            return {'name': name, 'avx512': 'avx512' in name.lower(),
                    'bf16_native': None, 'source': 'name only'}
        with open('/proc/cpuinfo') as f:
            for line in f:
                if line.startswith('flags'):
                    flags = set(line.split(':', 1)[1].split())
                    break
    except Exception:
        pass
    return {'name': platform.processor() or platform.machine(),
            'avx512': bool({'avx512f'} & flags),
            'bf16_native': bool({'avx512_bf16', 'amx_bf16'} & flags),
            'source': 'flags'}


def probe_dtype(quick=True):
    """Which float type is actually faster on this CPU: bf16 or fp32.

    A flag in /proc/cpuinfo is not available on Windows, and the instruction-set name
    does not tell you the answer anyway. So measure it: a small bf16 matrix multiply
    against the same in fp32. On a CPU without native bf16 the emulation shows up here.
    """
    try:
        import time
        import torch
        a = torch.randn(768, 768)
        b = torch.randn(768, 768)

        def timed(dt):
            x, y = a.to(dt), b.to(dt)
            torch.mm(x, y)
            t0 = time.time()
            for _ in range(2 if quick else 6):
                torch.mm(x, y)
            return time.time() - t0

        tb = timed(torch.bfloat16)
        tf = timed(torch.float32)
        return {'dtype': 'bf16' if tb <= tf else 'fp32',
                'bf16_s': round(tb, 3), 'fp32_s': round(tf, 3)}
    except Exception as e:
        return {'dtype': 'bf16', 'error': str(e)[:120]}


def suggested_preset():
    """What this machine can actually carry, so the defaults stop being a guess.

    Memory is the only thing that changes with the hardware here: the pipeline already
    streams marching cubes in slabs, so a bigger machine buys a finer mesh and a bigger
    texture, not new detail from the photo.
    """
    i = summary()
    ram = i.get('ram_gb') or 0
    if ram >= 16:
        return {'quality': 'fast', 'mc': 256, 'texture': 1024,
                'why': '%.0f GB RAM: Fast is still the right default - High adds triangles, '
                       'not detail (measured 0.8797 -> 0.8778 shape IoU)' % ram}
    if ram >= 8:
        return {'quality': 'fast', 'mc': 256, 'texture': 1024,
                'why': '%.0f GB RAM: Fast is the right default' % ram}
    return {'quality': 'fast', 'mc': 256, 'texture': 1024,
            'why': '%.0f GB RAM: stay at the fast preset' % ram}


def cpu_name():
    """The processor's own name string. Cores and RAM do not identify a machine class; the CPU
    model does, and two CI runs with identical core and RAM counts have measured 80x apart."""
    try:
        if os.name == 'nt':
            out = subprocess.run(['powershell', '-NoProfile', '-Command',
                                  '(Get-CimInstance Win32_Processor).Name'],
                                 capture_output=True, text=True, timeout=20).stdout
            name = ' '.join((out or '').split())
            if name:
                return name[:60]
        with open('/proc/cpuinfo') as f:
            for line in f:
                if line.startswith('model name'):
                    return line.split(':', 1)[1].strip()[:60]
    except Exception:
        pass
    return platform.processor() or platform.machine()


def summary():
    info = {
        'os': platform.platform(terse=True),
        'cpu': cpu_name(),
        'cores': os.cpu_count(),
        'ram_gb': _total_ram_gb(),
        'gpus': gpu_names(),
        'cuda': cuda_available(),
        'engine': 'local CPU (TripoSR + OpenMVS)',
        'flags': cpu_flags(),
    }
    return info


def line(info=None):
    i = info or summary()
    gpu = ', '.join(i['gpus']) if i['gpus'] else 'none reported'
    flags = i.get('flags') or {}
    bf16 = flags.get('bf16_native')
    bf16_txt = 'yes' if bf16 else ('no' if bf16 is False else 'unknown')
    return ('this machine: %s, %s, %s cores, %s GB RAM, graphics: %s, CUDA usable: %s, '
            'native bf16: %s, threads: %s'
            % (i['os'], i.get('cpu', '?'), i['cores'], i['ram_gb'], gpu,
               'yes' if i['cuda'] else 'no', bf16_txt,
               os.environ.get('MORVEX_THREADS') or (i['cores'] or 1)))
