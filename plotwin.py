"""The floor plan on the LAYOUT page: real sizes on foundations of 8 x 8 m. Drag a row to put it somewhere else."""
import flowwin, plot

LINE = {'out': '#93e07a', 'in': flowwin.BELT}


class Plot(flowwin.Flow):
    LEAST, MOST = .6, 24                          # pixels for a metre
    SAID = 'Drag to move, scroll to zoom, click a row for more. One square is one foundation'

    def show(self, key, items, belts, put, chosen, empty):
        """items: {id: {at (x, y), size (wide, high) as it lies, turn, block (from plot.block, or None), art, name, more, lanes {(side, number): (text, wet)}}}, belts: [(from, number, to, number, wet)]."""
        self.fit = self.fit or key != self.key or set(items) != set(self.nodes); self.key, self.nodes, self.belts, self.put, self.chosen, self.empty, self.on = key, items, belts, put, chosen, empty, True; self.later()

    def spot(self, k): return self.put.get(k) or self.nodes[k]['at']
    def rect(self, k): return (*self.spot(k), *self.nodes[k]['size'])
    def snap(self, v): return round(v)

    def turn(self, k, x, y):                      # a place in a row to a place on the ground, for a row that is turned
        (a, b), n = self.spot(k), self.nodes[k]; w, h = n['size'] if n['turn'] % 2 == 0 else n['size'][::-1]
        p, q = [(x, y), (h - y, x), (w - x, h - y), (y, w - x)][n['turn'] % 4]; return a + p, b + q

    def draw(self):
        self.wait = None
        if not self.on: return
        c, (w, h) = self.c, self.room(); c.delete('all')
        if self.fit and w > 60 and c.winfo_ismapped(): self.look(self.LEAST); self.fit = False
        z = self.k; X, Y = (lambda x: (x - self.x) * z), (lambda y: (y - self.y) * z); text = lambda n: ('Segoe UI Semibold', -n)
        s = plot.FLOOR * z * (1 if plot.FLOOR * z > 7 else 5)
        for a, b, o in ((w, h, 0), (h, w, 1)):
            p = -((self.y if o else self.x) * z) % s
            while p < a: c.create_line(*((0, p, b, p) if o else (p, 0, p, b)), fill='#1f2430'); p += s
        if not self.nodes: c.create_text(w / 2, h / 2, text=self.tr(self.empty), fill='#8b90a0', font=('Segoe UI Semibold', 11), width=w - 60, justify='center'); return self.point(None)
        lit = self.hot or self.chosen; tone = lambda k, col: '#343843' if lit and lit != k else col
        for k, n in self.nodes.items():
            x, y, a, b = self.rect(k); B = n['block']; on = k == self.chosen
            c.create_rectangle(X(x), Y(y), X(x + a), Y(y + b), fill='#232836' if on else '#171b25', outline='#ffffff' if on else '#3b4254', width=2 if on else 1)
            if not B:
                art = self.picture(n['art'], min(1, a * z / 60)); art and c.create_image(X(x + a / 2), Y(y + b / 2), image=art); c.create_rectangle(X(x), Y(y), X(x + a), Y(y + b), outline='#ffffff' if on else '#6fa8ff', width=2)
                if a * z > 40: c.create_text(X(x + a / 2), Y(y + b) + 2, text=n['name'], anchor='n', fill='#c8ccd8', font=text(11))
                continue
            mw, ml = B['size']; r = lambda x, y, a, b: (lambda p, q: (X(p[0]), Y(p[1]), X(q[0]), Y(q[1])))(self.turn(k, x, y), self.turn(k, x + a, y + b))
            for y_, side, i, many, wide in B['lanes']:
                said, wet = n['lanes'].get((side, i), ('', False)); col = flowwin.PIPE if wet else LINE[side]; p, q = self.turn(k, 0, y_), self.turn(k, wide - mw / 2, y_); c.create_line(X(p[0]), Y(p[1]), X(q[0]), Y(q[1]), fill=col, width=max(1, 1.2 * z))
                for m in range(many):             # to every machine, with a splitter or merger in front of all but the last
                    x_ = (m + .5) * mw + (i - (sum(1 for l in B['lanes'] if l[1] == side) // B['rows'] - 1) / 2) * min(2, mw / 5); edge = next(t for _, t in B['machines'] if (t + ml <= y_ if side == 'in' else t >= y_) and abs(t + (ml if side == 'in' else 0) - y_) <= plot.LANE * 5); p, q = self.turn(k, x_, y_), self.turn(k, x_, edge + (ml if side == 'in' else 0)); c.create_line(X(p[0]), Y(p[1]), X(q[0]), Y(q[1]), fill=col, width=max(1, .7 * z))
                    if m < many - 1 and z > 1.4 and not wet: c.create_rectangle(*r(x_ - 1.4, y_ - 1.4, 2.8, 2.8), fill='#2b303d', outline=col)
            for x_, y_ in B['machines']:
                g = r(x_ + .3, y_ + .3, mw - .6, ml - .6); c.create_rectangle(*g, fill='#2b303d', outline=n.get('edge') or '#7a8194', width=1)
                if mw * z > 15 and (art := self.picture(n['art'], min(1, mw * z / 60))): c.create_image((g[0] + g[2]) / 2, (g[1] + g[3]) / 2, image=art)
        for a, i, b, j, wet in self.belts:
            if a not in self.nodes or b not in self.nodes: continue
            A, B = self.nodes[a]['block'], self.nodes[b]['block']; p = self.turn(a, 0, A['lanes'][i][0]); q = self.turn(b, 0, next(l for l in B['lanes'] if l[1] == 'in' and l[2] == j)[0]); on = lit in (a, b); m = min(p[0], q[0]) - 3 - 1.5 * j
            c.create_line(X(p[0]), Y(p[1]), X(m), Y(p[1]), X(m), Y(q[1]), X(q[0]), Y(q[1]), fill=tone(a, flowwin.PIPE if wet else '#fa9549') if not on else '#ffffff', width=3 if on else 2, dash=() if on else (6, 3), arrow='last')
        for k, n in self.nodes.items():
            if not n['block'] or z < 1.7 and lit != k: continue      # from far away only the one under the mouse has its name
            x, y, a, b = self.rect(k); t = c.create_text(X(x + a / 2), Y(y) - 2, text=n['name'] + ('  ' + n['more'][0] if a * z > 170 or lit == k else ''), anchor='s', fill='#ffffff' if not lit or lit == k else '#8b90a0', font=text(12 if z > 2.4 or lit == k else 10), width=0 if lit == k else max(70, a * z + 20), justify='center'); g = c.bbox(t); c.tag_lower(c.create_rectangle(g[0] - 3, g[1], g[2] + 3, g[3], fill='#0e1016', outline=''), t)
            if lit == k and z > 1:
                for y_, side, i, many, wide in n['block']['lanes']:
                    if n['lanes'].get((side, i)): p = self.turn(k, wide, y_); t = c.create_text(X(p[0]) + 6, Y(p[1]), text=n['lanes'][side, i][0], anchor='w', fill=LINE[side], font=text(11)); g = c.bbox(t); c.tag_lower(c.create_rectangle(g[0] - 2, g[1], g[2] + 2, g[3], fill='#0e1016', outline=''), t)
        self.point(None, False)
