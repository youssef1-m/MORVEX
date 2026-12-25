"""Simple desktop window: pick a photo, press Convert, get GLB/OBJ/STL.

Runs the same pipeline as worker.py. Kept deliberately plain so it works on a
school laptop with no admin rights and no internet.
"""
import os, queue, subprocess, sys, threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from version import VERSION
import preflight
import tripo

HERE = os.path.dirname(os.path.abspath(__file__))


class App:
    def __init__(self, root):
        self.root = root
        self.path = None
        self.q = queue.Queue()
        root.title(f'MORVEX {VERSION} - photo to 3D')
        self.set_icon(root)
        root.geometry('560x380')
        tk.Label(root, text='MORVEX', font=('Segoe UI', 20, 'bold')).pack(pady=(14, 0))
        tk.Label(root, text=f'version {VERSION}', fg='#777', font=('Segoe UI', 9)).pack()
        tk.Label(root, text='Pick one photo of a single object, then press Convert.',
                 font=('Segoe UI', 10)).pack(pady=(0, 10))
        self.lbl = tk.Label(root, text='no photo chosen', fg='#555')
        self.lbl.pack()
        bar = tk.Frame(root); bar.pack(pady=(0, 4))
        tk.Label(bar, text='Engine:', font=('Segoe UI', 9)).pack(side='left')
        self.provider = tk.StringVar(value='local')
        tk.OptionMenu(bar, self.provider, 'local', 'tripo').pack(side='left', padx=6)
        tk.Button(bar, text='Tripo settings...', command=self.tripo_settings,
                  font=('Segoe UI', 9)).pack(side='left', padx=6)
        self.engine_note = tk.Label(root, text='Local: offline, free, one photo.',
                                    fg='#777', font=('Segoe UI', 9))
        self.engine_note.pack()
        row = tk.Frame(root); row.pack(pady=8)
        tk.Button(row, text='Choose photo...', command=self.choose, width=22).pack(side='left', padx=4)
        tk.Button(row, text='Choose 4 views...', command=self.choose_four, width=20).pack(side='left', padx=4)
        self.btn = tk.Button(root, text='Convert', command=self.convert, width=22,
                             bg='#b3122b', fg='white', state='disabled')
        self.btn.pack(pady=4)
        self.btn4 = tk.Button(root, text='Convert 4 views (front, left, back, right)...',
                              command=self.convert_four, width=44, state='disabled')
        self.btn4.pack(pady=2)
        self.log = tk.Text(root, height=10, width=64)
        self.log.pack(pady=8)
        self.outdir = None
        self.four = []
        self.provider.trace_add('write', lambda *a: self.describe_engine())
        root.after(200, self.drain)

    def describe_engine(self):
        if self.provider.get() == 'tripo':
            note = ('Tripo: online, paid per model, uses your own key (%s). '
                    'Local stays the default.' % tripo.key_hint())
        else:
            note = 'Local: offline, free, one photo. Nothing leaves this computer.'
        self.engine_note.config(text=note)

    def tripo_settings(self):
        """Paste the key once. It is stored locally and shown back only as its last four."""
        win = tk.Toplevel(self.root)
        win.title('Tripo API key')
        win.transient(self.root)
        tk.Label(win, text='Paste your Tripo API key. It is saved on this computer only\n'
                           'and is sent to nothing except Tripo\'s API.',
                 justify='left', font=('Segoe UI', 9)).pack(padx=12, pady=(12, 6))
        entry = tk.Entry(win, width=46, show='*')
        entry.pack(padx=12)
        current = tripo.get_key()
        if current:
            entry.insert(0, current)
        tk.Label(win, text='Currently: ' + tripo.key_hint(), fg='#777',
                 font=('Segoe UI', 8)).pack(pady=4)

        def save():
            tripo.set_key(entry.get())
            entry.delete(0, 'end')
            win.destroy()
            self.describe_engine()
            self.say('Tripo key saved locally (%s).' % tripo.key_hint())

        def clear():
            tripo.set_key('')
            win.destroy()
            self.describe_engine()
            self.say('Tripo key removed from this computer.')

        row = tk.Frame(win); row.pack(pady=10)
        tk.Button(row, text='Save', command=save, bg='#b3122b', fg='white', width=12).pack(side='left', padx=6)
        tk.Button(row, text='Remove key', command=clear, width=12).pack(side='left', padx=6)
        win.grab_set()

    def set_icon(self, root):
        """Window icon from the branding assets; never generated, always the shipped file."""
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

    def choose(self):
        p = filedialog.askopenfilename(filetypes=[('Images', '*.jpg *.jpeg *.png *.webp *.bmp')])
        if p:
            self.path = p
            self.lbl.config(text=os.path.basename(p))
            self.btn.config(state='normal')

    def choose_four(self):
        ps = filedialog.askopenfilenames(
            title='Pick 4 photos in order: front, left, back, right',
            filetypes=[('Images', '*.jpg *.jpeg *.png *.webp *.bmp')])
        if len(ps) != 4:
            messagebox.showinfo('MORVEX', 'Pick exactly four photos: front, left, back, right.')
            return
        self.four = list(ps)
        self.lbl.config(text='4 views: ' + ', '.join(os.path.basename(p) for p in self.four))
        self.btn4.config(state='normal')

    def say(self, msg):
        self.log.insert('end', msg + '\n')
        self.log.see('end')

    def pick_box(self, path):
        """Let the user drag a rectangle over the object. Returns fractions or None.
        The box is the whole point: the model does not know which object he means."""
        try:
            from PIL import Image, ImageTk
        except Exception:
            return None
        win = tk.Toplevel(self.root)
        win.title('Pick the object')
        win.transient(self.root)
        im = Image.open(path).convert('RGB')
        maxw, maxh = 760, 540
        scale = min(maxw / im.width, maxh / im.height, 1.0)
        disp = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))))
        photo = ImageTk.PhotoImage(disp)
        tk.Label(win, text='Drag a box around the object you want, then press Use this box.').pack(pady=6)
        canvas = tk.Canvas(win, width=disp.width, height=disp.height, cursor='crosshair')
        canvas.pack()
        canvas.create_image(0, 0, anchor='nw', image=photo)
        canvas.image = photo
        state = {'x0': None, 'y0': None, 'rect': None, 'box': None}

        def down(ev):
            state['x0'], state['y0'] = ev.x, ev.y
            if state['rect']:
                canvas.delete(state['rect'])
            state['rect'] = canvas.create_rectangle(ev.x, ev.y, ev.x, ev.y, outline='#b3122b', width=2)

        def move(ev):
            if state['rect']:
                canvas.coords(state['rect'], state['x0'], state['y0'], ev.x, ev.y)

        def up(ev):
            if state['x0'] is None:
                return
            x0, x1 = sorted((state['x0'], ev.x)); y0, y1 = sorted((state['y0'], ev.y))
            if x1 - x0 < 8 or y1 - y0 < 8:
                state['box'] = None
                return
            state['box'] = (x0 / disp.width, y0 / disp.height, x1 / disp.width, y1 / disp.height)

        canvas.bind('<ButtonPress-1>', down)
        canvas.bind('<B1-Motion>', move)
        canvas.bind('<ButtonRelease-1>', up)

        def use():
            win.destroy()

        def skip():
            state['box'] = None
            win.destroy()

        bar = tk.Frame(win); bar.pack(pady=8)
        tk.Button(bar, text='Use this box', command=use, bg='#b3122b', fg='white', width=16).pack(side='left', padx=6)
        tk.Button(bar, text='Skip (automatic)', command=skip, width=16).pack(side='left', padx=6)
        win.grab_set()
        self.root.wait_window(win)
        return state['box']

    def convert(self):
        if not self.path:
            return
        tripo_mode = self.provider.get() == 'tripo'
        box = None if tripo_mode else self.pick_box(self.path)
        self.btn.config(state='disabled')
        name = os.path.splitext(os.path.basename(self.path))[0]
        self.outdir = os.path.join(HERE, 'output', name)
        cmd = [sys.executable, os.path.join(HERE, 'worker.py'), self.path, self.outdir,
               '--mc', '256', '--texture', '1024',
               '--weights', os.path.join(HERE, 'weights', 'model_bf16.ckpt')]
        if tripo_mode:
            cmd += ['--provider', 'tripo']
        elif box:
            cmd += ['--crop-box', ','.join(f'{v:.4f}' for v in box)]
        threading.Thread(target=self.run, args=(cmd,), daemon=True).start()

    def convert_four(self):
        """Four photos in view order: front, left, back, right."""
        if len(self.four) != 4:
            return
        self.btn4.config(state='disabled')
        self.outdir = os.path.join(HERE, 'output',
                                   os.path.splitext(os.path.basename(self.four[0]))[0] + '_4views')
        cmd = [sys.executable, os.path.join(HERE, 'worker.py'), ','.join(self.four),
               self.outdir, '--multiview', '--max-image-size', '1000']
        if self.provider.get() == 'tripo':
            cmd += ['--provider', 'tripo']
        threading.Thread(target=self.run, args=(cmd,), daemon=True).start()

    def run(self, cmd):
        self.q.put('working... (one to two minutes on a laptop)')
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True)
            tail = [l for l in proc.stdout.splitlines() if l.startswith(('RESULT', 'ERROR'))]
            self.q.put(tail[-1] if tail else 'no result line; see log')
        except Exception as e:
            self.q.put('failed: %r' % (e,))
        self.q.put('__done__')

    def drain(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m == '__done__':
                    self.btn.config(state='normal')
                    self.btn4.config(state='normal' if len(self.four) == 4 else 'disabled')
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


if __name__ == '__main__':
    ok, problems = preflight.check()
    if not ok:
        preflight.report(problems)
        try:
            r = tk.Tk(); r.withdraw()
            messagebox.showerror('MORVEX cannot start', '\n\n'.join(problems))
            r.destroy()
        except Exception:
            pass
        raise SystemExit(1)
    root = tk.Tk()
    App(root)
    root.mainloop()
