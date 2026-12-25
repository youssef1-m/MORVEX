"""Simple desktop window: pick a photo, press Convert, get GLB/OBJ/STL.

Runs the same pipeline as worker.py. Kept deliberately plain so it works on a
school laptop with no admin rights and no internet.
"""
import os, queue, subprocess, sys, threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from version import VERSION
import preflight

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
        q = tk.Frame(root); q.pack(pady=(2, 4))
        tk.Label(q, text='Quality:', font=('Segoe UI', 9)).pack(side='left')
        self.quality = tk.StringVar(value='fast')
        tk.OptionMenu(q, self.quality, 'fast', 'high').pack(side='left', padx=6)
        self.qnote = tk.Label(q, text='fast: about 1-2 minutes', fg='#777',
                              font=('Segoe UI', 9))
        self.qnote.pack(side='left')
        self.quality.trace_add('write', lambda *a: self.describe_quality())
        tk.Button(root, text='Choose photo...', command=self.choose, width=22).pack(pady=8)
        self.btn = tk.Button(root, text='Convert', command=self.convert, width=22,
                             bg='#b3122b', fg='white', state='disabled')
        self.btn.pack(pady=4)
        self.log = tk.Text(root, height=10, width=64)
        self.log.pack(pady=8)
        self.outdir = None
        root.after(200, self.drain)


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

    def describe_quality(self):
        if self.quality.get() == 'high':
            self.qnote.config(text='high: more detail, about 4-6 minutes')
        else:
            self.qnote.config(text='fast: about 1-2 minutes')

    def choose(self):
        p = filedialog.askopenfilename(filetypes=[('Images', '*.jpg *.jpeg *.png *.webp *.bmp')])
        if p:
            self.path = p
            self.lbl.config(text=os.path.basename(p))
            self.btn.config(state='normal')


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
        box = self.pick_box(self.path)
        self.btn.config(state='disabled')
        name = os.path.splitext(os.path.basename(self.path))[0]
        self.outdir = os.path.join(HERE, 'output', name)
        cmd = [sys.executable, os.path.join(HERE, 'worker.py'), self.path, self.outdir,
               '--quality', self.quality.get(),
               '--weights', os.path.join(HERE, 'weights', 'model_bf16.ckpt')]
        if box:
            cmd += ['--crop-box', ','.join(f'{v:.4f}' for v in box)]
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
