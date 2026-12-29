"""Loot routes for the Satisfactory tracker: what is still out there, the best trip, and markers in a copy of the save.
loot.json holds every loot spot of the map (facts taken from github.com/GreyHak/sat_sav_parse, game version 1.2)."""
import base64, hashlib, json, math, os, re, struct, time, uuid, zlib
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
COLLECT = ['Mercer Sphere', 'Somersloop', 'Blue Power Slug', 'Yellow Power Slug', 'Purple Power Slug', 'Crash Pod']
STEPS = {True: [1, 2, 3, 5, 10, 15, 20, 30, 50, 0], False: [10, 25, 50, 100, 200, 300, 500, 1000, 0]}      # 0 = all
KM = [1, 2, 3, 4, 5, 7, 10, 15, 20, 30, 0]                                                                 # 0 = no limit
JOIN, MOST = 40, 60          # spots this close (m) are one stop; most stops in one route


def load():
    d = json.load(open(os.path.join(HERE, 'loot.json'), encoding='utf-8'))
    return [(k, n, (x, y, z), name, info) for k, v in d.items() for n, x, y, z, name, info in v]


def mine(objs, sid):
    """Which of the players in the save is the one with this Steam number: 'Char_Player_C_123', or None if the save does not say."""
    if not sid: return None
    for n, actor, d in objs:
        if actor and b'PlayerState' in n and int(sid).to_bytes(8, 'little') in d:
            m = re.search(rb'mOwnedPawn\0.{0,200}?\.(Char_Player_C_\d+)\0', d, re.S) or re.search(rb'\.(Char_Player_C_\d+)\0', d)
            if m: return m.group(1).decode()


def look(s, loot, who=None):
    """(taken names, seen names, player position in metres) from an unpacked save. who: which player, None = the first one."""
    there, me = set(), None
    for m in re.finditer(rb'/(?:Game|Script)/[^\0]+\0....[^\0]+\0....Persistent_Level:PersistentLevel\.([^\0]+)\0', s, re.S):
        n = m.group(1).decode('latin1'); there.add(n)
        if n.startswith('Char_Player') and (n == who if who else me is None): me = tuple(v / 100 for v in struct.unpack_from('<3f', s, m.end() + 24))
    named = {x.decode('latin1') for x in re.findall(rb'Persistent_Level:PersistentLevel\.([^\0]+)(?=\0)', s)}
    names = {l[3] for l in loot}
    return names & named - there, names & named, me


KINDS = (('Generators', r'Generator|AlienPower'), ('Miners and pumps', r'Miner|WaterPump|OilPump|Fracking'), ('Stations', r'TruckStation|TrainStation|DroneStation|TrainDocking'), ('Machines', r'Constructor|Assembler|Manufacturer|Foundry|Smelter|OilRefinery|Packager|Blender|HadronCollider|QuantumEncoder|Converter|ResourceSink$|WorkBench|TradingPost|SpaceElevator|Mam$'))


def buildings(s):
    """{kind: [(building, position in metres)]} of the machines and stations in an unpacked save."""
    out = {}
    for m in re.finditer(rb'Persistent_Level\0....Persistent_Level:PersistentLevel\.(Build_(\w+?)_C)_\d+\0', s, re.S):
        name = m.group(2).decode(); k = next((k for k, r in KINDS if re.match(r, name)), None)
        if k and m.end() + 36 <= len(s):
            p = tuple(v / 100 for v in struct.unpack_from('<3f', s, m.end() + 24))
            if all(abs(v) < 6000 for v in p) and any(p): out.setdefault(k, []).append((m.group(1).decode(), p))
    return out


def heading(before, now, stops):
    """Which of these places the player is going to, from where they were and where they are: its number in the list, or None if it is not clear."""
    flat = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1]); d = [flat(now, p) for p in stops]
    if not d: return None
    if min(d) < 120: return d.index(min(d))       # there already
    moved = flat(before, now) if before else 0
    if moved < 60: return None
    good = [n for n, p in enumerate(stops) if (flat(before, p) - d[n]) / moved > .75]      # most of the way went towards it
    return min(good, key=lambda n: d[n]) if good else None


def standing(s):
    """{name of the machine: position in metres} of everything that makes parts in an unpacked save."""
    out = {}
    for m in re.finditer(rb'Persistent_Level\0....Persistent_Level:PersistentLevel\.(Build_\w+?_C_\d+)\0', s, re.S):
        if m.end() + 36 <= len(s) and re.match(KINDS[3][1], m.group(1)[6:].decode()):
            p = tuple(v / 100 for v in struct.unpack_from('<3f', s, m.end() + 24))
            if all(abs(v) < 6000 for v in p) and any(p): out[m.group(1).decode()] = p
    return out


def everything(s):
    """{name: position in metres} of every building in an unpacked save."""
    out = {}
    for m in re.finditer(rb'Persistent_Level\0....Persistent_Level:PersistentLevel\.(Build_\w+?_C_\d+)\0', s, re.S):
        if m.end() + 36 <= len(s):
            p = tuple(v / 100 for v in struct.unpack_from('<3f', s, m.end() + 24))
            if all(abs(v) < 6000 for v in p) and any(p): out[m.group(1).decode()] = p
    return out


def together(places, far):
    """[[name]] of what stands closer than far metres to another one of its group, the biggest group first."""
    cell = {}                                     # only looks at the squares next to it, so thousands of machines are no problem
    for k, p in places.items(): cell.setdefault((p[0] // far, p[1] // far), []).append(k)
    left, out = set(places), []
    for k in sorted(places):
        if k not in left: continue
        left.discard(k); group, todo = [k], [k]
        while todo:
            p = places[todo.pop()]; near = [n for x in (-1, 0, 1) for y in (-1, 0, 1) for n in cell.get((p[0] // far + x, p[1] // far + y), ()) if n in left and dist(p[:2], places[n][:2]) <= far]; left.difference_update(near); group += near; todo += near
        out.append(sorted(group))
    return sorted(out, key=lambda g: (-len(g), g[0]))


dist = math.dist


def load_nodes():
    """{name: [resource, purity 0 1 2, (x, y, z)]} of every node and geyser in a normal world (same source as loot.json)."""
    return {k: (a, p, tuple(xyz)) for k, (a, p, xyz) in json.load(open(os.path.join(HERE, 'nodes.json'), encoding='utf-8')).items()}


def world_nodes(objs, normal):
    """([(resource, purity, position)] nobody uses yet, how many are different from a normal world, the ones with a miner on them): a world with other nodes or purity has that written on each node."""
    used, other = in_use(objs, normal)
    all_ = {**normal, **other}; return [v for k, v in all_.items() if k not in used], sum(v[:2] != normal[k][:2] for k, v in other.items()), [v for k, v in all_.items() if k in used]


def in_use(objs, normal):
    """(the names of nodes with a miner on them, {node: (resource, purity, position)} of the ones this world has changed)."""
    used, other = set(), {}
    for name, _, d in objs:
        m = re.search(rb'mExtractableResource\0.{0,200}?PersistentLevel\.(\w+)\0', d, re.S)
        if m: used.add(m.group(1).decode())
        n = name.rsplit(b'.', 1)[-1].decode('latin1')
        if n in normal:
            a, p = re.search(rb'mResourceClassOverride\0.{0,300}?\.Desc_(\w+)_C\0', d, re.S), re.search(rb'mPurityOverride\0.{0,200}?RP_(\w+)\0', d, re.S)
            a, p = a and a.group(1).decode(), p and {'inpure': 0, 'impure': 0, 'normal': 1, 'pure': 2}.get(p.group(1).decode().lower())
            if a or p is not None: other[n] = (a or normal[n][0], normal[n][1] if p is None else p, normal[n][2])
    return used, other


SORTS = ['Best', 'Closest', 'Most']


WATER = {}
def water_near(pos, reach=600, up=40):
    """(metres to the closest water that has room for a Water Extractor, metres it lies lower), or None. Water far below or above does not count."""
    if not WATER:
        with open(os.path.join(HERE, 'water.json'), encoding='utf-8') as f: WATER.update(json.load(f))
        z = zlib.decompress(base64.b64decode(WATER['z'])); WATER['z'] = struct.unpack(f'<{len(z) // 2}h', z)
    c, w, z = WATER['cell'], WATER['wide'], WATER['z']; high = len(z) // w; best = None
    i, j, n = int((pos[0] - WATER['x']) // c), int((pos[1] - WATER['y']) // c), reach // c + 1
    for y in range(max(0, j - n), min(high, j + n + 1)):
        for x in range(max(0, i - n), min(w, i + n + 1)):
            if z[y * w + x] == -9999 or abs(z[y * w + x] - pos[2]) > up: continue
            d = math.hypot(WATER['x'] + (x + .5) * c - pos[0], WATER['y'] + (y + .5) * c - pos[1])
            if d <= reach and (best is None or d < best[0]): best = d, pos[2] - z[y * w + x]
    return best


def build_spots(nodes, kind, me, sort='Best'):
    """Nodes of one kind that are close together are one spot: [{'pos', 'pure': [impure, normal, pure], 'size': 1 per normal node, 'far'}]. Best = much of it for the way.
    Coal needs water: spots next to water come first, and Best is then the one with the most coal, with pure nodes first when it is the same."""
    todo, out = [n for n in nodes if n[0] == kind], []
    while todo:
        g = [todo.pop()]
        for a in g:
            near = [n for n in todo if dist(a[2], n[2]) <= 100]
            for n in near: todo.remove(n); g.append(n)
        pos = tuple(sum(n[2][i] for n in g) / len(g) for i in range(3)); pure = [sum(n[1] == i for n in g) for i in range(3)]
        out.append({'pos': pos, 'pure': pure, 'size': pure[0] / 2 + pure[1] + pure[2] * 2, 'far': dist(me, pos)})
        if kind == 'Coal': out[-1]['water'] = min(filter(None, (water_near(n[2]) for n in g)), default=None); out[-1]['wet'] = bool(out[-1]['water'] and out[-1]['water'][0] <= 160)
    if kind == 'Coal': return sorted(out, key=lambda x: (not x['wet'], *{'Best': (-x['size'], -x['pure'][2], x['far']), 'Closest': (x['far'],), 'Most': (-x['size'], x['far'])}[sort]))
    return sorted(out, key={'Best': lambda x: -x['size'] / (x['far'] + 500), 'Closest': lambda x: x['far'], 'Most': lambda x: (-x['size'], x['far'])}[sort])


def ore_plan(nodes, kind, me, amount, rates, count=None):
    """Free nodes near me for this much a minute (rates = what an impure, normal and pure node give): ([(position, [impure, normal, pure] to use there)], how much is still short, what these nodes can give at most).
    One place that has it all is best, if it is not much further than the closest one. Otherwise the closest places together: three at most, or as many as it takes for the count of nodes the player picked."""
    spots = build_spots(nodes, kind, me, 'Closest'); near = spots[0]['far'] if spots else 0
    has = lambda x: sum(sorted((rates[p] for p in range(3) for _ in range(x['pure'][p])), reverse=True)[:count])
    whole = [x for x in spots if has(x) >= amount - 1e-6 and x['far'] <= max(near * 1.5, near + 400)][:1]
    out, give, left = [], 0, count
    for x in whole + [x for x in spots if x not in whole] if count else whole or spots[:3]:
        use = [0, 0, 0]
        for p in (2, 1, 0):                       # the purest first
            for _ in range(x['pure'][p]):
                if left == 0: break
                if left: left -= 1
                give += rates[p]
                if amount > 1e-6: use[p] += 1; amount -= rates[p]
        if any(use): out.append((x['pos'], use))
    return out, max(0, amount), give


# places for a main base that players and guides name. Coordinates: gamersdecide.com; the rest also from thegamer.com, bisecthosting.com and two Steam threads (2022-2024)
# (name, area, x, y, guides that name the area, players who recommend it, view 0-3, what is good, what is not)
BASES = [('Infinity Pool', 'Crater Lakes', -1000, -300, 2, 0, 3, 'Great view over the lake, water, coal', 'You have to climb up'),
         ('Cliffside', 'Blue Crater', 1500, 2300, 2, 1, 3, 'One of the nicest views, water, a lot of oil', 'Monsters around'),
         ('Overlook', 'Abyss Cliffs', 2200, 1200, 1, 0, 3, 'Wide view, SAM and coal', 'Close to the swamp'),
         ('Coastal Cliffs', 'Northern Forest', -600, -1400, 3, 4, 2, 'Beach, water, a bit of everything', 'Steep land'),
         ('Highlands', 'Titan Forest', 1500, 0, 2, 1, 2, 'Middle of the map, almost every ore', 'Hard to get around'),
         ('The Beach', 'Dangle Spires', -1700, 1800, 2, 1, 2, 'Flat beach, the sea for water', 'Monsters in the jungle next to it'),
         ('Aluminum Line', 'Red Jungle', -1800, 300, 2, 0, 2, 'High up, bauxite for aluminum', 'Many monsters, not much for the start'),
         ('Northern Coast', 'Rocky Desert', -2700, -1600, 3, 0, 1, 'A lot of flat space, sea view, limestone', 'Not much iron'),
         ("Ironman's Paradise", 'Dune Desert', 2500, -1700, 2, 3, 0, 'Most iron of the map, water close by', 'Not much copper'),
         ('World Edge', 'Dune Desert', 4000, -1900, 2, 3, 0, 'Easy start, coal and iron, water close by', 'In the corner of the map')]
BASE_SORTS = ['Best', 'Popular', 'Scenic', 'Resources', 'Closest']


def base_spots(nodes, me, sort='Best', near=800):
    """The places in BASES with the free nodes around them in this world."""
    out = []
    for name, area, x, y, guides, players, view, good, bad in BASES:
        by = {}
        for k, p, pos in nodes:
            if dist((x, y), pos[:2]) <= near: by[k] = by.get(k, 0) + 1
        out.append({'name': name, 'area': area, 'pos': (x, y, me[2]), 'guides': guides, 'players': players, 'view': view, 'good': good, 'bad': bad, 'near': by, 'far': dist(me[:2], (x, y))})
    liked, rich = (lambda b: b['guides'] * 2 + b['players']), (lambda b: len(b['near']) * 3 + sum(b['near'].values()))
    top = max(map(liked, out)), max(map(rich, out)) or 1
    return sorted(out, key={'Best': lambda b: -(liked(b) / top[0] + b['view'] / 3 + rich(b) / top[1]), 'Popular': lambda b: (-liked(b), -b['view']), 'Scenic': lambda b: (-b['view'], -liked(b)), 'Resources': lambda b: -rich(b), 'Closest': lambda b: b['far']}[sort])


def passing(path, loot, taken, trip, near=150):
    """Crash pods close to the straight way from point to point: {leg: [(metres off the way, pod)]}. path[0] is where you are. What the trip avoids is left out."""
    out = {}
    for l in loot:
        info = l[4]
        if l[0] != 'Crash Pod' or l[3] in taken or trip.get('nogas') and info.get('gas') or trip.get('norad') and info.get('rad') or max((f[1] for f in info.get('foes', ())), default=0) > trip.get('foes', 3): continue
        best = None
        for i, (a, b) in enumerate(zip(path, path[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]; t = max(0, min(1, ((l[2][0] - a[0]) * dx + (l[2][1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
            off = math.hypot(l[2][0] - a[0] - t * dx, l[2][1] - a[1] - t * dy)
            if off <= near and (best is None or off < best[0]): best = (off, i)
        if best: out.setdefault(best[1], []).append((best[0], l))
    return out


def nearby(pos, loot, taken, trip, near=80):
    """What else lies around a place, closest first: [(metres, spot)]. What the trip avoids is left out."""
    out = []
    for l in loot:
        info = l[4]
        if l[3] in taken or abs(l[2][0] - pos[0]) > near or trip.get('nogas') and info.get('gas') or trip.get('norad') and info.get('rad') or max((f[1] for f in info.get('foes', ())), default=0) > trip.get('foes', 3): continue
        off = dist(pos, l[2])
        if off <= near: out.append((off, l))
    return sorted(out, key=lambda a: a[0])


def pick_up(path, loot, taken, part, amount, last, trip):
    """Where to get a part before leg number last: (extra metres, leg, stop) with the smallest detour, a place with enough of it first. None if there is none."""
    best = None
    for st in stops_for(loot, taken, {part}, trip.get('nogas'), trip.get('norad'), trip.get('foes', 3))[0]:
        few = sum(i[1] for i in st['items']) < amount
        for i, (a, b) in list(enumerate(zip(path, path[1:])))[:last + 1]:
            extra = dist(a, st['pos']) + dist(st['pos'], b) - dist(a, b)
            if best is None or (few, extra) < best[0]: best = ((few, extra), i, st)
    return best and (best[0][1], best[1], best[2])


def to_pack(infos):
    """({part: amount}, [MW of each pod that needs power]) for these crash pods."""
    parts, power = {}, []
    for i in infos:
        if i.get('cost'): parts[i['cost'][0]] = parts.get(i['cost'][0], 0) + i['cost'][1]
        if i.get('power'): power.append(i['power'])
    return parts, power


def where(a, b):
    """'350 m NE, 20 m up' seen from a."""
    dx, dy, dz = (q - p for p, q in zip(a, b))
    d = math.hypot(dx, dy); way = ['E', 'SE', 'S', 'SW', 'W', 'NW', 'N', 'NE'][round(math.atan2(dy, dx) / (math.pi / 4)) % 8]
    far = f'{d / 1000:.1f} km' if d >= 1000 else f'{round(d, -1):.0f} m'
    return f'{far} {way}' + (f", {abs(dz):.0f} m {'up' if dz > 0 else 'down'}" if abs(dz) >= 15 else '')


FOES = ['No monsters', 'Small ones only', 'No elites', 'Any monsters']


def stops_for(loot, taken, want, nogas, norad=False, foes=3, grab=False):
    """Join spots that are close together. Returns stops and how many spots were left out, by reason. foes = the hardest monsters that are fine: 0 none, 1 small, 2 tough, 3 all. grab: whoever is there takes everything that lies there, so it all counts."""
    left, out, stops = [l for l in loot if l[0] in want and l[3] not in taken], {'gas': 0, 'radiation': 0, 'monsters': 0}, []
    for k, n, pos, name, info in sorted(left, key=lambda l: l[2]):
        if nogas and info.get('gas'): out['gas'] += 1; continue
        if norad and info.get('rad'): out['radiation'] += 1; continue
        if max((f[1] for f in info.get('foes', ())), default=0) > foes: out['monsters'] += 1; continue
        for st in stops:
            if dist(st['pos'], pos) <= JOIN: st['items'].append((k, n, name, info)); break
        else: stops.append({'pos': pos, 'items': [(k, n, name, info)]})
    if grab:
        cell = {}
        for st in stops: cell.setdefault((st['pos'][0] // JOIN, st['pos'][1] // JOIN), []).append(st)
        for k, n, pos, name, info in loot:
            if k in want or k == 'Crash Pod' or name in taken or nogas and info.get('gas') or norad and info.get('rad') or max((f[1] for f in info.get('foes', ())), default=0) > foes: continue
            near = min(((dist(st['pos'], pos), n_, st) for n_, st in enumerate(st for x in (-1, 0, 1) for y in (-1, 0, 1) for st in cell.get((pos[0] // JOIN + x, pos[1] // JOIN + y), ()))), default=None, key=lambda q: q[:2])
            if near and near[0] <= JOIN: near[2]['items'].append((k, n, name, info))
    return stops, out


def got(stops, want):
    c = Counter(dict.fromkeys(want, 0))
    for st in stops:
        for i in st['items']: c[i[0]] += i[1]
    return c


def way(a, b, climb=0):
    """Metres from a to b. climb: how many metres a metre straight up counts for, on top of a normal slope that you just walk."""
    d = dist(a, b); return d + climb * max(0, abs(b[2] - a[2]) - .3 * math.hypot(b[0] - a[0], b[1] - a[1])) if climb else d


def raised(stops, points, near=150):
    """Writes on every stop how many metres it stands above what is known around it ('high'): on a rock or a cliff. The game does not say what the ground looks like, only where things lie."""
    cell = {}
    for p in points: cell.setdefault((p[0] // near, p[1] // near), []).append(p)
    for st in stops:
        q = st['pos']; l = []
        for p in (p for x in (-1, 0, 1) for y in (-1, 0, 1) for p in cell.get((q[0] // near + x, q[1] // near + y), ())):
            d = math.hypot(p[0] - q[0], p[1] - q[1])
            if 8 < d <= near: l.append(max(0, q[2] - p[2] - .4 * d))
        l.sort(); st['high'] = l[len(l) // 2] if len(l) > 1 and l[len(l) // 2] > 8 else 0


def steep(start, stops):
    """[metres that are too steep to walk up on the way to each stop]: what you need ramps or a jetpack for."""
    p = [start] + [s['pos'] for s in stops]; return [max(st.get('high', 0), u if (u := b[2] - a[2] - .3 * math.hypot(b[0] - a[0], b[1] - a[1])) > 8 else 0) for a, b, st in zip(p, p[1:], stops)]


def tour_len(start, stops, back, home=None, climb=0):
    p = [start] + [s['pos'] for s in stops] + ([home or start] if back else [])
    return sum(way(a, b, climb) for a, b in zip(p, p[1:])) + climb * sum(s.get('high', 0) for s in stops)


def tidy(start, tour, back, home=None, climb=0):
    """2-opt and moving single stops until nothing gets shorter."""
    P = [start] + [s['pos'] for s in tour] + [home or start]; order = list(range(1, len(P) - 1)); n = len(order)
    D = [[way(a, b, climb) for b in P] for a in P]
    def edge(a, b): return 0 if a is None or b is None else D[a][b]
    better = True
    while better:
        better = False
        o = [0] + order + [n + 1 if back else None]
        for i in range(1, n):
            for j in range(i + 1, n + 1):
                if edge(o[i - 1], o[j]) + edge(o[i], o[j + 1]) < edge(o[i - 1], o[i]) + edge(o[j], o[j + 1]) - 1e-6:
                    o[i:j + 1] = o[i:j + 1][::-1]; better = True
        for i in range(1, n + 1):
            x = o[i]; save = edge(o[i - 1], x) + edge(x, o[i + 1]) - edge(o[i - 1], o[i + 1]); r = o[:i] + o[i + 1:]
            j = min(range(1, len(r)), key=lambda j: edge(r[j - 1], x) + edge(x, r[j]) - edge(r[j - 1], r[j]))
            if edge(r[j - 1], x) + edge(x, r[j]) - edge(r[j - 1], r[j]) < save - 1e-6: o = r[:j] + [x] + r[j:]; better = True
        order = o[1:-1]
    return [tour[i - 1] for i in order]


def slots(count, room):
    """How many free inventory slots these things take. room: free slots, size of a full stack, and what still fits in stacks that are already there."""
    return sum(math.ceil(max(0, n - room['part'].get(k, 0)) / room['size'].get(k, 1)) for k, n in count.items() if n)


def empties(stops, room, empty):
    """{n}: before these stops the pockets have to be emptied, because the next one does not fit any more. room: what is free now, empty: what is free with empty pockets."""
    out, now, bag = set(), room, Counter()
    for n, s in enumerate(stops):
        new = bag + got([s], {i[0] for i in s['items']})
        if slots(new, now) > now['free'] and (bag or now is not empty and now['free'] < empty['free']): out.add(n); now, new = empty, got([s], {i[0] for i in s['items']})
        bag = new
    return out


def best_route(stops, want, start, limit, back, room=None, home=None, climb=0, worth=False):
    """Most of what is wanted within limit metres (None = no limit) and the free inventory slots (room, None = do not count); among equals the shortest. want: {kind: amount, 0 = all}.
    home: where it ends when it goes back, None = the start. climb: see way(). worth: leave out stops that cost far more way than the others for what they give."""
    home = home or start; total = got(stops, want); goal = {k: min(a or total[k], total[k]) for k, a in want.items()}
    def score(c): return sum(min(c[k], goal[k]) / goal[k] for k in goal if goal[k])
    full = sum(1 for k in goal if goal[k]); limit = limit or math.inf
    answers = []
    if room: stops = [s for s in stops if slots(got([s], want), room) <= room['free']]
    for power, heavy in [(.6, 0), (1, 0), (1.6, 0)] + ([(1, 60), (1, 400)] if room else []):      # heavy: how much a used slot counts against a stop, in metres
        tour, c, packed = [], Counter(dict.fromkeys(want, 0)), False
        for _ in range(3):
            before = [id(s) for s in tour]; used = set(before); length = tour_len(start, tour, back, home, climb)
            pool = [s for s in stops if id(s) not in used and way(start, s['pos'], climb) + (way(s['pos'], home, climb) if back else 0) <= limit]
            END = object(); path = [start] + [s['pos'] for s in tour] + [END]
            def d(a, b): return (way(a, home, climb) if back else 0) if b is END else way(a, b, climb)
            def spot(q, edges): return min(((d(a, q) + d(q, b) - d(a, b), n) for n, (a, b) in enumerate(edges)), key=lambda t: t[0])
            def edges(): return list(zip(path, path[1:]))
            E = edges(); near = []                     # per stop: cheapest place to fit it in, kept up to date instead of redone
            for s in pool: add, n = spot(s['pos'], E); near.append([add, E[n], s])
            while len(tour) < MOST and score(c) < full - 1e-9:
                pick = None
                for e in near:
                    more = e[0] + climb * e[2].get('high', 0)
                    if length + more > limit: continue
                    gain = extra = 0
                    for i in e[2]['items']:
                        k = i[0]
                        if goal.get(k, 0) > c[k]: gain += min(i[1], goal[k] - c[k]) / goal[k]
                    if gain > 0:
                        if room:
                            c2 = Counter(c)
                            for i in e[2]['items']: c2[i[0]] += i[1]
                            extra = slots(c2, room) - slots(c, room)
                            if slots(c2, room) > room['free']: packed = True; continue
                        v = gain ** power / (more + 15 + heavy * extra)
                        if pick is None or v > pick[0]: pick = (v, e)
                if not pick: break
                add, (a, b), s = pick[1]; q = s['pos']; j = next(n for n in range(len(path) - 1) if path[n] is a and path[n + 1] is b)
                path.insert(j + 1, q); tour.insert(j, s); length += add + climb * s.get('high', 0); near = [e for e in near if e[2] is not s]; E = edges()
                for i in s['items']: c[i[0]] += i[1]
                for e in near:
                    p = e[2]['pos']
                    if e[1][0] is a and e[1][1] is b: e[0], n = spot(p, E); e[1] = E[n]
                    else:
                        add, n = spot(p, ((a, q), (q, b)))
                        if add < e[0]: e[0], e[1] = add, ((a, q), (q, b))[n]
            now = score(c)
            for s in sorted(tour, key=lambda s: sum(i[1] for i in s['items'])):      # drop stops that turned out not to be needed
                t = [x for x in tour if x is not s]; c2 = got(t, want)
                if score(c2) >= now - 1e-9: tour, c = t, c2
            tour = tidy(start, tour, back, home, climb)
            if [id(s) for s in tour] == before: break
        answers.append((-round(score(c), 6), tour_len(start, tour, back, home, climb), len(answers), tour, packed))
    _, _, _, tour, packed = min(answers, key=lambda a: a[:3]); cut = 0
    while worth and len(tour) > 2:                # what a person would do: not a kilometre more for ten plates
        all_ = tour_len(start, tour, back, home, climb) + 60 * len(tour); now = score(got(tour, want)); worst = None
        for s in tour:
            t = [x for x in tour if x is not s]; less = now - score(got(t, want)); more = all_ - tour_len(start, t, back, home, climb) - 60 * len(t)
            if more > 250 and less / more < .3 * now / all_ and (worst is None or less / more < worst[0]): worst = less / more, t
        if not worst: break
        tour = worst[1]; cut += 1
    if cut: tour = tidy(start, tour, back, home, climb)
    c = got(tour, want); length = tour_len(start, tour, back, home)
    return {'cut': cut, 'up': steep(start, tour), 'slots': slots(c, room) if room else None, 'packed': packed and score(c) < full - 1e-9, 'stops': tour, 'length': length, 'got': c, 'left': total, 'goal': goal}


def warnings(st, have=None):
    """Short notes for one stop: gas, caves, monsters, what a pod needs."""
    out = []
    for k, n, name, info in st['items']:
        if info.get('cost') and k == 'Crash Pod':
            what, need = info['cost']; h = (have or {}).get(what)
            out.append(f'pod needs {need} {what}' + (f' (you have {h:,})' if h is not None else ''))
        if info.get('power') and k == 'Crash Pod': out.append(f"pod needs {info['power']} MW of power")
        if info.get('gas'): out.append('GAS')
        if info.get('cave'): out.append('in a cave')
        if info.get('nobelisk'): out.append('needs a Nobelisk')
        if info.get('access'): out.append(str(info['access']))
        if info.get('rad'): out.append('RADIATION')
        for f, hard, many in info.get('foes', ()): out.append(f'{many} {f}' + ('s' if many > 1 else ''))
    return list(dict.fromkeys(out))


def add_markers(path, stops, unpack, objects, magic, again=None):
    """Write a COPY of the save with one marker per stop. The original is only read. Returns the new file's path.
    again = path of the copy it made before, to be replaced by this one."""
    raw = open(path, 'rb').read(); s = unpack(path); i32, i64 = struct.Struct('<i'), struct.Struct('<q')
    d = next(d for n, a, d in objects(s) if n.endswith(b'.MapManager')); at = s.find(d)
    if s.count(d) != 1: raise ValueError('map data not found')
    a = d.find(b'mMapMarkers\0') - 4
    if a < 0: raise ValueError('put one marker on your map first, any marker')
    hit = re.search(rb'/Script/FactoryGame\0\0\0\0\0', d[a:a + 200]); size_at = a + hit.end(); count_at = size_at + 5
    size, count = i32.unpack_from(d, size_at)[0], i32.unpack_from(d, count_at)[0]
    inside = d[count_at + 4:size_at + 5 + size]
    cut = [m.start() for m in re.finditer(rb'\x0b\0\0\0markerGuid\0', inside)]
    if len(cut) != count or not count or cut[0]: raise ValueError('markers look different than expected')
    old = [inside[x:y] for x, y in zip(cut, cut[1:] + [len(inside)])]
    name_re = re.compile(rb'(\x05\0\0\0Name\0\x0c\0\0\0StrProperty\0\0\0\0\0)(....)\0(....)([^\0]*)\0', re.S)
    keep = [m for m in old if not re.match(rb'R\d+ ', name_re.search(m).group(4))]      # an older route is replaced
    base = old[-1]; new = []
    text = lambda t: i32.pack(len(t) + 1) + t + b'\0'
    for i, st in enumerate(stops, 1):
        m = base; label = f"R{i} {st['label']}"[:40].encode('ascii', 'ignore')
        g = m.index(b'/Script/CoreUObject\0\0\0\0\0\x10\0\0\0\x08') + 29
        m = m[:g] + uuid.uuid4().bytes + m[g + 16:]
        for axis, v in zip(b'XYZ', st['pos']):
            tag = b'\x02\0\0\0' + bytes([axis]) + b'\0\x0f\0\0\0DoubleProperty\0\0\0\0\0\x08\0\0\0\0'
            if m.count(tag) != 1: raise ValueError('marker position not found')
            k = m.index(tag) + len(tag); m = m[:k] + struct.pack('<d', v * 100) + m[k + 8:]
        q = name_re.search(m); m = m[:q.start()] + q.group(1) + i32.pack(len(label) + 5) + b'\0' + text(label) + m[q.end():]
        q = re.search(rb'....\0....ECompassViewDistance::CVD_\w+\0', m, re.S); v = text(b'ECompassViewDistance::CVD_Always')
        m = m[:q.start()] + i32.pack(len(v)) + b'\0' + v + m[q.end():]
        k = m.index(b'LinearColor\0'); k = m.index(b'\x10\0\0\0\x08', k) + 5; m = m[:k] + struct.pack('<4f', 1, .35, .05, 1) + m[k + 16:]
        new.append(m)
    if len(keep) + len(new) > 250: raise ValueError('too many markers on the map')
    block = b''.join(keep + new)
    d2 = d[:size_at] + i32.pack(len(block) + 4) + d[size_at + 4:count_at] + i32.pack(len(keep) + len(new)) + block + d[size_at + 5 + size:]
    grow = len(d2) - len(d)
    if i32.unpack_from(s, at - 4)[0] != len(d): raise ValueError('map data size not found')
    blob = None
    for m in re.finditer(rb'[\0\1]\0\0\0[^\0]\0\0\0/(?:Script|Game)/[^\0]+\0\x11\0\0\0Persistent_Level\0', s[:at]):      # size of the part the map data sits in
        b = m.start()
        if b < 12: continue
        n, head = i32.unpack_from(s, b - 4)[0], i64.unpack_from(s, b - 12)[0]; e = b - 4 + head
        if 200 < n < 500000 and 0 < head < at and i32.unpack_from(s, e + 8)[0] == n and e < at < e + 8 + i64.unpack_from(s, e)[0]: blob = e; break
    if blob is None or i64.unpack_from(s, 0)[0] != len(s) - 8: raise ValueError('save sizes not found')
    s2 = bytearray(s[:at - 4] + i32.pack(len(d2)) + d2 + s[at + len(d):])
    i64.pack_into(s2, blob, i64.unpack_from(s, blob)[0] + grow); i64.pack_into(s2, 0, len(s2) - 8)

    first = raw.find(magic); body = b''.join(
        raw[first:first + 17] + (i64.pack(len(z)) + i64.pack(len(part))) * 2 + z
        for part in (bytes(s2[i:i + 131072]) for i in range(0, len(s2), 131072)) for z in (zlib.compress(part),))
    head = raw[:first]; fresh = os.path.basename(again)[:-4] if again else (re.sub(r'(_autosave_\d+|_ROUTE_\d{4}_\d{6}|[^\w \-])', '', os.path.basename(path)[:-4], flags=re.A) or 'WORLD') + time.strftime('_ROUTE_%d%m_%H%M%S')
    if not re.fullmatch(r'[\w \-]+_ROUTE_\d{4}_\d{6}', fresh, re.A): raise ValueError('wrong name for the copy')
    if head[-20:-4] != hashlib.md5(raw[first:]).digest(): raise ValueError('save check code not understood')
    n = i32.unpack_from(head, 12)[0]; head = head[:12] + text(fresh.encode()) + head[16 + n:]
    q = 12                                        # one second newer than the save it came from, so the menu's Continue takes it
    for _ in range(4):
        n = i32.unpack_from(head, q)[0]; q += 4 + (n if n >= 0 else -2 * n)
    ticks = i64.unpack_from(head, q + 4)[0]
    if not 6.3e17 < ticks < 6.6e17: raise ValueError('save date not found')
    head = head[:q + 4] + i64.pack(ticks + 10 ** 7) + head[q + 12:]
    head = head[:-20] + hashlib.md5(body).digest() + head[-4:]
    out = os.path.join(os.path.dirname(path), fresh + '.sav'); tmp = out + '.tmp'
    with open(tmp, 'xb') as f: f.write(head + body)
    try:                                          # read it back before the game can see it
        t = unpack(tmp); e = next(x for q, _, x in objects(t) if q.endswith(b'.MapManager'))
        if t != bytes(s2) or e != d2 or len(objects(t)) != len(objects(s)): raise ValueError('the copy did not come out right')
        st = os.stat(path); os.utime(tmp, (st.st_atime, st.st_mtime + 1))
        os.replace(tmp, out) if again else os.rename(tmp, out)
    except Exception:
        os.remove(tmp); raise
    return out


def main():                                       # the tracker asks for a route here, in a program of its own, so its buttons never wait
    import sys
    q = json.loads(sys.stdin.buffer.read()); me = tuple(q['me'])
    ways = {'home': q.get('home') and tuple(q['home']), 'climb': q.get('climb', 0)}; loot, taken = load(), set(q['taken'])
    stops, gas = stops_for(loot, taken, q['want'], q['nogas'], q.get('norad'), q.get('foes', 3), q.get('grab'))
    points = [l[2] for l in loot] + [n[2] for n in load_nodes().values()]; raised(stops, points)
    room = q.get('room'); a = best_route(stops, q['want'], me, q['km'] * 1000, q['back'], room, **ways, worth=q.get('worth', False))
    if q.get('grab') and not a['stops']:          # not everything fits anywhere: then only what is wanted
        stops, gas = stops_for(loot, taken, q['want'], q['nogas'], q.get('norad'), q.get('foes', 3)); raised(stops, points); a = best_route(stops, q['want'], me, q['km'] * 1000, q['back'], room, **ways, worth=q.get('worth', False))
    same = not q['km'] and not a['cut'] or all(a['got'][k] >= g for k, g in a['goal'].items())
    full = None if same else best_route(stops, q['want'], me, None, q['back'], room, **ways)
    near = min((dist(me, x['pos']) for x in stops), default=None)
    try: sys.stdout.buffer.write(json.dumps([a, full, gas, near]).encode()); sys.stdout.flush()
    except OSError: os._exit(0)                   # the window was closed meanwhile: nobody is waiting for it
