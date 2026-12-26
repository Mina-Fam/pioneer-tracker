"""The drawing of a factory: boxes with pictures on a grid and the belts between them. Drag the ground to move, a box to put it somewhere else, scroll to zoom. It only draws when something changes."""
import math, os
import tkinter as tk
import lines as flow

W, H, COL, ROW = 188, 62, 290, 84                 # a box, and from one box to the next, at full size
BELT, PIPE, SHORT = '#d08b4a', '#5b9bd8', '#e5533d'
EDGE = {'ore': '#7fd8c4', 'short': SHORT, 'out': '#93e07a', 'sink': '#fa9549', 'make': '#565b66'}


class Flow:
    LEAST, MOST = .12, 1.6                        # how far you can zoom
    SAID = 'Drag to move, scroll to zoom, click for more'

    def __init__(self, r, tr, log, art, picked, moved):
        self.r, self.tr, self.log, self.art, self.picked, self.moved = r, tr, log, art, picked, moved
        self.pics, self.nodes, self.lines, self.at, self.via, self.put = {}, {}, [], {}, {}, {}; self.key = self.shape = self.chosen = self.wait = self.hold = self.hot = None; self.on = self.free = False; self.x = self.y = 0; self.k = 1
        f = self.f = tk.Frame(r); f.columnconfigure(0, weight=1); f.rowconfigure(0, weight=1)
        c = self.c = tk.Canvas(f, highlightthickness=0, bg='#0e1016', cursor='fleur', width=300, height=300); c.grid(row=0, column=0, sticky='nswe'); self.b = {}
        self.top = tk.Frame(c, bg='#0e1016'); self.top.place(relx=1, x=-6, y=6, anchor='ne')
        for k, t, do in (('tidy', 'Tidy up', self.tidy), ('all', 'Show all', self.whole), ('-', '\u2212', lambda: self.zoom(1 / 1.3)), ('+', '+', lambda: self.zoom(1.3))):
            self.b[k] = tk.Button(self.top, text=t, command=do, relief='flat', bd=0, padx=8, pady=2, cursor='hand2'); self.b[k].pack(side='left', padx=(1, 0)); self.b[k].said = t
        self.foot = tk.Label(f, anchor='w'); self.foot.grid(row=1, column=0, sticky='we', pady=(3, 0))
        c.bind('<Configure>', self.size); c.bind('<Button-1>', self.press); c.bind('<B1-Motion>', self.pull); c.bind('<ButtonRelease-1>', self.drop); self.fit = True
        c.bind('<MouseWheel>', lambda e: self.zoom(1.2 if e.delta > 0 else 1 / 1.2, e.x, e.y) or 'break'); c.bind('<Motion>', self.point); c.bind('<Leave>', lambda e: self.point(None))

    def paint(self, look, font):
        bg, btn, sel, fg, dim = look; self.f.config(bg=bg); self.foot.config(bg=bg, fg=dim, font=font(('Segoe UI Semibold', 9)))
        for b in self.b.values(): b.config(bg=btn, fg=fg, activebackground=sel, activeforeground=fg, font=font(('Segoe UI Semibold', 9)), text=self.tr(b.said))

    def show(self, key, nodes, lines, put, chosen, empty, fixed=None):
        """nodes: {id: {kind, art, name, more: [text], edge}}, lines: [(from, to, text, wet, short)], put: {id: [x, y]} moved by hand, chosen: the box that is lit, empty: what to say when there is nothing, fixed: {id: (x, y)} when the boxes stand like on the map."""
        shape = (key, tuple(sorted(nodes)), tuple(sorted({(a, b) for a, b, *_ in lines})))
        if fixed is not None: self.fit = self.fit or key != self.key or len(nodes) != len(self.nodes); self.at, self.via, self.shape, self.key = fixed, {}, None, key
        elif shape != self.shape:
            cols, via = flow.places(nodes, [(a, b, 0, 0) for a, b, *_ in lines]); self.at = {k: (x * COL, y * ROW) for k, (x, y) in cols.items()}; self.via = {w: [(x * COL, y * ROW) for x, y in l] for w, l in via.items()}
            self.fit = self.fit or key != self.key or len(nodes) != len(self.nodes); self.shape, self.key = shape, key
        self.nodes, self.lines, self.put, self.chosen, self.empty, self.on = nodes, lines, put, chosen, empty, True; self.free = fixed is not None; self.later()

    def hide(self): self.on = False; self.c.delete('all'); self.pics.clear(); self.fit = True
    def room(self): return max(50, self.c.winfo_width()), max(50, self.c.winfo_height())
    def size(self, e): self.later()
    def spot(self, k): return self.put.get(k) or self.at[k]
    def rect(self, k): return (*self.spot(k), W, H)
    def snap(self, v): return round(v)
    def tidy(self): self.put.clear(); self.moved(); self.fit = True; self.later()
    def whole(self): self.fit = 'all'; self.later()
    def look(self, low):                          # everything in sight, but never bigger than full size. A big factory starts at its left end, so the words can be read
        l = [self.rect(k) for k in self.nodes]; w, h = self.room()
        if not l: return
        a, b, c, d = min(x[0] for x in l), min(x[1] for x in l), max(x[0] + x[2] for x in l), max(x[1] + x[3] for x in l)
        k = self.k = max(low, min(self.MOST if self.MOST > 2 else 1, (w - 30) / (c - a), (h - 64) / (d - b))); self.x = (a + c) / 2 - w / 2 / k if (c - a) * k <= w - 20 else a - 15 / k; self.y = (b + d) / 2 - (h + 30) / 2 / k if (d - b) * k <= h - 50 else b - 44 / k

    def zoom(self, by, x=None, y=None):
        w, h = self.room(); x, y = (w / 2, h / 2) if x is None else (x, y); n = max(self.LEAST, min(self.MOST, self.k * by)); self.x += x / self.k - x / n; self.y += y / self.k - y / n; self.k = n; self.later()

    def under(self, e):
        x, y = self.x + e.x / self.k, self.y + e.y / self.k
        return next((k for k in reversed(list(self.nodes)) if (p := self.rect(k))[0] <= x <= p[0] + p[2] and p[1] <= y <= p[1] + p[3]), None)

    def press(self, e): k = self.under(e); self.hold = [e.x, e.y, k, *(self.spot(k) if k else (self.x, self.y)), False]
    def pull(self, e):
        if not self.hold: return
        x, y, k, a, b, far = self.hold; dx, dy = (e.x - x) / self.k, (e.y - y) / self.k
        if not far and abs(e.x - x) + abs(e.y - y) < 5: return
        self.hold[5] = True
        if k: self.put[k] = [self.snap(a + dx), self.snap(b + dy)]
        else: self.x, self.y = a - dx, b - dy
        self.later()

    def drop(self, e):
        h, self.hold = self.hold, None
        if h and h[5]: h[2] and self.moved()
        elif h: self.picked(h[2])

    def later(self):
        if self.on and not self.wait: self.wait = self.r.after(16, self.draw)

    def picture(self, name, z):
        small = 0 if z >= .97 else 1 if z >= .66 else 2 if z >= .48 else 3      # 48, 32, 24 and 16 pixels
        if (name, small) not in self.pics:
            try: p = tk.PhotoImage(master=self.r, file=os.path.join(self.art, name + '.png')); self.pics[name, small] = p if not small else p.zoom(2).subsample(3) if small == 1 else p.subsample(small)
            except tk.TclError: self.pics[name, small] = None
        return self.pics[name, small]

    def across(self, a, b, ends):                 # a belt between two boxes that stand anywhere: from the side that looks at the other one
        (x, y), (p, q) = self.spot(a), self.spot(b); dx, dy = p - x, q - y; at, to = ends[0][1] - y, ends[1][1] - q
        if abs(dx) > W * 1.05 or abs(dx) * H > abs(dy) * W:
            s = 1 if dx > 0 else -1; u, v = x + (W if s > 0 else 0), p + (0 if s > 0 else W); m = abs(v - u) / 2; return [(u, y + at), (u + s * m, y + at), (v - s * m, q + to), (v, q + to)], (-12 * s, -6, -12 * s, 6)
        s = 1 if dy > 0 else -1; u, v = y + (H if s > 0 else 0), q + (0 if s > 0 else H); m = abs(v - u) / 2; f, g = x + W * (.2 + .6 * at / H), p + W * (.2 + .6 * to / H); return [(f, u), (f, u + s * m), (g, v - s * m), (g, v)], (-6, -12 * s, 6, -12 * s)

    def draw(self):
        self.wait = None
        if not self.on: return
        c, (w, h) = self.c, self.room(); c.delete('all')
        if self.fit and w > 60 and self.c.winfo_ismapped(): low = .12 if self.fit == 'all' else .5; self.fit = False; self.look(low)
        z, k0 = self.k, 48 * self.k * (4 if self.k < .3 else 2 if self.k < .6 else 1); X, Y = (lambda x: (x - self.x) * z), (lambda y: (y - self.y) * z); text = lambda n: ('Segoe UI Semibold', -max(1, round(n * z)))
        for a, b, o in ((w, h, 0), (h, w, 1)):    # the ground: squares, like foundations
            p = -((self.y if o else self.x) * z) % k0
            while p < a: c.create_line(*((0, p, b, p) if o else (p, 0, p, b)), fill='#181b24'); p += k0
        if not self.nodes: c.create_text(w / 2, h / 2, text=self.tr(self.empty), fill='#8b90a0', font=('Segoe UI Semibold', 11), width=w - 60, justify='center'); return self.point(None)
        lit = self.hot or self.chosen; sides, many = {}, {}
        for a, b, *_ in self.lines: many[a, 1] = many.get((a, 1), 0) + 1; many[b, 0] = many.get((b, 0), 0) + 1
        def door(k, side): n = sides[k, side] = sides.get((k, side), 0) + 1; x, y = self.spot(k); return x + W * side, y + H * n / (many[k, side] + 1)      # every belt its own place on the box
        ends = {}
        for n, (a, b, *_) in sorted(enumerate(self.lines), key=lambda x: self.spot(x[1][1])[1]): ends[n] = [door(a, 1)]
        for n, (a, b, *_) in sorted(enumerate(self.lines), key=lambda x: self.spot(x[1][0])[1]): ends[n].append(door(b, 0))
        for n, (a, b, said, wet, short) in sorted(enumerate(self.lines), key=lambda x: lit in x[1][:2]):
            (x, y), (p, q) = ends[n]; way = [] if a in self.put or b in self.put else [v for u, t in self.via.get((a, b), []) for v in ((u + 6, t + H / 2), (u + W - 6, t + H / 2))]
            bow = max(30, min(90, abs(p - x) / 2)); pts = [(x, y), (x + bow, y), *way, (p - bow, q), (p - 9, q)]; tip = (-12, -6, -12, 6)
            if self.free: pts, tip = self.across(a, b, ends[n])
            (x, y), (p, q) = pts[0], pts[-1] if self.free else (p, q); flat = [v for u, t in pts for v in (X(u), Y(t))]; on = lit in (a, b); col = SHORT if short else PIPE if wet else BELT
            if lit and not on: col = '#343843'
            c.create_line(*flat, smooth=True, fill='#07080b', width=max(3, 9 * z)); c.create_line(*flat, smooth=True, fill=col, width=max(1, (5 if on else 4) * z))
            c.create_polygon(X(p), Y(q), X(p + tip[0]), Y(q + tip[1]), X(p + tip[2]), Y(q + tip[3]), fill=col)
            if z >= .5 and (not lit or on):
                if way: u, t = way[0]; u += W / 2
                else: u, t = (x + p) / 2, (y + q) / 2
                t_ = c.create_text(X(u), Y(t), text=said, fill='#e8eaf0', font=text(12)); g = c.bbox(t_); c.tag_lower(c.create_rectangle(g[0] - 3, g[1] - 1, g[2] + 3, g[3] + 1, fill='#0e1016', outline=''), t_)
        for k, n in self.nodes.items():
            x, y = self.spot(k); a, b, p, q = X(x), Y(y), X(x + W), Y(y + H)
            if p < 0 or q < 0 or a > w or b > h: continue
            c.create_rectangle(a, b, p, q, fill='#2b303d' if k == self.chosen else '#1b1e27', outline='#ffffff' if k == self.chosen else n.get('edge') or EDGE[n['kind']], width=max(1, 2 * z))
            art = self.picture(n['art'], z) if z >= .3 and n.get('art') else None; left = x + 8
            if art: c.create_image(X(x + 30), Y(y + H / 2), image=art); left = x + 58
            if z >= .34:
                t = c.create_text(X(left), Y(y + 6), text=n['name'], anchor='nw', fill='#ffffff', font=text(13), width=(x + W - left - 4) * z); low = c.bbox(t)[3]
                if low - Y(y) > 25 * z and len(n['more']) > 1: t = c.create_text(X(left), low, text=n['more'][0] + '  ' + n['more'][1] if len(n['more'][0]) < 8 else n['more'][0], anchor='nw', fill=n.get('tone') or '#aab0c0', font=text(11))
                else: t = c.create_text(X(left), low + z, text='\n'.join(n['more'][:2]), anchor='nw', fill=n.get('tone') or '#aab0c0', font=text(11))
                wide = c.bbox(t)[2] - X(left); room = (x + W - left - 4) * z
                if wide > room: c.itemconfig(t, font=text(max(7, 11 * room / wide)))      # long words: smaller, never over the edge
        self.point(None, False)

    def point(self, e, again=True):               # the box under the mouse and its belts light up
        k = self.under(e) if e and self.nodes else self.hot if not again else None; self.c.config(cursor='hand2' if k else 'fleur')
        n = self.nodes.get(k); self.foot.config(text='  '.join([n['name'], *n['more']]) if n else self.tr(self.SAID))
        if k != self.hot and again: self.hot = k; self.later()
