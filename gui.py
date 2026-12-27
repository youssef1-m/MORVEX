"""MORVEX window: dark, in his own palette, one photo in and files out.

Local only. No account, no key, no network. The window never invents anything: it runs
worker.py and shows what came back.
"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from version import VERSION
import preflight
import exporters
import hardware

HERE = os.path.dirname(os.path.abspath(__file__))

# His identity sheet, used as given.
BG = '#050408'          # Deep Space
PANEL = '#070510'       # Emblem Base
VIOLET = '#5E1AD8'      # accent
VIOLET_LIGHT = '#B474FA'  # accent, light
TEXT = '#C1B0DA'        # Lavender White
MUTED = '#4F4670'       # Metal Mid, secondary text
BUTTON_ON = '#5E1AD8'    # violet, ready
BUTTON_OFF = '#2A1E4A'   # muted violet, nothing to convert yet

FONT = 'Segoe UI'
FORMAT_LABELS = [('stl', 'STL (print)'), ('glb', 'GLB'), ('blend', 'Blender .blend'),
                 ('obj', 'OBJ + texture'), ('ply', 'PLY'), ('fbx', 'FBX'), ('3mf', '3MF')]
DEFAULT_ON = ('stl', 'glb', 'blend')


def _dark_title_bar(root):
    """Windows only: ask DWM for a dark title bar so the frame matches the window."""
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE, older builds use 19
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(ctypes.c_int(1)), ctypes.sizeof(ctypes.c_int))
    except Exception:
        pass


class App:
    def __init__(self, root):
        self.root = root
        self.path = None
        self.paths = []
        self.q = queue.Queue()
        self.outdir = None
        self.fmt_vars = {}
        root.title('MORVEX %s - photo to 3D' % VERSION)
        root.configure(bg=BG)
        self.set_icon(root)
        _dark_title_bar(root)
        # fit the window to the screen it is actually on: a 768-tall screen (or a VM window
        # inside one) with a taskbar leaves under 730 px, and the machine line sits at the bottom
        try:
            _sw, _sh = root.winfo_screenwidth(), root.winfo_screenheight()
        except Exception:
            _sw, _sh = 1280, 800
        _w = max(520, min(620, _sw - 40))
        _h = max(460, min(730, _sh - 90))
        root.geometry('%dx%d' % (_w, _h))
        root.minsize(min(560, _w), min(640, _h))

        self.header_img = self._load_header(root)
        if self.header_img is not None:
            tk.Label(root, image=self.header_img, bg=BG, bd=0).pack(pady=(10, 2))
        else:
            tk.Label(root, text='MORVEX', font=(FONT, 20, 'bold'), bg=BG, fg=TEXT).pack(pady=(14, 0))

        tk.Label(root, text='photo to 3D   .   version %s' % VERSION, font=(FONT, 9),
                 bg=BG, fg=MUTED).pack()
        tk.Label(root, text='Fully local. Free. No account, no key, works offline.',
                 font=(FONT, 9), bg=BG, fg=MUTED).pack(pady=(2, 10))

        # drop zone / file picker
        zone = tk.Frame(root, bg=PANEL, highlightbackground=VIOLET, highlightthickness=1)
        zone.pack(fill='x', padx=18)
        self.lbl = tk.Label(zone, text='No photo yet. Click here to choose one.',
                            font=(FONT, 10), bg=PANEL, fg=TEXT, pady=18, cursor='hand2')
        self.lbl.pack(fill='x')
        self.lbl.bind('<Button-1>', lambda e: self.choose())
        tk.Label(zone, text='One object, plain background, whole object in frame.',
                 font=(FONT, 8), bg=PANEL, fg=MUTED).pack(pady=(0, 10))

        # quality
        qrow = tk.Frame(root, bg=BG)
        qrow.pack(fill='x', padx=18, pady=(12, 0))
        tk.Label(qrow, text='Quality', font=(FONT, 10, 'bold'), bg=BG, fg=TEXT).pack(anchor='w')
        try:
            import hardware
            _suggested = hardware.suggested_preset().get('quality', 'fast')
        except Exception:
            _suggested = 'fast'
        self.quality = tk.StringVar(value=_suggested)
        for value, text in (('fast', 'Fast   -  about 1-2 minutes'),
                            ('high', 'High   -  more detail, about 4-6 minutes')):
            tk.Radiobutton(qrow, text=text, value=value, variable=self.quality,
                           font=(FONT, 9), bg=BG, fg=TEXT, selectcolor=PANEL,
                           activebackground=BG, activeforeground=VIOLET_LIGHT,
                           highlightthickness=0, bd=0).pack(anchor='w')

        # subject isolation
        srow = tk.Frame(root, bg=BG)
        srow.pack(fill='x', padx=18, pady=(8, 0))
        self.keep_all = tk.BooleanVar(value=False)
        tk.Checkbutton(srow, text='Keep every object in the photo',
                       variable=self.keep_all, font=(FONT, 9), bg=BG, fg=TEXT,
                       selectcolor=PANEL, activebackground=BG, activeforeground=VIOLET_LIGHT,
                       highlightthickness=0, bd=0).pack(anchor='w')
        tk.Label(srow, text='Off: only the biggest object is kept, the rest of the frame is dropped.',
                 font=(FONT, 8), bg=BG, fg=MUTED).pack(anchor='w', pady=(2, 0))

        # formats
        frow = tk.Frame(root, bg=BG)
        frow.pack(fill='x', padx=18, pady=(10, 0))
        tk.Label(frow, text='Files to write', font=(FONT, 10, 'bold'), bg=BG,
                 fg=TEXT).pack(anchor='w')
        grid = tk.Frame(frow, bg=BG)
        grid.pack(fill='x')
        for i, (key, label) in enumerate(FORMAT_LABELS):
            var = tk.BooleanVar(value=key in DEFAULT_ON)
            self.fmt_vars[key] = var
            tk.Checkbutton(grid, text=label, variable=var, font=(FONT, 9), bg=BG, fg=TEXT,
                           selectcolor=PANEL, activebackground=BG,
                           activeforeground=VIOLET_LIGHT, highlightthickness=0,
                           bd=0).grid(row=i // 3, column=i % 3, sticky='w', padx=(0, 14))
        tk.Label(frow, text='STL is geometry only. GLB, OBJ, PLY, FBX, 3MF and .blend keep colour.',
                 font=(FONT, 8), bg=BG, fg=MUTED).pack(anchor='w', pady=(2, 0))

        # convert
        # A Label styled as a button: Tk's Button greys its own text on Windows and the
        # label came out dark violet on violet. This keeps the wording readable in every state.
        self.btn = tk.Label(root, text='Convert', font=(FONT, 11, 'bold'), bg=BUTTON_OFF,
                            fg='#FFFFFF', pady=9, cursor='hand2')
        self.btn.pack(fill='x', padx=18, pady=12)
        self.btn.bind('<Button-1>', lambda e: self.convert() if self.path else None)
        self.btn.bind('<Enter>', lambda e: self.btn.config(bg=BUTTON_ON if self.path else BUTTON_OFF))
        self.btn.bind('<Leave>', lambda e: self.btn.config(bg=BUTTON_ON if self.path else BUTTON_OFF))
        self._set_convert_enabled(False)

        self.status = tk.Label(root, text='Ready.', font=(FONT, 9), bg=BG, fg=MUTED)
        self.status.pack()

        self.log = tk.Text(root, height=4, wrap='word', bg=PANEL, fg=TEXT,
                           insertbackground=VIOLET_LIGHT,
                           relief='flat', bd=0, font=('Consolas', 9), padx=8, pady=6)
        self.log.pack(fill='both', expand=True, padx=18, pady=(6, 14))

        try:
            self.say(hardware.line())
        except Exception:
            pass
        root.after(200, self.drain)

    def _load_header(self, root):
        base = os.path.join(HERE, 'assets')
        if not os.path.isdir(base):
            base = os.path.join(HERE, '..', 'assets')
        path = os.path.join(base, 'morvex-header-dark-1200x200.png')
        if not os.path.exists(path):
            return None
        try:
            from PIL import Image, ImageTk
            im = Image.open(path).convert('RGB')
            width = 560
            im = im.resize((width, max(1, int(im.height * width / im.width))))
            return ImageTk.PhotoImage(im)
        except Exception:
            return None

    def set_icon(self, root):
        base = os.path.join(HERE, 'assets')
        if not os.path.isdir(base):
            base = os.path.join(HERE, '..', 'assets')
        for name in ('morvex.ico', 'morvex-appicon-1024.png'):
            path = os.path.join(base, name)
            if not os.path.exists(path):
                continue
            try:
                if name.endswith('.ico'):
                    root.iconbitmap(path)
                else:
                    self._icon = tk.PhotoImage(file=path)
                    root.iconphoto(True, self._icon)
                return
            except Exception:
                continue

    def _set_convert_enabled(self, on):
        self.btn.config(bg=BUTTON_ON if on else BUTTON_OFF, fg='#FFFFFF')

    def choose(self):
        picked = filedialog.askopenfilenames(
            filetypes=[('Images', '*.jpg *.jpeg *.png *.webp *.bmp')])
        if not picked:
            return
        self.paths = list(picked)
        self.path = self.paths[0]
        if len(self.paths) == 1:
            self.lbl.config(text=os.path.basename(self.path))
            self.status.config(text='Ready: ' + os.path.basename(self.path))
        else:
            self.lbl.config(text='%d photos (multi-photo)' % len(self.paths))
            self.status.config(text='%d photos: photogrammetry, not the one-photo guess'
                                    % len(self.paths))
            self.say('%d photos selected. Multi-photo measures the surface instead of inventing '
                     'it, and it wants 20-60 overlapping photos walking around the object.'
                     % len(self.paths))
        self._set_convert_enabled(True)

    def say(self, msg):
        self.log.insert('end', msg + '\n')
        self.log.see('end')

    def pick_box(self, path):
        """Drag a rectangle over the object. The model cannot know which object he means."""
        try:
            from PIL import Image, ImageTk
        except Exception:
            return None
        win = tk.Toplevel(self.root)
        win.title('Pick the object')
        win.configure(bg=BG)
        win.transient(self.root)
        im = Image.open(path).convert('RGB')
        maxw, maxh = 760, 540
        scale = min(maxw / im.width, maxh / im.height, 1.0)
        disp = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
        photo = ImageTk.PhotoImage(disp)
        tk.Label(win, text='Drag a box around the object, then press Use this box.',
                 bg=BG, fg=TEXT, font=(FONT, 9)).pack(pady=6)
        canvas = tk.Canvas(win, width=disp.width, height=disp.height, bg=PANEL,
                           highlightthickness=0, cursor='crosshair')
        canvas.pack()
        canvas.create_image(0, 0, anchor='nw', image=photo)
        canvas.image = photo
        state = {'x0': None, 'y0': None, 'rect': None, 'box': None}

        def down(ev):
            state['x0'], state['y0'] = ev.x, ev.y
            if state['rect']:
                canvas.delete(state['rect'])
            state['rect'] = canvas.create_rectangle(ev.x, ev.y, ev.x, ev.y,
                                                    outline=VIOLET_LIGHT, width=2)

        def move(ev):
            if state['rect']:
                canvas.coords(state['rect'], state['x0'], state['y0'], ev.x, ev.y)

        def up(ev):
            if state['x0'] is None:
                return
            x0, x1 = sorted((state['x0'], ev.x))
            y0, y1 = sorted((state['y0'], ev.y))
            if x1 - x0 < 8 or y1 - y0 < 8:
                state['box'] = None
                return
            state['box'] = (x0 / disp.width, y0 / disp.height,
                            x1 / disp.width, y1 / disp.height)

        canvas.bind('<ButtonPress-1>', down)
        canvas.bind('<B1-Motion>', move)
        canvas.bind('<ButtonRelease-1>', up)

        bar = tk.Frame(win, bg=BG)
        bar.pack(pady=8)
        tk.Button(bar, text='Use this box', command=win.destroy, bg=VIOLET, fg='white',
                  activebackground=VIOLET_LIGHT, relief='flat', width=16).pack(side='left', padx=6)
        tk.Button(bar, text='Skip (automatic)', command=lambda: (state.update(box=None),
                  win.destroy()), bg=PANEL, fg=TEXT, activebackground=VIOLET,
                  activeforeground='white', relief='flat', width=16).pack(side='left', padx=6)
        win.grab_set()
        self.root.wait_window(win)
        return state['box']

    def weights_path(self):
        for base in (os.path.join(os.path.dirname(HERE), 'weights'), os.path.join(HERE, 'weights')):
            p = os.path.join(base, 'model_bf16.ckpt')
            if os.path.exists(p):
                return p
        return os.path.join(os.path.dirname(HERE), 'weights', 'model_bf16.ckpt')

    def selected_formats(self):
        picked = [k for k, v in self.fmt_vars.items() if v.get()]
        return picked or list(DEFAULT_ON)

    def convert(self):
        if not self.path:
            return
        multi = len(self.paths) > 1
        box = None if multi else self.pick_box(self.path)
        self._set_convert_enabled(False)
        self.status.config(text='Working...')
        name = os.path.splitext(os.path.basename(self.path))[0]
        self.outdir = os.path.join(HERE, 'output', name)
        target = ','.join(self.paths) if multi else self.path
        cmd = [sys.executable, os.path.join(HERE, 'worker.py'), target, self.outdir,
               '--quality', self.quality.get(),
               '--formats', ','.join(self.selected_formats()),
               '--weights', self.weights_path()]
        if multi:
            cmd += ['--multiview']
        if box:
            cmd += ['--crop-box', ','.join('%.4f' % v for v in box)]
        if self.keep_all.get():
            cmd += ['--no-isolate']
        self.say('engine: local (offline)   quality: %s   files: %s'
                 % (self.quality.get(), ', '.join(self.selected_formats())))
        threading.Thread(target=self.run, args=(cmd,), daemon=True).start()

    def run(self, cmd):
        self.q.put('working... this stays on this computer')
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True)
            lines = [l for l in proc.stdout.splitlines() if l.startswith(('RESULT', 'ERROR'))]
            if lines:
                self.q.put(lines[-1][:400])
            else:
                self.q.put('no result line; see the log')
            for line in proc.stdout.splitlines():
                if line.startswith(('cleanup:', 'export ')):
                    self.q.put(line)
        except Exception as e:
            import traceback
            self.q.put('failed: %s' % (traceback.format_exc().strip().splitlines()[-1],))
            self.q.put('command was: %s' % ' '.join(cmd[:2]))
        self.q.put('__done__')

    def drain(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m == '__done__':
                    self._set_convert_enabled(True)
                    self.status.config(text='Done. Files are in the output folder.')
                    if self.outdir and os.path.isdir(self.outdir):
                        try:
                            os.startfile(self.outdir)  # Windows
                        except Exception:
                            pass
                    continue
                self.say(m)
        except queue.Empty:
            pass
        self.root.after(300, self.drain)


def main():
    ok, problems = preflight.check()
    if not ok:
        preflight.report(problems)
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror('MORVEX cannot start', '\n\n'.join(problems))
            r.destroy()
        except Exception:
            pass
        raise SystemExit(1)
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
