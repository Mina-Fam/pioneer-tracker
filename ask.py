"""The question box: turns 'closest caterium' or 'where are my copper sheets' into an answer from the save. No internet, no guessing: what it does not understand it says, with the closest matches to click."""
import difflib, math, re
from collections import Counter

EXAMPLES = ('What can I research now?', 'Closest caterium', 'Where are my copper sheets?', 'How do I make a computer?', 'How many screws do I have?')
ALSO = {'hard drive': 'Crash Pod', 'drop pod': 'Crash Pod', 'sloop': 'Somersloop', 'sommersloop': 'Somersloop', 'mercer': 'Mercer Sphere', 'sphere': 'Mercer Sphere', 'iron': 'Iron Ore', 'copper': 'Copper Ore', 'caterium': 'Caterium Ore', 'quartz': 'Raw Quartz',
        'uranium': 'Uranium', 'oil': 'Crude Oil', 'steel': 'Steel Ingot', 'plate': 'Iron Plate', 'rod': 'Iron Rod', 'screw': 'Screws', 'beam': 'Steel Beam', 'pipe': 'Steel Pipe', 'reinforced plate': 'Reinforced Iron Plate', 'encased beam': 'Encased Industrial Beam',
        'oscillator': 'Crystal Oscillator', 'hmf': 'Heavy Modular Frame', 'heavy frame': 'Heavy Modular Frame', 'polymer': 'Polymer Resin', 'biofuel': 'Solid Biofuel', 'mushroom': 'Mycelia', 'nitrogen': 'Nitrogen Gas', 'geyser': 'Geyser', 'sam': 'SAM'}
WORDS = {'find': ('closest', 'nearest', 'closer', 'find', 'nearby', 'spot', 'node', 'near', 'ground', 'map', 'collect'), 'where': ('where', 'wheres', 'stored', 'storage', 'which box'), 'make': ('make', 'craft', 'recipe', 'made', 'build', 'produce'),
         'count': ('many', 'much', 'have', 'got', 'count', 'any'), 'need': ('need', 'mam', 'research', 'enough', 'missing', 'required', 'cost', 'require'), 'can': ('unlock', 'research', 'available')}


def plain(text):
    """Lower case words without plural s: 'Copper Sheets?' -> ['copper', 'sheet']."""
    return [w[:-1] if len(w) > 3 and w.endswith('s') and not w.endswith('ss') else w for w in re.findall(r"[^\W_]+", text.lower().replace("'", ''))]


def like(a, b): return difflib.SequenceMatcher(None, a, b).ratio()


def best(words, names, low=.8):
    """[(how sure, name)], surest first. names: {the words as typed: name}. An exact match wins, and of those the longest."""
    said = ' ' + ' '.join(words) + ' '; exact = [(len(k), n) for k, n in names.items() if f' {k} ' in said]
    if exact: return [(1, max(exact)[1])]
    out = {}
    for k, n in names.items():
        size = k.count(' ') + 1
        for i in range(max(1, len(words) - size + 1)):
            part = ' '.join(words[i:i + size])
            if len(part) < 4 or abs(len(part) - len(k)) > 4: continue
            v = like(part, k)
            if v >= low and v > out.get(n, 0): out[n] = v
    return sorted(((v, n) for n, v in out.items()), key=lambda x: (-x[0], len(x[1]), x[1]))


def intents(words):
    out = set()
    for kind, l in WORDS.items():
        l = {plain(x)[-1] for x in l}
        if any(w in l or len(w) > 4 and any(len(k) > 4 and like(w, k) > .8 for k in l) for w in words): out.add(kind)
    return out


def answer(text, w):
    """What to show: {'title', 'lines': [(kind, text)], 'do': [(text of the button, what, ...)]}. w: the world, see world() in tracker.pyw."""
    words = plain(text); want = intents(words); num = lambda x: f'{math.ceil(x):,}' if x == int(x) else f'{x:,.1f}'
    if not words: return None
    names = {' '.join(plain(n)): n for n in w.items}; names.update({k: n for k, n in ALSO.items() if n in w.items and k not in names})
    names.update({' '.join(plain(w.tr(n))): n for n in w.items if w.tr(n) != n}); tasks = {' '.join(plain(n)): n for n in w.tasks}
    keep = [x for x in words if x not in ('for', 'the', 'my', 'a', 'an', 'to', 'of', 'do', 'i', 'is', 'are', 'in', 'on', 'can', 'how', 'where', 'what', 'many', 'much', 'more', 'have', 'need', 'closest', 'spot', 'make', 'node', 'research', 'mam', 'unlock', 'now')]
    found = best(words, names, 1) or best(keep, names); task = best(words, tasks, 1)
    if task and (not found or found[0][0] < 1 or len(task[0][1]) > len(found[0][1])) and 'make' not in want: return about_task(task[0][1], w, num)
    if not found:
        if 'can' in want or 'need' in want and not keep: return ready(w)
        if {'power', 'energy', 'fuel'} & set(words): return {'title': 'POWER', 'lines': [('big', w.power)], 'do': [('POWER', 'go', 'WATT')]}
        if {'stop', 'route'} & set(words): return {'title': 'ROUTE', 'lines': [('big', w.next or 'No route yet')], 'do': [('My route', 'page', 'ROUTE', 'Stops')]}
        if w.last and want: found = [(1, w.last)]      # 'how many are on the ground': still about the last thing
    if not found:
        near = best(keep, {**names, **tasks}, .62)[:4]
        return {'title': 'I did not get that', 'lines': [('text', 'Try one of these')], 'do': [(n, 'ask', n) for _, n in near] or [(x, 'ask', x) for x in EXAMPLES[:3]], 'lost': True}
    if found[0][1] == 'Hard Drive' and ('find' in want or 'where' in want): found = [(1, 'Crash Pod')]      # they lie in the crash pods
    name = found[0][1]; w.last = name; i = w.items[name]; have = w.have.get(i, 0) if i else 0; lines, do = [], []; ground = 'ground' in words or 'map' in words
    spots = sorted((math.dist(w.me, p), n, p, k) for k, n, p in w.loot.get(name, ())) if w.me else []; nodes = sorted((math.dist(w.me, p), q, p) for q, p in w.nodes.get(name, ())) if w.me else []

    def closest():
        if spots:
            d, n, p, k = spots[0]; lines.append(('big', f'{n} x {w.tr(name)}: {w.way(p)}' if n > 1 else w.way(p))); lines.append(('dim', f'{p[0]:.0f}, {p[1]:.0f}'))
            lines.append(('text', f'Loot still out there: {sum(s[1] for s in spots):,}')); do.extend([('Make a route', 'route', name), ('Show on the map', 'map', name)])
        elif nodes:
            d, q, p = nodes[0]; pure = [x for x in nodes if x[1] == 2]; say = ('Impure', 'Normal', 'Pure'); lines.append(('big', f'{w.tr(say[q])}: {w.way(p)}')); lines.append(('dim', f'{p[0]:.0f}, {p[1]:.0f}'))
            if q != 2 and pure: lines.append(('text', f'{w.tr("Pure")}: {w.way(pure[0][2])}  ({pure[0][2][0]:.0f}, {pure[0][2][1]:.0f})'))
            do.extend([('Show on the map', 'map', name), ('Best place to build', 'spots', i)])
        elif not w.me: lines.append(('hot', 'Your position is not in this save'))
        else: lines.append(('text', 'NONE LEFT TO FIND' if name in w.kinds else 'The tracker does not know where this lies')); i in w.recipes and recipe()

    def stored():
        l = [(n, where) for k, n, where in w.boxes if k == i]
        if not l: lines.append(('big', 'You have 0')); closest() if spots or nodes else recipe(); return
        lines.append(('big', f'You have {num(have)}'))
        by = Counter(); at = {}
        for n, (kind, p) in l:
            key = (kind, tuple(p) if p else None); by[key] += n; at[key] = p
        for (kind, p), n in by.most_common(4): lines.append(('text', f'{num(n)}  {kind}' + (f'  -  {w.way(p)}' if p and w.me else '')))
        if len(by) > 4: lines.append(('dim', f"{len(by) - 4} more thing{'s' * (len(by) != 5)}"))

    def recipe():
        r = w.recipes.get(i)
        if not r: lines.append(('text', 'TO FIND')); return
        made, parts = r; lines.append(('big', f'{num(made)} from ' + ', '.join(f'{num(q)} {w.tr(w.names.get(k, k))}' for k, q in parts)))
        if w.maker.get(i): lines.append(('dim', w.maker[i]))
        short = [(k, q) for k, q in parts if w.have.get(k, 0) < q]; can = min((w.have.get(k, 0) // q for k, q in parts), default=0) * made
        lines.append(('good', f'You can make {num(can)} with what you have') if can else ('hot', 'Still to make: ' + ', '.join(f'{num(q - w.have.get(k, 0))} {w.tr(w.names.get(k, k))}' for k, q in short)))
        i in w.plannable and do.append(('Factory plan', 'plan', i))

    def needed():
        l = [(t, page, max(0, q), now) for t, page, k, q, now in w.costs if k == i and (page != 'tier' or 'mam' not in words) and q > 0]
        total = sum(x[2] for x in l if x[3]); lines.append(('big', f'{num(have)} / {num(total)}' if total else f'You have {num(have)}'))
        if not l: lines.append(('good', 'Nothing left to unlock needs it')); return
        if total: lines.append(('good', 'You have enough') if have >= total else ('hot', f'{num(total - have)} left'))
        for t, _, q, now in sorted(l, key=lambda x: (not x[3], x[2]))[:5]: lines.append(('text' if now else 'dim', f'{num(q)}  {w.tr(t)}' + ('' if now else f'  ({w.tr("needed later")})')))
        if total > have and spots: do.append(('Make a route', 'route', name))
        if total > have and i in w.recipes: do.append(('Recipe', 'ask', f'how do i make {name}'))

    if 'make' in want and i in w.recipes: recipe()
    elif 'find' in want or ground or i is None and not want & {'where', 'count'}: closest()
    elif 'need' in want: needed()
    elif 'where' in want: stored() if have or not (spots or nodes) else closest()
    elif 'count' in want: stored() if have else (lines.append(('big', 'You have 0')), closest() if spots or nodes or i not in w.recipes else recipe())
    elif i in w.raw: closest()
    else: stored() if have else recipe()
    if len(found) > 1 and found[0][0] < 1: do += [(n, 'ask', f'{n}') for _, n in found[1:3]]
    return {'title': w.tr(name).upper(), 'lines': lines, 'do': do[:4]}


def ready(w):
    """What can be unlocked with what is in store."""
    by = {}
    for t, page, k, q, now in w.costs:
        if now: by.setdefault((t, page), []).append((k, q))
    full = sorted(t for t, l in by.items() if all(w.have.get(k, 0) >= q for k, q in l)); close = sorted(((sum(w.have.get(k, 0) < q for k, q in l), t, l) for t, l in by.items() if t not in full), key=lambda x: (x[0], x[1]))[:3]; lines = []
    for t, page in full[:8]: lines.append(('good', f'\u2713  {w.tr(t)}  ({"MAM" if page == "mam" else "HUB"})'))
    if close:
        lines.append(('dim', 'Closest'))
        for _, (t, _), l in close: lines.append(('text', f'{w.tr(t)}: ' + ', '.join(f'{math.ceil(q - w.have.get(k, 0)):,} {w.tr(w.names.get(k, k))}' for k, q in l if w.have.get(k, 0) < q)))
    return {'title': 'YOU CAN UNLOCK', 'lines': lines, 'do': [('MAM', 'go', 'MAM'), ('Milestones', 'go', 'TIERS')]}


def about_task(name, w, num):
    l = [(k, q, now) for t, _, k, q, now in w.costs if t == name]
    if not l: return {'title': w.tr(name).upper(), 'lines': [('good', 'You have this already')], 'do': []}
    lines = [('good' if w.have.get(k, 0) >= q else 'hot', f'{num(w.have.get(k, 0))} / {num(q)}  {w.tr(w.names.get(k, k))}') for k, q, _ in l]
    if not l[0][2]: lines.append(('dim', 'not open yet'))
    return {'title': w.tr(name).upper(), 'lines': lines, 'do': [(f'{w.tr("Recipe")}: {w.tr(w.names.get(k, k))}', 'ask', f'how do i make {w.names.get(k, k)}') for k, q, _ in l if w.have.get(k, 0) < q and k in w.recipes][:2]}
