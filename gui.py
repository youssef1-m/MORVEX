"""Simple desktop window: pick a photo, press Convert, get GLB/OBJ/STL.

Runs the same pipeline as worker.py. Kept deliberately plain so it works on a
school laptop with no admin rights and no internet.
"""
import os, queue, subprocess, sys, threading
import tkinter as tk
from tkinter import filedialog, messagebox

from version import VERSION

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

    def choose(self):
        p = filedialog.askopenfilename(filetypes=[('Images', '*.jpg *.jpeg *.png *.webp *.bmp')])
        if p:
            self.path = p
            self.lbl.config(text=os.path.basename(p))
            self.btn.config(state='normal')

    def say(self, msg):
        self.log.insert('end', msg + '\n')
        self.log.see('end')

    def convert(self):
        if not self.path:
            return
        self.btn.config(state='disabled')
        name = os.path.splitext(os.path.basename(self.path))[0]
        self.outdir = os.path.join(HERE, 'output', name)
        cmd = [sys.executable, os.path.join(HERE, 'worker.py'), self.path, self.outdir,
               '--mc', '256', '--texture', '1024', '--weights', os.path.join(HERE, 'weights', 'model_bf16.ckpt')]
        threading.Thread(target=self.run, args=(cmd,), daemon=True).start()

    def run(self, cmd):
        self.q.put('working...')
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
    root = tk.Tk()
    App(root)
    root.mainloop()
