"""The map window: the world map with dots on it. Drag to move, scroll to zoom. It only draws when something changes, and lets go of the picture when it closes."""
import math
import tkinter as tk
import gamemap

NEAR, FAR = .25, 14                               # metres in a pixel: closest, furthest


class Map:
    def __init__(self, r, keep, tr, under, saved, log, close):
        self.r, self.keep, self.tr, self.under, self.saved, self.log = r, keep, tr, under, saved, log
        self.pic = self.photo = self.wait = self.path = self.me = None; self.layers, self.on, self.hot = [], False, None
        w = self.w = tk.Toplevel(r); w.withdraw(); w.overrideredirect(True); w.title('Pioneer Tracker map'); w.columnconfigure(0, weight=1); w.rowconfigure(1, weight=1)
        self.bar = tk.Frame(w); self.bar.grid(row=0, column=0, sticky='we', padx=8, pady=(6, 4)); self.bar.columnconfigure(0, weight=1)
        self.name = tk.Label(self.bar, anchor='w'); self.name.grid(row=0, column=0, sticky='we'); self.b = {}
        for i, (k, t, do) in enumerate((('me', 'Me', self.home), ('all', 'Whole map', self.whole), ('-', '\u2212', lambda: self.zoom(1.5)), ('+', '+', lambda: self.zoom(1 / 1.5)), ('x', '\u2715', close))):
            self.b[k] = tk.Button(self.bar, text=t, command=do, relief='flat', bd=0, padx=8, pady=2, cursor='hand2'); self.b[k].grid(row=0, column=1 + i, padx=(6, 0))
        c = self.c = tk.Canvas(w, highlightthickness=0, bg='#0b0d12', cursor='fleur'); c.grid(row=1, column=0, sticky='nswe', padx=8)
        self.foot = tk.Label(w, anchor='w'); self.foot.grid(row=2, column=0, sticky='we', padx=8, pady=(3, 5)); self.grip = tk.Label(w, text='\u25e2', cursor='size_nw_se', padx=2); self.grip.place(relx=1, rely=1, anchor='se')
        self.back = c.create_image(0, 0, anchor='nw')
        c.bind('<Configure>', lambda e: self.later())
        c.bind('<Button-1>', lambda e: setattr(self, 'hold', (e.x, e.y, *self.at[:2]))); c.bind('<B1-Motion>', self.pull); c.bind('<ButtonRelease-1>', lambda e: self.saved())
        c.bind('<MouseWheel>', lambda e: self.zoom(1 / 1.25 if e.delta > 0 else 1.25, e.x, e.y) or 'break'); c.bind('<Motion>', self.point); c.bind('<Leave>', lambda e: self.point(None)); w.bind('<MouseWheel>', lambda e: 'break')
        for x in (self.name, self.foot): x.bind('<Button-1>', lambda e: setattr(self, 'grab', (e.x_root, e.y_root, *self.box[:2]))); x.bind('<B1-Motion>', self.move); x.bind('<ButtonRelease-1>', lambda e: self.saved())
        self.grip.bind('<Button-1>', lambda e: setattr(self, 'grab', (e.x_root, e.y_root, *self.box[2:]))); self.grip.bind('<B1-Motion>', self.size); self.grip.bind('<ButtonRelease-1>', lambda e: self.saved())
        good = lambda l, n: isinstance(l, list) and len(l) == n and all(type(v) in (int, float) and abs(v) < 1e5 for v in l)
        self.box = list(map(int, keep['box'])) if good(keep.get('box'), 4) else None; self.at = list(keep['at']) if good(keep.get('at'), 3) else None      # at: metres at the top left corner, metres in a pixel
        if self.box: self.box[2:] = [max(420, self.box[2]), max(320, self.box[3])]
        if self.at: self.at[2] = max(NEAR, min(FAR, self.at[2]))

    def paint(self, look, font):                  # the colours and letters of the tracker
        bg, btn, sel, title, fg, dim = look; self.w.config(bg=bg, highlightthickness=1, highlightbackground=sel); self.bar.config(bg=bg); self.name.config(bg=bg, fg=title, font=font(('Segoe UI', 10, 'bold')), text=self.tr('MAP')); self.foot.config(bg=bg, fg=dim, font=font(('Segoe UI Semibold', 9))); self.grip.config(bg=bg, fg=dim)
        for k, b in self.b.items(): b.config(bg=btn, fg=fg, activebackground=sel, activeforeground=fg, font=font(('Segoe UI Semibold', 9)), text=self.tr({'me': 'Me', 'all': 'Whole map'}.get(k, b.cget('text'))))

    def show(self, path, layers, me, beside):
        """layers: [(colour of the ring, colour inside, size, [(x, y, text)])], me: where the player is, beside: the tracker on the screen (left, top, width)."""
        self.layers, self.me = layers, me
        if path != self.path or path and not self.pic and not self.on:
            self.path = path; self.free()
            try: self.pic = gamemap.Picture(path) if path else None
            except OSError as e: self.log(type(e), e)
        if not self.box or not self.under(self.box[0] + 40, self.box[1] + 10):
            l, t, w = beside; s = self.under(l + 20, t + 10); L, T, R, B = (s.left, s.top, s.right, s.bottom) if s else (0, 0, 1280, 720); right, left = R - l - w - 12, l - L - 12; wide = max(420, min(900, max(right, left))); high = max(320, min(820, B - max(T, t)))
            self.box = [l + w + 6 if right >= left else l - wide - 6, max(T, min(t, B - high)), wide, high]
        self.on = True; self.place(); self.w.update_idletasks()
        if not self.at: self.whole()
        self.later()

    def hide(self): self.on = False; self.w.withdraw(); self.free()
    def free(self):                               # 48 MB that nobody needs while it is closed
        if self.pic: self.pic.close(); self.pic = None
        self.photo = None; self.c.itemconfig(self.back, image='')

    def place(self): self.w.geometry('%dx%d+%d+%d' % (*self.box[2:], *self.box[:2]))
    def move(self, e):
        x, y = self.grab[2] + e.x_root - self.grab[0], self.grab[3] + e.y_root - self.grab[1]
        if self.under(e.x_root, e.y_root): self.box[:2] = x, y; self.place()

    def size(self, e): self.box[2:] = max(420, self.grab[2] + e.x_root - self.grab[0]), max(320, self.grab[3] + e.y_root - self.grab[1]); self.place(); self.later()
    def room(self): w, h = self.c.winfo_width(), self.c.winfo_height(); return (w, h) if w > 50 and h > 50 else (self.box[2] - 18, self.box[3] - 75)      # not on the screen yet
    def look_at(self, x, y, k): w, h = self.room(); self.at = [x - w * k / 2, y - h * k / 2, k]; self.later(); self.saved()
    def home(self): self.look_at(*self.me[:2], min(self.at[2], 1.5)) if self.me else None
    def whole(self): w, h = self.room(); self.look_at(gamemap.WEST + gamemap.SIZE / 2, gamemap.NORTH + gamemap.SIZE / 2, min(FAR, gamemap.SIZE / min(w, h)))
    def zoom(self, by, x=None, y=None):           # what is under the mouse stays under the mouse
        w, h = self.room(); x, y = w / 2 if x is None else x, h / 2 if y is None else y; a, b, k = self.at; n = max(NEAR, min(FAR, k * by)); self.at = [a + x * (k - n), b + y * (k - n), n]; self.later()

    def pull(self, e):
        x, y, a, b = self.hold; k = self.at[2]; w, h = self.room(); clamp = lambda v, low, size: max(low - size / 2, min(low + gamemap.SIZE - size / 2, v))
        self.at[:2] = clamp(a - (e.x - x) * k, gamemap.WEST, w * k), clamp(b - (e.y - y) * k, gamemap.NORTH, h * k); self.later()

    def later(self):                              # not more often than the eye can see
        if not self.wait: self.wait = self.r.after(16, self.draw)

    def draw(self):
        self.wait = None
        if not self.on or not self.at: return
        c = self.c; w, h = self.room(); a, b, k = self.at; c.delete('dot')
        if self.pic: self.photo = tk.PhotoImage(master=c, data=self.pic.view(a, b, k, (w + 3) // 4 * 4, h), format='ppm'); c.itemconfig(self.back, image=self.photo)
        grow = max(.8, min(1.7, 1.9 - math.log2(k) * .3)); self.dots = []
        for ring, colour, size, l in self.layers:
            s = size * grow
            for x, y, text in l:
                p, q = (x - a) / k, (y - b) / k
                if -s < p < w + s and -s < q < h + s: c.create_oval(p - s - 1, q - s - 1, p + s + 1, q + s + 1, fill=ring, outline='#0b0d12', tags='dot'); c.create_oval(p - s * .5, q - s * .5, p + s * .5, q + s * .5, fill=colour, outline='#0b0d12', tags='dot'); self.dots.append((p, q, s, text))
        if self.me:
            p, q = (self.me[0] - a) / k, (self.me[1] - b) / k; c.create_oval(p - 13, q - 13, p + 13, q + 13, outline='#ffffff', width=2, tags='dot'); c.create_oval(p - 7, q - 7, p + 7, q + 7, fill='#fa9549', outline='#ffffff', width=2, tags='dot'); self.dots.append((p, q, 12, self.tr('You, at the last save')))
        self.point(self.hot)

    def point(self, e):                           # what is under the mouse
        c = self.c; c.delete('tip'); self.hot = e
        if not e or not self.at: self.foot.config(text=self.tr('Drag the map to move, scroll to zoom')); return
        a, b, k = self.at; self.foot.config(text=f'{a + e.x * k:.0f}, {b + e.y * k:.0f}')
        near = min(((math.hypot(p - e.x, q - e.y), t) for p, q, s, t in getattr(self, 'dots', ()) if math.hypot(p - e.x, q - e.y) <= s + 3), default=None)
        if near:
            t = c.create_text(e.x + 14, e.y + 16, text=near[1], anchor='nw', fill='#ffffff', font=('Segoe UI Semibold', 10), tags='tip'); x, y, X, Y = c.bbox(t); w, h = self.room(); dx, dy = min(0, w - X - 8), -(Y - y) - 34 if Y > h - 6 else 0
            c.move(t, dx, dy); c.tag_lower(c.create_rectangle(x + dx - 6, y + dy - 3, X + dx + 6, Y + dy + 3, fill='#0b0d12', outline='#565b66', tags='tip'), t)
