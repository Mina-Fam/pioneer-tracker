"""The map on the MAP page: the world with dots on it. Drag to move, scroll to zoom. It only draws when something changes, and lets go of the picture when it closes."""
import math, os
import tkinter as tk
import gamemap

NEAR, FAR = .25, 16                               # metres in a pixel: closest, furthest
CLOSE = 4.5                                       # from here the dots get their pictures


class Map:
    def __init__(self, r, keep, tr, saved, log, copy):
        self.r, self.keep, self.tr, self.saved, self.log, self.copy = r, keep, tr, saved, log, copy
        self.pic = self.photo = self.wait = self.path = self.me = self.hot = self.at = self.now = None; self.layers, self.stops, self.dots, self.on, self.hold, self.art = [], [], [], False, None, {}
        f = self.f = tk.Frame(r); f.columnconfigure(0, weight=1); f.rowconfigure(0, weight=1)
        c = self.c = tk.Canvas(f, highlightthickness=0, bg='#0b0d12', cursor='fleur', width=300, height=300); c.grid(row=0, column=0, sticky='nswe'); self.b = {}
        self.top = tk.Frame(c, bg='#0b0d12'); self.top.place(relx=1, x=-6, y=6, anchor='ne')
        for k, t, do in (('me', 'You', self.home), ('all', 'Show all', self.whole), ('-', '\u2212', lambda: self.zoom(1.5)), ('+', '+', lambda: self.zoom(1 / 1.5))):
            self.b[k] = tk.Button(self.top, text=t, command=do, relief='flat', bd=0, padx=8, pady=2, cursor='hand2'); self.b[k].pack(side='left', padx=(1, 0)); self.b[k].said = t
        self.foot = tk.Label(f, anchor='w'); self.foot.grid(row=1, column=0, sticky='we', pady=(3, 0)); self.back = c.create_image(0, 0, anchor='nw')
        c.bind('<Configure>', lambda e: self.later()); c.bind('<Button-1>', self.press); c.bind('<B1-Motion>', self.pull); c.bind('<ButtonRelease-1>', self.drop)
        c.bind('<MouseWheel>', lambda e: self.zoom(1 / 1.25 if e.delta > 0 else 1.25, e.x, e.y) or 'break'); c.bind('<Motion>', self.point); c.bind('<Leave>', lambda e: self.point(None))
        at = keep.get('at')
        if isinstance(at, list) and len(at) == 3 and all(type(v) in (int, float) and abs(v) < 1e5 for v in at): self.at = [at[0], at[1], max(NEAR, min(FAR, at[2]))]      # metres in the middle, metres in a pixel

    def paint(self, look, font):                  # the colours and letters of the tracker
        bg, btn, sel, fg, dim = look; self.f.config(bg=bg); self.foot.config(bg=bg, fg=dim, font=font(('Segoe UI Semibold', 9)))
        for b in self.b.values(): b.config(bg=btn, fg=fg, activebackground=sel, activeforeground=fg, font=font(('Segoe UI Semibold', 9)), text=self.tr(b.said))

    def picture(self, k):                         # of ore or loot, None if there is none
        if k not in self.art:
            try: self.art[k] = tk.PhotoImage(master=self.r, file=os.path.join(os.path.dirname(self.path or ''), 'icons', k + '.png'))
            except tk.TclError: self.art[k] = None
        return self.art[k]

    def show(self, path, layers, me, stops):
        """layers: [(picture, colour, ring, [(x, y, text)], True = with a tick: in use)], me: where the player is, stops: [(number, x, y, text)] of the route in order, the next one first."""
        self.layers, self.me, self.stops = layers, me, stops
        if path != self.path or path and not self.pic and not self.on:
            self.free(); self.path = path; self.art = {}
            try: self.pic = gamemap.Picture(path) if path else None
            except OSError as e: self.log(type(e), e)
        self.on = True
        if not self.at: self.look_at(*(me[:2] if me else (gamemap.WEST + gamemap.SIZE / 2, gamemap.NORTH + gamemap.SIZE / 2)), 2.5 if me else 10)
        self.later()

    def live(self, now, me):                      # from the mod: where you, your friends and the next stop are
        self.now, self.me = now, me or self.me; self.later()

    def hide(self): self.on = False; self.free()
    def free(self):                               # 48 MB that nobody needs while it is closed
        if self.pic: self.pic.close(); self.pic = None
        self.photo = None; self.c.itemconfig(self.back, image=''); self.c.delete('dot')

    def room(self): return max(50, self.c.winfo_width()), max(50, self.c.winfo_height())
    def look_at(self, x, y, k): self.at = [x, y, k]; self.later(); self.saved(self.at)
    def home(self): self.look_at(*self.me[:2], min(self.at[2], 1.5)) if self.me else None
    def whole(self): self.look_at(gamemap.WEST + gamemap.SIZE / 2, gamemap.NORTH + gamemap.SIZE / 2, min(FAR, gamemap.SIZE / min(self.room())))
    def zoom(self, by, x=None, y=None):           # what is under the mouse stays under the mouse
        w, h = self.room(); dx, dy = (0, 0) if x is None else (x - w / 2, y - h / 2); a, b, k = self.at; n = max(NEAR, min(FAR, k * by)); self.look_at(a + dx * (k - n), b + dy * (k - n), n)

    def press(self, e): self.hold = [e.x, e.y, *self.at[:2], False]
    def pull(self, e):
        if not self.hold: return
        x, y, a, b, far = self.hold; k = self.at[2]; clamp = lambda v, low: max(low, min(low + gamemap.SIZE, v))
        if far or abs(e.x - x) + abs(e.y - y) > 4: self.hold[4] = True; self.at[:2] = clamp(a - (e.x - x) * k, gamemap.WEST), clamp(b - (e.y - y) * k, gamemap.NORTH); self.later()

    def drop(self, e):                            # a click on a dot copies where it is
        if self.hold and not self.hold[4] and (d := self.under(e)): self.copy(f'{d[4]:.0f}, {d[5]:.0f}'); self.foot.config(text=self.tr('Copied!'))
        elif self.hold: self.saved(self.at)
        self.hold = None

    def later(self):                              # not more often than the eye can see
        if self.on and not self.wait: self.wait = self.r.after(16, self.draw)

    def draw(self):
        self.wait = None
        if not self.on or not self.at: return
        c = self.c; w, h = self.room(); x0, y0, k = self.at; x0, y0 = x0 - w * k / 2, y0 - h * k / 2; c.delete('dot'); self.dots = []; big = k <= CLOSE
        if self.pic: self.photo = tk.PhotoImage(master=c, data=self.pic.view(x0, y0, k, (w + 3) // 4 * 4, h), format='ppm'); c.itemconfig(self.back, image=self.photo)
        for name, colour, ring, l, *busy in self.layers:
            art = self.picture(name) if big and name else None; s = 15 if art else 7 if big else 5
            for x, y, text in l:
                p, q = (x - x0) / k, (y - y0) / k
                if not (-s < p < w + s and -s < q < h + s): continue
                if art: c.create_oval(p - s, q - s, p + s, q + s, fill='#1b1e27', outline=ring, width=3, tags='dot'); c.create_image(p, q, image=art, tags='dot')
                else: c.create_oval(p - s, q - s, p + s, q + s, fill=colour, outline=ring, width=2, tags='dot')
                if any(busy) and big: c.create_oval(p + s - 9, q - s - 4, p + s + 5, q - s + 10, fill='#ffffff', outline='#0b0d12', tags='dot'); c.create_text(p + s - 2, q - s + 3, text='\u2713', fill='#0b0d12', font=('Segoe UI', 8, 'bold'), tags='dot')
                self.dots.append((p, q, s, text, x, y))
        way = ([self.me[:2]] if self.me else []) + [(x, y) for _, x, y, _ in self.stops]
        if self.stops and len(way) > 1:
            line = [v for x, y in way for v in ((x - x0) / k, (y - y0) / k)]; c.create_line(*line, fill='#0b0d12', width=6, joinstyle='round', tags='dot'); c.create_line(*line, fill='#fa9549', width=3, joinstyle='round', tags='dot')
            if self.me: c.create_line(*line[:4], fill='#ffffff', width=3, arrow='last', arrowshape=(14, 16, 6), tags='dot')
        for j, (n, x, y, text) in reversed(list(enumerate(self.stops))):      # the next one on top
            p, q, s = (x - x0) / k, (y - y0) / k, 11 if j else 14; c.create_oval(p - s, q - s, p + s, q + s, fill='#fa9549' if j else '#ffffff', outline='#0b0d12' if j else '#fa9549', width=2 if j else 3, tags='dot'); c.create_text(p, q, text=n, fill='#0b0d12', font=('Segoe UI', 9 if j else 11, 'bold'), tags='dot'); self.dots.append((p, q, s, text, x, y))
        if self.now:
            at = lambda v: ((v[0] - x0) / k, (v[1] - y0) / k); line = [v for t in self.now['way'] for v in at(t)]
            if len(line) > 3: c.create_line(*line, fill='#ffffff', width=6, joinstyle='round', tags='dot'); c.create_line(*line, fill='#1f6fff', width=3, joinstyle='round', tags='dot')
            if self.now['stop']: p, q = at(self.now['stop']['at']); c.create_oval(p - 8, q - 8, p + 8, q + 8, fill='#fa9549', outline='#ffffff', width=2, tags='dot'); self.dots.append((p, q, 8, 'GPS: ' + self.now['stop']['name'], *self.now['stop']['at'][:2]))
            for f in self.now['friends']: p, q = at(f['at']); c.create_oval(p - 7, q - 7, p + 7, q + 7, fill='#5fd35f', outline='#0b0d12', width=2, tags='dot'); [c.create_text(p + 12 + i, q + j, text=f['name'], anchor='w', fill=g, font=('Segoe UI Semibold', 10), tags='dot') for i, j, g in ((-1, -1, '#0b0d12'), (1, -1, '#0b0d12'), (-1, 1, '#0b0d12'), (1, 1, '#0b0d12'), (0, 0, '#5fd35f'))]; self.dots.append((p, q, 7, f['name'], *f['at'][:2]))
        if self.me:
            p, q = (self.me[0] - x0) / k, (self.me[1] - y0) / k; c.create_oval(p - 11, q - 11, p + 11, q + 11, outline='#ffffff', width=2, tags='dot'); c.create_oval(p - 6, q - 6, p + 6, q + 6, fill='#3d9bff', outline='#ffffff', width=2, tags='dot'); self.dots.append((p, q, 11, self.tr('You'), *self.me[:2]))
        self.point(self.hot)

    def under(self, e): l = [(math.hypot(d[0] - e.x, d[1] - e.y), n) for n, d in enumerate(self.dots) if math.hypot(d[0] - e.x, d[1] - e.y) <= d[2] + 2]; return self.dots[min(l)[1]] if l else None
    def point(self, e):                           # what is under the mouse
        c = self.c; c.delete('tip'); self.hot = e
        if not e or not self.at: self.foot.config(text=self.tr('Drag to move, scroll to zoom, click for more')); return
        w, h = self.room(); x, y, k = self.at; self.foot.config(text=f'{x + (e.x - w / 2) * k:.0f}, {y + (e.y - h / 2) * k:.0f}'); d = self.under(e); c.config(cursor='hand2' if d else 'fleur')
        if d:
            t = c.create_text(e.x + 14, e.y + 16, text=d[3], anchor='nw', fill='#ffffff', font=('Segoe UI Semibold', 10), tags='tip'); x, y, X, Y = c.bbox(t); dx, dy = min(0, w - X - 8), -(Y - y) - 34 if Y > h - 6 else 0
            c.move(t, dx, dy); c.tag_lower(c.create_rectangle(x + dx - 6, y + dy - 3, X + dx + 6, Y + dy + 3, fill='#0b0d12', outline='#565b66', tags='tip'), t)
