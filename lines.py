"""What goes where in a factory: which machine feeds which, how much of it, and where to put the boxes so the lines are easy to follow. Only sums, no windows."""
import math

LITTLE = .05                                      # a minute: less than this is only rounding


def box(key, recipe, n, recipes, twice=1, share=1):
    """n machines with a recipe. share: how much of the time they run."""
    r = recipes[recipe]; runs = n * 60 / r['time'] * share
    return {'id': key, 'recipe': recipe, 'n': n, 'share': share, 'in': {a: q * runs for a, q in r['in']}, 'out': {a: q * runs * twice for a, q in r['out']}}


def running(boxes, raw, ores, recipes):
    """How much of the time every machine runs when only this much ore comes in. boxes: {recipe: how many}, ores: {ore: a minute}, an ore that is not in it is never short."""
    full = {k: box(k, k, n, recipes) for k, n in boxes.items()}; share = {k: 1.0 for k in full}; before = {}
    for _ in range(200):
        got = {}                                  # (recipe, part): what part of what it wants it gets
        for a in {a for b in full.values() for a in b['in']}:
            if a in raw and a not in ores: continue
            left = ores.get(a, 0) + sum(b['out'].get(a, 0) * share[k] for k, b in full.items()); wants = [(k, b['in'][a]) for k, b in full.items() if b['in'].get(a)]
            room = {k: min((v for (j, x), v in before.items() if j == k and x != a), default=1) for k, _ in wants}
            for k, q in sorted(wants, key=lambda x: room[x[0]]):      # who can use the least goes first, the rest is shared
                rest = sum(x for j, x in wants if (j, a) not in got); f = min(1, left / rest) if rest > 0 else 1; got[k, a] = f; left -= q * min(f, room[k])
        before = got; new = {k: max(0, min((got[k, a] for a in b['in'] if (k, a) in got), default=1)) for k, b in full.items()}
        if all(abs(new[k] - share[k]) < 1e-6 for k in new): break
        share = new
    return share


def graph(boxes, raw, ores=None, loose=(), sink=()):
    """(boxes by id, lines [(from, to, part, a minute)]). boxes: from box(). ores: {ore: a minute} there is, None = always enough.
    loose: {(box id, part)} that is not used again. sink: the parts that go in an AWESOME Sink when they are left over."""
    nodes, lines = {b['id']: {'kind': 'make', **b} for b in boxes}, []
    def node(kind, i): k = f'{kind}:{i}'; nodes.setdefault(k, {'id': k, 'kind': kind, 'item': i, 'rate': 0}); return k
    def line(a, b, i, q):
        if q > LITTLE: lines.append((a, b, i, q)); [nodes[x].__setitem__('rate', nodes[x]['rate'] + q) for x in (a, b) if nodes[x]['kind'] != 'make']
    for i in dict.fromkeys(a for b in boxes for d in (b['in'], b['out']) for a in d):
        made = [(b['id'], b['out'][i]) for b in boxes if b['out'].get(i) and (b['id'], i) not in loose]; used = [(b['id'], b['in'][i]) for b in boxes if b['in'].get(i)]
        S, U = sum(q for _, q in made), sum(q for _, q in used); given = min(1, S / U) if U else 0
        for k, q in used:
            for j, p in made: line(j, k, i, q * given * p / S if S else 0)
            lack = q * (1 - given)
            if lack > LITTLE: line(node('ore' if i in raw else 'short', i), k, i, lack)
        end = lambda: node('sink', '') if i in sink else node('out', i)
        if S - U > LITTLE:
            for j, p in made: line(j, end(), i, (S - U) * p / S)
        for b in boxes:
            if (b['id'], i) in loose and b['out'].get(i, 0) > LITTLE: line(b['id'], end(), i, b['out'][i])
    for i, q in (ores or {}).items():             # ore that is there: what is used of it, or nothing yet
        k = node('ore', i); nodes[k]['have'] = q
    return nodes, lines


def places(nodes, lines):
    """Where every box goes: lines that have nothing to do with each other are put under each other, the biggest first. Gives what one() gives."""
    group = {k: {k} for k in nodes}
    for a, b, *_ in lines:
        if group[a] is not group[b]:
            group[a] |= group[b]
            for k in group[b]: group[k] = group[a]
    at, via, top = {}, {}, 0
    for g in sorted({id(g): g for g in group.values()}.values(), key=lambda g: -len(g)):
        p, v = one({k: n for k, n in nodes.items() if k in g}, [l for l in lines if l[0] in g]); at.update({k: (x, y + top) for k, (x, y) in p.items()}); via.update({w: [(x, y + top) for x, y in l] for w, l in v.items()})
        top = max([y for _, y in p.values()] + [y for l in v.values() for _, y in l]) + top + 1
    return at, via


def one(nodes, lines):
    """{box id: (column, row)} and {(from, to): [(column, row)] a long line passes on its way}. Ore on the left, what comes out on the right, as few crossings as a quick look finds."""
    down = {k: [] for k in nodes}; pairs = list(dict.fromkeys((a, b) for a, b, _, _ in lines if a != b))
    for a, b in pairs: down[a].append(b)
    state, back = {}, set()
    def visit(k):                                 # a circle (plastic from rubber from plastic) is cut at one line
        todo = [(k, iter(down[k]))]; state[k] = 1
        while todo:
            k_, it = todo[-1]; n = next(it, None)
            if n is None: state[k_] = 2; todo.pop()
            elif state.get(n) == 1: back.add((k_, n))
            elif n not in state: state[n] = 1; todo.append((n, iter(down[n])))
    starts = {b for _, b in pairs}
    for k in [k for k in nodes if k not in starts] + list(nodes):
        if k not in state: visit(k)
    ways = [(a, b) for a, b in pairs if (a, b) not in back]; col = {k: 0 for k in nodes}
    for _ in nodes:                               # every box one column after the last one it needs
        moved = False
        for a, b in ways:
            if col[b] <= col[a]: col[b] = col[a] + 1; moved = True
        if not moved: break
    for k, n in nodes.items():                    # ore right before where it goes in
        l = [col[b] for a, b in ways if a == k]
        if n['kind'] in ('ore', 'short') and l: col[k] = min(l) - 1
    last = max(col.values(), default=0)
    for k, n in nodes.items():
        if n['kind'] == 'sink': col[k] = max(last, 1)
    rows, via, near = {}, {}, {}
    for k in nodes: rows.setdefault(col[k], []).append(k)
    for a, b in ways:
        chain = [a]
        for x in range(col[a] + 1, col[b]): p = (a, b, x); rows.setdefault(x, []).append(p); chain.append(p)
        chain.append(b); via[a, b] = chain[1:-1]
        for p, q in zip(chain, chain[1:]): near.setdefault(p, ([], []))[1].append(q); near.setdefault(q, ([], []))[0].append(p)
    order = sorted(rows); at = {}
    for x in order: at.update({k: float(n) for n, k in enumerate(rows[x])})
    mid = lambda k, side: (lambda l: sum(at[p] for p in l) / len(l) if l else at[k])(near.get(k, ([], []))[side])
    for turn in range(10):
        for x in (order if turn % 2 == 0 else order[::-1]):
            rows[x].sort(key=lambda k: mid(k, turn % 2)); at.update({k: float(n) for n, k in enumerate(rows[x])})
    tall = lambda k: .5 if isinstance(k, tuple) else 1
    for turn in range(12):                        # next to what they are connected to, without touching
        for x in (order if turn % 2 == 0 else order[::-1]):
            l = rows[x]; want = [mid(k, turn % 2) for k in l]; put = []
            for n, k in enumerate(l): put.append(want[n] if not n else max(want[n], put[-1] + (tall(l[n - 1]) + tall(k)) / 2))
            off = sum(w - p for w, p in zip(want, put)) / len(l); at.update({k: p + off for k, p in zip(l, put)})
    top, side = min(at.values(), default=0), min(col.values(), default=0); col = {k: x - side for k, x in col.items()}
    return {k: (col[k], at[k] - top) for k in nodes}, {w: [(p[2] - side, at[p] - top) for p in l] for w, l in via.items()}


def for_points(goal, points, choose, factory):
    """[(part, a minute, machines, MW)] that give this many points a minute, best first: few machines and little ore. choose: the parts to look at, factory(part, a minute) gives (machines, ore a minute, MW) or None."""
    out = []
    for i in choose:
        if points.get(i, 0) > 0 and (f := factory(i, goal / points[i])): out.append((i, goal / points[i], *f))
    if not out: return []
    few, little = min(x[2] for x in out) or 1, min(x[3] for x in out) or 1
    return [(i, q, n, mw) for i, q, n, ore, mw in sorted(out, key=lambda x: x[2] / few + x[3] / little)]
