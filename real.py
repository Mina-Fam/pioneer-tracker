"""The factories as they really stand in the save: every belt, lift and pipe followed from machine to machine, and where the boxes go so it looks like the map. Only sums, no windows."""
import math, re, struct
from collections import Counter

LITTLE = .05                                      # a minute: less than this is only rounding
SPEED = [60, 120, 270, 480, 780, 1200]            # what belts Mk.1 to Mk.6 move in a minute
WET = re.compile(r'Build_(Pipeline|PipeStorageTank|IndustrialTank|Valve)')
STORE = re.compile(r'Build_(Storage(?!Integrated)|CentralStorage|IndustrialTank|PipeStorageTank)')
kind = lambda n: re.sub(r'_\d+$', '', n)
part = lambda n: 'ConveyorAttachment' in n        # splitters and mergers: things only pass through


def wires(objs):
    """What is connected in the save: {'belts': [(from, to, slowest Mk. on the way)], 'pipes': [[everything on one pipe line]], 'dig': {miner: (node, speed)}}."""
    to, dig = {}, {}
    for n, actor, d in objs:
        m = re.search(rb'PersistentLevel\.(Build_\w+?_C_\d+)(?:\.(\w+))?$', n)
        if not m: continue
        name = m.group(1).decode()
        if actor:
            q = re.search(rb'mExtractableResource\0.{0,200}?PersistentLevel\.(\w+)\0', d, re.S)
            if q and b'\0mIsProductionPaused\0' not in d:
                i = d.find(b'\0mPendingPotential\0'); j = d.find(b'\x04\0\0\0\0', i, i + 90) if i >= 0 else -1; v = struct.unpack_from('<f', d, j + 5)[0] if j > 0 else 1
                dig[name] = q.group(1).decode(), v if 0 < v < 10 else 1
            continue
        q = re.search(rb'mConnectedComponent\0.{0,200}?PersistentLevel\.(Build_\w+?_C_\d+)\.(\w+)\0', d, re.S)
        if q: to[name, m.group(2).decode()] = q.group(1).decode(), q.group(2).decode()
    belts, moving = [], lambda n: re.match(r'Build_Conveyor(Belt|Lift)Mk(\d)', n)
    for (n, port), (b, at) in to.items():         # from everything that lets go of parts, along the belts, to what takes them
        if not port.startswith('Output') or moving(n): continue
        slow, seen = 9, 0
        while (m := moving(b)) and seen < 5000:
            slow = min(slow, int(m.group(2))); seen += 1; nxt = to.get((b, 'ConveyorAny1' if at == 'ConveyorAny0' else 'ConveyorAny0'))
            if not nxt: b = None; break
            b, at = nxt
        if b and not moving(b) and at.startswith('Input'): belts.append((n, b, min(slow, 6)))
    near = {}
    for (n, port), (b, at) in to.items():
        if 'Hyper' in n + b or 'onveyor' in port + at or re.match(r'(In|Out)put\d', port) or re.match(r'(In|Out)put\d', at): continue
        near.setdefault(n, set()).add(b); near.setdefault(b, set()).add(n)
    pipes, left = [], {n for n in near if WET.match(n)}
    while left:                                   # a machine with two pipes does not join them
        todo = [left.pop()]; line = set(todo)
        while todo:
            for b in near[todo.pop()]:
                if b not in line: line.add(b); (todo.append(b), left.discard(b)) if WET.match(b) else None
        l = sorted(n for n in line if not re.match(r'Build_(Pipeline|Valve)', n))
        if len(l) > 1: pipes.append(l)
    return {'belts': belts, 'pipes': pipes, 'dig': dig}


def reach(belts):
    """{box: {box its parts can get to}} through splitters and mergers."""
    out = {}
    for a, b, _ in belts: out.setdefault(a, []).append(b)
    go = {}
    for a in out:
        if part(a): continue
        seen, todo, hit = {a}, [a], set()
        while todo:
            for b in out.get(todo.pop(), ()):
                if not part(b): hit.add(b)
                elif b not in seen: seen.add(b); todo.append(b)
        go[a] = hit
    return go


def groups(names, go, same):
    """[[name]]: machines on the same belts that do the same thing are one box. same(name): what it does."""
    back, line = {}, {n: n for n in names}
    def root(n):
        while line[n] != n: line[n] = line[line[n]]; n = line[n]
        return n
    for a, l in go.items():
        for b in l: back.setdefault(b, set()).add(a); line[root(a)] = root(b)
    mark = {n: hash((root(n), same(n))) if n in go or n in back else hash(n) for n in names}
    for _ in names:                               # split them when they are fed by, or feed, something else
        new = {n: hash((mark[n], frozenset(mark[b] for b in go.get(n, ())), frozenset(mark[b] for b in back.get(n, ())))) for n in names}
        if len(set(new.values())) == len(set(mark.values())): break
        mark = new
    out = {}
    for n in sorted(names): out.setdefault(mark[n], []).append(n)
    return list(out.values()), {n: root(n) for n in names}


def room(a, b, belts):
    """The most that fits on the belts from these machines to those: (a minute, slowest Mk., fastest Mk.)."""
    a, b = set(a), set(b); out, back = {}, {}
    for x, y, mk in belts:
        if (x in a or part(x)) and (y in b or part(y)): out.setdefault('A' if x in a else x, []).append(('B' if y in b else y, mk))
    def seen_from(k, l):
        got, todo = {k}, [k]
        while todo:
            for n in l.get(todo.pop(), ()):
                if n not in got: got.add(n); todo.append(n)
        return got
    for x, l in out.items():
        for y, _ in l: back.setdefault(y, []).append(x)
    on = seen_from('A', {x: [y for y, _ in l] for x, l in out.items()}) & seen_from('B', back); cap, used = Counter(), []
    for x, l in out.items():
        for y, mk in l:
            if x in on and y in on: cap[x, y] += SPEED[mk - 1]; used.append(mk)
    if not used: return 0, 1, 1
    near = {}
    for x, y in list(cap): near.setdefault(x, set()).add(y); near.setdefault(y, set()).add(x)
    total = 0
    while total < 1e6:                            # fill one way after the other until nothing fits
        came, todo = {'A': None}, ['A']
        for x in todo:
            for y in near.get(x, ()):
                if y not in came and cap[x, y] > 0: came[y] = x; todo.append(y)
        if 'B' not in came: break
        way, y = [], 'B'
        while came[y] is not None: way.append((came[y], y)); y = came[y]
        q = min(cap[w] for w in way); total += q
        for x, y in way: cap[x, y] -= q; cap[y, x] += q
    return total, min(used), max(used)


def flow(net, running, where, nodes, recipes, only=None):
    """(boxes {id: {...}}, lines [(from, to, part, a minute, what fits, slowest Mk., fastest Mk.)]) of the real factories.
    running: {machine: (building, recipe, speed)}, where: {name: position}, nodes: {node: (ore, purity, position)}, only: just the factories with one of these machines."""
    ends = {n for a, b, _ in net['belts'] for n in (a, b) if not part(n)} | {n for l in net['pipes'] for n in l}
    makes = {n: v for n, v in running.items() if v[1] in recipes}; go = reach(net['belts']); wet = {}
    for l in net['pipes']:
        for a in l:
            out = {i for i, _ in recipes[makes[a][1]]['out']} if a in makes else {nodes[net['dig'][a][0]][0]} if a in net['dig'] and net['dig'][a][0] in nodes else {'Water'} if 'WaterPump' in a else set()
            for b in l:
                if a != b and b in makes and out & {i for i, _ in recipes[makes[b][1]]['in']} or a != b and out and re.match(r'Build_(Generator|IndustrialTank|PipeStorageTank)', b): wet.setdefault(a, set()).add(b)
    ways = {a: go.get(a, set()) | wet.get(a, set()) for a in go.keys() | wet.keys()}
    names = set(makes) | {n for n in ends if not WET.match(n) or STORE.match(n)}
    def digs(n): node = nodes.get(net['dig'][n][0]) if n in net['dig'] else None; return node and node[0] or ('Water' if 'WaterPump' in n else None)
    found, line = groups(names, {a: b & names for a, b in ways.items() if a in names}, lambda n: (kind(n), makes[n][1] if n in makes else digs(n)))
    if only is not None: keep = {line[n] for n in only if n in line}; found = [g for g in found if line[g[0]] in keep]
    boxes, home = {}, {}
    for g in found:
        n = g[0]; b = {'id': n, 'names': g, 'many': len(g), 'build': kind(n), 'line': line[n], 'recipe': None, 'in': {}, 'out': {}, 'tied': any(x in ends for x in g)}
        pos = [where[x] for x in g if x in where]; b['pos'] = tuple(sum(p[k] for p in pos) / len(pos) for k in range(3)) if pos else None
        if n in makes:
            r = recipes[makes[n][1]]; runs = sum(makes[x][2] for x in g) * 60 / r['time']; b.update(kind='make', recipe=makes[n][1], **{'in': {i: q * runs for i, q in r['in']}, 'out': {i: q * runs for i, q in r['out']}})
        elif digs(n):
            m = re.search(r'MinerMk(\d)', n); each = 60 * 2 ** (int(m.group(1)) - 1) if m else 60 if 'Fracking' in n else 120; q = 0
            for x in g: node = nodes.get(net['dig'].get(x, ('',))[0]); q += each * (node[1] and 2 ** (node[1] - 1) or .5 if node else 1) * net['dig'].get(x, (0, 1))[1]
            b.update(kind='ore', out={digs(n): q})
        elif STORE.match(n) and ways.get(n): b['kind'] = 'store'
        else: b['kind'] = 'sink' if 'ResourceSink' in n else 'end'
        boxes[n] = b
        for x in g: home[x] = n
    next_ = {}
    for a, l in ways.items():
        if a in home:
            for b in l:
                if b in home and home[a] != home[b]: next_.setdefault(home[a], set()).add(home[b])
    fits = {(a, b): room(boxes[a]['names'], boxes[b]['names'], net['belts']) for a, l in next_.items() for b in l}; pipe = {(home[a], home[b]) for a, l in wet.items() for b in l if a in home and b in home}
    kinds, todo = {k: set(b['out']) for k, b in boxes.items()}, list(boxes)      # which parts can come out of a box: a store gives what comes in
    fed = {k: {a for a, l in next_.items() if k in l} for k in boxes}
    while todo:
        a = todo.pop()
        for b in next_.get(a, ()):
            if boxes[b]['kind'] == 'store' and not kinds[a] <= kinds[b]: kinds[b] |= kinds[a]; todo.append(b)
    share, store, sent = {k: 1.0 for k in boxes}, {}, {}
    for _ in range(80):
        sent, came = {}, Counter(); before = dict(share), {k: dict(v) for k, v in store.items()}
        for i in {i for b in boxes.values() for i in (*b['in'], *b['out'])}:
            left = {k: b['out'][i] * share[k] for k, b in boxes.items() if i in b['out']}; left.update({k: v[i] for k, v in store.items() if v.get(i)})
            for k, b in boxes.items():            # a store that is filled by hand never runs out
                if b['kind'] == 'store' and not fed[k]: left[k] = sum(boxes[x]['in'].get(i, 0) for x in next_.get(k, ()))
            want = {k: b['in'][i] for k, b in boxes.items() if i in b['in']}; fit = {w: v[0] for w, v in fits.items()}
            for turn in range(12):                # first the machines that need it, then stores, sinks and the rest
                for a in left:
                    to = {b: want[b] for b in next_.get(a, ()) if want.get(b, 0) > 1e-6 and (fit[a, b] > 1e-6 or (a, b) in pipe)}; total = sum(to.values()); have = min(left[a], total)
                    for b, w in to.items():
                        q = min(have * w / total, want[b], 1e9 if (a, b) in pipe and not fits[a, b][0] else fit[a, b]) if total else 0
                        if q > 0: sent[a, b, i] = sent.get((a, b, i), 0) + q; left[a] -= q; want[b] -= q; fit[a, b] -= q; came[b, i] += q
            for a in left:
                to = [b for b in next_.get(a, ()) if boxes[b]['kind'] in ('store', 'sink', 'end') and i not in boxes[b]['in']]
                for b in to:
                    q = min(left[a] / len(to), fit[a, b] if fits[a, b][0] else 1e9)
                    if q > LITTLE: sent[a, b, i] = sent.get((a, b, i), 0) + q; came[b, i] += q
        for k, b in boxes.items():
            if b['in']: new = min(((came[k, i] / q if q else 1) if any(i in kinds[a] or boxes[a]['kind'] == 'store' and not fed[a] for a in fed[k]) else 1) for i, q in b['in'].items()); share[k] = 0 if any(boxes[a]['kind'] == 'end' or not share[a] for a in fed[k]) and not any(x[1] == k for x in sent) else max(0, min(1, new))
            if b['kind'] == 'store' and fed[k]: store[k] = {i: came[k, i] for i in kinds[k] if came[k, i] > LITTLE}
        if all(abs(share[k] - before[0][k]) < 1e-4 for k in share) and store.keys() == before[1].keys() and all(abs(q - before[1][k].get(i, 0)) < .01 for k, v in store.items() for i, q in v.items()): break
    filled = {k for k, b in boxes.items() if b['kind'] == 'store' and not fed[k]}      # stores that you fill by hand, and stores behind those
    while more := {k for k, b in boxes.items() if b['kind'] == 'store' and k not in filled and any(a in filled for a in fed[k])}: filled |= more
    for k, b in boxes.items():
        b['share'] = share[k]; b['hand'] = [i for i in b['in'] if not any(i in kinds[a] or a in filled for a in fed[k])]
        b['spare'] = {i: q * share[k] - sum(v for (a, _, j), v in sent.items() if a == k and j == i) for i, q in b['out'].items()}; b['spare'] = {i: q for i, q in b['spare'].items() if q > max(LITTLE, .005 * b['out'][i])}
        b['holds'] = sorted(kinds[k]) if b['kind'] == 'store' else []; b['next'] = bool(next_.get(k))
    return boxes, [(a, b, i, q, *(fits[a, b] if fits[a, b][0] else (1e9, 0, 0))) for (a, b, i), q in sorted(sent.items()) if q > LITTLE] + [(a, b, None, 0, *(fits[a, b] if fits[a, b][0] else (1e9, 0, 0))) for a, l in next_.items() for b in l if not any(q > LITTLE for (x, y, _), q in sent.items() if (x, y) == (a, b))]


def apart(rects, gap, turns=400):
    """Move [x, y, wide, high] so none touch, as little as possible: the picture stays the same."""
    r = [list(x) for x in rects]
    for _ in range(turns):
        moved = False
        for i in range(len(r)):
            for j in range(i + 1, len(r)):
                a, b = r[i], r[j]; dx, dy = b[0] + b[2] / 2 - a[0] - a[2] / 2, b[1] + b[3] / 2 - a[1] - a[3] / 2; x, y = (a[2] + b[2]) / 2 + gap[0] - abs(dx), (a[3] + b[3]) / 2 + gap[1] - abs(dy)
                if x <= .5 or y <= .5: continue
                moved = True
                if x < y: s = x / 2 * (1 if dx >= 0 else -1); a[0] -= s; b[0] += s
                else: s = y / 2 * (1 if dy > 0 or dy == 0 and i < j else -1); a[1] -= s; b[1] += s
        if not moved: break
    return [(x, y) for x, y, _, _ in r]


def spots(boxes, w, h, gap=(70, 34)):
    """{id: (x, y)}: every box where it stands on the map, north up. Boxes of one factory keep their places to each other, and so do the factories, only the empty land between them is made smaller."""
    lines, out, blocks = {}, {}, []
    for k, b in boxes.items(): lines.setdefault(b['line'], []).append(k)
    for l in lines.values():
        l.sort(); pos = [boxes[k]['pos'] or (0, 0, 0) for k in l]; near = [min((math.dist(p[:2], q[:2]) for m, q in enumerate(pos) if m != n), default=1) for n, p in enumerate(pos)]
        mid = sorted(near)[len(near) // 2] or 1; z = (w + gap[0]) / max(8, mid) * .7; far = max(max(abs(p[k] - pos[0][k]) for p in pos) for k in (0, 1)) * z; most = (w + gap[0]) * max(2, 1.6 * math.sqrt(len(l))) ; z *= min(1, most / far) if far else 1
        at = apart([(p[0] * z, p[1] * z, w, h) for p in pos], gap); x0, y0 = min(x for x, _ in at), min(y for _, y in at)
        blocks.append((l, [(x - x0, y - y0) for x, y in at], max(x for x, _ in at) - x0 + w, max(y for _, y in at) - y0 + h, [sum(p[k] for p in pos) / len(pos) for k in (0, 1)]))
    if not blocks: return {}
    for k in (0, 1):                              # no empty land wider than a few boxes: a far factory does not make the rest tiny
        l = sorted(blocks, key=lambda b: b[4][k]); gaps = [b[4][k] - a[4][k] for a, b in zip(l, l[1:])]; most = 3 * (sorted(gaps)[len(gaps) // 2] if gaps else 0) + 20; at_ = l[0][4][k]; new = [at_]
        for g in gaps: at_ += min(g, most); new.append(at_)
        for b, v in zip(l, new): b[4][k] = v
    wide = math.sqrt(sum((b[2] + 120) * (b[3] + 90) for b in blocks)); span = max(max(b[4][k] for b in blocks) - min(b[4][k] for b in blocks) for k in (0, 1)) or 1; z = wide / span
    at = apart([(b[4][0] * z - b[2] / 2, b[4][1] * z - b[3] / 2, b[2], b[3]) for b in blocks], (120, 90))
    for (l, inside, *_), (x, y) in zip(blocks, at):
        for k, (a, b) in zip(l, inside): out[k] = (x + a, y + b)
    x0, y0 = min(x for x, _ in out.values()), min(y for _, y in out.values()); return {k: (x - x0, y - y0) for k, (x, y) in out.items()}
