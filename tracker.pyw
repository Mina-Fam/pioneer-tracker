"""Pioneer Tracker: a see-through window over Satisfactory with what you still need, power warnings, hard drives, coupons and loot routes.
It only READS your saves. The one thing it ever writes in the save folder is a copy with map markers, and only when you press ADD STOPS TO MY MAP.
Fan-made, not made or endorsed by Coffee Stain Studios. License: GPL-3.0, see LICENSE."""
import calendar, glob, json, math, os, platform, re, struct, sys, threading, time, traceback, types, webbrowser, zlib
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ask, drives, gamemap, land, lang, lines, live, plot, real, route, share, subprocess, update as renew

VERSION = '0.1.47'
PAGE = 'https://github.com/Mina-Fam/pioneer-tracker'
FROZEN = getattr(sys, 'frozen', False)           # made into a program by PyInstaller
ME = [sys.executable] if FROZEN else [sys.executable, os.path.abspath(__file__)]      # how to start this again
LOOT = route.load()
GPS_KINDS = ('Crash Pod', 'Blue Power Slug', 'Yellow Power Slug', 'Purple Power Slug', 'Mercer Sphere', 'Somersloop')      # what the mod Pioneer GPS tells about
NODES = route.load_nodes()

SAVES = os.environ.get('TRACKER_TEST') or os.path.join(os.environ['LOCALAPPDATA'], 'FactoryGame', 'Saved', 'SaveGames', '**', '*.sav')
HERE = os.path.dirname(os.path.abspath(__file__))
MAM_ORDER = json.load(open(os.path.join(HERE, 'mam.json')))      # {research: [its tree, [what comes before it: one of them is enough]]}, from github.com/ArchipelagoMW/Archipelago
DATA = os.environ.get('TRACKER_DATA') or os.path.join(os.environ['LOCALAPPDATA'], 'PioneerTracker')      # settings and what was read from the game files
os.makedirs(DATA, exist_ok=True)
CFG = os.path.join(DATA, 'window.json')
NEW = os.path.join(DATA, 'update')               # a new version waits here for the next start
ERRORS = os.path.join(os.path.dirname(CFG), 'errors.txt')
MAGIC = b'\xc1\x83\x2a\x9e'
FUEL_WARN = 5      # warn when this many minutes of generator fuel are left
MOTORS = {}        # {world: Motors to collect on the side until Phase 2 is done}, from 'motors' in the settings


_names = {}


def session(path):
    """Name of the world a save belongs to, from the start of the file."""
    try:
        key = (path, os.path.getmtime(path))
        if key in _names: return _names[key]
        with open(path, 'rb') as f: b = f.read(65536)
        at = 12
        for _ in range(4):                        # save name, map, options, world name
            n = struct.unpack_from('<i', b, at)[0]; at += 4; size = n if n >= 0 else -2 * n
            name = b[at:at + size].decode('utf-8' if n >= 0 else 'utf-16-le', 'replace').rstrip('\0'); at += size
        _names[key] = name
        return name
    except (OSError, struct.error): return None


BAD = set()                                   # saves that cannot be read, (path, time): from a very old version of the game, or damaged


def newest(world=None, friend=None):
    """The newest save of the world that is being played, or the newest of all when no world is open. world: of that one.
    friend: the world a friend shares with you. It is shown unless you play a world of your own."""
    files = []
    for f in glob.glob(SAVES, recursive=True):
        try: t = os.path.getmtime(f); (f, t) in BAD or files.append((t, f))
        except OSError: pass
    files.sort(reverse=True); now = world or _log['world']
    if friend and (not now or session(friend) == now or not any(session(f) == now for _, f in files)): return friend
    if world: return next((f for _, f in files if session(f) == world), None)
    if now:
        for _, f in files:
            if session(f) == now: return f
        if now.isascii(): return None             # a new world that was not saved yet, or somebody else's
    return files[0][1] if files else None


def unpack(path):
    b = open(path, 'rb').read()
    out, i = [], b.find(MAGIC)
    while i >= 0:
        j = i + 49                                # each piece has a 49 byte header; searching for the start can hit a size number by accident
        d = zlib.decompressobj()
        out.append(d.decompress(b[j:]))
        if not d.eof:
            raise ValueError('save is still being written')
        i = b.find(MAGIC, len(b) - len(d.unused_data))
    if not out:
        raise ValueError('no data in save')
    return b''.join(out)


def amount_after(s, pos, prop):
    a = s[pos:pos + 110]
    n = a.find(prop + b'\0')
    if n < 0 or b'/Game/' in a[:n]:
        return None
    k = a.find(b'\x04\0\0\0\0', n)
    return struct.unpack_from('<i', a, k + 5)[0] if 0 < k <= len(a) - 9 else None


def objects(s):
    """Yield (full name, is_building, data) for everything in the always-loaded part of the save."""
    i32, i64 = struct.Struct('<i'), struct.Struct('<q')

    def text(p):
        n = i32.unpack_from(s, p)[0]
        if not 0 <= n < 2000:
            raise ValueError('bad text')
        return (s[p + 4:p + 3 + n], p + 4 + n) if n else (b'', p + 4)
    for m in re.finditer(rb'[\0\1]\0\0\0[^\0]\0\0\0/(?:Script|Game)/[^\0]+\0\x11\0\0\0Persistent_Level\0', s):
        b = m.start()
        if b < 12:
            continue
        n, size = i32.unpack_from(s, b - 4)[0], i64.unpack_from(s, b - 12)[0]
        if not (200 < n < 500000 and 0 < size < len(s)):
            continue
        try:
            p, heads, found = b, [], []
            for _ in range(n):
                actor = i32.unpack_from(s, p)[0] == 1
                _, p = text(p + 4); _, p = text(p); name, p = text(p); p += 4
                if actor: p += 48
                else: _, p = text(p)
                heads.append((name, actor))
            end = b - 4 + size
            if i32.unpack_from(s, end + 8)[0] != n:
                continue
            p, ver = end + 12, s[end + 12:end + 16]
            for name, actor in heads:
                if s[p:p + 4] != ver:
                    raise ValueError('lost place')
                size = i32.unpack_from(s, p + 8)[0]
                found.append((name, actor, s[p + 12:p + 12 + size])); p += 12 + size
                gap = s.find(ver, p, p + 13)
                p = gap if gap >= 0 else p
            return found
        except (ValueError, struct.error):
            continue
    return []


GEN_MW = {'GeneratorIntegratedBiomass': 20}      # the ones in the HUB are not in the game's list; all others are read from it


# power() is further down, after the recipe data it needs


def boosts(objs):
    """{item, or special recipe: output multiplier} with the Somersloops that are in machines right now. Several machines on one recipe: their average, by speed."""
    try: known = (POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO)['recipes']
    except Exception: known = {}
    slots = {'AssemblerMk1': 2, 'ConstructorMk1': 1, 'FoundryMk1': 2, 'SmelterMk1': 1, 'ManufacturerMk1': 4}
    all_, inv = {}, {n: d for n, actor, d in objs if not actor and n.endswith(b'.InventoryPotential')}
    for name, actor, d in objs:
        m = re.search(rb'\.Build_(\w+?)_C_\d+$', name) if actor else None
        r = re.search(rb'mCurrentRecipe\0.{0,200}?\.Recipe_(\w+?)_C\0', d, re.S) if m else None
        if r and m.group(1).decode() in slots:
            p = inv.get(name + b'.InventoryPotential', b'')
            n = sum(amount_after(p, x.end(), b'NumItems') or 0 for x in re.finditer(rb'Desc_WAT1_C\0', p))
            k = r.group(1).decode(); x = known.get(f'Recipe_{k}_C')
            if x and not x['alt'] and x['out']: k = x['out'][0][0]      # the normal recipe goes by its part: Recipe_IngotSteel makes SteelIngot
            v = d.find(b'\0mPendingPotential\0'); v = d.find(b'\x04\0\0\0\0', v, v + 90) if v >= 0 else -1; speed = struct.unpack_from('<f', d, v + 5)[0] if v > 0 else 1
            all_.setdefault(k, []).append((speed, 1 + min(1, n / slots[m.group(1).decode()])))
    return {k: sum(a * b for a, b in l) / sum(a for a, _ in l) for k, l in all_.items() if any(b > 1 for _, b in l) and sum(a for a, _ in l) > 0}


def looped(objs):
    """{(building, recipe): [Somersloops in each machine that has any, most first]}"""
    out, inv = {}, {n: d for n, actor, d in objs if not actor and n.endswith(b'.InventoryPotential') and b'Desc_WAT1_C\0' in d}
    for name, actor, d in objs:
        p = inv.get(name + b'.InventoryPotential') if actor else None
        m = p and re.search(rb'\.(Build_\w+?_C)_\d+$', name); r = m and re.search(rb'mCurrentRecipe\0.{0,200}?\.(Recipe_\w+?_C)\0', d, re.S)
        n = sum(amount_after(p, x.end(), b'NumItems') or 0 for x in re.finditer(rb'Desc_WAT1_C\0', p)) if r else 0
        if n: out.setdefault((m.group(1).decode(), r.group(1).decode()), []).append(n)
    return {k: sorted(l, reverse=True) for k, l in out.items()}


def sloops_left(rows, slots, loops, inside):
    """How many Somersloops the plan still takes, after those that are in its machines already."""
    need = 0
    for i, q, k, b, n in rows:
        m, each = math.ceil(n - 1e-6), slots.get(b[:-2], 0)
        if i in loops: need += each * m - sum(min(each, x) for x in inside.get((b, k), [])[:m])
    return need


def save_json(path, data):
    """Write a file in one go: when something goes wrong halfway, the old one is still there."""
    text = json.dumps(data); tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: f.write(text)
    os.replace(tmp, path)


def log_error(kind, error, tb=None):
    """Keep what went wrong in errors.txt, for a report. Stays on this PC, without the name of the user, and never gets big."""
    try:
        text = ''.join(traceback.format_exception(kind, error, tb)); home = r'[\\/]+'.join(map(re.escape, re.split(r'[\\/]+', os.path.expanduser('~'))))
        text = re.sub(r'(SaveGames[\\/]+)\w+', r'\1...', re.sub(home, '~', text, flags=re.I))      # no user name, no Steam number
        old = open(ERRORS, encoding='utf-8').read()[-40000:] if os.path.exists(ERRORS) else ''
        if text[-600:] in old: return             # the same one again
        with open(ERRORS, 'w', encoding='utf-8') as f: f.write(f"{old}{time.strftime('%Y-%m-%d %H:%M')}  version {VERSION}, {platform.platform()}\n{text}\n")
    except Exception: pass


def good_route(t):
    """True for a route the way the tracker writes it down."""
    try: return isinstance(t['got'], list) and isinstance(t['back'], bool) and bool(t['stops']) and all(len(x['pos']) == 3 and all(isinstance(v, (int, float)) for v in x['pos']) and all(isinstance(q[0], str) and isinstance(q[1], (int, float)) and isinstance(q[2], str) for q in x['items']) for x in t['stops'])
    except (TypeError, KeyError, IndexError): return False


def aims(t):
    """What a route is for: the loot of the kinds that were picked, and what was added to a stop by hand. The rest only lies there too."""
    if isinstance(t.get('main'), list): return {x for x in t['main'] if isinstance(x, str)}      # the route of a friend: they picked
    want = t.get('want') if isinstance(t.get('want'), dict) else {}; return {q[2] for x in t['stops'] for q in x['items'] if q[0] in want} | set(t.get('extra') or ())


def stops_left(t, taken):
    """The numbers of the stops that are not done: not skipped, and what you go there for is still there. A stop without anything like that is done when it is empty."""
    main = aims(t); return [i for i, x in enumerate(t['stops']) if i not in t['got'] and any(q[2] not in taken for q in [q for q in x['items'] if q[2] in main] or x['items'])]


def bags(mine, mates, both):
    """What can be carried: (slots, [(item, amount)]). both: your friends carry too."""
    return (mine[0] + sum(b[0] for b in mates), mine[1] + [x for b in mates for x in b[1]]) if both and mine else mine


def good_routes(t):
    """The finished and half done routes, less what is not one."""
    t = t if isinstance(t, dict) else {}; l = lambda k: t[k] if isinstance(t.get(k), list) else []
    return {'done': [x for x in l('done') if isinstance(x, dict) and all(k in x for k in ('when', 'stops', 'skipped', 'loot'))], 'half': [x for x in l('half') if good_route(x)]}


MODS = {'Ctrl': 2, 'Alt': 1, 'Shift': 4}
KEYS = {**{f'F{i}': 0x6F + i for i in range(1, 25)}, **{chr(i): i for i in (*range(48, 58), *range(65, 91))}, **{f'Num {i}': 0x60 + i for i in range(10)},
        'Num *': 0x6A, 'Num Plus': 0x6B, 'Num -': 0x6D, 'Num .': 0x6E, 'Num /': 0x6F, 'Backspace': 8, 'Tab': 9, 'Enter': 13, 'Pause': 19, 'Caps Lock': 20, 'Space': 32, 'Page Up': 33, 'Page Down': 34, 'End': 35, 'Home': 36,
        'Left': 37, 'Up': 38, 'Right': 39, 'Down': 40, 'Print Screen': 44, 'Insert': 45, 'Delete': 46, 'Num Lock': 0x90, 'Scroll Lock': 0x91}


def key_code(k):
    """(Ctrl, Alt and Shift, the key) the way Windows numbers them, for 'F8', 'Ctrl+Home' or 'Key 219' (a key without a fixed name). None = no such key."""
    if not isinstance(k, str): return None
    *held, k = k.split('+'); m = re.fullmatch(r'Key (\d{1,3})', k); code = KEYS.get(k) or m and 7 < int(m.group(1)) < 255 and int(m.group(1))
    return (sum(MODS[x] for x in held), code) if code and len(set(held)) == len(held) and all(x in MODS for x in held) else None


def key_name(k):
    """How a key is shown: the ones without a fixed name by what is printed on this keyboard."""
    import ctypes
    return re.sub(r'Key (\d+)$', lambda m: chr(ctypes.windll.user32.MapVirtualKeyW(int(m.group(1)), 2) & 0xffff).strip('\0') or m.group(0), k)


PURITY = ['Impure', 'Normal', 'Pure']


def good_keys(k):
    """The keys to open, close and hide with. Open and close can be the same key, hide is always another one."""
    std = {'open': 'F8', 'close': 'F8', 'hide': 'F9'}; k = {a: b for a, b in (k.items() if isinstance(k, dict) else ()) if a in std and key_code(b)}
    if 'open' in k: k.setdefault('close', k['open'])
    k = {**std, **k}
    return k if k['hide'] not in (k['open'], k['close']) else std


def new_keys(old, which, k):
    """The keys after one is changed. A key that was taken goes to the other in exchange."""
    now = {**old, which: k}
    if which == 'hide': now.update({a: old['hide'] for a in ('open', 'close') if old[a] == k})
    elif now['hide'] == k: now['hide'] = next(x for x in [old[which], 'F8', 'F9', 'F10'] if x not in (now['open'], now['close']))
    return now


def good_plan(p):
    """What the player planned in one world (factory, power, loot, recipes), less everything that cannot be right."""
    d = lambda k: p[k].items() if isinstance(p.get(k), dict) else (); known = {l[0] for l in LOOT}
    return {'factory': {k: v for k, v in d('factory') if type(v) in (int, float) and 0 < v < 1e6},
            'adds': {k: v for k, v in d('adds') if isinstance(v, list) and len(v) == 2 and type(v[0]) is int and 0 < v[0] < 1000 and type(v[1]) is bool},
            'ores': {k: v for k, v in d('ores') if v in PURITY}, 'nodes': {k: v for k, v in d('nodes') if type(v) is int and 0 < v < 1000},
            'picks': {k: v for k, v in d('picks') if isinstance(v, str)}, 'want': {k: v for k, v in d('want') if k in known and type(v) is int and 0 <= v < 100000},
            'todo': {k: v for k, v in d('todo') if type(v) is int and 0 < v < 100000},
            'loops': [k for k in p['loops'] if isinstance(k, str)] if isinstance(p.get('loops'), list) else [], 'shards': p.get('shards') is True, 'zero': p.get('zero') is True, 'gen': p['gen'] if isinstance(p.get('gen'), str) else None}


def settings(path):
    """The saved settings, less everything that cannot be right. A file that cannot be read is kept as window.broken.json."""
    try:
        with open(path, encoding='utf-8') as f: c = json.load(f)
        if not isinstance(c, dict): raise ValueError('no settings in it')
    except FileNotFoundError: return {}
    except (OSError, ValueError):
        try: os.replace(path, path[:-5] + '.broken.json')
        except OSError: pass
        return {}
    kinds = {'page': str, 'double': bool, 'mini': bool, 'glass': bool, 'picks': dict, 'trip': dict, 'goal': str, 'spot': dict, 'place': list, 'wide': int, 'tall': int, 'high': int, 'look': dict, 'routes': dict, 'worlds': dict, 'adds': dict, 'quiet': bool, 'map': dict, 'motors': dict, 'factory': dict, 'keys': dict, 'auto': list, 'lang': str, 'ores': dict, 'nodes': dict, 'todo': dict, 'shards': bool, 'loops': list}
    c = {k: v for k, v in c.items() if k not in kinds or type(v) is kinds[k]}
    p = c.get('place', [0, 0])
    if len(p) not in (2, 3) or any(type(v) not in (int, float) for v in p[:2]) or type((p + [None])[2]) not in (int, float, type(None)): c.pop('place')
    if 'picks' in c: c['picks'] = {k: v for k, v in c['picks'].items() if isinstance(v, str)}
    if 'adds' in c: c['adds'] = {k: v for k, v in c['adds'].items() if isinstance(v, list) and len(v) == 2 and type(v[0]) is int and 0 < v[0] < 1000 and type(v[1]) is bool}
    ok = {'want': lambda v: isinstance(v, dict), 'km': lambda v: type(v) is int and 0 <= v < 1000, 'foes': lambda v: v in (0, 1, 2, 3), 'space': lambda v: v in ('now', 'empty', 'off'), 'grab': lambda v: isinstance(v, bool), 'build': lambda v: isinstance(v, bool), 'route': good_route}
    t = {k: v for k, v in c.get('trip', {}).items() if (ok[k](v) if k in ok else type(v) is bool)}
    if 'want' in t: known = {l[0] for l in LOOT}; t['want'] = {k: v for k, v in t['want'].items() if k in known and type(v) is int and 0 <= v < 100000}
    c['loops'] = [k for k in c.get('loops', []) if isinstance(k, str)]
    c['ores'] = {k: v for k, v in c.get('ores', {}).items() if v in PURITY}; c['nodes'] = {k: v for k, v in c.get('nodes', {}).items() if type(v) is int and 0 < v < 1000}
    c['todo'] = {k: v for k, v in c.get('todo', {}).items() if type(v) is int and 0 < v < 100000}
    c['motors'] = {k: v for k, v in c.get('motors', {}).items() if type(v) is int and 0 < v < 100000}
    c['factory'] = {k: v for k, v in c.get('factory', {}).items() if type(v) in (int, float) and 0 < v < 1e6}; c['keys'] = good_keys(c.get('hotkeys'))      # 'keys' was 0.1.23, with other standard keys
    if not key_code(c.get('next')): c.pop('next', None)
    c['trip'] = t; s = c.get('spot', {})
    c['spot'] = {k: v for k, v in s.items() if k == 'sort' and v in route.SORTS or k == 'by' and v in route.BASE_SORTS or k == 'kind' and (v is None or isinstance(v, str))}
    c['routes'] = good_routes(c.get('routes'))
    c['worlds'] = {k: {'route': v['route'] if good_route(v.get('route')) else None, 'routes': good_routes(v.get('routes')), **({'plan': good_plan(v['plan'])} if isinstance(v.get('plan'), dict) else {})} for k, v in c.get('worlds', {}).items() if isinstance(v, dict)}
    return c


def rule(s, name):
    """True when a setting like No Power is on in this world. A switch that is on is written as 0x10 behind its name."""
    return any(m.group(1) == b'\x10' for m in re.finditer(re.escape(name) + rb'\0\x0d\0\0\0BoolProperty\0.{8}(.)', s, re.S))


def world_costs(s):
    """What this world was started with (Game Modes): how many times the normal amount the Space Elevator, the recipes and the power take. The game only writes down what is not normal."""
    out = []
    for key in (b'mSpacePartsCostMultiplier', b'mPartsCostMultiplier', b'mEnergyCostMultiplier'):
        i = s.find(b'\0' + key + b'\0'); j = s.find(b'\x04\0\0\0\0', i, i + 90) if i >= 0 else -1
        v = struct.unpack_from('<f', s, j + 5)[0] if j > 0 else 1; out.append(v if 0 < v <= 1000 else 1)
    return out


def times(q, by):
    """An amount in a world with other costs. Whole parts stay whole."""
    return q if by == 1 else max(1, math.ceil(round(q * by, 4))) if q == int(q) else q * by


def phase_parts(n, c):
    """[(part, amount)] a phase takes in this world."""
    return [(t, times(q, getattr(c, 'space', 1))) for t, q in PHASES[n]]


def scale(costs, data, by):
    """Give the recipes the amounts of this world. True if that changed something."""
    if costs.get('by', 1) == by: return False
    if 'plain' not in costs: costs['plain'], data['plain'] = costs['recipes'], data['recipes']
    wet = set(costs.get('fluid', ())); much = lambda a, q: q * by if a in wet else times(q, by)      # the game counts fluids in litres: no rounding to whole ones
    costs['recipes'] = {i: [n, [[a, much(a, q)] for a, q in parts]] for i, (n, parts) in costs['plain'].items()}
    data['recipes'] = {k: {**r, 'in': [[a, much(a, q)] for a, q in r['in']]} for k, r in data['plain'].items()}; costs['by'] = by
    return True


def milestones(d):
    """(finished ones, {milestone: parts already put in}) from the game's list of milestones and research."""
    k = d.find(b'mPurchasedSchematics\0'); end = re.compile(rb'\0m[A-Z]\w+\0').search(d, k + 20) if k >= 0 else None      # stop at the next list: picked or half paid is not finished
    own = {x.decode() for x in re.findall(rb'\.([\w\-]+_C)\0', d[k:end.start() if end else len(d)])} if k >= 0 else set()
    put, at, k = {}, None, d.find(b'mPaidOffSchematic\0')
    for m in re.finditer(rb'\0([Ss]chematic|ItemClass)\0\x0f\0\0\0ObjectProperty\0[^/]{0,40}/[^\0]+\.([\w\-]+)\0', d[k:]) if k >= 0 else ():
        x = m.group(2).decode()
        if m.group(1) != b'ItemClass': at = put.setdefault(x, Counter())
        elif at is not None: at[x[5:-2] if x.startswith('Desc_') else x] += amount_after(d, k + m.end(), b'Amount') or 0
    return own, put


def phase_now(s):
    """The phase the Space Elevator is waiting for, 6 when all are finished. The game leaves the next phase out when there is none, then only the last finished one is there."""
    for key, more in ((b'mTargetGamePhase\0', 0), (b'mCurrentGamePhase\0', 1)):
        t = s.find(key); m = re.search(rb'Phase_(\d+)\0', s[t:t + 300]) if t >= 0 else None
        if m: return min(6, int(m.group(1)) + more)
    return None


def read(path):
    s = unpack(path)
    c = Counter(); c.boxes = []                  # boxes: [(item, how many, what it lies in)]
    objs = objects(s)
    if not objs:
        raise ValueError('could not read the inventories')      # never fall back to a wrong count
    for name, actor, d in objs:                   # only real inventories, NOT loot still lying in the world
        if name.endswith(b'.CentralStorageSubsystem'):      # the Dimensional Depot keeps its own list
            for m in re.finditer(rb'\0ItemClass\0\x0f\0\0\0ObjectProperty\0[^/]{0,40}/[^\0]+\.(?:Desc_(\w+)_C|(BP_\w+_C))\0', d): i = (m.group(1) or m.group(2)).decode(); n = amount_after(d, m.end(), b'Amount') or 0; c[i] += n; n and c.boxes.append((i, n, 'depot'))
        if actor and b'ConveyorChainActor' in name:                  # conveyors: every item on them is written down once
            for m in re.finditer(rb'/[^\0]+\.(?:Desc_(\w+)_C|(BP_\w+_C))\0', d): c[(m.group(1) or m.group(2)).decode()] += 1; c.boxes.append(((m.group(1) or m.group(2)).decode(), 1, 'belt'))
        if actor or b'inventory' not in name.lower():
            continue
        for m in re.finditer(rb'\.(?:Desc_(\w+)_C|(BP_\w+_C))\0', d):
            v = amount_after(d, m.end(), b'NumItems')
            if v:
                c[(m.group(1) or m.group(2)).decode()] += v; c.boxes.append(((m.group(1) or m.group(2)).decode(), v, name.decode('utf-8', 'replace').split('PersistentLevel.')[-1].rsplit('.', 1)[0]))
    sid = re.search(r'[\\/](\d{17})[\\/]', path); who = route.mine(objs, sid and sid.group(1)); c.who = who; c.taken, c.seen, c.me = route.look(s, LOOT, who); c.fly = any(re.search(rb'Char_Player_C_\d+\.BackSlot$', n) and (not who or who.encode() in n) and re.search(rb'Jet_?Pack|Hover_?Pack', d, re.I) for n, _, d in objs); c.nodes, c.odd, c.busy = route.world_nodes(objs, NODES); c.drives = drives.waiting(objs); c.built, c.making = drives.factory(objs); c.lines = drives.lines(objs); c.alone, c.stand = drives.running(objs), route.standing(s); c.net, c.where = real.wires(objs), route.everything(s); used_, other_ = route.in_use(objs, NODES); c.dug = {k: v for k, v in {**NODES, **other_}.items() if k in used_}; c.places = route.buildings(s); c.looped = looped(objs)
    c.boost = boosts(objs); c.paid = Counter(); c.own, c.put, c.trees = set(), {}, set(); c.space, c.parts, c.energy = world_costs(s)
    for name, _, d in objs:
        if name.endswith(b'.SchematicManager'): c.own, c.put = milestones(d)
        if name.endswith(b'.ResearchManager'): c.trees = {x.decode() for x in re.findall(rb'\.BPD_ResearchTree_(\w+)_C\0', d)}      # MAM trees that are open
    c.pockets, c.mates, c.sunk = None, [], [0, 0]      # yours, and those of who plays with you
    for name, actor, d in objs:
        if not actor and re.search(rb'Char_Player_C_\d+\.inventory$', name):      # (slots, [(item, amount)] of the used ones)
            used = [(m.group(1).decode(), amount_after(d, m.end(), b'NumItems') or 0) for m in re.finditer(rb'\.(\w+_C)\0', d)]
            bag_ = (d.count(b'NumItems\0'), [(k[5:-2] if k.startswith('Desc_') else k, v) for k, v in used if v])
            if c.pockets is None and (not who or re.search(who.encode() + rb'\.inventory$', name)): c.pockets = bag_
            else: c.mates.append(bag_)
        elif name.endswith(b'.ResourceSinkSubsystem'):
            k = d.find(b'mTotalPoints\0'); k = d.find(b'Int64Property\0', k) if k >= 0 else -1      # normal points, DNA points
            if k >= 0:
                n = struct.unpack_from('<i', d, k + 23)[0]
                if 0 < n < 5: c.sunk = (list(struct.unpack_from(f'<{n}q', d, k + 27)) + [0, 0])[:2]
    i = s.find(b'mTargetGamePhasePaidOffCosts\0')     # parts already sent up the Space Elevator
    if i >= 0:
        end = s.find(b'None\0\x05\0\0\0None\0', i, i + 3000)      # the end of this list
        for m in re.finditer(rb'Desc_(SpaceElevatorPart_\d)_C\0', s[i:end if end > 0 else i + 3000]):
            v = amount_after(s, i + m.end(), b'Amount')
            if v:
                c.paid[m.group(1).decode()] += v
    c.phase = phase_now(s)
    c.motors = MOTORS.get(session(path), 0)
    c.free, c.unplugged, c.gift = rule(s, b'NoBuildCost') or rule(s, b'mCheatNoCost'), rule(s, b'mCheatNoPower'), rule(s, b'mNoUnlockCost')      # buildings cost nothing, machines need no power, milestones and research cost nothing
    c.nofuel = rule(s, b'mCheatNoFuel')           # only for vehicles: generators still need fuel, tried in the game
    try: pw = ('ok', 'NO POWER NEEDED in this world', None) if c.unplugged else power(s)
    except Exception: pw = ('unknown', 'POWER: could not read it')
    c.watt = pw[3] if len(pw) > 3 else {}; c.fix = power_fix(c, pw[3]) if len(pw) > 3 and pw[3]['over'] else []; c.trip = pw[0] == 'off'; c.dry = len(pw) > 3 and any(x in (20, 30) for x in pw[3]['dry']); c.short = bool(len(pw) > 3 and pw[3]['over'])
    return c, c.phase, pw


def options(c, costs, data):
    """{item: [(recipe key, name, [made, parts])]}: the normal recipe first, then the special ones that are unlocked, with a machine and parts that can be had now."""
    given = {r for k in c.own for r in data['gives'].get(k, ())}; recipes = data['recipes']; out = {}
    makes = {a for k in given if k in recipes for a, _ in recipes[k]['out']} | set(data['raw']) | {i for i in c if c[i] > 0}
    for k in sorted(given):
        r = recipes.get(k)
        if not r or not r['alt'] or not r['out'] or data['builds'].get(r['maker'], '?') not in given: continue
        i, made = r['out'][0]
        if i in costs['recipes'] and i not in costs['raw'] and all(a in makes for a, _ in r['in']):
            out.setdefault(i, [('', 'Normal', costs['recipes'][i])]).append((k, r['name'], [made, r['in']]))
    return out


def chosen(choices, costs, picks, boost={}):
    """The recipes to count with: the normal one, unless another was picked and can be used in this world. Somersloops in the machines make more from the same parts."""
    recipes = dict(costs['recipes'])
    for i, l in choices.items(): recipes[i] = next((x[2] for x in l if x[0] == picks.get(i)), l[0][2])
    for i in recipes:
        b = boost.get(boost_key(i, picks, choices), 1)
        if b > 1: recipes[i] = [recipes[i][0] * b, recipes[i][1]]
    return recipes


def all_doubled(choices, costs, picks, data):
    """The recipes for the Somersloop plan on every page but Phase 2: what an Assembler or Manufacturer makes comes out double."""
    recipes = chosen(choices, costs, picks); normal = {r['out'][0][0]: r for r in data['recipes'].values() if not r['alt'] and r['out']}
    for i in recipes:
        r = data['recipes'].get(picks[i]) if picks.get(i) and any(x[0] == picks[i] for x in choices.get(i, ())) else normal.get(i)
        if r and re.match('Build_(Assembler|Manufacturer)', r['maker'] or ''): recipes[i] = [recipes[i][0] * 2, recipes[i][1]]
    return recipes


def boost_key(i, picks, choices):
    """What boosts() calls the recipe that item i is made with."""
    return re.sub(r'^Recipe_|_C$', '', picks[i]) if picks.get(i) and any(x[0] == picks[i] for x in choices.get(i, ())) else i


ROWS = (('BASIC CRAFTS', ('IronRod', 'IronScrew', 'IronPlate', 'Wire', 'CopperSheet')), ('CRAFT', ('IronPlateReinforced', 'ModularFrame', 'Rotor', 'Stator', 'Motor', 'Cable')), ('STEEL', ('SteelPlate', 'SteelPipe')))
NAMED = {'IronRod': 'Iron Rods', 'IronScrew': 'Screws', 'IronPlate': 'Iron Plates', 'IronPlateReinforced': 'Reinforced Plates', 'ModularFrame': 'Modular Frames', 'Rotor': 'Rotors', 'Motor': 'Motors', 'Stator': 'Stators',
         'Cable': 'Cable', 'SteelPlate': 'Steel Beams', 'SteelPipe': 'Steel Pipes', 'CopperSheet': 'Copper Sheets', 'Wire': 'Wire'}
PHASE2 = (('SpaceElevatorPart_1', 'Smart Plating', 1000), ('SpaceElevatorPart_2', 'Versatile Framework', 1000), ('SpaceElevatorPart_3', 'Automated Wiring', 100))
DOUBLED = ('SpaceElevatorPart_1', 'SpaceElevatorPart_2', 'ModularFrame', 'Rotor', 'IronPlateReinforced')      # what the Somersloop plan doubles


def doubling(c, i, picks, double):
    """What the Somersloop plan adds on top of the Somersloops that are already in the machines (those are in the recipe)."""
    if not double or i not in DOUBLED: return 1
    now = getattr(c, 'boost', {}).get(re.sub(r'^Recipe_|_C$', '', picks.get(i) or '') or i, 1)
    return max(1, 2 / now)


def plan(c, costs, recipes=None, picks={}, double=False):
    """What Phase 2 still takes: [(name, have, need, item)], need None = a heading. double=True plans with 2 Somersloops in every Assembler step."""
    recipes, raw, fluid = recipes or chosen({}, costs, {}, getattr(c, 'boost', {})), set(costs['raw']), set(costs['fluid'])
    order, seen, need, ask, short = [], set(), Counter(), {}, {}

    def visit(i):                                 # what uses a part is counted before the part itself
        seen.add(i)
        for k, _ in recipes[i][1] if i in recipes and i not in raw else ():
            if k not in seen: visit(k)
        order.append(i)
    for i, q in [(i, times(q, getattr(c, 'space', 1))) for i, _, q in PHASE2] + ([('Motor', c.motors)] if getattr(c, 'motors', 0) else []):
        need[i] += q
        if i not in seen: visit(i)
    first = {i for i, _, _ in PHASE2}; up = lambda v: math.ceil(round(v, 6))
    for i in reversed(order):
        short[i] = max(0, up(need[i]) - c[i] - (c.paid[i] if i in first else 0))
        if i in raw or i not in recipes: continue
        made, parts = recipes[i]; many = doubling(c, i, picks, double)
        runs = short[i] / made / many; runs = up(runs) if i in first else runs
        for k, q in parts: need[k] += runs * q; ask[k, i] = runs * q
    out, used = [], first | {'IronIngot', 'CopperIngot', 'SteelIngot', 'OreIron', 'OreCopper', 'Coal'}
    old = {'IronRod', 'IronScrew', 'IronPlate', 'IronPlateReinforced', 'ModularFrame', 'Rotor', 'Motor', 'Cable', 'SteelPlate'}      # always in the list while a recipe uses them
    for head, items in ROWS:
        out.append((head, None, None, None)); used |= set(items)
        out += [(NAMED[i], c[i], up(need[i]), i) for i in items if i in seen and (i in old or need[i])]
        if head == 'BASIC CRAFTS':
            for metal in ('Iron', 'Copper'):
                n = up(need[metal + 'Ingot'])
                if n or metal == 'Iron': out.append((metal + ' ore + ingots', c['Ore' + metal] + c[metal + 'Ingot'], n, None))
        if head == 'STEEL':
            if 'SteelIngot' in seen: out.append(('Coal', c['Coal'], up(need['Coal']), None))
            ore = up(need['OreIron'] - ask.get(('OreIron', 'IronIngot'), 0))
            if ore: out.append(('Iron ore for steel', max(0, c['OreIron'] + c['IronIngot'] - up(need['IronIngot'])), ore, None))
    more = [(costs['names'].get(i) or i, c[i], up(need[i]), i) for i in reversed(order) if need[i] and i not in used and i not in fluid]
    if more: out += [('OTHER PARTS', None, None, None)] + more
    return out + [('PHASE 2', None, None, None)] + [(n, c[i] + c.paid[i], times(q, getattr(c, 'space', 1)), i) for i, n, q in PHASE2]


def game_started():
    """When Satisfactory was started (UTC seconds), or None if it is not running."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD), ('heap', ctypes.c_size_t),
                    ('module', wintypes.DWORD), ('threads', wintypes.DWORD), ('parent', wintypes.DWORD), ('pri', ctypes.c_long),
                    ('flags', wintypes.DWORD), ('exe', ctypes.c_wchar * 260)]
    k = ctypes.WinDLL('kernel32')
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.OpenProcess.restype = wintypes.HANDLE
    k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4
    want = os.environ.get('TRACKER_GAME', 'factorygame')
    snap = k.CreateToolhelp32Snapshot(2, 0)
    e = Entry(); e.size = ctypes.sizeof(Entry)
    started = None
    try:
        ok = k.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.exe.lower().startswith(want):
                h = k.OpenProcess(0x1000, False, e.pid)          # only allowed to ask for basic info
                if h:
                    t = [ctypes.c_uint64() for _ in range(4)]
                    if k.GetProcessTimes(h, *map(ctypes.byref, t)):
                        started = max(started or 0, t[0].value / 1e7 - 11644473600)
                    k.CloseHandle(h)
            ok = k.Process32NextW(snap, ctypes.byref(e))
        return started
    finally: k.CloseHandle(snap)


LOG = os.environ.get('TRACKER_LOG') or os.path.join(os.environ['LOCALAPPDATA'], 'FactoryGame', 'Saved', 'Logs', 'FactoryGame.log')
_log = {'pos': 0, 'line': None, 'world': None}


def world_open():
    """Name of the world that is loaded, or None, going by the last map the game's own log says it loaded."""
    _log['world'] = _world()
    return _log['world']


def _world():
    started = game_started()
    if not started: return None
    try:
        if os.path.getsize(LOG) < _log['pos']: _log.update(pos=0, line=None)      # the game began a new log
        with open(LOG, 'rb') as fh:
            fh.seek(_log['pos']); data = fh.read()
    except OSError: return None
    cut = data.rfind(b'\n') + 1; _log['pos'] += cut
    for line in re.findall(rb'^\[[^\r\n]*LogLoad: LoadMap: [^\r\n]*', data[:cut], re.M): _log['line'] = line
    line = _log['line']
    if not line: return None
    when = calendar.timegm(time.strptime(line[1:20].decode(), '%Y.%m.%d-%H.%M.%S'))
    name = re.search(rb'\?sessionName=([^?\r\n]*)', line)
    return name.group(1).decode('utf-8', 'replace').strip() or None if when >= started - 5 and name else None


def is_open(what='PioneerTracker'):
    """True while a tracker runs. what: or the helper that goes on sharing without it."""
    import ctypes
    k = ctypes.WinDLL('kernel32'); k.OpenMutexW.restype = ctypes.c_void_p; k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenMutexW(0x100000, False, what + os.environ.get('TRACKER_TEST', ''))
    if h: k.CloseHandle(h)
    return bool(h)


def choosing():
    """Another key is being picked in the tracker right now, so the ones that are pressed do nothing."""
    try:
        with open(os.path.join(DATA, 'choosing.flag')) as f: return time.time() < float(f.read())
    except (OSError, ValueError): return False


def watch(command):
    """Steam runs this in place of the game: start the game, then wait beside it and stop when it closes. Opens the tracker each time a world is loaded ('auto' in the settings can name the only worlds for that);
    the tracker closes itself after. The open key (F8) opens and closes it at any time."""
    import ctypes, subprocess
    from ctypes import wintypes
    if command: subprocess.Popen(command)         # the game always goes first
    k, u = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('user32')
    k.CreateMutexW(None, False, 'PioneerTrackerWatcher' + os.environ.get('TRACKER_TEST', ''))
    if ctypes.get_last_error() == 183: return
    def shared():
        with open(CFG, encoding='utf-8') as f: return json.load(f).get('share')
    keep = share.Keep(shared, lambda w: newest(w), is_open); threading.Thread(target=keep.loop, daemon=True).start(); k.CreateMutexW(None, False, 'PioneerTrackerKeep' + os.environ.get('TRACKER_TEST', ''))
    before, now, seen, gone, began, look, m = None, None, False, 0, time.time(), 0, wintypes.MSG(); stamp, key, auto, has = 0, ('F8', 'F8'), None, None
    while True:
        while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1):
            if m.message == 0x0312 and not choosing():
                if is_open():
                    if m.wParam == 2 or key[0] == key[1]: open(os.path.join(DATA, 'quit.flag'), 'w').close()
                elif m.wParam == 1:
                    try: now = world_open()
                    except Exception: pass
                    subprocess.Popen(ME + ['--with-world'] * bool(now))
        if time.time() > look:
            look = time.time() + 5
            try: now = world_open()
            except Exception: now = before
            if now and now != before and (auto is None or now in auto): subprocess.Popen(ME + ['--with-world'])
            before = now
            if game_started(): seen, gone = True, 0
            elif seen or time.time() - began > 180:
                gone += 1
                if gone >= 2:
                    try: keep.step()              # the last save of the evening
                    except Exception: pass
                    return
        try: fresh = os.path.getmtime(CFG)
        except OSError: fresh = 0
        if fresh != stamp:                        # another key can be chosen under Customize
            stamp = fresh
            try:
                with open(CFG, encoding='utf-8') as f: c = json.load(f)
                both = good_keys(c.get('hotkeys')); key, auto = (both['open'], both['close']), c.get('auto') if isinstance(c.get('auto'), list) else None
            except (OSError, ValueError, AttributeError): pass
        if has != key and not os.environ.get('TRACKER_TEST'):
            u.UnregisterHotKey(None, 1); u.UnregisterHotKey(None, 2)
            go = lambda i, x: u.RegisterHotKey(None, i, 0x4000 | key_code(x)[0], key_code(x)[1]); ok = go(1, key[0])
            if key[0] != key[1]: ok = go(2, key[1]) and ok
            has = key if ok else None             # tries again while another program has one of them
        time.sleep(.05)


def wav(sound, rate):
    import array, io, wave
    b = io.BytesIO()
    with wave.open(b, 'wb') as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate); f.writeframes(array.array('h', (int(32767 * max(-1, min(1, x))) for x in sound)).tobytes())
    return b.getvalue()


def level_up(rate=22050, long=1.8):
    """Something is finished: four quick notes going up that ring out, with a little echo."""
    n = int(rate * long); out = [0.0] * n
    for start, f, loud, fade in ((0, 523.3, .8, 3.2), (.09, 659.3, .8, 3.2), (.18, 784, .85, 3), (.27, 1046.5, 1, 2.2), (.27, 523.3, .5, 2.2)):
        for i in range(int(start * rate), n):
            t = i / rate - start; w = 2 * math.pi * f * t
            out[i] += loud * min(1, t / .006) * math.exp(-fade * t) * (math.sin(w) + .5 * math.sin(w * 1.003) + .3 * math.sin(2 * w) * math.exp(-2 * t) + .14 * math.sin(3 * w) * math.exp(-5 * t) + .06 * math.sin(5.4 * w) * math.exp(-14 * t))
    for late, part in ((.11, .22), (.23, .12)):
        k = int(late * rate)
        for i in range(n - 1, k - 1, -1): out[i] += part * out[i - k]
    top = max(map(abs, out)); return wav([x / top * .42 * min(1, (n - i) / (rate * .25)) for i, x in enumerate(out)], rate)


def warning(rate=22050, long=.11):
    """Trouble with power or fuel: three short beeps, twice."""
    out = [0.0] * int(rate * 1.3)
    for start in (0, .16, .32, .8, .96, 1.12):
        for i in range(int(long * rate)):
            t = i / rate; w = 2 * math.pi * 988 * t
            out[int(start * rate) + i] = .29 * min(1, t / .004, (long - t) / .02) * (math.sin(w) + .2 * math.sin(2 * w))
    return wav(out, rate)


def play(kind):
    """'alert' for power and fuel, 'done' for finished parts."""
    import threading, winsound
    def go():
        try: winsound.PlaySound((warning if kind == 'alert' else level_up)(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except Exception: pass
    threading.Thread(target=go, daemon=True).start()


COSTS = os.path.join(DATA, 'costs.json')


def kept(name):
    """What was read from the game files before, or else what came with the program."""
    for d in (DATA, HERE):
        try: return json.load(open(os.path.join(d, name), encoding='utf-8'))
        except (OSError, ValueError): pass


PHASES = {1: [('Smart Plating', 50)],                                              # default costs, satisfactory.wiki.gg/wiki/Space_Elevator
          2: [('Smart Plating', 1000), ('Versatile Framework', 1000), ('Automated Wiring', 100)],
          3: [('Versatile Framework', 2500), ('Modular Engine', 500), ('Adaptive Control Unit', 100)],
          4: [('Assembly Director System', 500), ('Magnetic Field Generator', 500), ('Thermal Propulsion Rocket', 250), ('Nuclear Pasta', 100)],
          5: [('Nuclear Pasta', 1000), ('Biochemical Sculptor', 1000), ('AI Expansion Server', 256), ('Ballistic Warp Drive', 200)]}
TIER_NEEDS = {3: 1, 4: 1, 5: 2, 6: 2, 7: 3, 8: 3, 9: 4}
MAM = {'ACarapace': 'Alien Organisms', 'AO': 'Alien Organisms', 'AOrganisms': 'Alien Organisms', 'AOrgans': 'Alien Organisms',
       'Alien': 'Alien Tech', 'Caterium': 'Caterium', 'Mycelia': 'Mycelia', 'Nutrients': 'Nutrients', 'PowerSlugs': 'Power Slugs',
       'Quartz': 'Quartz', 'Sulfur': 'Sulfur', 'XMas': 'FICSMAS'}


def docs_path():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k: steam = winreg.QueryValueEx(k, 'SteamPath')[0]
    except OSError: steam = None
    libs = [steam] if steam else []
    try: libs += [] if not steam else [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', open(steam + '/steamapps/libraryfolders.vdf', encoding='utf-8').read())]
    except OSError: pass
    for lib in libs:
        p = os.path.join(lib, 'steamapps', 'common', 'Satisfactory', 'CommunityResources', 'Docs', 'en-US.json')
        if os.path.exists(p): return p
    for item in glob.glob(os.path.join(os.environ.get('ProgramData', ''), 'Epic', 'EpicGamesLauncher', 'Data', 'Manifests', '*.item')):
        try: d = json.load(open(item, encoding='utf-8'))
        except (OSError, ValueError): continue
        p = os.path.join(d.get('InstallLocation', ''), 'CommunityResources', 'Docs', 'en-US.json')
        if 'Satisfactory' in d.get('DisplayName', '') and os.path.exists(p): return p


def load_costs():
    try: return read_costs()
    except Exception: return kept('costs.json')   # the game files look different than expected


def read_costs():
    """Milestones, MAM research and recipes from the game's own files; rebuilt whenever the game updates."""
    p = docs_path(); stamp = os.path.getmtime(p) if p else None
    try:
        old = kept('costs.json')
        if 'Tier 0' in old['pages'] and (not p or old['stamp'] == stamp): return old
    except Exception: pass
    groups = json.load(open(p, encoding='utf-16'))
    every = {x['ClassName']: x for g in groups for x in g['Classes']}
    raw = {x['ClassName'][5:-2] for g in groups if 'FGResourceDescriptor' in g['NativeClass'] for x in g['Classes']}
    short = lambda cl: cl[5:-2] if cl.startswith('Desc_') else cl
    names = {short(k): (x.get('mDisplayName') or '').replace('\xa0', ' ') for k, x in every.items() if k.startswith(('Desc_', 'BP_'))}
    names['HardDrive'] = names.get('HardDrive') or 'Hard Drive'
    fluid = {short(k) for k, x in every.items() if x.get('mForm') in ('RF_LIQUID', 'RF_GAS')}

    def items(t):
        found = [(short(a), int(n)) for a, n in re.findall(r"\.(\w+_C)'?\"?,Amount=(\d+)", t or '')]
        return [[a, n / 1000 if a in fluid else n] for a, n in found]
    recipes, score = {}, {}
    for k, x in every.items():
        made = x.get('mProducedIn', '')
        if not k.startswith('Recipe_') or 'Alternate' in k or 'Build_' not in made or 'Converter' in made or 'mIngredients' not in x: continue
        out, need = items(x['mProduct']), items(x['mIngredients'])
        if not out or not need or out[0][0] in raw: continue
        i = out[0][0]; good = x['mDisplayName'] == names.get(i)
        if 'Unpackage' in k or (i in recipes and score[i] >= good): continue
        recipes[i], score[i] = [out[0][1], need], good
    pages = {}
    for k, x in every.items():
        kind, name = x.get('mType'), (x.get('mDisplayName') or '').replace('\xa0', ' ').strip()
        if kind not in ('EST_Milestone', 'EST_MAM', 'EST_Tutorial') or not name or name.startswith('Discontinued'): continue
        page = 'Tier ' + x['mTechTier'] if kind != 'EST_MAM' else MAM.get(k.split('_')[1])
        if page: pages.setdefault(page, []).append({'id': k, 'name': name, 'cost': items(x['mCost'])})
    stack = {short(k): int(x.get('mCachedStackSize') or 1) for k, x in every.items() if 'mStackSize' in x}
    stack.setdefault('HardDrive', 100)            # not in the game's list; a save had 25 of them in one slot
    parts = {x['ClassName'] for g in groups if g['NativeClass'].endswith("FGItemDescriptor'") for x in g['Classes']}      # normal parts only: no ammo, fuel, tools or slugs
    points = {short(k): int(x['mResourceSinkPoints']) for k, x in every.items() if int(x.get('mResourceSinkPoints') or 0) > 0 and short(k) not in raw | fluid and k in parts}
    shop = []
    for k, x in every.items():
        price = re.search(r'ResourceSinkCoupon_C[^,]*,Amount=(\d+)', x.get('mCost') or '')
        if x.get('mType') != 'EST_ResourceSink' or not price: continue
        kind = re.findall(r'SC_RSS_(\w+?)_C', x.get('mSubCategories') or ''); first = [[str(q.get('mRequireAllSchematicsToBePurchased')) == 'True'] + re.findall(r'\.([\w\-]+_C)', str(q.get('mSchematics'))) for q in x.get('mSchematicDependencies') or [] if isinstance(q, dict) and q.get('mSchematics')]
        shop.append({'id': k, 'name': re.sub(r'[^ -~]', '', (x['mDisplayName'] or '').replace('\xa0', ' ')).strip(), 'price': int(price.group(1)), 'kind': kind[-1] if kind else 'Statues', 'first': first,
                     'again': any('GiveItem' in str(q.get('Class')) for q in x.get('mUnlocks') or [])})
    data = {'stack': stack, 'points': points, 'shop': shop, 'stamp': stamp, 'names': names, 'recipes': recipes, 'pages': pages, 'raw': sorted(raw - fluid), 'fluid': sorted(fluid)}
    try: save_json(COSTS, data)
    except OSError: pass
    return data


def suggest(need, have, left, worth):
    """What to go for when nothing is picked: {kind: amount}. First the two parts you are short of now that are worth most and of which the map has a good share, then things that help in every world.
    need, have, left on the map and worth in points: all {kind: number}."""
    want = {}
    lack = {k: math.ceil(need.get(k, 0) - have.get(k, 0)) for k in left if k not in route.COLLECT}
    good = sorted((k for k, n in lack.items() if n > 0 and left[k] * 4 >= n), key=lambda k: (-worth.get(k, 0), k))
    for k in good[:2]: want[k] = min(lack[k], left[k])      # what you are short of, or all there is
    for k, n in (('Somersloop', 2), ('Mercer Sphere', 3), ('Crash Pod', 2)):
        if left.get(k): want[k] = n
    return want


HOMES = {'NOW': ('Now', '\u2302', ()), 'FIND': ('Find', '\u2315', ('ROUTE', 'MAP')), 'MAKE': ('Make', '\u2692', ('PLAN', 'MINE', 'GENS', 'FLOW', 'PLOT', 'WATT', 'SITES', 'LIST')), 'GROW': ('Grow', '\u2605', ('PHASES', 'TIERS', 'MAM', 'DRIVES', 'SINK'))}      # the four tabs: (page, picture, the pages behind it)
HOME_NAMES = {'NOW': 'NOW', 'FIND': 'FIND', 'MAKE': 'FACTORY', 'GROW': 'PROGRESS'}
TAB_NAMES = {'ROUTE': 'ROUTES', 'WATT': 'POWER', 'PLAN': 'FACTORY PLAN', 'MINE': 'FACTORY PLAN', 'GENS': 'FACTORY PLAN', 'FLOW': 'FACTORY PLAN', 'PLOT': 'FACTORY PLAN', 'DRIVES': 'Hard Drives', 'SINK': 'COUPONS', 'LOOK': 'CUSTOMIZE', 'HELP': 'ABOUT', 'MAP': 'MAP', 'SITES': 'MY FACTORIES', 'FRIENDS': 'MULTIPLAYER', 'LIST': 'BUILD LIST', 'PHASES': 'SPACE ELEVATOR', 'TIERS': 'MILESTONES', 'MAM': 'MAM'}
PLANNER = (('PLAN', 'PARTS'), ('MINE', 'MACHINES'), ('GENS', 'GENERATORS'), ('FLOW', 'FLOW'), ('PLOT', 'LAYOUT'))


def page_list(costs):
    return {'PHASES': ['Phase %d' % i for i in PHASES], 'TIERS': ['Tier %d' % i for i in range(10)],
            'MAM': sorted(p for p in costs['pages'] if not p.startswith('Tier'))}


def groups_on(page, c, costs):
    """[(title, [(item id, have, need)])] still to do on a page, and the names of what is finished."""
    if page.startswith('Phase'):
        n = int(page[-1]); ids = {v: k for k, v in costs['names'].items() if k.startswith('SpaceElevatorPart')}
        if c.phase and c.phase > n: return [], [page]
        paid = c.paid if c.phase == n else Counter()
        return [(page, [(ids[t], c[ids[t]] + paid[ids[t]], q) for t, q in phase_parts(n, c)])], []
    todo, done = [], []
    for m in costs['pages'].get(page, []):
        if m['id'] in c.own: done.append(m['name'])
        else: put = c.put.get(m['id'], Counter()); todo.append((m['name'], [(i, c[i] + put[i], q) for i, q in ([] if getattr(c, 'gift', False) else m['cost'])]))      # what is already in the HUB counts
    # closest to finished first, then the cheapest
    return sorted(todo, key=lambda g: (-sum(h >= q for _, h, q in g[1]) / max(1, len(g[1])), sum(q for _, _, q in g[1]))), done


def broken_down(rows, c, costs, recipes, raw):
    """What rows [(item, have, need)] take at every step: (items in order, needed, there, asked for directly)."""
    order, state = [], {}

    def visit(i):                                 # what uses a part has to be counted before the part itself
        state[i] = 1
        for k, _ in recipes[i][1] if i in recipes and i not in raw else ():
            if k not in state: visit(k)
        order.append(i)
    need, have, direct = Counter(), {}, set()
    for i, h, q in rows: need[i] += q; have[i] = h; direct.add(i)
    for i in list(need):
        if i not in state: visit(i)
    for i in reversed(order):
        short = max(0, need[i] - have.setdefault(i, c[i]))
        if short and i in recipes and i not in raw:
            made, parts = recipes[i]
            for k, q in parts: need[k] += math.ceil(round(short / made, 6)) * q
    return order, need, have, direct


def basic_parts(rows, c, costs, recipes):
    """Everything in rows [(item, have, need)] broken down to simple parts and ore, after using up what is already there."""
    raw, fluid = set(costs['raw']), set(costs['fluid'])
    ingot = lambda i: i.endswith('Ingot')

    def simple(i, seen=()):                       # made in one step after another from a single thing: plates, rods, wire...
        if i not in recipes or i in raw or ingot(i): return True
        return i not in seen and len(recipes[i][1]) == 1 and simple(recipes[i][1][0][0], seen + (i,))
    order, need, have, direct = broken_down(rows, c, costs, recipes, raw)
    parts = [(i, have[i], math.ceil(need[i])) for i in order if need[i] and i not in fluid]
    return [('BASIC CRAFTS', [x for x in parts if x[0] in recipes and x[0] not in raw and simple(x[0]) and not ingot(x[0])]),
            ('INGOTS AND ORE', [x for x in parts if ingot(x[0]) or x[0] in raw]),
            ('TO FIND', [x for x in parts if x[0] not in recipes and x[0] not in raw and x[0] not in direct])]


def next_coupon(n):
    """Points the coupon after n coupons costs. The running game says 500, 1,000, 1,500, 2,750, 4,000, 5,250, 7,250 ... points in all. Checked with a save: 281,616 points is 31 coupons, 81,000 DNA points is 20."""
    return 250 * (n // 3) ** 2 + 1000 if n > 2 else 500


def coupon_state(points):
    """(coupons made, points still needed for the next one)."""
    n = 0
    while points >= next_coupon(n): points -= next_coupon(n); n += 1
    return n, next_coupon(n) - points


def can_research(k, c):
    """True for MAM research that can be done right now: its tree is open, and so is the way to it."""
    tree, before = MAM_ORDER.get(k, ('', ()))
    return tree in c.trees and (not before or any(b in c.own for b in before))


def still_needed(c, costs, recipes, what='next'):
    """{item: how many are needed in all}, down to the simple parts. now = the phase, the open tiers and the MAM research that is open.
    next = the whole MAM and the tiers that open next too. later = the next phase on top of that."""
    now = what == 'now'
    phase = min(5, c.phase or 1); add = Counter({'Motor': getattr(c, 'motors', 0)} if phase <= 2 else {})
    for page in ['Phase %d' % phase] + (['Phase %d' % (phase + 1)] if what == 'later' and phase < 5 else []) + [p for p in costs['pages'] if not p.startswith('Tier') or TIER_NEEDS.get(int(p[5:]), 0) < phase]:
        shut = {m['name'] for m in costs['pages'][page] if not can_research(m['id'], c)} if now and page in costs['pages'] and not page.startswith('Tier') else ()
        for name, rows in groups_on(page, c, costs)[0]:
            if name in shut: continue
            for i, h, q in rows: add[i] += max(0, q - (h - c[i]))      # less what is already handed in
    need = broken_down([(i, c[i], q) for i, q in add.items()], c, costs, recipes, set(costs['raw']))[1]
    for page in (p for p in costs['pages'] if not now and p.startswith('Tier') and TIER_NEEDS.get(int(p[5:]), 0) == phase):      # the tiers that open next
        for _, rows in groups_on(page, c, costs)[0]:
            for i, h, q in rows: need[i] += max(0, q - (h - c[i]))
    return need


def sinkable(c, costs, recipes):
    """[(item, how many extra, points each, first later page that asks for it)]: parts beyond what the phase, the open tiers and the MAM still need, most points first."""
    phase, need = min(5, c.phase or 1), still_needed(c, costs, recipes)
    def easy(i, seen=()): return i in ('OreIron', 'OreCopper', 'Stone', 'Coal', 'RawQuartz', 'OreGold') or i in costs['recipes'] and i not in seen and all(easy(k, seen + (i,)) for k, _ in costs['recipes'][i][1])
    later = {}                                    # hard to replace, and a later phase or tier needs it, by itself or inside something else
    for page in sorted((p for p in costs['pages'] if p.startswith('Tier') and TIER_NEEDS.get(int(p[5:]), 0) >= phase)) + ['Phase %d' % n for n in range(phase + 1, 6)]:
        rows = [(i, 0, max(0, q - (h - c[i]))) for _, l in groups_on(page, c, costs)[0] for i, h, q in l]
        for i, n in broken_down(rows, Counter(), costs, costs['recipes'], set(costs['raw']))[1].items():
            if n and (costs['points'].get(i, 0) >= 1000 or not easy(i)): later.setdefault(i, page)
    out = [(i, int(c[i] - math.ceil(need[i])), p, later.get(i)) for i, p in costs['points'].items() if c[i] > need[i]]
    return sorted(out, key=lambda x: -x[1] * x[2])


USEFUL = {'Conveyor Lift Floor Hole': 'Lifts go straight through a floor, so you can stack your factory in layers.', 'Conveyor Wall Hole': 'Belts go through walls without leaving a gap.',
          'Pipeline Floor Hole': 'Pipes go straight through floors. You want it as soon as you start with coal and water.', 'Wall Power Outlets Mk.1': 'Power on the wall: no more poles in your way inside.',
          'Label Sign Bundle': 'Put a name on every container, so you find your parts back.', 'Foundation Stairs Set': 'Walk up between floors instead of jumping.', 'Factory Ladder': 'Straight up in one tile, takes almost no room.',
          'Conveyor Ceiling Mount': 'Hang belts from the ceiling and keep the floor free.', 'Conveyor Wall Mount': 'Run belts along a wall and keep the floor free.', 'Conveyor Throughput Monitor': 'Shows how much a belt really moves, so you find what slows you down.',
          'Half Foundation Set': 'Half pieces, for tidy edges and small steps.', 'Industrial Walkways': 'Walk over your machines instead of around them.', 'Pipeline Wall Attachments': 'Keeps pipes neat along walls.',
          'Hypertube Floor Hole': 'A hypertube straight through a floor.', 'Personnel Elevator': 'A real lift, for when your factory gets tall.'}


def art_names(d):
    """The parts and buildings that get a picture in the drawings."""
    return {i for r in d['recipes'].values() for t in ('in', 'out') for i, _ in r[t]} | {k.removeprefix('Build_') for k in d['kit']} | set(plot.SIZE)


def load_drives():
    try: return read_drives()
    except Exception: return kept('drives.json')


def read_drives():
    """Alternate recipes from the game's own files; rebuilt whenever the game updates."""
    p, f = docs_path(), os.path.join(DATA, 'drives.json'); stamp = os.path.getmtime(p) if p else None
    try:
        old = kept('drives.json')
        if 'gun' in old and (not p or old['stamp'] == stamp): return old
    except Exception: pass
    d = {**drives.build(json.load(open(p, encoding='utf-16'))), 'stamp': stamp}
    try: save_json(f, d)
    except OSError: pass
    return d


def waiting(k, recipe, building, inside, info, by=1):
    """True for a machine that has been standing still for five minutes because a part it needs is not in it."""
    if b'\0mIsProducing\0' in building: return False
    t = building.find(b'\0mTimeSinceStartStopProducing\0'); t = building.find(b'\x04\0\0\0\0', t, t + 90) if t >= 0 else -1
    if t < 0 or struct.unpack_from('<f', building, t + 5)[0] < 300: return False      # five minutes: a slow belt leaves a machine empty for a moment too
    if k == 'Build_ResourceSink': return True
    r = info['recipes'].get(recipe) if recipe else None
    if not r: return False
    have = Counter()
    for m in re.finditer(rb'Desc_(\w+)_C\0', inside): have[m.group(1).decode()] += amount_after(inside, m.end(), b'NumItems') or 0
    return any(have[i] < min(q, 1) or have[i] < q <= 100 for i, q in ((i, times(q, by)) for i, q in r['in']))


def power(s):
    """(state, text, minutes of fuel, facts). States: ok, risk (could overload), low, empty, off, unknown.
    The megawatts are worked out per power network, the way the game does it: speed ^ 1.3219 and Somersloop boost squared."""
    d = {n: x for n, _, x in objects(s)}; info = POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO; nets = []; _, parts, energy = world_costs(s)

    def num(x, key, default):
        i = x.find(b'\0' + key + b'\0'); j = x.find(b'\x04\0\0\0\0', i) if i >= 0 else -1
        return struct.unpack_from('<f', x, j + 5)[0] if 0 < j < i + 90 else default
    for n, x in d.items():
        if b'.FGPowerCircuit_' not in n: continue
        net = {'made': 0, 'most': 0, 'now': 0, 'gens': 0, 'on': 0, 'empty': 0, 'fuel': 0, 'mins': [], 'users': [], 'idle': [], 'dry': [], 'bio': 0, 'alien': 0, 'boost': 0, 'battery': b'Build_PowerStorage' in x}
        for b in set(re.findall(rb'(Persistent_Level:PersistentLevel\.Build_\w+?_C_\d+)\.', x)):
            k = re.search(rb'\.(Build_\w+?)_C_\d+$', b).group(1).decode(); y = d.get(b, b''); pi = d.get(b + b'.powerInfo', d.get(b + b'.PowerInfo', b'')); speed = num(y, b'mPendingPotential', 1)
            if k.startswith('Build_Generator'):
                net['gens'] += 1; on = b'\0mIsProducing\0' in y; net['on'] += on; mj = num(y, b'mCurrentFuelAmount', 0); inv = d.get(b + b'.FuelInventory', b'')
                mw = GEN_MW.get(k[6:], info['makes_power'].get(k, 0)) * speed
                for m in re.finditer(rb'Desc_(\w+)_C\0', inv): mj += (amount_after(inv, m.end(), b'NumItems') or 0) * info['energy'].get(m.group(1).decode(), 0)
                full = mj > 0 or on; net['empty'] += not full; net['fuel'] += full
                if not full: net['dry'].append(mw)
                if full: real = num(pi, b'mDynamicProductionCapacity', 0) or mw; net['made'] += real; net['bio'] += real * ('Biomass' in k)
                if mw and mj > 0: net['mins'].append(mj / mw / 60)
            elif k == 'Build_AlienPowerBuilding': net['alien'] += 1; net['boost'] += .3 if b'Desc_AlienPowerFuel_C' in d.get(b + b'.FuelInventory', b'') else .1
            elif k in info['watts'] and b'\0mIsProductionPaused\0' not in y:
                r = re.search(rb'mCurrentRecipe\0.{0,120}?\.(Recipe_\w+_C)\0', y, re.S)
                if k + '_C' in drives.MAKERS and not r: continue             # nothing set in it: it does not run
                mw = info['watts'][k] * energy * speed ** 1.321929 * (loops := num(y, b'mPendingProductionBoost', 1) ** 2)
                net['now'] += num(pi, b'mTargetConsumption', 0)
                if waiting(k, r and r.group(1).decode(), y, d.get(b + b'.InputInventory', b''), info, parts): net['idle'].append((mw, k, loops, speed)); continue      # nothing to work on: it hardly takes power
                net['most'] += mw; net['users'].append((mw, k, loops, speed))
        net['made'] = (net['made'] + 500 * net['alien']) * (1 + net['boost']); net['bio'] *= 1 + net['boost']      # Alien Power Augmenters: 500 MW each, and a part of all the power on top
        if net['gens'] or net['alien']: nets.append(net)
    tied = {b for n, x in d.items() if b'.FGPowerCircuit_' in n for b in re.findall(rb'(Persistent_Level:PersistentLevel\.Build_\w+?_C_\d+)\.', x)}; loose = []      # generators without any power line
    for n in d:
        k = re.search(rb'\.(Build_Generator\w+?)_C_\d+$', n)
        if k and n not in tied: k = k.group(1).decode(); loose.append((GEN_MW.get(k[6:], info['makes_power'].get(k, 0)) * num(d[n], b'mPendingPotential', 1), b'Desc_' not in d.get(n + b'.FuelInventory', b'')))
    if not nets: return 'unknown', 'POWER: no generator connected'
    trip = [n for n in nets if n['fuel'] and not n['on'] and n['most'] + len(n['idle']) > 0]
    n = max(trip or nets, key=lambda n: (n['most'] + len(n['idle']) > 0 or n['now'] > 0, n['made'], n['most']));      # the line with machines on it, not a generator that stands alone
    made, most, now = round(n['made']), round(n['most']), round(n['now'])
    big = max(n['users'], default=(0, '', 1, 1)); big = f"\nBiggest consumption: {info['names'].get(big[1] + '_C', big[1][6:])}, {big[0]:.0f} MW" + (f'\n{big[2]:.3g}x power use (use of Somersloops)' if big[2] > 1.01 else '') if big[0] else ''
    facts = {'made': made, 'most': most, 'now': now, 'over': most > made and not n['battery'], 'users': sorted(n['users'], reverse=True), 'dry': n['dry'], 'loose': loose, 'bio': round(n['bio']), 'boost': n['boost'], 'burners': sum(bool(re.search(rb'\.Build_GeneratorBiomass\w*?_C_\d+$', x)) for x in d), 'hub': sum(b'.Build_GeneratorIntegratedBiomass_C_' in x and x.rsplit(b'_', 1)[1].isdigit() for x in d), 'all': sum(bool(re.search(rb'\.Build_Generator\w+?_C_\d+$', x)) for x in d)}; mins = min((m for x in nets for m in x['mins']), default=None)
    total = round(n['most'] + sum(x[0] for x in n['idle'])); facts['total'] = total; facts['each'] = Counter(); [facts['each'].update({x[1]: x[0]}) for x in n['users'] + n['idle']]; facts['count'] = Counter(x[1] for x in n['users'] + n['idle']); facts['rest'] = total if total > made and not n['battery'] else 0
    rest = f"\n{len(n['idle'])} machine{'s are' if len(n['idle']) > 1 else ' is'} idle and not counted. If everything runs at once: {total} MW" if facts['rest'] and n['idle'] else ''
    gens, on, empty, alien = (sum(x[k] for x in nets) for k in ('gens', 'on', 'empty', 'alien'))      # Alien Power Augmenters always run
    if trip:
        return 'off', (f'BREAKER TRIPPED - {made} MW made, up to {most} needed{big}{rest}' if facts['over'] else f'POWER OFF - pull the lever to turn it on\nThe breaker tripped. You make {made} MW and the machines with work need up to {most}, so it can go back on.{rest}'), None, facts
    if not on and not empty and not alien: return 'ok', f'POWER OK - nothing is using it, {made} MW ready', mins, facts
    if not on and not alien: return 'off', f'POWER OFF - {empty} of {gens} generators out of fuel', None, facts
    if empty: return 'empty', f'OUT OF FUEL - {empty} of {gens} generators\n' + (f'Can overload: {most} MW needed, {made} made' if facts['over'] else f'Using {now} of {made} MW') + rest, mins, facts
    if on < gens: return 'low', f'POWER ON - only {on} of {gens} generators running{rest}', mins, facts
    more = '' if mins is None else f', {int(mins)}+ min of fuel'
    if facts['over']: return 'risk', f'USING {now} OF {made} MW{more}\nCan overload: the machines with work need {most} MW{rest}', mins, facts
    if made and most >= made * .9 and not n['battery']:      # close to the edge: say it before the next machine trips it
        facts['near'] = True; facts['room'] = made - most
        facts['calm'] = f'POWER ON - {now} of {made} MW used{more}\nAlmost full: {made - most} MW left if every machine with work runs at once. Add a generator before the next machine.{rest}'
        return 'ok', f'POWER ALMOST FULL - {made - most} MW left{more}\nIf every machine runs at once they need {most} of your {made} MW. Add a generator before the next machine.{rest}', mins, facts
    return 'ok', f'POWER ON - {now} of {made} MW used{more}{rest}', mins, facts


CALM = 60      # seconds the bar stays orange when the power is almost full, then it is green again until it gets worse
POWER_INFO = {}



ADDS = ['Build_SmelterMk1', 'Build_ConstructorMk1', 'Build_AssemblerMk1', 'Build_FoundryMk1', 'Build_ManufacturerMk1', 'Build_OilRefinery', 'Build_Packager', 'Build_Blender', 'Build_HadronCollider', 'Build_Converter', 'Build_QuantumEncoder',
        'Build_MinerMk1', 'Build_MinerMk2', 'Build_MinerMk3', 'Build_WaterPump', 'Build_OilPump', 'Build_FrackingSmasher', 'Build_ResourceSink', 'Build_TruckStation', 'Train', 'Build_TrainStation', 'Build_TrainDockingStation', 'Build_DroneStation', 'Build_PipeHyperStart', 'Build_RadarTower',
        'Build_PipelinePump', 'Build_PipelinePumpMk2', 'Build_FluidTruckStation', 'Build_TrainDockingStationLiquid', 'Build_Portal', 'Build_PortalSatellite', 'Build_Elevator', 'Build_JumpPadAdjustable', 'Build_StreetLight', 'Build_CeilingLight', 'Build_FloodlightPole', 'Build_FloodlightWall']


PLACES = {'fuel': 'LiquidOil', 'IonizedFuel': 'LiquidOil', 'RocketFuel': 'LiquidOil', 'LiquidTurboFuel': 'LiquidOil', 'coal': 'Coal', 'geyser': 'Geyser'}      # which place on the map a way to get power needs


def unlocked(c):
    """The recipes this player has, buildings too."""
    return {r for k in c.own for r in POWER_INFO['gives'].get(k, ())}


def now_first(c, way):
    """Sorts ways to get power: what stands there already, then what can be built from the parts in store, then the ones with the fewest parts missing. A part your machines make counts half."""
    kind, text, _, miss = way; self_run = ['alien', 'fuel', 'IonizedFuel', 'RocketFuel', 'LiquidTurboFuel', 'geyser', 'coal', 'atom', 'burn', 'slow'].index(kind) if kind != 'use' else 0
    if kind == 'use': return 0, 0, 0
    if kind == 'atom' or kind == 'alien' and miss.get('WAT1', 0) > 20 or kind == 'burn' and int(text.split()[0]) > 10: return 4, 0, self_run      # nobody wants to feed that many burners, or look for that many Somersloops
    if not miss: return 2 if kind == 'slow' else 1, 0, self_run
    made = {a for (_, k) in getattr(c, 'making', ()) if k in POWER_INFO['recipes'] for a, _ in POWER_INFO['recipes'][k]['out']}
    return 3, sum(n / (n + max(0, c[i])) * (.5 if i in made else 1) for i, n in miss.items()), self_run


def factory(want, data, std, watts, energy=1, picks={}, loops=()):
    """Everything it takes to make these parts all the time. want: {item: amount a minute}. Gives (machines [(item, a minute, recipe, building, how many)], {raw material: a minute}, {also made: a minute}, {from somewhere else: a minute}, MW).
    loops: parts made in machines full of Somersloops, which give double for four times the power.
    A part that needs itself on the way (like plastic made from rubber made from plastic) is not followed in a circle but listed as from somewhere else."""
    R = data['recipes']; raw = set(data['raw']); state, order, need, ore, extra, other, out, mw = {}, [], Counter(), Counter(), Counter(), Counter(), [], 0
    def how(i): return None if i in raw else picks[i] if picks.get(i) in R else std.get(i, (None,))[0]
    circle = set()
    def visit(i):
        state[i] = 1; k = how(i)
        for a, _ in R[k]['in'] if k else ():
            if state.get(a) == 1: circle.add((i, a))
            elif a not in state: visit(a)
        state[i] = 2; order.append(i)
    for i in want:
        if i not in state: visit(i)
    need.update(want)
    for i in reversed(order):
        q, k = need[i], how(i)
        if q <= 0: continue
        if not k: (ore if i in raw else other)[i] += q; continue
        r = R[k]; made = next((n for a, n in r['out'] if a == i), 0)
        if not made: other[i] += q; continue
        twice = 2 if i in loops else 1; runs = q / made / twice; n = runs * r['time'] / 60; out.append((i, q, k, r['maker'], n)); full = int(n + 1e-6); rest = max(0, n - full)
        mw += watts.get(r['maker'][:-2], r['power']) * energy * twice ** 2 * (full + (rest ** 1.321929 if rest > 1e-6 else 0))
        for a, x in r['in']: (other if (i, a) in circle else need)[a] += x * runs
        for a, x in r['out']:
            if a != i: extra[a] += x * runs * twice
    return out, ore, extra, other, mw


OTHER = {'StorageContainerMk1': 'Storage Container', 'PipeStorageTank': 'Fluid Buffer', 'IndustrialTank': 'Industrial Fluid Buffer', 'Mam': 'MAM', 'TradingPost': 'The HUB', 'CentralStorage': 'Dimensional Depot Uploader', 'SpaceElevator': 'Space Elevator'}      # buildings that are only on LAYOUT
BELTS = [60, 120, 270, 480, 780, 1200]            # what belts Mk.1 to Mk.6 move in a minute
PIPES = [300, 600]                                # and pipes Mk.1 and Mk.2


def pipes(rate, machines, best):
    """(how many pipes, which Mk.)"""
    n = min(max(1, math.ceil(rate / PIPES[best - 1] - 1e-6)), max(1, machines)); return n, next((i for i, v in enumerate(PIPES[:best], 1) if v * n >= rate - 1e-6), best)


def belts(rate, machines, best):
    """How to share a belt over machines (or join what comes out): (belts, which Mk., splitters or mergers). One splitter feeds up to 3 machines, a longer row has one in front of every machine but the last."""
    n = min(max(1, math.ceil(rate / BELTS[best - 1] - 1e-6)), max(1, machines)); mk = next((i for i, v in enumerate(BELTS[:best], 1) if v * n >= rate - 1e-6), best)
    groups = [machines // n + (i < machines % n) for i in range(n)]
    return n, mk, sum(0 if g < 2 else 1 if g <= 3 else g - 1 for g in groups)


def goes_to(rows, recipes, loops=()):
    """{part: [(what it goes in, how many a minute)]} for the machines of a factory."""
    out = {}
    for i, q, k, _, _ in rows:
        made = next(x for a, x in recipes[k]['out'] if a == i) * (1 + (i in loops))
        for a, x in recipes[k]['in']: out.setdefault(a, []).append((i, x * q / made))
    return out


def adding(c, adds):
    """[(building, how many, with Somersloops, MW)] for what the player wants to add. Somersloops in every slot make it twice as fast for four times the power."""
    return [(k, n, bool(two and POWER_INFO['slots'].get(k)), n * POWER_INFO['watts'][k] * c.energy * (4 if two and POWER_INFO['slots'].get(k) else 1)) for k, (n, two) in adds.items() if k in POWER_INFO['watts']]


def fuel_text(car, energy, n=1):
    """What n vehicles burn. car: [MW with the player at the wheel, MJ a metre when it drives itself]. The Power Consumption setting of a world is for electricity, vehicles burn the same in every world."""
    coal = energy['Coal']; return f'Burns {n * car[0] * 60 / coal:.0f} coal a minute when you drive, {n * car[1] * 1000 / coal:.0f} coal for each km when it drives itself. Better fuel lasts longer.'


def recipes_here(by):
    """The recipes with the amounts of this world (Recipe Parts Cost)."""
    if by == 1: return POWER_INFO['recipes']
    wet = set(POWER_INFO['fluid']); return {k: {**r, 'in': [[a, q * by if a in wet else times(q, by)] for a, q in r['in']]} for k, r in POWER_INFO['recipes'].items()}


def fuel_plan(i, can, gap, energy, R):
    """Fuel Generators on a better fuel, made with the recipes the player has: (generators, MW left after making the fuel, {building: how many}, {raw material: a minute}), or None when it cannot be made from what is in the ground."""
    D = {**POWER_INFO, 'recipes': R}; W = D['watts']; fuel = D['makes_power']['Build_GeneratorFuel']; std = {}
    for k in sorted((k for k in R if k in can and 'ackage' not in k and D['builds'].get(R[k]['maker']) in can), key=lambda k: (R[k]['alt'], R[k]['name'] != D['names'].get(R[k]['out'][0][0]))): std.setdefault(R[k]['out'][0][0], (k, True))      # the normal recipe before an alternate
    if i not in std: return None
    each = fuel * 60 / D['energy'][i] / 1000; mk = 3 if 'Recipe_MinerMk3_C' in can else 2 if 'Recipe_MinerMk2_C' in can else 1
    def plan(n):
        rows, ore, _, other, mw = factory({i: n * each}, D, std, W, energy); b = Counter()
        for x in rows: b[x[3][:-2]] += math.ceil(x[4] - 1e-6)
        for a, q in ore.items():
            k, rate = {'Water': ('Build_WaterPump', 120), 'LiquidOil': ('Build_OilPump', 120), 'NitrogenGas': ('Build_FrackingExtractor', 60)}.get(a, (f'Build_MinerMk{mk}', 60 * 2 ** (mk - 1))); m = math.ceil(q / rate - 1e-6); b[k] += m
            if a == 'NitrogenGas': k = 'Build_FrackingSmasher'; m = math.ceil(m / 6); b[k] += m      # a well has about six holes
            mw += m * W.get(k, 0) * energy
        return None if other else (n, n * fuel - mw, b, ore)
    lo, hi = 0, 1
    while hi < 5000 and (x := plan(hi)) and x[1] < gap: lo, hi = hi, hi * 2
    if not (x := plan(hi)) or x[1] < gap: return None
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if plan(mid)[1] >= gap: hi = mid
        else: lo = mid
    return plan(hi)


def power_fix(c, facts):
    """[(kind, short text, explanation, {part still missing: amount})]: ways to stop the breaker from tripping, for what this player has unlocked and stored."""
    made, most, users = facts['made'], facts['most'], facts['users']; out, last = [], False; can, me, nodes = unlocked(c), getattr(c, 'me', None), getattr(c, 'nodes', None) or []
    better = any(f'Recipe_Generator{k}_C' in can for k in ('Coal', 'Fuel', 'Nuclear')) or 'Recipe_AlienPowerBuilding_C' in can or 'Recipe_GeneratorGeoThermal_C' in can and bool(me) and any(x[0] == 'Geyser' for x in nodes)
    bio = min(made, facts.get('bio', 0)) if better else 0; gap = most - made         # burners are for the start: with something better unlocked, that has to replace them
    if gap <= 0 and not (facts.get('ahead') and gap + bio > 0): return out
    c.spots, c.needs = {}, {}; K = POWER_INFO['kit']; W = POWER_INFO['watts']

    def spot(kind, enough, what):                 # the closest place that has enough of it, or else the biggest one
        l = route.build_spots(nodes, kind, me, 'Closest') if me else []; l = [x for x in l if kind != 'Coal' or x['wet']]; good = [x for x in l if x['size'] >= enough]
        if not l: return ''
        x = good[0] if good else max(l, key=lambda x: x['size']); c.spots[kind] = x['pos']
        return f" {'Closest' if good else 'No single place has enough. Biggest'} {what}: {x['pos'][0]:.0f}, {x['pos'][1]:.0f} ({route.where(me, x['pos'])})."

    def add(kind, text, why, cost, all_=True):
        if better and facts.get('burners') and all_ and kind not in ('use', 'slow'): why += ' That is enough to take down your Biomass Burners.'
        c.needs[kind] = dict(cost); out.append((kind, text, why, {} if getattr(c, 'free', False) else {k: n - c[k] for k, n in cost.items() if n > c[k]}))
    def many(cost, n): return Counter({k: v * n for k, v in cost.items()})
    dry, loose = facts['dry'], facts['loose']; weak = lambda mw: mw in (20, 30)
    if facts.get('ahead') and better: dry, loose = [x for x in dry if not weak(x)], [x for x in loose if not weak(x[0])]      # planning ahead: no fuel for burners
    solid = sum(x for x in dry if not weak(x)) + sum(x for x, _ in loose if not weak(x)); more = sum(dry) + sum(mw for mw, _ in loose)
    if more:                                      # generators that stand there but do nothing: those come first
        fuel = len(dry) + sum(e for _, e in loose); hub = facts['hub']; hub_dry = sum(x == 20 for x in dry); own = facts['all'] - hub      # the two in the HUB are weaker (20 MW, less fuel) and always connected
        do = ' and '.join(x for x in (f'connect {len(loose)}' if loose else '', f'fuel {fuel - hub_dry}' if fuel > hub_dry else '') if x); text = do and f'{do} of your {own} generators'
        if hub_dry: text = (text + ', and ' if text else '') + f'fuel the {hub_dry} in the HUB'
        why = ' '.join(x for x in (f'{len(loose)} have no power line.' if loose else '', f'{fuel - hub_dry} have no fuel.' if fuel > hub_dry else '', f'The {hub} in your HUB count too: 20 MW each, and they burn less.' if hub else '') if x)
        add('use', text[0].upper() + text[1:], why + f' All together that gives {made + more:.0f} MW' + (f', enough for the {most} you need.' if more >= gap else f', still {gap - more:.0f} short of the {most} you need.'), {})
        if more >= gap: last = True               # enough for now. What runs by itself is shown too, big enough to do without them
        else: gap -= solid if better else more
    gap += bio
    P, E = POWER_INFO['makes_power'], POWER_INFO['energy']; burn, coal, fuel = (P['Build_Generator' + k] for k in ('Biomass_Automated', 'Coal', 'Fuel')); wet = coal * 60 * POWER_INFO['water']['Build_GeneratorCoal'] / 1000; pump = POWER_INFO['watts']['Build_WaterPump'] * c.energy
    n = 0 if last or better else math.ceil(gap / burn); n and add('burn', f'{n} more Biomass Burner' + 's' * (n > 1), f'Adds {n * burn:.0f} MW. Quick to place, but you have to keep feeding them: {n * burn * 60 / E["Biofuel"]:.0f} Solid Biofuel a minute at full use.', many(K['Build_GeneratorBiomass_Automated'], n))
    if gap and 'Recipe_GeneratorCoal_C' in can:
        mk = 3 if 'Recipe_MinerMk3_C' in can else 2 if 'Recipe_MinerMk2_C' in can else 1; each = 60 * 2 ** (mk - 1); eat = coal * 60 / E['Coal']; dig = W[f'Build_MinerMk{mk}'] * c.energy
        for n in range(1, 10000):
            w, m = math.ceil(n * wet / 120), math.ceil(n * eat / each)
            if n * coal - w * pump - m * dig >= gap: break
        add('coal', f'{n} Coal Generator' + 's' * (n > 1) + f' + {w} Water Extractor' + 's' * (w > 1), f'Adds {n * coal - w * pump - m * dig:.0f} MW after the water and the mining. Runs by itself on {n * eat:.0f} coal and {n * wet:.0f} water a minute.' + spot('Coal', n * eat / each, 'coal next to water'), many(K['Build_GeneratorCoal'], n) + many(K['Build_WaterPump'], w))
    if gap and 'Recipe_GeneratorFuel_C' in can:
        R = recipes_here(getattr(c, 'parts', 1)); r = R['Recipe_LiquidFuel_C']; eat = fuel * 60 / E['LiquidFuel'] / 1000; out_, in_ = (r[k][0][1] * 60 / r['time'] for k in ('out', 'in'))
        for n in range(1, 10000):
            f = math.ceil(n * eat / out_ - 1e-6); oil = n * eat / out_ * in_; p = math.ceil(oil / 120 - 1e-6); net = n * fuel - (f * W['Build_OilRefinery'] + p * W['Build_OilPump']) * c.energy
            if net >= gap: break
        s = lambda n, w: f'{n} {w}' + 's' * (n > 1)
        add('fuel', s(n, 'Fuel Generator'), f'With {s(f, "Refiner" + ("y" if f < 2 else "ie"))} and {s(p, "Oil Extractor")}. Adds {net:.0f} MW after those. Runs by itself on {oil:.0f} oil a minute.' + spot('LiquidOil', oil / 120, 'oil'), many(K['Build_GeneratorFuel'], n) + many(K['Build_OilRefinery'], f) + many(K['Build_OilPump'], p))
        for i in ('IonizedFuel', 'RocketFuel', 'LiquidTurboFuel'):      # better fuel: more power out of the same oil
            x = fuel_plan(i, can, gap, c.energy, R)
            if x: n, net, build_, raw = x; add(i, s(n, 'Fuel Generator') + f" ({POWER_INFO['names'].get(i, i)})", f"Adds {net:.0f} MW after making the fuel. Machines for the fuel: {', '.join(f'{m} x ' + POWER_INFO['names'].get(b + '_C', b[6:]) for b, m in build_.items())}. Needs each minute: {', '.join(f'{math.ceil(q - 1e-6):,} ' + POWER_INFO['names'].get(a, a) for a, q in raw.items())}." + spot('LiquidOil', raw.get('LiquidOil', 0) / 120, 'oil'), sum((many(K.get(b, {}), m) for b, m in build_.items()), many(K['Build_GeneratorFuel'], n)))
    if gap and me and 'Recipe_GeneratorGeoThermal_C' in can:
        l, got = [], 0
        for x in sorted((x for x in nodes if x[0] == 'Geyser'), key=lambda x: route.dist(me, x[2])):
            l.append(x); got += 100 * 2 ** x[1]
            if got >= gap: break
        if l: c.spots['Geyser'] = l[0][2]; add('geyser', f'{len(l)} Geothermal Generator' + 's' * (len(l) > 1), f'Adds {got:.0f} MW on average, it goes up and down. Needs no fuel. Closest geyser: {l[0][2][0]:.0f}, {l[0][2][1]:.0f} ({route.where(me, l[0][2])}).', many(K['Build_GeneratorGeoThermal'], len(l)), got >= gap)
    if gap and 'Recipe_GeneratorNuclear_C' in can:
        n = math.ceil(gap / (P['Build_GeneratorNuclear'] - 2 * pump)); add('atom', f'{n} Nuclear Power Plant' + 's' * (n > 1) + f' + {2 * n} Water Extractors', f'Adds {n * (P["Build_GeneratorNuclear"] - 2 * pump):,.0f} MW. Needs Uranium Fuel Rods, and you have to store the waste.', many(K['Build_GeneratorNuclear'], n) + many(K['Build_WaterPump'], 2 * n))
    if gap > 0 and 'Recipe_AlienPowerBuilding_C' in can:
        rest, up = made - bio, facts.get('boost', 0); gain = lambda n: (rest / (1 + up) + 500 * n) * (1 + up + .1 * n) - rest      # the 10% counts for its own 500 MW too
        n = next((n for n in range(1, 10) if gain(n) >= gap), 10)      # there are Somersloops for 10 in a world
        add('alien', f'{n} x Alien Power Augmenter', f'Adds {gain(n):.0f} MW: 500 each, and {10 * n}% on top of all your power. Needs no fuel.', many(K['Build_AlienPowerBuilding'], n), gain(n) >= gap)
    out.sort(key=lambda x: now_first(c, x))
    if not users: return out
    mw, k, loops, speed = users[0]; rest = most - mw; name = POWER_INFO['names'].get(k + '_C', k[6:])
    if made > rest and (to := speed * ((made - rest) / mw) ** (1 / 1.321929)) >= .1:
        add('slow', f'Slow the {name} down to {int(to * 100)}%', f'Builds nothing. It is at {speed * 100:.0f}% now and takes {mw:.0f} of the {most} MW.', {})
    elif made > 0:
        add('slow', f'Slow every machine down to {int((made / most) ** (1 / 1.321929) * 100)}% of its speed now', f'Builds nothing, but everything takes longer. Only switching off the {name} is ' + ('enough too.' if made >= rest else f'not enough: the others need {rest:.0f} MW.'), {})
    if last: out.insert(1, out.pop())             # both build nothing, so they stand together
    return out


def lasting(ways):
    """The first way that runs by itself, when starting what stands there is already enough. Else None."""
    return next((i for i, x in enumerate(ways) if x[0] not in ('use', 'slow')), None) if ways and ways[0][0] == 'use' and 'short' not in ways[0][2] else None


def locked_power(can):
    """What makes power but is not unlocked yet."""
    return [t for r, t in (('Coal', 'Coal Power (Tier 3)'), ('Fuel', 'Fuel Generators (Tier 5 or 6)'), ('GeoThermal', 'Geothermal Generator (MAM, Caterium)'), ('Nuclear', 'Nuclear Power (Tier 8)')) if f'Recipe_Generator{r}_C' not in can] + ([] if 'Recipe_AlienPowerBuilding_C' in can else ['Alien Power Augmenter (MAM, Alien Tech)'])



def biofuel(c, costs, data):
    """(Solid Biofuel that can be made from what is in store, [(amount, item)] it takes), with unlocked recipes only and without what the MAM and the open tiers still ask for."""
    can = {r for k in c.own for r in data['gives'].get(k, ())}; R = data['recipes']; keep = Counter()
    if 'Recipe_Biofuel_C' not in can: return 0, []
    for page in costs['pages']:
        if page.startswith('Tier') and TIER_NEEDS.get(int(page[5:]), 0) >= (c.phase or 1): continue
        for _, rows in groups_on(page, c, costs)[0]:
            for i, h, q in rows: keep[i] += max(0, q - (h - c[i]))
    have = lambda i: max(0, c[i] - keep[i]); mass, used = have('GenericBiomass'), []
    if mass: used.append((mass, 'GenericBiomass'))
    meat = have('AlienProtein')
    if 'Recipe_Biomass_AlienProtein_C' in can:
        if meat: used.append((meat, 'AlienProtein'))
        for k in ('Hog', 'Spitter', 'Stinger', 'Crab'):
            i = R.get(f'Recipe_Protein_{k}_C', {'in': [['', 1]]})['in'][0][0]
            if f'Recipe_Protein_{k}_C' in can and have(i): meat += have(i); used.append((have(i), i))
        mass += meat * R['Recipe_Biomass_AlienProtein_C']['out'][0][1]
    for k in ('Mycelia', 'Wood', 'Leaves'):
        r = R.get(f'Recipe_Biomass_{k}_C')
        if r and f'Recipe_Biomass_{k}_C' in can:
            n = have(k) // r['in'][0][1]
            if n: mass += n * r['out'][0][1]; used.append((n * r['in'][0][1], k))
    r = R['Recipe_Biofuel_C']; made = int(mass // r['in'][0][1] * r['out'][0][1])
    return (made, [(int(n), i) for n, i in used]) if made else (0, [])


def gui():
    """Hidden window. Pops up (without taking focus from the game) when power drops or something finishes."""
    import ctypes
    from ctypes import wintypes
    import tkinter as tk, tkinter.font as tkfont
    u = ctypes.WinDLL('user32'); k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    for fn in (u.GetParent, u.GetWindowLongPtrW, u.SetWindowLongPtrW, u.GetForegroundWindow, u.MonitorFromWindow, u.MonitorFromPoint): fn.restype = ctypes.c_ssize_t
    u.GetParent.argtypes = [wintypes.HWND]
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
    u.BeginDeferWindowPos.restype = u.DeferWindowPos.restype = ctypes.c_void_p; u.DeferWindowPos.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]; u.EndDeferWindowPos.argtypes = [ctypes.c_void_p]
    u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    u.GetMonitorInfoW.argtypes = [ctypes.c_ssize_t, ctypes.c_void_p]
    flag = os.path.join(DATA, 'show.flag')
    k32.CreateMutexW(None, False, 'PioneerTracker' + os.environ.get('TRACKER_TEST', ''))
    if ctypes.get_last_error() == 183:            # already running: ask that one to show itself
        if '--with-world' not in sys.argv: open(flag, 'w').close()
        return
    bye = os.path.join(os.path.dirname(flag), 'quit.flag')      # the key that opened it asks it to close
    if os.path.exists(bye): os.remove(bye)

    # colours: Catppuccin Mocha (catppuccin.com), with a darker background and whiter text. BG is not drawn when see-through is on: there you see the panel, a second window behind this one that is lightly dark all over
    BG, FG, DIM, OR, OK, RED = '#11111c', '#eceef4', '#a9afc0', '#e8a66c', '#93c79a', '#b3261e'
    BOX = '#11111b'
    BTN, SEL, MAIN, GOOD = '#1f212d', '#383c4d', '#c9793a', '#213a2a'   # button, chosen button, the one main button, calm green bar
    LEFT = '#8ab8ea'                              # the "left" numbers
    HOT, INK = '#e8622c', '#08080c'   # orange-red = warning, RED = out of fuel or power off
    TALL = 330                                    # tallest the list gets before it scrolls
    WIDE, SMALL = 390, 310                        # full width, mini strip width
    costs = load_costs(); tabs = page_list(costs); tabs['DRIVES'] = ['Waiting', 'Ranking']; tabs['ROUTE'] = ['Pick', 'Stops', 'Spots']; tabs['WATT'] = ['Power']; tabs['PLAN'] = ['Factory']; tabs['MINE'] = ['Machines']; tabs['GENS'] = ['Generators']; tabs['LIST'] = ['List']; tabs['HELP'] = ['Welcome']; tabs['SINK'] = ['Sink', 'Board', 'Shop']; tabs['FLOW'] = ['Flow']; tabs['SITES'] = ['Sites']; tabs['PLOT'] = ['Plot']; tabs['LOOK'] = ['Look']; tabs['MAP'] = ['Map']; tabs['FRIENDS'] = ['Friends']; tabs.update({k: [v[0]] for k, v in HOMES.items()}); rater = drives.Rater(load_drives())
    new_here = not os.path.exists(CFG); cfg = settings(CFG); cfg['keys'] = good_keys(cfg.get('keys')); MOTORS.update(cfg.get('motors', {}))
    todo = cfg.get('todo') or {}                   # the BUILD LIST: {recipe of the build gun: how many}
    adds, quiet = cfg.get('adds') or {}, bool(cfg.get('quiet'))      # what to add to the power plan; no power pop-ups and sounds
    trip_was = cfg.get('trip') or {}
    HIGH = cfg.get('high')                         # how tall the whole window was dragged, None = as tall as the page needs
    WIDE, TALL = max(340, min(900, cfg.get('wide', WIDE))), max(100, min(1400, cfg.get('tall', TALL)))      # the size chosen with the grip
    THEMES = {'Night': ('#11111b', '#1f212d', '#383c4d', '#e8a66c', '#eceef4', '#8ab8ea'), 'Factory orange': ('#17120d', '#2a2118', '#533a1f', '#fa9549', '#f6eee4', '#f3c677'),
              'Ocean': ('#0b1620', '#152736', '#24506e', '#62c4e8', '#e6f2f8', '#8fd6c4'), 'Forest': ('#0e1711', '#1a2a1f', '#2f5239', '#8fd694', '#eaf4ea', '#d8d47a'),
              'Violet': ('#150f1e', '#261c36', '#48346a', '#c79bf2', '#f1ebf9', '#8fc1f0'), 'Rose': ('#1d1016', '#33202a', '#6a3550', '#f29bbd', '#fbeef3', '#f0c98f')}
    PARTS = ['Background', 'Buttons', 'Chosen button', 'Titles', 'Text', 'Numbers left']; PANEL = {'Very clear': .35, 'Clear': .5, 'Medium': .65, 'Dark': .8}; SIZES = {'Small': .88, 'Normal': 1, 'Big': 1.18, 'Huge': 1.4}
    look = {'theme': 'Night', 'own': {}, 'size': 'Normal', 'panel': 'Medium', 'hide': [], **(cfg.get('look') or {})}
    for k, l, first in (('theme', THEMES, 'Night'), ('size', SIZES, 'Normal'), ('panel', PANEL, 'Medium')):
        if not isinstance(look[k], str) or look[k] not in l: look[k] = first
    look['hide'] = [x for x in look['hide'] if isinstance(x, str)] if isinstance(look['hide'], list) else []
    if not look.get('calm'): look['calm'] = True; look['hide'] = sorted({*look['hide'], 'HINT'})      # the bottom line is off until it is turned on, also for who had the tracker before
    look['own'] = {k: v for k, v in look['own'].items() if k in PARTS and re.fullmatch('#[0-9a-fA-F]{6}', str(v))} if isinstance(look['own'], dict) else {}
    gps = live.Link(LOOT); together = share.Share(DATA, SAVES, lambda w: newest(w), cfg.get('share'))
    st8 = {'world': None, 'said': None, 'ghost': False, 'near': None, 'tight': None, 'copied': 0, 'which': None, 'key': None, 'new': None, 'busy': False, 'prev': {}, 'time': None, 'done': None, 'pw': None,
           'shown': False, 'until': 0, 'hot': False, 'flip': False, 'seen': False, 'gone': 0,
           'fuel': None, 'last': None, 'warned': False, 'alert': False, 'mini': cfg.get('mini', False), 'next': [], 'title': None, 'calc': None, 'ready': None, 'plan': None, 'rated': None, 'ranks': None, 'proc': None, 'made': None, 'frost': None, 'clear': None, 'menu': False, 'picked': True, 'asked': None, 'asking': False, 'power': '', 'more': False, 'pin': None, 'live': False, 'floor': None, 'fix': False, 'resume': False, 'armed': False, 'copy': None, 'data': None, 'at': None, 'top': 60,
           'page': cfg.get('page') if any(cfg.get('page') in v for k, v in tabs.items() if k != 'HELP') else 'Now', 'open': set()}
    st8['page'] = 'Now' if not new_here and time.time() - cfg.get('left', 0) > 600 else st8['page']      # opened again: the short overview first
    if new_here:                                  # opened for the first time: say hello, in the language of Windows
        ui = {0x0c: 'fr', 0x07: 'de', 0x0a: 'es-ES', 0x10: 'it', 0x16: 'pt-BR', 0x13: 'nl', 0x15: 'pl', 0x19: 'ru', 0x11: 'ja', 0x12: 'ko', 0x1f: 'tr', 0x22: 'uk', 0x05: 'cs'}.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff)
        cfg['lang'] = ui if ui in lang.full() else 'en'; st8.update(tab='HELP', page='Welcome', picked=True)
    lang.use(cfg.get('lang', 'en'), docs_path(), DATA)
    loops = list(cfg.get('loops') or [])           # parts made with Somersloops on the FACTORY page
    ores = dict(cfg.get('ores') or {})             # {raw material: kind of node to count with on the FACTORY page}; not in it = the real ones close by
    node_n = dict(cfg.get('nodes') or {})          # {raw material: how many nodes the player wants to use}; not in it = as many as needed
    shards = [cfg.get('shards', False)]            # Miners at 250% on the FACTORY page
    making = dict(cfg.get('factory') or {})        # {item: how many a minute} on the FACTORY page
    picks = dict(cfg.get('picks') or {})           # {item: special recipe to count with}; not in it = the normal one
    spot = {'kind': None, 'sort': 'Best', **(cfg.get('spot') or {})}
    trip = {'want': {}, 'km': 3, 'back': True, 'nogas': True, 'norad': False, 'foes': 3, 'space': 'now', 'pods': True, 'grab': True, 'build': True, 'route': None, **(cfg.get('trip') or {})}; trip['space'] = 'empty' if trip['space'] == 'off' else trip['space']      # not counting the slots gave routes nobody could carry
    routes = cfg.get('routes') or {'done': [], 'half': []}; worlds = cfg.get('worlds') or {}      # finished routes (short), and the ones that were stopped halfway (whole)
    chart = cfg.get('map') or {}; chart = {'on': [x for x in chart['on'] if isinstance(x, str)] if isinstance(chart.get('on'), list) else ['me', 'route'], 'at': chart.get('at'), 'wide': chart['wide'] if type(chart.get('wide')) is int else 720, 'high': chart['high'] if type(chart.get('high')) is int else None, 'plain': chart.get('plain') is True}      # the map: what is on it, where you look, how big the tracker is there
    sinks = {k: v for k, v in (cfg.get('sinks') if isinstance(cfg.get('sinks'), dict) else {}).items() if type(v) in (int, float) and 0 < v < 1e5 and k in costs['points']}      # the coupon calculator: {part: a minute}
    d_ = cfg.get('board') if isinstance(cfg.get('board'), dict) else {}; few = lambda k, ok: {a: b for a, b in (d_.get(k) if isinstance(d_.get(k), dict) else {}).items() if type(b) in (int, float) and 0 < b < 1e6 and ok(a)}
    board = {'goal': d_['goal'] if type(d_.get('goal')) is int and 0 <= d_['goal'] < 1e7 else 0, 'boxes': few('boxes', lambda k: k in rater.d['recipes']), 'ores': few('ores', lambda k: k in rater.d['raw'])}      # the sink line on COUPONS: {recipe: machines}, {ore: a minute}
    d_ = cfg.get('flow') if isinstance(cfg.get('flow'), dict) else {}; drawing = {'what': d_['what'] if d_.get('what') in ('plan', 'have') else 'plan', 'put': {a: {k: p for k, p in b.items() if isinstance(p, list) and len(p) == 2 and all(type(v) is int and abs(v) < 1e6 for v in p)} for a, b in (d_.get('put') if isinstance(d_.get('put'), dict) else {}).items() if a in ('plan', 'have', 'board') and isinstance(b, dict)}}      # boxes that were moved by hand
    d_ = cfg.get('sites') if isinstance(cfg.get('sites'), dict) else {}; sites = {'far': d_['far'] if d_.get('far') in (30, 60, 120, 250) else 60, 'names': {k: v[:24] for k, v in (d_.get('names') if isinstance(d_.get('names'), dict) else {}).items() if isinstance(v, str)}}      # MY FACTORIES: metres between two factories, {a machine in it: the name you gave it}
    d_ = cfg.get('plot') if isinstance(cfg.get('plot'), dict) else {}; spot_ok = lambda p: isinstance(p, list) and len(p) == 2 and all(type(v) is int and abs(v) < 1e5 for v in p); part_ = lambda k, ok: {a: b for a, b in (d_.get(k) if isinstance(d_.get(k), dict) else {}).items() if ok(b)}
    ground = {'put': part_('put', spot_ok), 'turn': part_('turn', lambda v: v in (1, 2, 3)), 'across': part_('across', lambda v: type(v) is int and 0 < v < 1000), 'own': part_('own', lambda v: v in plot.SIZE)}      # LAYOUT: what you moved, turned, made wider and added yourself
    totals = set()                                # the page where the total is open; closes when you leave it
    st8['tab'] = next(t for t, v in tabs.items() if st8['page'] in v)
    if st8['tab'] in look['hide'] + ['LOOK']: st8['tab'], st8['page'] = 'NOW', 'Now'

    newer = renew.Look(NEW, VERSION, cfg.get('renew') is True)
    r = tk.Tk(); r.withdraw(); r.overrideredirect(True); r.title('Pioneer Tracker')
    r.configure(bg=BG, padx=12, pady=8, highlightthickness=1, highlightbackground='#2e3140')
    st8['left'] = 0
    back = tk.Toplevel(r, bg=BOX); back.withdraw(); back.overrideredirect(True); back.title('Pioneer Tracker panel')
    bar = tk.Frame(r, bg=BG); bar.grid(row=0, column=0, sticky='we'); bar.columnconfigure(0, weight=1)
    head = tk.Label(bar, text='Reading save...', width=1, bg=BG, fg=DIM, font=('Segoe UI Semibold', 9), anchor='w'); head.grid(row=0, column=0, sticky='we')
    news = tk.Label(r, text='', bg=GOOD, fg=INK, font=('Segoe UI', 12, 'bold'), pady=5, wraplength=WIDE - 20)
    pwl = tk.Label(r, text='', bg=BG, fg=INK, font=('Segoe UI', 11, 'bold'), pady=4); pwl.grid(row=2, column=0, sticky='we', pady=(4, 2))
    def say_power(text=None):                     # the power bar: its first line, the rest drops down after a click
        if text is not None: st8['power'] = text
        first, _, more = st8['power'].partition('\n')
        pwl.config(text=first if not more else ('\u25be  ' if st8['more'] else '\u25b8  ') + first + ('\n' + more if st8['more'] else ''), cursor='hand2' if more else '')

    def more_power(e):
        if '\n' in st8['power']: st8['more'] = not st8['more']; say_power(); changed()
    pwl.bind('<Button-1>', more_power)
    strip = tk.Frame(r, bg=BG, cursor='hand2'); strip.grid(row=3, column=0, sticky='we'); strip.columnconfigure(0, weight=1)
    nav = tk.Frame(r, bg=BG); nav.grid(row=3, column=0, sticky='we', pady=(4, 2))
    box = tk.Canvas(r, bg=BG, highlightthickness=0, width=WIDE, height=100); box.grid(row=4, column=0, sticky='w')
    body = tk.Frame(box, bg=BG); inner = box.create_window(0, 0, window=body, anchor='nw', width=WIDE - 12); body.columnconfigure(0, weight=1)
    hint = tk.Label(r, text='', bg=BG, fg=DIM, font=('Segoe UI Semibold', 9)); hint.grid(row=6, column=0, sticky='w', padx=(16, 0))
    gap = tk.Frame(r, height=16, width=1)         # room for the corners when the bottom line is off
    dbl = tk.BooleanVar(value=bool(cfg.get('double')))
    sloop = tk.Button(r, relief='flat', bd=0, font=('Segoe UI', 11, 'bold'), pady=4, cursor='hand2', command=lambda: (dbl.set(not dbl.get()), changed()))

    glass = tk.BooleanVar(value=cfg.get('glass', True))
    asker = tk.Entry(bar, relief='flat', bd=0, highlightthickness=1, font=('Segoe UI Semibold', 11)); asker.grid(row=1, column=0, columnspan=9, sticky='we', pady=(6, 0), ipady=5)      # the question box
    see = tk.Button(bar, text='\u25d0', relief='flat', bd=0, font=('Segoe UI Semibold', 9), padx=6, pady=2, cursor='hand2', command=lambda: (glass.set(not glass.get()), paint(), changed()))
    see.grid(row=0, column=1, padx=(6, 0))

    def screen(m):                                # the usable part of a screen
        class Info(ctypes.Structure): _fields_ = [('size', wintypes.DWORD), ('full', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
        i = Info(); i.size = ctypes.sizeof(Info)
        return i.work if m and u.GetMonitorInfoW(m, ctypes.byref(i)) else None

    def under(x, y): return screen(u.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 0))      # None if there is no screen there

    def game_window():
        h = u.GetForegroundWindow(); name = ctypes.create_unicode_buffer(40); u.GetClassNameW(wintypes.HWND(h), name, 40); return h if name.value == 'UnrealWindow' else 0

    def game_corner():                            # the inside corner of the game when it is in front, also when it plays in a window
        h = game_window(); p = wintypes.POINT(0, 0)
        return (p.x, p.y) if h and u.ClientToScreen(wintypes.HWND(h), ctypes.byref(p)) and under(p.x + 40, p.y + 15) else None

    def on_top():                                 # in Fullscreen the game can put itself in front of everything: go back in front of it
        h = game_window()
        if h and u.GetWindowLongPtrW(h, -20) & 8:
            for w_ in (hback, hwnd): u.SetWindowPos(w_, -1, 0, 0, 0, 0, 0x13)

    def place():                                  # where you dragged it, or else the top right corner of the screen in use
        spot = cfg.get('place')
        if spot and under(spot[0] + 40, spot[1] + 15): st8['left'], st8['top'] = spot[:2]; st8['pin'] = (spot + [None])[2]; return      # that screen may be unplugged
        front = u.GetForegroundWindow()
        if front == hwnd: return
        s = screen(u.MonitorFromWindow(front, 1)); g = game_corner()      # 1 = main screen if nothing is in front
        if g: st8['left'], st8['top'] = g
        elif s: st8['left'], st8['top'] = s.left, s.top

    def eyes():                                   # (is the game in front, does it hold the mouse). Satisfactory draws its own cursor in menus, so the cursor of Windows says nothing;
        name = ctypes.create_unicode_buffer(40); u.GetClassNameW(wintypes.HWND(u.GetForegroundWindow()), name, 40)
        aware = u.SetThreadDpiAwarenessContext; aware.restype = ctypes.c_void_p; aware.argtypes = [ctypes.c_void_p]; was = aware(-4)      # real pixels: the difference can be 1
        try:                                      # but while you walk it locks the mouse inside its own window, and it lets go in every menu
            c = wintypes.RECT(); ok = u.GetClipCursor(ctypes.byref(c)); x, y, w, h = (u.GetSystemMetrics(k) for k in (76, 77, 78, 79))
        finally: aware(was)
        return name.value == 'UnrealWindow', bool(ok) and (c.left > x or c.top > y or c.right < x + w or c.bottom < y + h)

    def ghost(on):                                # on: the mouse goes straight through to the game
        for h in (hwnd, hback):
            s = u.GetWindowLongPtrW(h, -20)
            if on and s & 0x80020 != 0x80020:
                u.SetWindowLongPtrW(h, -20, s | 0x80020)
                if not s & 0x80000: u.SetLayeredWindowAttributes(wintypes.HWND(h), 0, 255, 2)
            elif not on and s & 0x20: u.SetWindowLongPtrW(h, -20, s & ~0x20)
        st8['ghost'] = on

    def mouse():                                  # walking around: this window must not catch the mouse. In a menu, or outside the game, it can be clicked
        try:
            game, held = r.eyes(); want = game and held
            if want or st8['ghost']: ghost(want)
            x, y = r.winfo_pointerxy(); x -= head.winfo_rootx(); y -= head.winfo_rooty(); on = st8['shown'] and not want and -14 <= x < head.winfo_width() and -10 <= y < head.winfo_height() + 4
            if on != st8.get('hovers'):                 # see-through lets the mouse fall past everything but the letters, so look where it is
                st8['hovers'] = on; ago() if on else hint_off() if tip.words is saved else None
        finally: r.after(50, mouse)

    def fit():                                    # stay in the corner whatever the size
        if st8['live']: return                    # being resized by hand right now
        r.update_idletasks()
        w, h = r.winfo_reqwidth(), r.winfo_reqheight()
        if st8['pin'] is not None: st8['left'] = st8['pin'] - w      # on the right half of a screen its right edge stays where it is
        if st8['floor'] is not None: st8['top'] = st8['floor'] - h      # pulled at the top: the bottom stays
        g = (w, h, st8['left'], st8['top'])
        was = st8['at']; st8['at'] = g
        if g != was: r.geometry('%dx%d+%d+%d' % g)
        if st8['shown']:                          # set for real every time: a move sent while hidden can get lost. The text belongs to the panel, so it stays in front of it
            if g != was: r.update_idletasks()
            lost = False
            for w_, h_ in ((back, hback), (r, hwnd)):      # something took 'always on top' away: ask for it again
                if not u.GetWindowLongPtrW(h_, -20) & 8: lost = True; w_.attributes('-topmost', False); w_.attributes('-topmost', True)
            u.SetWindowPos(hwnd, -1 if lost else 0, g[2], g[3], w, h, 0x0010 if lost else 0x0014)      # only then to the front: otherwise it would jump over the screenshot tool, and the mouse would move it
            u.SetWindowPos(hback, hwnd, g[2], g[3], w, h, 0x0210)      # right behind the text, without pulling the text along

    widths = {}
    def flow(text, font, room=0):                 # right to left languages: the text wrapped and turned around
        if (font, 0) not in widths: widths[font, 0] = tkfont.Font(font=font).measure
        return lang.flow(text, widths[font, 0], int(room))

    def Z(font):                                  # a font in the chosen text size
        return (font[0], max(6, round(font[1] * SIZES[look['size']])), *font[2:])

    def paint():                                  # put the chosen colours and text size on everything that is always there; the rest is drawn with them
        nonlocal BG, BOX, BTN, SEL, OR, FG, DIM, LEFT, OK
        l = [look['own'].get(p) or c for p, c in zip(PARTS, THEMES[look['theme']])]; BOX, BTN, SEL, OR, FG, LEFT = l
        v = [int(BOX[i:i + 2], 16) for i in (1, 3, 5)]; t = [int(FG[i:i + 2], 16) for i in (1, 3, 5)]
        BG = '#%02x%02x%02x' % (v[0], v[1], v[2] + (1 if v[2] < 255 else -1))      # one step beside BOX: looks the same, but is the colour that is not drawn
        up = {'Very clear': .5, 'Clear': .4, 'Medium': .25}.get(look['panel'], .1) if glass.get() and sum(t) > sum(v) else 0      # the more of the game you see, the brighter the text
        dim = .7 + up * .5; DIM = '#%02x%02x%02x' % tuple(round(a * dim + b * (1 - dim)) for a, b in zip(t, v))
        OR, LEFT, OK, FG = ('#%02x%02x%02x' % tuple(round(int(c[i:i + 2], 16) * (1 - up) + 255 * up) for i in (1, 3, 5)) for c in (OR, LEFT, '#93c79a', FG))
        r.configure(bg=BG, highlightbackground=SEL); asker.config(bg=BTN, fg=FG if st8['asking'] else DIM, insertbackground=FG, highlightbackground=SEL, highlightcolor=OR, font=Z(('Segoe UI Semibold', 11)))
        for w in (bar, strip, nav, box, body): w.config(bg=BG)
        for w in (head, hint): w.config(bg=BG, fg=DIM, font=Z(('Segoe UI Semibold', 9)))
        for w in tops.values(): w.config(bg=BTN, fg=DIM, activebackground=SEL, activeforeground=FG, font=Z(('Segoe UI Semibold', 9)))
        see.config(font=Z(('Segoe UI Semibold', 9))); sloop.config(font=Z(('Segoe UI', 11, 'bold'))); slide.config(bg=SEL); [g.config(bg=BTN, fg=DIM) for g in grips]; tip.config(bg=SEL); said.config(bg=BTN, fg=FG, font=Z(('Segoe UI Semibold', 9)))
        st8['frost'] = None; frost()

    def far_apart(a, b):                          # how well one colour can be read on another (WCAG contrast, 1 to 21)
        def light(c): return sum(k * (x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4) for k, x in zip((.2126, .7152, .0722), (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))))
        x, y = sorted((light(a), light(b)), reverse=True); return (x + .05) / (y + .05)

    def relook(**new):
        nonlocal WIDE
        old = SIZES[look['size']]; look.update(new)
        if SIZES[look['size']] != old:
            WIDE = int(max(340, min(900, WIDE * SIZES[look['size']] / old))); box.config(width=WIDE); box.itemconfig(inner, width=WIDE - 12)
        paint(); changed()

    def own_colour(p):
        from tkinter import colorchooser
        now = look['own'].get(p) or dict(zip(PARTS, THEMES[look['theme']]))[p]; c = colorchooser.askcolor(now, parent=r, title=f'Colour for: {p}')[1]
        if c: relook(own={**look['own'], p: c})

    def pop_switch():                             # one switch for every power message; the power bar itself stays
        def flip_():
            nonlocal quiet
            quiet = not quiet
            if quiet and st8['alert']: st8['alert'] = False; news.grid_forget()
            changed()
        f = row(2); small(f, 'On' if not quiet else 'Off', flip_, not quiet); tell(row(), 'Nothing pops up for power. The power bar still shows it.' if quiet else 'It pops up when the power needs you.', DIM)

    def power_page(c):                            # what there is, what the player wants to add, and the best ways to get the power for it
        facts = getattr(c, 'watt', None) or {}; I = POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO; can = unlocked(c); made, total = facts.get('made', 0), facts.get('total', 0); st8['title'] = 'Power plan'
        if getattr(c, 'unplugged', False):
            title('THIS WORLD NEEDS NO POWER', OK, 11); tell(row(), 'No Power is switched on in its settings, so every machine runs without generators.'); st8['next'] = [('No power needed', '')]
            title('POWER POP-UPS AND SOUNDS', size=10); pop_switch(); return set()
        sleep = round(sum(facts.get('dry', ())) + sum(mw for mw, _ in facts.get('loose', ()))); name = lambda k: 'Train' if k == 'Train' else I['names'].get(k + '_C') or k[6:]
        title('YOUR POWER', size=10); tell(row(), f'You make {made:,} MW now' + (f', {made + sleep:,} if every generator runs.' if sleep else '.')); tell(row(), f'All your machines together need up to {total:,} MW.')
        each = facts.get('each') or {}
        if each and unfold(('power', 'each'), 'What uses the power', LEFT):
            for k, mw in each.most_common(12): f = row(1); tell(f, f"{facts['count'][k]} {name(k)}"); tell(f, f'{mw:,.0f} MW', LEFT, True, side='right', padx=(4, 0))
        if not making and getattr(c, 'lines', None): small(row(3), 'Factory plan', lambda: go(tab='PLAN'))
        if making:
            mw_, need_, _ = plan_power(c); title('FACTORY POWER', size=10); tell(row(), ', '.join(f'{round(q, 1):,g} {costs["names"].get(i, i)}' for i, q in making.items()), LEFT)
            tell(row(), f'POWER: {mw_:,} MW', FG, True)
            if need_ > made: tell(row(), f'That is {need_ - made:,} MW more than you make now.', HOT)
            else: tell(row(), f'You have enough. {made - need_:,} MW is left after this.', OK)
            small(row(3), 'Parts to build it', lambda: go(tab='GENS'))
        title('WHAT DO YOU WANT TO ADD?', size=10); l = [k for k in ADDS if k in I['watts']]; open_ = [k for k in l if I['unlock'].get(k) in can]; shut = [k for k in l if k not in open_]
        def flip_(k): adds.pop(k) if k in adds else adds.update({k: [1, False]}); changed()
        def line_(): [adds.setdefault(k, [n, False]) for k, n in (('Train', 1), ('Build_TrainStation', 2), ('Build_TrainDockingStation', 2))]; changed()
        shown = open_ + (shut if st8.get('locked') else [k for k in shut if k in adds]); f = row(2, 'grid'); columns(f, 3)
        for i, k in enumerate(shown):
            put(make(tk.Button, f, do=lambda k=k: flip_(k), text=name(k), bg=SEL if k in adds else BTN, fg=OR if k in adds else FG if k in open_ else '#8ab8ea', font=('Segoe UI Semibold', 9), pady=3, wraplength=(WIDE - 40) // 3), 'grid', row=i // 3, column=i % 3, sticky='nswe', padx=1, pady=1)
        def road_(): adds.setdefault('Build_TruckStation', [2, False]); changed()
        f = row(4); small(f, 'A whole train line', line_); small(row(2), 'A truck route', road_); f = row(2)
        if shut: small(f, 'Hide what is locked' if st8.get('locked') else 'Show what is locked', lambda: (st8.update(locked=not st8.get('locked')), changed()))
        if adds: small(row(2), 'Clear all', lambda: (adds.clear(), changed()))
        l = adding(c, adds); plan_ = plan_power(c)[0] if making else 0; more = sum(x[3] for x in l) + plan_      # the plan of FACTORY counts too: what it takes on top of the machines that stand there
        def count(k, n): adds.pop(k) if adds[k][0] + n < 1 else adds[k].__setitem__(0, min(999, adds[k][0] + n)); changed()
        def two_(k): adds[k][1] = not adds[k][1]; changed()
        for k, n, two, mw in l:
            f = row(6); [small(f, t, lambda k=k, v=v: count(k, v), side='right', padx=(4, 0)) for t, v in (('+10', 10), ('+', 1), ('\u2212', -1), ('\u221210', -10))]; tell(f, f'{n} {name(k)}', FG if k in open_ else '#8ab8ea', True)
            f = row(); tell(f, f'{mw:,.0f} MW' + (' at full pull, 25 when it waits' if k == 'Train' else ''), LEFT)
            if I['slots'].get(k): f = row(2); need = n * I['slots'][k]; small(f, 'Somersloops', lambda k=k: two_(k), two); tell(f, f"Takes {need}, you have {c['WAT1']}" if two else '2x the parts, 4x the power', DIM if not two or need <= c['WAT1'] else HOT)
        if any(k not in open_ for k, *_ in l): tell(row(4), 'Blue is not unlocked yet.', '#8ab8ea')
        if any(k.startswith('Build_Train') or k == 'Train' for k in adds): tell(row(4), 'The track carries the power from station to station, so you only need power at one end.', DIM)
        if any('TruckStation' in k for k in adds): tell(row(4), 'Tractors and trucks share the Truck Station. They run on fuel, not on power.', DIM)
        need = round(total + more); gap = need - made; plan = need if gap > 0 else made + 100
        title(f'WITH THIS YOU NEED {need:,} MW' if l or plan_ else 'RIGHT NOW', size=10); plan_ and tell(row(), f'Your machines now, plus {plan_:,} MW for your factory plan', DIM)
        if gap > 0: tell(row(), f'That is {gap:,} MW more than you make now.', HOT); st8['next'] = [('Power still to make', f'{gap:,} MW')]
        else: tell(row(), f'You have enough. {-gap:,} MW is left' + (' after this.' if l or plan_ else '.'), OK); st8['next'] = [('Power left', f'{-gap:,} MW')]
        ways = power_fix(c, {'dry': [], 'loose': [], 'hub': 0, 'all': 0, **facts, 'ahead': True, 'made': made, 'most': plan, 'users': [] if l or plan_ or gap <= 0 else facts.get('users', [])})
        title('HOW TO GET IT, BEST FIRST' if gap > 0 else 'IF YOU WANT 100 MW MORE, BEST FIRST', size=10); short = bool(ways) and ways[0][0] == 'use' and 'short' in ways[0][2]
        self_ = lasting(ways)
        for i, (kind, text, why, miss) in enumerate(ways):
            if i == self_: tell(row(8), 'Or something that runs by itself:', OR)
            f = row(6); at = getattr(c, 'spots', {}).get(PLACES.get(kind))
            if at: copy_one(f, at, 'power' + kind)
            tell(f, f'{i + 1}.  {text}', OK if not miss else FG, True, **({} if not at else {})); tell(row(), why, DIM)
            if miss: tell(row(), 'Still to make: ' + ', '.join(f'{math.ceil(n):,} {costs["names"].get(k, k)}' for k, n in miss.items()), LEFT)
            elif kind not in ('use', 'slow'): tell(row(), 'Building is free in this world.' if getattr(c, 'free', False) else 'You have all the parts.', OK)
            if not i and short and len(ways) > 1: tell(row(4), 'And then one of these:', OR)
        for n, x in enumerate(locked_power(can)): tell(row(1 if n else 6), f'Later: {x}.', '#8ab8ea')
        title('POWER POP-UPS AND SOUNDS', size=10); pop_switch()
        return set()

    def factory_sum(c):                           # everything the plan on the FACTORY page needs: machines, miners on which nodes, power
        D = rater.d; I = POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO; can = unlocked(c); wet = set(costs.get('fluid', ())); runs = getattr(c, 'making', {}); shard_ok = 'Research_PowerSlugs_2_C' in c.own
        mine = {i: x[0] for i, l in st8['choices'].items() for x in l if x[0] and x[0] == picks.get(i)}; sloops_on = loops if 'Research_Alien_ProductionBooster_C' in c.own else []; best = max([x for x in range(1, 7) if f'Recipe_ConveyorBeltMk{x}_C' in can] or [1])
        rows, ore, extra, other, mw = factory(making, D, rater.std, I['watts'], c.energy, mine, sloops_on); build_, had, raw, need_shards = Counter(), [], [], 0
        for i, q, k, b, n in rows:
            m = math.ceil(n - 1e-6); there = min(m, runs.get((b, k), 0)); had.append(there); build_[b[:-2]] += m - there; mw -= min(there, n) * I['watts'].get(b[:-2], 0) * c.energy * (4 if i in sloops_on else 1)
        mk = 3 if 'Recipe_MinerMk3_C' in can else 2 if 'Recipe_MinerMk2_C' in can else 1; fast = shards[0] and shard_ok
        for i, q in ore.most_common():
            b, each, what = ('Build_WaterPump', 120, 'Water Extractor') if i == 'Water' else ('Build_OilPump', 120, 'Oil Extractor') if i == 'LiquidOil' else (None, 0, '') if i in wet else (f'Build_MinerMk{mk}', 60 * 2 ** (mk - 1), f'Miner Mk.{mk}')
            x = types.SimpleNamespace(i=i, q=q, b=b, what=what, m=0, node=bool(b) and i != 'Water', top=None); raw.append(x)
            if i == 'Water': x.m = math.ceil(q / each - 1e-6); mw += x.m * I['watts'].get(b, 0) * c.energy
            if x.node:
                x.how = ores.get(i) if c.me else ores.get(i, 'Normal'); x.most = PIPES['Recipe_PipelineMK2_C' in can] if i == 'LiquidOil' else BELTS[best - 1]
                full = [each * a * (2.5 if fast else 1) for a in (.5, 1, 2)]; x.rates = [min(a, x.most) for a in full]; x.held = x.rates != full
                free = [sum(n[0] == i and n[1] == k for n in c.nodes) for k in range(3)]; free = [a if not x.how or PURITY[k] == x.how else 0 for k, a in enumerate(free)]; x.room = sum(free)      # as they are in this world
                x.count = min(node_n[i], x.room) if i in node_n and x.room else None; x.there = []
                if x.how: k = PURITY.index(x.how); x.m = min(math.ceil(q / x.rates[k] - 1e-6), x.count or x.room); use = [x.m * (a == k) for a in range(3)]; give = (x.count or x.m) * x.rates[k]; x.short = max(0, q - x.m * x.rates[k])
                else: x.there, x.short, give = route.ore_plan(c.nodes, i, c.me, q, x.rates, x.count); use = [sum(u[k] for _, u in x.there) for k in range(3)]; x.m = sum(use)
                x.give = give; x.top = (give if x.count else sum(a * r for a, r in zip(free, x.rates))) / q
                for n, r, a in zip(use, x.rates, (.5, 1, 2)): speed = r / each / a; mw += n * I['watts'].get(b, 0) * c.energy * speed ** 1.321929; need_shards += n * max(0, math.ceil((speed - 1) * 2 - 1e-6))
            if b: build_[b] += x.m
        return types.SimpleNamespace(rows=rows, had=had, raw=raw, extra=extra, other=other, mw=max(0, mw), build=+build_, shards=need_shards, fast=fast, shard_ok=shard_ok, best=best, sloops_on=sloops_on, sloops=sloops_left(rows, I['slots'], sloops_on, getattr(c, 'looped', {})))

    def mine_page(c):                             # BUILDING, FACTORY: the machines of the plan and what it takes to build them
        st8['title'] = 'My factory'; nm = lambda i: costs['names'].get(i) or rater.d['names'].get(i, i)
        if not making: tell(row(4), 'Pick a part to plan', DIM); small(row(4), 'Factory plan', lambda: go(tab='PLAN'), 'main'); st8['next'] = [('Pick a part to plan', '')]; return set()
        F = factory_sum(c); I = POWER_INFO; free = getattr(c, 'free', False); st8['next'] = [('Machines for this', f'{sum(F.build.values()):,}')]
        for i, q in making.items(): tell(row(), f'{round(q, 1):,g} {nm(i)} a minute', LEFT)
        small(row(4), 'Factory plan', lambda: go(tab='PLAN')); title('MACHINES', size=10); cost = Counter()
        if not F.build: tell(row(), 'Everything is built.', OK)
        if not F.build and not F.sloops: return set()
        for b, m in F.build.most_common():
            kit = I['kit'].get(b, {}); text = f'{m:,} x {I["names"].get(b + "_C") or b[6:]}'
            for a, x in kit.items(): cost[a] += x * m
            if free or not kit: tell(row(3), text, FG, True)
            elif unfold(('mine', b), text, FG): [line(nm(a), c[a], math.ceil(x * m), 1, key=('mine', b, a)) for a, x in kit.items() if x > 0]
        title('PARTS TO BUILD IT', size=10)
        if F.sloops: cost['WAT1'] += F.sloops        # they go in the machines, also where building is free
        if free: tell(row(), 'Building is free in this world.', OK); cost = Counter({'WAT1': F.sloops})
        for a, x in sorted(((a, x) for a, x in cost.items() if x > 0), key=lambda x: c[x[0]] / x[1]): line(nm(a), c[a], math.ceil(x), key=('factory', a))
        if not free: tell(row(4), 'Belts, splitters, pipes and power lines are not counted.', DIM)
        return set()

    def plan_power(c):                            # (MW the machines of the plan take that are not built yet, MW all machines need then, MW there is now)
        F = factory_sum(c); facts = getattr(c, 'watt', None) or {}; return math.ceil(F.mw), math.ceil(facts.get('total', 0) + F.mw), facts.get('made', 0)

    def list_page(c):                             # BUILDING, BUILD LIST: anything the build gun can make, and the parts for it
        I = POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO; gun, cars, can = I['gun'], I['cars'], unlocked(c); st8['title'] = 'Build list'; nm = lambda i: costs['names'].get(i) or rater.d['names'].get(i, i)
        free = getattr(c, 'free', False); twins = Counter(x[0] for x in gun.values()); name = lambda k: gun[k][0] + (f'  -  {nm(max(gun[k][2], key=gun[k][2].get))}' if twins[gun[k][0]] > 1 else '')      # the same wall in steel and in concrete
        title('WHAT DO YOU WANT TO ADD?', size=10)
        def flip_(k): todo.pop(k) if k in todo else todo.update({k: 1}); changed()
        for g in drives.GROUPS:
            l = sorted((k for k in gun if gun[k][1] == g), key=lambda k: (k not in can, [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', name(k))])); seen = set()
            l = [k for k in l if k in todo or not ((name(k), str(gun[k][2])) in seen or seen.add((name(k), str(gun[k][2]))))]
            if not unfold(('list', g), g): continue
            f = row(2, 'grid'); columns(f, 2)
            for n, k in enumerate(l): put(make(tk.Button, f, do=lambda k=k: flip_(k), text=name(k), bg=SEL if k in todo else BTN, fg=OR if k in todo else FG if k in can else '#8ab8ea', font=('Segoe UI Semibold', 9), pady=3, wraplength=(WIDE - 40) // 2), 'grid', row=n // 2, column=n % 2, sticky='nswe', padx=1, pady=1)
            if any(k not in can for k in l): tell(row(4), 'Blue is not unlocked yet.', '#8ab8ea')
        mine = {k: n for k, n in todo.items() if k in gun}
        if not mine: st8['next'] = [('Build list', '')]; return set()
        title('BUILD LIST', size=10); small(row(2), 'Clear all', lambda: (todo.clear(), changed())); cost = Counter()
        def count(k, n): todo.pop(k) if todo[k] + n < 1 else todo.update({k: min(99999, todo[k] + n)}); changed()
        for k, n in mine.items():
            f = row(6); [small(f, t, lambda k=k, v=v: count(k, v), side='right', padx=(4, 0)) for t, v in (('+10', 10), ('+', 1), ('\u2212', -1), ('\u221210', -10))]; tell(f, f'{n:,} x {name(k)}', FG if k in can else '#8ab8ea', True)
            for a, x in gun[k][2].items(): cost[a] += x * n
            if gun[k][3]: tell(row(), f'That is {n * gun[k][3]:,g} m.', DIM)
            if k in cars and not getattr(c, 'nofuel', False): tell(row(), fuel_text(cars[k], I['energy'], n), DIM)
        if any(k in cars for k in mine) and getattr(c, 'nofuel', False): tell(row(4), 'No Fuel is on in this world, so vehicles drive without it.', OK)
        title('PARTS TO BUILD IT', size=10)
        if free: tell(row(), 'Building is free in this world.', OK); return set()
        for a, x in sorted(cost.items(), key=lambda x: c[x[0]] / x[1]): line(nm(a), c[a], math.ceil(x), key=('list', a))
        left = sum(x > c[a] for a, x in cost.items()); st8['next'] = [('Still to make', f'{left}')] if left else [('You have all the parts.', '')]
        return set()

    def gens_page(c):                             # BUILDING, GENERATORS: the power for the plan and the parts to build it
        st8['title'] = 'Power plan'; nm = lambda i: costs['names'].get(i) or rater.d['names'].get(i, i)
        if not making: tell(row(4), 'Pick a part to plan', DIM); small(row(4), 'Factory plan', lambda: go(tab='PLAN'), 'main'); st8['next'] = [('Pick a part to plan', '')]; return set()
        I = POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO; mw, need, made = plan_power(c); gap = need - made; free = getattr(c, 'free', False)
        for i, q in making.items(): tell(row(), f'{round(q, 1):,g} {nm(i)} a minute', LEFT)
        f = row(4); small(f, 'Factory plan', lambda: go(tab='PLAN')); small(f, 'Power plan', lambda: go(tab='WATT'))
        if getattr(c, 'unplugged', False): title('THIS WORLD NEEDS NO POWER', OK, 11); st8['next'] = [('No power needed', '')]; return set()
        title(f'POWER: {mw:,} MW', size=10); tell(row(), f'All your machines together need up to {need:,} MW.'); tell(row(), f'You make {made:,} MW now.')
        if gap <= 0: tell(row(), f'You have enough. {-gap:,} MW is left after this.', OK, True); st8['next'] = [('Power left', f'{-gap:,} MW')]
        else: tell(row(), f'That is {gap:,} MW more than you make now.', HOT, True); st8['next'] = [('Power still to make', f'{gap:,} MW')]
        ways = [x for x in power_fix(c, {'dry': [], 'loose': [], 'hub': 0, 'all': 0, **(getattr(c, 'watt', None) or {}), 'ahead': True, 'made': made, 'most': need, 'users': []}) if x[0] != 'slow']; parts, spots = c.needs, c.spots; self_ = lasting(ways)
        if not ways: return set()                 # enough, and not from burners that something better can replace
        title('HOW TO GET IT, BEST FIRST', size=10); kinds = [x[0] for x in ways if x[0] != 'use']; on = st8.get('gen') if st8.get('gen') in kinds + [''] else (kinds or [''])[0]
        for i, (kind, text, why, miss) in enumerate(ways):
            if i == self_: tell(row(6), 'Or something that runs by itself:', OR)
            if kind == 'use': tell(row(4), text, OK, True); tell(row(), why, DIM); 'short' in why and tell(row(4), 'And then one of these:', OR); continue
            f = row(3, 'grid'); columns(f, 1); open_ = kind == on
            put(make(tk.Button, f, do=lambda k=kind, o=open_: (st8.update(gen='' if o else k), changed()), text=('\u25be  ' if open_ else '\u25b8  ') + text, bg=SEL if open_ else BTN, fg=OK if not miss else FG, font=('Segoe UI Semibold', 10), pady=6, padx=8, anchor='w', justify='left', wraplength=WIDE - 34), 'grid', sticky='we')
            if not open_: continue
            at = spots.get(PLACES.get(kind)); f = row(3)
            if at: copy_one(f, at, 'gens' + kind)
            tell(f, why, DIM); title('PARTS TO BUILD IT', size=10)
            if free: tell(row(), 'Building is free in this world.', OK); continue
            for a, x in sorted(((a, x) for a, x in parts[kind].items() if x > 0), key=lambda x: c[x[0]] / x[1]): line(nm(a), c[a], math.ceil(x), key=('gens', kind, a))
        later = locked_power(unlocked(c))
        for n, x in enumerate(later): tell(row(1 if n else 6), f'Later: {x}.', '#8ab8ea')
        tell(row(4), 'Belts, splitters, pipes and power lines are not counted.', DIM)
        return set()

    def factory_page(c):                          # what to build to make parts at a steady pace
        boost = 'Research_Alien_ProductionBooster_C' in c.own; sloops_on = loops if boost else []
        D = rater.d; I = POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO; can = unlocked(c); st8['title'] = 'Factory plan'; nm = lambda i: costs['names'].get(i) or D['names'].get(i, i); wet = set(costs.get('fluid', ()))
        mine = {i: x[0] for i, l in st8['choices'].items() for x in l if x[0] and x[0] == picks.get(i)}; how = lambda i: mine.get(i) or rater.std[i][0]
        def ready(i): r = D['recipes'][how(i)]; return how(i) in can and D['builds'].get(r['maker'], '?') in can
        num = lambda x: f'{round(x, 1):,g}' if x < 1000 else f'{round(x):,}'; l = [i for i in rater.std if i not in wet]; ids = {v: k for k, v in costs['names'].items() if k.startswith('SpaceElevatorPart')}
        first = [ids[t] for t, _ in PHASES[c.phase]] if c.phase in PHASES else []; near = list(first)
        for i in near:                            # the parts of this phase, and what goes in them
            if len(near) < 12: near += [a for a, _ in D['recipes'][how(i)]['in'] if a in l and a not in near and not a.endswith('Ingot')]
        everything = st8.get('allparts') or not near; show_ = sorted((i for i in l if ready(i)), key=nm) if everything else near[:12]; show_ += [i for i in making if i not in show_]
        spare, short_, by = drives.balance(getattr(c, 'lines', {}), D['recipes'], set(D['raw'])); spare = {i: q for i, q in spare.items() if i in l}
        def have_():
            if (spare or short_) and unfold(('plan', 'have'), 'My factory now', HOT if short_ else None):                       # what stands there already, from the save
                tell(row(), 'What is left over when every machine runs', DIM); order_ = sorted(spare.items(), key=lambda x: -x[1] * rater.cost(x[0])[0])
                for i, q in order_ if st8.get('allmade') else order_[:6]: f = row(1); tell(f, nm(i)); tell(f, f'{num(q)} a minute', OK, True, side='right', padx=(4, 0))
                if len(order_) > 6: small(row(3), 'Show less' if st8.get('allmade') else f'Show all ({len(order_)})', lambda: (st8.update(allmade=not st8.get('allmade')), changed()))
                if short_:
                    tell(row(4), 'Short of', HOT, True)
                    for i, q in sorted(short_.items(), key=lambda x: -x[1])[:6]: f = row(1); tell(f, nm(i)); tell(f, f'{num(q)} a minute short', HOT, True, side='right', padx=(4, 0))
                def use_():                           # the plan becomes what is there, with the recipes that are in the machines
                    making.clear(); making.update({i: round(q, 1) for i, q in order_ if q >= .1}); offers = st8['choices']
                    for i, k in by.items():
                        if any(x[0] == k for x in offers.get(i, ())): picks[i] = k
                        elif i in rater.std and k == rater.std[i][0]: picks.pop(i, None)
                    changed()
                f = row(4); small(f, 'USE MY FACTORY', use_, 'main')
                if short_: small(f, 'Plan what is short', lambda: (making.update({i: round(q, 1) for i, q in short_.items() if i in rater.std}), changed()))
        title('WHAT DO YOU WANT TO MAKE?', size=10)
        if near:                                  # two lists, the lit one is the one you see
            f = row(2, 'grid'); columns(f, 2)
            for k, (t, v) in enumerate((('This phase', False), ('All parts', True))): on = bool(everything) == v; put(make(tk.Button, f, do=lambda v=v: (st8.update(allparts=v), changed()), text=t, bg=SEL if on else BTN, fg=OR if on else DIM, font=('Segoe UI', 10, 'bold'), pady=2), 'grid', column=k, row=0, sticky='we', padx=1)
        f = row(4, 'grid'); columns(f, 3)
        def one(i): r = D['recipes'][how(i)]; return round(60 / r['time'] * next(n for a, n in r['out'] if a == i), 2)
        def flip_(i): making.pop(i) if i in making else making.update({i: max(1, round(one(i)))}); changed()
        def choices(f, l):
            for n, i in enumerate(l):
                put(make(tk.Button, f, do=lambda i=i: flip_(i), text=nm(i), bg=SEL if i in making else BTN, fg=OR if i in making else FG if ready(i) else '#8ab8ea', font=('Segoe UI Semibold', 9), pady=3, wraplength=(WIDE - 40) // 3), 'grid', row=n // 3, column=n % 3, sticky='nswe', padx=1, pady=1)
        choices(f, show_)
        if everything:
            shut = sorted((i for i in l if not ready(i) and i not in show_), key=nm)
            if shut and unfold(('plan', 'shut'), f'Not unlocked yet ({len(shut)})', '#8ab8ea'): f = row(2, 'grid'); columns(f, 3); choices(f, shut)
        if making: small(row(4), 'Clear all', lambda: (making.clear(), changed()))
        if any(not ready(i) for i in show_): tell(row(4), 'Blue is not unlocked yet.', '#8ab8ea')
        if spare or short_: have_()
        if not making: st8['next'] = [('Pick a part to plan', '')]; return set()
        def count(i, n): making.pop(i) if making[i] + n <= 0 else making.update({i: min(99999, making[i] + n)}); changed()
        for i, q in list(making.items()):
            f = row(6); [small(f, t, lambda i=i, v=v: count(i, v), side='right', padx=(4, 0)) for t, v in (('+10', 10), ('+', 1), ('\u2212', -1), ('\u221210', -10))]; tell(f, nm(i), FG if ready(i) else '#8ab8ea', True); tell(row(), f'{num(q)} a minute', LEFT)
        F = factory_sum(c); rows, extra, other, mw, best = F.rows, F.extra, F.other, F.mw, F.best; to = goes_to(rows, D['recipes'], sloops_on)
        def connect(i, q, k, m):                  # belts, splitters and mergers for one kind of machine
            R = D['recipes'][k]; made = next(x for a, x in R['out'] if a == i) * (1 + (i in sloops_on)); ways = to.get(i, [])
            if m < 2 and len(ways) < 2 and i not in wet and not any(a in wet for a, _ in R['in']) or not unfold(('join', i), 'How to connect them', DIM): return
            def belt(rate, what): n, mk_, s = belts(rate, m, best); tell(row(), (f'Belt: Mk.{mk_}' if n == 1 else f'Belts: {n} x Mk.{mk_}') + (f'   {what}: {s}' if s else ''), OK); return n
            if 'Recipe_ConveyorAttachmentSplitter_C' not in can: tell(row(4), 'Splitters and mergers come with Logistics in Tier 1.', HOT)
            def pipe(rate): n, mk_ = pipes(rate, m, 2 if 'Recipe_PipelineMK2_C' in can else 1); tell(row(), f'Pipe: Mk.{mk_}' if n == 1 else f'Pipes: {n} x Mk.{mk_}', '#8ab8ea'); return n
            title('GOES IN'); most = out_ = flow_ = 0; wet_ = i in wet or any(a in wet for a, _ in R['in'])
            for a, x in R['in']:
                rate = x * q / made; tell(row(2), f'{num(rate)} {nm(a)} a minute')
                if a in wet: flow_ = max(flow_, pipe(rate))
                else: most = max(most, belt(rate, 'Splitters'))
            title('COMES OUT'); tell(row(2), f'{num(q)} {nm(i)} a minute')
            if i in wet: flow_ = max(flow_, pipe(q))
            else: out_ = belt(q, 'Mergers')
            if m > 1 or wet_: title('HOW')
            if m > 1 and max(most, out_) > 2: tell(row(2), 'One belt is not fast enough, so make separate rows with a belt each.', OR)
            elif m > 1:
                if most == 2: tell(row(2), 'One belt is not fast enough, so feed the row from both ends with a belt each.', OR)
                if out_ == 2: tell(row(2), 'One belt is not enough for what comes out, so let half go out to each side.', OR)
            if m > 1:
                if most: tell(row(2), 'Put the splitter in front of the machines: each of its exits feeds one.' if m <= 3 else 'Run the belt along the whole row. Put a splitter in front of every machine but the last, that one gets the end of the belt.')
                if out_: tell(row(2), 'Behind the row do the same with mergers, so everything comes out on one belt.' if m > 3 and out_ == 1 else 'Put the merger behind them: it joins up to 3 belts.')
                if most and m > 3: tell(row(2), 'The first machines fill up first. After a few minutes they all run.', DIM)
            if most: tell(row(2), 'Every belt and lift on the way has to be this fast, or the last machines get too little.', DIM)
            if wet_:
                if flow_ > 1: tell(row(2), 'One pipe is not enough, so ' + ('feed the row from both ends with a pipe each.' if flow_ == 2 else 'make separate rows with a pipe each.'), OR)
                if m > 1: tell(row(2), 'Run the pipe along the whole row and connect every machine to it.')
                tell(row(2), 'Let the pipes fill up before you switch the machines on.'); tell(row(2), 'Liquids rise 10 m by themselves, higher they need a pump (Mk.1 lifts 20 m, Mk.2 50 m).', DIM)
            if ways:
                title('THEN IT GOES TO')
                for a, x in ways: tell(row(2), f'{nm(a)}: {num(x)} a minute')
                if len(ways) > 1: tell(row(2), 'Share it with a splitter. When one side is full, the rest goes to the other.', DIM)
        f = row(4); small(f, 'FLOW', lambda: (drawing.update(what='plan'), go(tab='FLOW')), 'main'); small(f, 'LAYOUT', lambda: go(tab='PLOT'))
        title('MACHINES', size=10)
        if not boost: tell(row(2), 'Somersloops can go in machines after Production Amplifier in the MAM.', DIM)
        for (i, q, k, b, n), there in zip(rows, F.had):
            m = math.ceil(n - 1e-6); last = n - int(n + 1e-6); f = row(4); tell(f, f'{m} x {I["names"].get(b) or b[6:-2]}', FG if k in can else '#8ab8ea', True)
            tell(row(), f'{num(q)} {nm(i)} a minute' + (f', the last one at {max(1, round(last * 100))}%' if last > 1e-6 else ''), DIM)
            each_ = I['slots'].get(b[:-2], 0)
            if each_ and boost:
                small(f, 'Somersloops', lambda i=i: (loops.remove(i) if i in loops else loops.append(i), changed()), i in sloops_on, side='right', padx=(4, 0))
                if i in sloops_on: tell(row(), f'Somersloops: {each_ * m}. 2x the parts, 4x the power', '#e58ad8')
            connect(i, q, k, m)
            if there: tell(row(), 'You have all of them.' if there == m else f'You have {there} of these {m}.', OK if there == m else LEFT)
        if F.sloops: tell(row(6), f'Somersloops for this: {F.sloops}. You have {c["WAT1"]:,}.', OK if c['WAT1'] >= F.sloops else HOT, True)      # without those that are in the machines already
        title('RAW MATERIAL', size=10); tops = {x.i: x.top for x in F.raw if x.node}
        if F.shard_ok and tops: small(row(2), '250% with Power Shards', lambda: (shards.__setitem__(0, not shards[0]), changed()), F.fast)
        for x in F.raw:
            f = row(4); tell(f, f'{num(x.q)} {nm(x.i)} a minute', FG, True)
            if not x.b: tell(row(), 'From a resource well', DIM); continue
            if not x.node: tell(row(), f'{x.m} x {x.what}', DIM); continue
            f = row(2)                            # which nodes: the real ones close by, or all of one kind
            for t in ([None] if c.me else []) + PURITY: small(f, t or 'Near me', lambda i=x.i, t=t: (node_n.pop(i, None), ores.update({i: t}) if t else ores.pop(i, None), changed()), t == x.how)
            tell(row(), f'1 node gives {num(x.rates[0])} impure, {num(x.rates[1])} normal, {num(x.rates[2])} pure a minute.', DIM)
            if x.held: tell(row(), f'Your best {"pipe" if x.i == "LiquidOil" else "belt"} carries {num(x.most)} a minute, so a node cannot give more.', OR)
            f = row(2); now_ = x.count or x.m; [small(f, t, lambda i=x.i, n=n: (node_n.update({i: n}), changed()), side='right', padx=(4, 0)) for t, n in (('+10', min(x.room, now_ + 10)), ('+', min(x.room, now_ + 1)), ('\u2212', max(1, now_ - 1)), ('\u221210', max(1, now_ - 10))) if x.room > (10 if t[1:] else 0)]
            tell(f, f'Nodes: {now_} of {x.room} free', FG if x.room else HOT)
            if x.count: small(row(), 'As many as needed', lambda i=x.i: (node_n.pop(i, None), changed())); tell(row(), f'Your nodes give {num(x.give)} a minute' + (f', {num(x.short)} short.' if x.short > 1e-6 else '.'), HOT if x.short > 1e-6 else OK)
            if x.how and x.m: tell(row(), f'{x.m} x {x.what}' + ((' on an impure node', ' on a normal node', ' on a pure node') if x.m == 1 else (' on impure nodes', ' on normal nodes', ' on pure nodes'))[PURITY.index(x.how)], DIM)
            for p, u in x.there:
                tell(row(), f'{sum(u)} x {x.what}: ' + ', '.join(f'{u[k]} {t}' for k, t in ((2, 'pure'), (1, 'normal'), (0, 'impure')) if u[k]), DIM)
                f = row(); tell(f, f'{p[0]:.0f}, {p[1]:.0f}', OR, True); tell(f, route.where(c.me, p), DIM); copy_one(f, p, ('ore', x.i, p))
            if x.short > 1e-6 and not x.count: tell(row(), f'Still {num(x.short)} a minute short' + (', the map has no more free nodes like this.' if x.how else ' with the free nodes close to you.'), HOT)
        if F.shards: tell(row(6), f'Power Shards for this: {F.shards}. You have {c["CrystalShard"]:,}.', OK if c['CrystalShard'] >= F.shards else HOT, True)
        if tops:                                  # how far these nodes go: the ore that runs out first decides
            low = min(tops, key=tops.get); cut = lambda q: math.floor(q * tops[low] * (1 if q * tops[low] >= 10 else 10) + 1e-6) / (1 if q * tops[low] >= 10 else 10); title('MOST YOU CAN MAKE', size=10)
            tell(row(), 'With the nodes you picked.' if any(i in node_n for i in tops) else 'With every free node you could pick.', DIM)
            for i, q in making.items(): tell(row(), f'{num(cut(q))} {nm(i)} a minute', HOT if tops[low] < 1 - 1e-6 else OK, True)
            tell(row(), f'{nm(low)} runs out first.', DIM); new_ = {i: min(99999, cut(q)) for i, q in making.items()}
            if all(new_.values()) and any(abs(new_[i] - making[i]) > .05 for i in new_): small(row(4), 'Make that much', lambda: (making.update(new_), changed()))
        for i, q in other.items(): tell(row(4), f'{num(q)} {nm(i)} a minute from somewhere else', HOT)
        for i, q in extra.items(): tell(row(4), f'Also makes {num(q)} {nm(i)} a minute: use it or the machines stop.', OR)
        facts = getattr(c, 'watt', None) or {}; free = facts.get('made', 0) - facts.get('total', 0); st8['next'] = [('Machines for this', f'{sum(F.build.values()):,}')]
        if not getattr(c, 'unplugged', False):
            title(f'POWER: {math.ceil(mw):,} MW', size=10); tell(row(), f'You have {max(0, free):,} MW left now' + (', that is enough.' if free >= mw else f'. You need {math.ceil(mw - max(0, free)):,} MW more, see POWER.'), OK if free >= mw else HOT)
            plan_ = {b: [n, False] for b, n in F.build.items() if b in ADDS and n < 1000}
            if plan_: small(row(4), 'Plan the power for this', lambda: (adds.clear(), adds.update(plan_), go(tab='WATT')))
        if F.mw > 0 and not getattr(c, 'unplugged', False): small(row(4), 'Generators for this', lambda: go(tab='GENS'))
        if F.build: small(row(8), 'Parts to build it', lambda: go(tab='MINE'), 'main')      # the list has its own page under BUILDING
        else: tell(row(8), 'Everything is built.', OK)
        return set()

    def choose(which):                            # wait for the key that is pressed next
        def until(t):
            with open(os.path.join(DATA, 'choosing.flag'), 'w') as f: f.write(str(t))
        def stop(k=None):
            until(time.time() + .6); st8['choose'] = None
            if not k: return changed()
            held, code = key_code(k); mine = k in cfg['keys'].values() or not held & ~4 and k.split('+')[-1] == cfg['keys']['hide']
            free = mine or u.RegisterHotKey(None, 9, 0x4000 | held, code)
            if free and not mine: u.UnregisterHotKey(None, 9)
            typing = not held and not re.fullmatch(r'F\d+|Insert|Home|End|Page Up|Page Down|Pause|Scroll Lock|Num Lock|Print Screen', k); nice = key_name(k)
            st8['key_note'] = f'{nice} is taken by another program. Choose another one.' if not free else f'Careful: {nice} does nothing else anymore while the tracker runs, also not in the game.' if typing else None
            if free and which == 'next':
                if k in cfg['keys'].values(): st8['key_note'] = f'{nice} already does something else here'
                else: cfg['next'] = k; st8.get('ear') and u.PostThreadMessageW(st8['ear'], 0x8001, 0, 0)
                remember(); return changed()
            set_key(which, k) if free else changed()
        def listen(end, before):
            if st8.get('choose') != which: return
            now = r.pressed(); new = [x for x in now if x not in before and x not in (16, 17, 18, 91, 92, *range(160, 166))]
            if new and new[0] == 27 or time.time() > end or st8['tab'] != 'LOOK': return stop()
            if new:
                back_ = {v: k for k, v in KEYS.items()}; return stop('+'.join([m for m, v in (('Ctrl', 17), ('Alt', 18), ('Shift', 16)) if v in now] + [back_.get(new[0], f'Key {new[0]}')]))
            r.after(30, listen, end, [x for x in before if x in now])
        if st8.get('choose') == which: return stop()
        st8.update(choose=which, key_note=None); until(time.time() + 11); changed(); listen(time.time() + 10, r.pressed())

    def set_key(which, k):
        cfg['keys'] = new_keys(cfg['keys'], which, k); shown_keys()
        remember()
        if st8.get('ear'): time.sleep(.15); u.PostThreadMessageW(st8['ear'], 0x8001, 0, 0)      # the helper lets go of its key first
        changed()

    def languages():                              # with everything translated, then the ones where only the names are known
        def buttons(l):
            f = row(2, 'grid'); columns(f, 3)
            for i, k in enumerate(l): on = k == lang.now; put(make(tk.Button, f, do=lambda k=k: speak(k), text=('\u2713 ' if on else '') + lang.NAMES[k], bg=SEL if on else BTN, fg=OR if on else DIM, font=('Segoe UI Semibold', 9), pady=4), 'grid', row=i // 3, column=i % 3, sticky='we', padx=1, pady=1)
        done = [k for k in lang.full() if k in lang.NAMES]; rest = [k for k in lang.NAMES if k not in done]; title('LANGUAGES')
        if not unfold(('look', 'languages'), lang.NAMES.get(lang.now, 'English'), OR): return      # a long list: only the one in use, until it is clicked
        buttons(done)
        if rest and docs_path():
            if unfold(('look', 'lang'), f'Only item names ({len(rest)})', DIM): buttons(rest)

    def welcome_page():
        st8['title'] = 'Welcome'; k = {a: key_name(b) for a, b in cfg['keys'].items()}; f = row(4)
        title('WELCOME TO PIONEER TRACKER', size=12); tell(row(), 'It shows what you still need, warns you about power, and plans factories and loot routes.')
        title('HOW IT WORKS', size=10); tell(row(), 'The numbers come from your newest save, so they change each time the game saves. Your saves are only read.')
        tell(row(4), 'Tip: let the game save every 5 minutes. You can set that in the options of the game.', DIM)
        title('KEYS', size=10); tell(row(), f'{k["hide"]} shows or hides it.'); tell(row(), f'{k["open"]} opens or closes it, when Steam starts it with the game.' if k['open'] == k['close'] else f'{k["open"]} opens it and {k["close"]} closes it, when Steam starts it with the game.'); tell(row(), 'You can change them under Customize.', DIM)
        title('START IT WITH THE GAME', size=10); tell(row(), 'In Steam: right click Satisfactory, Properties, Launch options. Paste this there:')
        words = ' '.join(f'"{x}"' for x in ME) + ' --steam %command%'; small(row(4), 'Copied!' if st8.get('which') == 'steam' and time.time() - (st8.get('copied') or 0) < 2 else 'Copy the launch options', lambda: copy_text(words, 'steam'))
        tell(row(4), 'In the game, open a menu or your inventory to click in this window. Drag it anywhere, double click it to put it back.')
        languages(); small(row(10), 'START', lambda: (st8.update(menu=False), go(tab='PHASES')), 'main')
        return set()

    def renew_box():                              # not for who runs it from the code: git does it there
        if not FROZEN: return
        small(row(4), 'Update by itself', lambda: (newer.flip(not newer.on), changed()), newer.on)
        tell(row(2), f'Version {newer.ready} is ready. It starts the next time you open the tracker.' if newer.ready else 'New versions come from GitHub. It starts the next time you open the tracker.', OK if newer.ready else DIM)
        if newer.failed: tell(row(2), 'The new version could not be put in this folder, download it from the page.', HOT)

    def look_page():
        st8['title'] = 'Customize'; wide = lambda n: (lambda f: (columns(f, n), f)[1])(row(2, 'grid'))
        def pick(l, n, on, do, colours=None):
            f = wide(n)
            for i, k in enumerate(l):
                bg, fg = colours(k) if colours else (SEL, OR) if on(k) else (BTN, DIM)
                put(make(tk.Button, f, do=lambda k=k: do(k), text=('\u2713 ' if on(k) else '') + k, bg=bg, fg=fg, font=('Segoe UI Semibold', 9), pady=4, wraplength=(WIDE - 40) // n - 6), 'grid', row=i // n, column=i % n, sticky='nswe', padx=1, pady=1)
        title('THEME'); pick(THEMES, 3, lambda k: k == look['theme'] and not look['own'], lambda k: relook(theme=k, own={}), lambda k: (THEMES[k][2], THEMES[k][3]))
        title('YOUR OWN COLOURS  -  click one to change it')
        l = {p: look['own'].get(p) or c for p, c in zip(PARTS, THEMES[look['theme']])}; pick(PARTS, 3, lambda k: k in look['own'], own_colour, lambda k: (l[k], '#08080c' if far_apart(l[k], '#08080c') > 6 else '#ffffff'))
        bad = [a for a, x, y in (('Text on background', FG, BOX), ('Titles on background', OR, BOX), ('Numbers on background', LEFT, BOX), ('Titles on chosen buttons', OR, SEL), ('Text on buttons', DIM, BTN)) if far_apart(x, y) < 3]
        if bad: tell(row(2), 'Hard to read: ' + ', '.join(bad), HOT)
        if look['own']: small(row(4), 'Back to the theme colours', lambda: relook(own={}))
        title('PANEL WHEN SEE-THROUGH IS ON'); pick(PANEL, 4, lambda k: k == look['panel'], lambda k: relook(panel=k))
        title('TEXT SIZE'); pick(SIZES, 4, lambda k: k == look['size'], lambda k: relook(size=k))
        names = {'Power bar': 'POWER', 'MILESTONES': 'TIERS', 'MAM': 'MAM', 'Hard Drives': 'DRIVES', 'ROUTES': 'ROUTE', 'POWER': 'WATT', 'FACTORY PLAN': 'PLAN', 'COUPONS': 'SINK', 'MAP': 'MAP', 'FLOW': 'FLOW', 'LAYOUT': 'PLOT', 'MY FACTORIES': 'SITES', 'MULTIPLAYER': 'FRIENDS', 'Bottom line': 'HINT'}
        title('THE MAP'); pick(('Realistic', 'As in the game'), 2, lambda k: chart['plain'] == (k != 'Realistic'), lambda k: (chart.update(plain=k != 'Realistic'), remember(), changed()))
        title('WHAT TO SHOW'); pick(names, 3, lambda k: names[k] not in look['hide'], lambda k: relook(hide=[x for x in look['hide'] if x != names[k]] + ([] if names[k] in look['hide'] else [names[k]])))
        title('KEYS')
        for w, text in (('hide', 'Show or hide'), ('open', 'Open'), ('close', 'Close'), ('next', 'Next stop')):
            f = row(3); tell(f, text); on = st8.get('choose') == w; on and tell(f, 'Press a key...', OR); small(f, key_name(cfg['keys'].get(w) or cfg.get('next') or 'F10'), lambda w=w: choose(w), 'main' if on else False, side='right', padx=(4, 0))
        tell(row(2), 'Click a key, then press the new one. Any key works, also with Ctrl, Alt or Shift. Esc stops.', DIM)
        if st8.get('key_note'): tell(row(2), st8['key_note'], OR)
        tell(row(2), 'Open or close works when Steam starts the tracker with the game.', DIM)
        title('POWER POP-UPS AND SOUNDS'); pop_switch()
        if 'POWER' in look['hide'] and not quiet: tell(row(2), 'Power warnings still pop up when something is wrong.', DIM)
        small(row(8), 'Reset the whole look', lambda: relook(theme='Night', own={}, size='Normal', panel='Medium', hide=['HINT']))
        languages(); title('ABOUT'); small(row(), 'Show the welcome page', lambda: go(tab='HELP')); tell(row(), f'Version {VERSION}'); renew_box(); small(row(4), 'Look for a new version', lambda: webbrowser.open(PAGE + '/releases')); small(row(2), 'Report a problem', lambda: webbrowser.open(PAGE + '/issues'))
        tell(row(2), 'Both open a page in your browser. The tracker itself only goes online for Play together and for updates, when you turn them on.', DIM)
        if os.path.exists(ERRORS): small(row(4), 'Copy the error report', lambda: copy_text(open(ERRORS, encoding='utf-8').read()[-8000:], 'errors')); tell(row(2), 'Something went wrong before. You can paste this report in the problem you write.', DIM)
        return set()

    def frost():                                  # see-through on: everything that is not a text or a button is simply not there
        want = glass.get()
        if st8['frost'] != (want, st8['shown']): st8['frost'] = (want, st8['shown']); r.attributes('-transparentcolor', BG if want else ''); r.attributes('-topmost', True)
        back.config(bg=BOX); st8['clear'] = PANEL[look['panel']]; back.attributes('-alpha', st8['clear']); back.attributes('-topmost', True)
        u.ShowWindow(hback, 4 if want and st8['shown'] else 0)

    def column(x, y, h):                          # green value of a 1 pixel wide strip of the screen
        g = ctypes.WinDLL('gdi32'); P = ctypes.c_void_p
        a, b = wintypes.POINT(x, y), wintypes.POINT(x, y + h)      # real pixels, for screens scaled to 125% and so on
        for p in (a, b): u.LogicalToPhysicalPointForPerMonitorDPI(wintypes.HWND(hwnd), ctypes.byref(p))
        x, y, h = a.x, a.y, b.y - a.y
        aware = u.SetThreadDpiAwarenessContext; aware.restype = P; aware.argtypes = [P]; was = aware(P(-4))
        for f in (u.GetDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject): f.restype = P
        dc = P(u.GetDC(None)); mem = P(g.CreateCompatibleDC(dc)); bmp = P(g.CreateCompatibleBitmap(dc, 1, h)); old = P(g.SelectObject(mem, bmp))
        try:
            if not g.BitBlt(mem, 0, 0, 1, h, dc, x, y, 0x00CC0020): return []
            buf = ctypes.create_string_buffer(h * 4); g.SelectObject(mem, old)
            info = struct.pack('<IiiHHIIiiII', 40, 1, -h, 1, 32, 0, 0, 0, 0, 0, 0)
            return list(buf.raw[1::4]) if g.GetDIBits(mem, bmp, 0, h, buf, info, 0) else []
        finally:
            g.SelectObject(mem, old); g.DeleteObject(bmp); g.DeleteDC(mem); u.ReleaseDC(None, dc)
            aware(P(was))

    def adapt():                                  # darker panel over bright things, as clear as was chosen over dark ones, so the text stays readable
        a = st8['clear'] or PANEL[look['panel']]; low = PANEL[look['panel']]; base = int(BOX[3:5], 16); w, h, x, y = st8['at']
        try: seen = sorted((v - base * a) / (1 - a) for v in column(x + 4, y + 8, h - 16) + column(x + w - 5, y + 8, h - 16))      # the empty edges: what is behind the panel there
        except Exception: seen = []
        if not seen: return
        g = min(255, seen[int(len(seen) * .8)]); want = max(low, min(.75, 1 - 85 / g)) if g > 85 else low
        a += (want - a) * .5; a = want if abs(want - a) < .01 else a      # glide
        if a != st8['clear']: st8['clear'] = a; u.SetLayeredWindowAttributes(wintypes.HWND(hback), 0, round(a * 255), 2)

    def show(seconds=None):                       # None = stay until hidden
        st8['until'] = time.time() + seconds if seconds else None
        if not st8['shown']: place()
        st8['shown'] = True
        st8['shown'] = True; frost(); u.ShowWindow(hwnd, 4)             # show, but leave the game focused
        fit()

    def hide():
        hint_off(); st8['shown'] = False; ear_next(); news.grid_forget(); u.ShowWindow(hwnd, 0); u.ShowWindow(hback, 0)

    def planned():                                # all that is planned in this world, every world keeps its own
        return {'factory': making, 'todo': todo, 'adds': adds, 'ores': ores, 'nodes': node_n, 'picks': picks, 'want': trip['want'], 'loops': loops, 'shards': shards[0], 'zero': bool(st8.get('zero')), 'gen': st8.get('gen')}

    def remember():
        try: save_json(CFG, {'page': st8['page'], 'left': time.time(), 'double': dbl.get(), 'mini': st8['mini'], 'glass': glass.get(), 'picks': picks, 'trip': {k: v for k, v in trip.items() if k != 'route'}, 'worlds': {**worlds, **({st8['world']: {'route': trip['route'], 'routes': routes, 'plan': planned()}} if st8['world'] else {})}, 'goal': cfg.get('goal', 'Balanced'), 'spot': spot, 'place': cfg.get('place'), 'wide': (st8.get('slim') or (WIDE,))[0], 'tall': TALL, 'high': (st8.get('slim') or (0, HIGH))[1], 'adds': adds, 'quiet': quiet, 'motors': MOTORS, 'factory': making, 'ores': ores, 'nodes': node_n, 'shards': shards[0], 'loops': loops, 'hotkeys': cfg['keys'], 'sinks': sinks, 'board': board, 'flow': drawing, 'sites': sites, 'plot': ground, 'share': together.on, 'renew': newer.on, 'next': cfg.get('next'), 'lang': lang.now, **({'auto': cfg['auto']} if 'auto' in cfg else {}), 'look': look, 'map': {**chart, **({'wide': WIDE, 'high': HIGH} if st8.get('slim') else {})}})
        except OSError: pass

    def changed():                                # another page or plan: new list, no announcements
        if st8['data']: st8['done'] = draw(*st8['data'])
        if st8['shown']: st8['until'] = None      # in use, so do not hide it by itself
        remember()

    def go(page=None, tab=None):
        st8['menu'] = False; st8['picked'] = True; st8['asked'] = None; ask_end()
        if tab: st8['tab'] = tab; page = cfg.get(tab) or (tabs[tab][0])
        if page != st8['page']: totals.clear()
        cfg[st8['tab']] = st8['page'] = page; st8['open'].clear(); box.yview_moveto(0); changed()

    def quit_():
        remember(); r.destroy()
        if st8['proc']: st8['proc'].kill()

    def flip(e=None):                             # small strip <-> full window
        st8['mini'] = not st8['mini']; changed()

    tops, keys = {}, {}
    def shown_keys(): h = cfg['keys']['hide']; keys.update(hide=key_name(h), size='' if key_code(h)[0] & 4 else 'Shift+' + key_name(h))
    shown_keys()
    for i, (t, cmd) in enumerate((('Friends', lambda: (st8.update(mini=False), go(tab='FRIENDS' if st8['tab'] != 'FRIENDS' else 'NOW'))), ('Look', lambda: (st8.update(mini=False), go(tab='LOOK' if st8['tab'] != 'LOOK' else 'NOW'))), ('Hide', hide), ('+', flip), ('Quit', quit_))):
        tops[t] = tk.Button(bar, text={'Hide': '\u2013', 'Quit': '\u2715', 'Look': '\u2699', 'Friends': '\U0001f465'}.get(t, t), command=cmd, cursor='hand2', bg=BTN, fg=DIM, activebackground=SEL, activeforeground=FG, relief='flat', bd=0, font=('Segoe UI Semibold', 9), padx=6, pady=2); tops[t].grid(row=0, column=2 + i, padx=(6, 0))
    r.bind_all('<MouseWheel>', lambda e: box.yview_scroll(-60 if e.delta > 0 else 60, 'units') if body.winfo_reqheight() > box.winfo_height() else None)
    slide = tk.Frame(box, bg='#4a4f63', cursor='hand2')                 # the scroll bar: shows where you are, can be dragged
    def moved(a, b):
        a, b = float(a), float(b)
        if b - a >= .999: slide.place_forget()
        else: slide.place(relx=1, x=-7, width=7, rely=a, relheight=b - a)
    box.configure(yscrollincrement=1, yscrollcommand=moved)
    slide.bind('<Button-1>', lambda e: setattr(slide, 'grab', (e.y_root, box.yview()[0])))
    slide.bind('<B1-Motion>', lambda e: box.yview_moveto(slide.grab[1] + (e.y_root - slide.grab[0]) / max(1, box.winfo_height())))
    strip.bind('<Button-1>', flip)

    card = tk.Frame(r, cursor='hand2'); card.columnconfigure(0, weight=1); dial = tk.Canvas(card, width=SMALL - 24, height=176, highlightthickness=0, bg='#0b0d12'); dial.grid(row=3, column=0, pady=(4, 0))      # the way to the next stop
    c_what, c_way, c_more = (tk.Label(card, anchor='w', justify='left', wraplength=SMALL - 24) for _ in range(3)); [w.grid(row=i, column=0, sticky='we') for i, w in enumerate((c_what, c_way, c_more))]; [w.bind('<Button-1>', flip) for w in (card, dial, c_what, c_way, c_more)]

    grips = [tk.Label(r, text=t, bg=BTN, fg=DIM, font=('Segoe UI', 8), cursor=k, padx=1, pady=0) for t, k in (('\u25e3', 'size_ne_sw'), ('\u25e2', 'size_nw_se'))]      # drag one to resize, there is one on each side
    drag = {}
    tip = tk.Toplevel(r, bg='#4a4f63'); tip.withdraw(); tip.overrideredirect(True); tip.attributes('-topmost', True)      # the small label when the mouse rests on a button
    said = tk.Label(tip, bg=BTN, fg=FG, font=('Segoe UI Semibold', 9), padx=8, pady=3, justify='left'); said.pack(padx=1, pady=1); tip.wait = tip.words = None

    def translated(w):                            # the texts that are not built with make()
        plain = w.configure; w.english = w.cget('text')
        turn = lambda t, font=None, room=None: flow(lang.tr(t), font or str(w.cget('font')), room if room is not None else int(str(w.cget('wraplength'))))
        def config(*a, **k):
            if 'text' in k: w.english = k['text']; k['text'] = turn(k['text'], k.get('font'), k.get('wraplength'))
            return plain(*a, **k)
        w.config = w.configure = config; w.again = lambda: plain(text=turn(w.english)); w.again()
    outside = [head, news, pwl, hint, said, sloop, see, c_what, c_way, c_more, *tops.values()]; [translated(w) for w in outside]

    def speak(code):                              # another language, right away
        lang.use(code, docs_path(), DATA); [w.again() for w in outside]; ask_end(); changed()

    def hint_off(e=None):
        if tip.wait: r.after_cancel(tip.wait); tip.wait = None
        tip.withdraw()

    def saved():                                  # how old the numbers are
        if not st8['time']: return 'Reading your newest save'
        m = int((time.time() - st8['time']) // 60)
        return 'Saved ' + ('just now' if m < 1 else f'{m} min ago' if m < 60 else f'{m // 60} h {m % 60} min ago') + time.strftime(', at %H:%M', time.localtime(st8['time']))

    def explain(w, words, own=False):             # words: something that gives the text of this moment. own: no waiting for the mouse, gives back what shows it
        def on():
            tip.wait = None; tip.words = words; said.config(text=words()); tip.update_idletasks(); tw, th = tip.winfo_reqwidth(), tip.winfo_reqheight()
            x, y = w.winfo_rootx(), w.winfo_rooty() + w.winfo_height() + 4; s = under(x + 5, y - 10)
            if s: x = max(s.left, min(x, s.right - tw)); y = y if y + th < s.bottom else w.winfo_rooty() - th - 4
            tip.geometry(f'+{x}+{y}'); h = u.GetParent(tip.winfo_id()) or tip.winfo_id()
            u.SetWindowLongPtrW(h, -20, u.GetWindowLongPtrW(h, -20) | 0x08000000 | 0xA0)      # never takes focus or clicks
            tip.deiconify(); u.SetWindowLongPtrW(h, -8, hwnd); u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x13)      # belongs to the tracker, so it stays in front of it until the mouse leaves
        def wait_(e=None): hint_off(); tip.words = words; tip.wait = r.after(100 if own else 350, on)
        if own: w.bind('<Button-1>', hint_off, add='+'); return wait_
        w.bind('<Enter>', wait_, add='+'); w.bind('<Leave>', hint_off, add='+'); w.bind('<Button-1>', hint_off, add='+')
    key = lambda text, k: text + (f'   [{keys[k]}]' if keys[k] else '')
    def close_text():                             # with the keys, when the helper that listens to them is there
        h = k32.OpenMutexW(0x100000, False, 'PioneerTrackerWatcher' + os.environ.get('TRACKER_TEST', '')); k = {a: key_name(b) for a, b in cfg['keys'].items()}
        if not h: return 'Close it'
        k32.CloseHandle(h); return f'Close it [{k["close"]}]. {k["open"]} opens it again.'

    explain(tops['Hide'], lambda: key('Minimize, the same key brings it back', 'hide')); explain(tops['+'], lambda: key('Open the full window' if st8['mini'] else 'Shrink to a small strip', 'size'))
    explain(tops['Friends'], lambda: 'Play together'); explain(tops['Look'], lambda: 'Colours, text size, language, keys and what to show'); explain(tops['Quit'], close_text); explain(see, lambda: 'See the game through it, on or off'); [explain(g, lambda: 'Drag to resize, double click to fit the page') for g in grips]
    ago = explain(head, saved, own=True)

    def grab(e):
        drag.clear(); drag.update(x=e.x_root, y=e.y_root, left=st8['left'], top=st8['top'], wide=WIDE, high=st8['at'][1], on=False)

    def move(e):
        dx, dy = e.x_root - drag['x'], e.y_root - drag['y']
        if not drag['on'] and abs(dx) + abs(dy) < 6: return      # a shaky click is not a drag
        s = under(e.x_root, e.y_root); drag['on'] = True
        if not s: return
        w, h = st8['at'][:2]; left, top = drag['left'] + dx, drag['top'] + dy
        if abs(left - s.left) < 15: left = s.left                # sticks to the edges
        if abs(left + w - s.right) < 15: left = s.right - w
        if abs(top - s.top) < 15: top = s.top
        st8['left'], st8['top'] = left, max(s.top, min(s.bottom - 40, top)); st8['pin'] = left + w if left + w / 2 > (s.left + s.right) / 2 else None; cfg['place'] = [left, st8['top'], st8['pin']]; st8['until'] = None; fit()

    def corner(e):                                # double click: back to the corner
        if any(side_of(e)): return own_height(e)  # on an edge: as tall as the page needs
        cfg['place'] = None; drag.clear(); s = under(e.x_root, e.y_root)
        st8['pin'] = None
        g = game_corner()
        if g and s and s.left <= g[0] < s.right: st8['left'], st8['top'] = g
        elif s: st8['left'], st8['top'] = s.left, s.top
        fit(); remember()

    def size(e):
        drag['to'] = (e.x_root, e.y_root)
        if not drag.get('wait'): drag['wait'] = r.after(12, resize)      # not more often than it can draw

    def resize():                                 # while dragging only the frame is stretched, that does not flicker; the page is laid out again when the mouse lets go
        nonlocal WIDE, HIGH
        if drag.get('wait'): r.after_cancel(drag['wait'])
        drag['wait'] = None; x, y = drag['to']; s = under(st8['left'] + 40, st8['top'] + 15); rest = drag['rest']; st8['live'] = True
        most = (s.bottom - st8['top'] if drag['up'] >= 0 else drag['floor'] - s.top) - rest if s else 1000; side = (s.right - st8['left'] if drag['way'] >= 0 else drag['edge'] - s.left) - 30 if s else 900
        if drag['way']: st8['pin'] = None if drag['way'] > 0 else drag['edge']      # the other side does not move
        if drag['up'] < 0: st8['floor'] = drag['floor']
        WIDE = int(max(340, min(900, side, drag['wide'] + (x - drag['x']) * drag['way'])))
        if drag['up']: HIGH = int(max(rest + 40, min(rest + most, drag['high'] + (y - drag['y']) * drag['up'])))
        w, h = WIDE + drag['extra'], HIGH if drag['up'] else drag['high']
        if st8['pin'] is not None: st8['left'] = st8['pin'] - w
        if st8['floor'] is not None: st8['top'] = st8['floor'] - h
        g = (w, h, st8['left'], st8['top'])
        if g == st8['at']: return
        st8['at'] = g; r.columnconfigure(0, minsize=WIDE); box.config(width=WIDE); (st8['atlas'].c if st8.get('slim') else box).config(width=WIDE - 4 if st8.get('slim') else WIDE, height=h - rest);
        both = u.BeginDeferWindowPos(2)           # text and panel move in the same instant
        for h_ in (hwnd, hback): both = both and u.DeferWindowPos(both, h_, None, g[2], g[3], w, h, 0x0214)
        if both: u.EndDeferWindowPos(both)
        r.update_idletasks()
    def free(e):                                  # an empty part, not a button or something else to click
        return not isinstance(e.widget, str) and e.widget.winfo_toplevel() is r and e.widget not in (slide, *grips) and not isinstance(e.widget, tk.Button) and (e.widget in (r, head) or not e.widget.bind('<Button-1>'))
    r.bind('<Button-1>', lambda e: press_(e, lambda e: grab(e) if free(e) else e.widget in (slide, *grips) or drag.clear()))
    r.bind('<B1-Motion>', lambda e: pull(e, lambda e: move(e) if drag and 'x' in drag and free(e) else None)); r.bind('<ButtonRelease-1>', lambda e: drop(e)); r.bind('<Motion>', lambda e: point(e)); back.bind('<Motion>', lambda e: point(e)); r.bind('<Double-Button-1>', lambda e: corner(e) if free(e) else None)
    back.bind('<Button-1>', lambda e: press_(e, grab)); back.bind('<B1-Motion>', lambda e: pull(e, lambda e: 'x' in drag and move(e))); back.bind('<ButtonRelease-1>', lambda e: drop(e)); back.bind('<Double-Button-1>', corner)
    def hold(e, way, up=1): grab(e); drag.update(way=way, up=up, rest=st8['at'][1] - (st8['atlas'].c if st8.get('slim') else box).winfo_height(), extra=st8['at'][0] - WIDE, edge=st8['at'][2] + st8['at'][0], floor=st8['at'][3] + st8['at'][1])
    def side_of(e):                               # which edge the mouse is on: (-1 left, 1 right, 0 none), (-1 top, 1 bottom, 0 none)
        w, h, l, t = st8['at'] or (0, 0, 0, 0); x, y = e.x_root - l, e.y_root - t
        if st8['mini'] or not (0 <= x < w and 0 <= y < h) or isinstance(e.widget, str): return 0, 0
        return (-1 if x < 8 else 1 if x >= w - 8 else 0), (-1 if y < 6 else 1 if y >= h - 8 else 0)
    ARROWS = {(0, 0): '', (1, 0): 'size_we', (-1, 0): 'size_we', (0, 1): 'size_ns', (0, -1): 'size_ns', (1, 1): 'size_nw_se', (-1, -1): 'size_nw_se', (1, -1): 'size_ne_sw', (-1, 1): 'size_ne_sw'}
    def point(e):                                 # the resize arrow on the edges, like on any window
        k = ARROWS[side_of(e)]
        for w in (r, back):
            if str(w.cget('cursor')) != k: w.config(cursor=k)
    def press_(e, other):
        way, up = side_of(e)
        if (way or up) and e.widget not in grips: hold(e, way, up); drag['side'] = True
        else: other(e)
    def pull(e, other): size(e) if drag.get('side') else other(e)
    def drop(e): let_go(e) if drag.get('side') else drag.get('on') and remember()
    def let_go(e):
        if drag.get('wait'): resize()
        if st8['live']: st8['live'] = False; box.itemconfig(inner, width=WIDE - 12); changed()
        l, t, w = st8['at'][2], st8['at'][3], st8['at'][0]; m = under(l + w // 2, t + 15) or under(l + 40, t + 15)
        st8['floor'] = None
        if m and 'to' in drag: st8['pin'] = l + w if l + w / 2 > (m.left + m.right) / 2 else None; cfg['place'] = [l, t, st8['pin']]; remember()
        return 'break'
    def own_height(e):
        nonlocal HIGH
        HIGH = None; drag.clear(); changed()
    for g_, way in zip(grips, (-1, 1)):
        g_.bind('<Double-Button-1>', own_height); g_.bind('<Button-1>', lambda e, way=way: hold(e, way)); g_.bind('<B1-Motion>', size); g_.bind('<ButtonRelease-1>', let_go)

    hwnd = hback = 0; paint()

    def work(p, key):
        try: st8['new'] = (key, *read(p))
        except Exception:                         # half-written save: tried again on the next tick
            if time.time() - key[1] > 60: BAD.add(key[:2]); log_error(*sys.exc_info())      # not half-written: go on with the one before it, or say that there is none
        st8['busy'] = False

    PLAIN = {tk.Label: {'padx': 1, 'wraplength': 0, 'width': 0, 'anchor': 'center', 'justify': 'center', 'cursor': ''}, tk.Button: {'anchor': 'center', 'justify': 'center', 'wraplength': 0, 'padx': 1, 'pady': 1, 'relief': 'flat', 'bd': 0, 'cursor': 'hand2'}, tk.Frame: {}}

    def start(p): p._i = 0; p._n = 0

    def make(cls, p, kind='', do=None, **o):      # the next widget in p: the one from last time if it fits, changed only where needed
        kids = p.__dict__.setdefault('_kids', []); i = p._i; p._i += 1; o = {'bg': BG, **PLAIN[cls], **o}
        if 'font' in o: o['font'] = Z(o['font'])
        if 'text' in o: o['text'] = re.sub(r'(?<=\d) (?=\S)', '\u00a0', lang.tr(o['text'])) if o.pop('glue', 0) else lang.tr(o['text'])      # glue: a number stays on the line of its name
        if 'text' in o: said_ = o['text']; o['text'] = flow(said_, o.get('font', 'TkDefaultFont'), o.get('wraplength', 0))
        if cls is tk.Button: o['activebackground'], o['activeforeground'] = o['bg'], o['fg']
        if i < len(kids) and (kids[i]._cls, kids[i]._kind) == (cls, kind):
            w = kids[i]; new = {a: b for a, b in o.items() if w._o.get(a) != b}
            if new: w.config(**new); w._o.update(new)
        else:
            for x in kids[i:]: x.destroy()
            del kids[i:]
            w = cls(p, **o); w._o, w._cls, w._kind, w._at = o, cls, kind, None; kids.append(w)
            if cls is tk.Button: w.config(command=lambda: w._do())
            if cls is tk.Label: w.bind('<Button-1>', lambda e: w._do and w._do())
        w._do = do
        if 'text' in o: w._said = said_
        if cls is tk.Frame: start(w)
        return w

    def put(w, how, **o):
        o = {**({'side': 'top', 'fill': 'none', 'expand': False, 'padx': 0, 'pady': 0} if how == 'pack' else {'row': 0, 'column': 0, 'columnspan': 1, 'sticky': '', 'padx': 0, 'pady': 0}), **o}
        if w._at != (how, o): getattr(w, how)(**o); w._at = (how, o)
        return w

    def columns(f, n):
        old = f.__dict__.get('_c', 0)
        if old != n:
            for i in range(max(old, n)): f.columnconfigure(i, weight=int(i < n), uniform='x' if i < n else '')
            f._c = n

    def end(p):                                   # drop what this page does not need
        kids = p.__dict__.setdefault('_kids', [])
        for x in kids[p._i:]: x.destroy()
        del kids[p._i:]
        for x in kids:
            if x._cls is tk.Frame: end(x)

    def fix_box(c):                               # how to get the power safe again: the best way for this player, the others after a click
        l = c.fix; on = st8['fix']; wrap = WIDE - 24
        def say(text, col, bold=False, **k): put(make(tk.Label, nav, text=text, fg=col, font=('Segoe UI Semibold', 10 if bold else 9), justify='left', anchor='w', wraplength=wrap), 'pack', fill='x', **k)
        def flip_(): st8['fix'] = not on; changed()
        put(make(tk.Button, nav, do=flip_, text=('\u25be  ' if on else '\u25b8  ') + 'FIX: ' + l[0][1], bg=SEL if on else BTN, fg=OR, font=('Segoe UI', 10, 'bold'), pady=4, padx=8, anchor='w', justify='left', wraplength=WIDE - 30), 'pack', fill='x', pady=(0, 4))
        if not on: return
        self_ = lasting(l)
        for i, (kind, text, why, miss) in enumerate(l):
            if i == self_: say('Or something that runs by itself:', OR, True, pady=(4, 0))
            say(('BEST FOR YOU:  ' if not i else '' if i == self_ else 'And then:  ' if i == 1 and l[0][0] == 'use' and 'short' in l[0][2] else 'Or:  ') + text, OK if not i else FG, True)
            say(why + ('  Still to make: ' + ', '.join(f'{math.ceil(n):,} {costs["names"].get(k, k)}' for k, n in miss.items()) + '.' if miss else ('  Building is free in this world.' if getattr(c, 'free', False) else '  You have all the parts.') if kind not in ('slow', 'use') else ''), DIM, pady=(0, 3))
        for x in locked_power(unlocked(c)): say(f'Later: {x}.', '#8ab8ea')
        where = next((k for x in l for f, k in PLACES.items() if x[0] == f), None)      # for the first one in the list
        if where and 'ROUTE' not in look['hide']: put(make(tk.Button, nav, do=lambda: (spot.update(kind=where), st8.update(tab='ROUTE', fix=False), go('Spots')), text='BEST PLACE TO BUILD IT', bg=BTN, fg=OR, font=('Segoe UI Semibold', 10), pady=2), 'pack', fill='x', pady=(2, 4))
        say(('Then pull the lever at a generator or power pole to switch the power back on.' if c.trip else 'Counted for all machines running at the same time.') + '  First what you can do now, with what you have. More under POWER.', DIM, pady=(0, 5))

    def home(): return next((h for h, x in HOMES.items() if st8['tab'] == h or st8['tab'] in x[2]), None)

    def draw_nav(c):                              # four tabs, always in the same place; on a page behind one of them a way back, and its own choices
        start(nav)
        def button(where, text, on, cmd, row, col, big, done=False, across=1):
            bg, fg = (SEL, OR) if on else (BTN, OK if done else DIM)
            put(make(tk.Button, where, do=cmd, text=text, bg=bg, fg=fg, font=('Segoe UI', 11 if big else 10, 'bold'), pady=4 if big else 2), 'grid', row=row, column=col, columnspan=across, sticky='we', padx=1, pady=1)
        top = put(make(tk.Frame, nav), 'pack', fill='x'); columns(top, len(HOMES)); here_ = home()
        for i, h in enumerate(HOMES):
            on = h == here_; put(make(tk.Button, top, do=lambda h=h: go(tab=h), text='RIGHT NOW' if h == 'NOW' and lang.now != 'en' else HOME_NAMES[h], bg=SEL if on else BTN, fg=OR if on else DIM, font=('Segoe UI', 9, 'bold'), pady=6), 'grid', column=i, sticky='we', padx=1)
        tab = st8['tab']
        if c.fix and tab in ('NOW', 'WATT') and not (st8['asked'] or st8['asking']): put(make(tk.Frame, nav, height=6), 'pack', fill='x'); fix_box(c)
        if tab in HOMES or st8['asked'] or st8['asking']: return end(nav)
        f = put(make(tk.Frame, nav), 'pack', fill='x', pady=(6, 0)); back_ = here_ or 'NOW'
        put(make(tk.Button, f, do=lambda: go(tab=back_), text='\u2039', bg=BTN, fg=FG, font=('Segoe UI', 11, 'bold'), padx=9, pady=0), 'pack', side='left'); put(make(tk.Label, f, text='Best place to build' if st8['page'] == 'Spots' else TAB_NAMES.get(tab, tab), fg=FG, font=('Segoe UI', 11, 'bold')), 'pack', side='left', padx=(8, 0))
        if tab in dict(PLANNER):
            l = [x for x in PLANNER if x[0] not in look['hide'] and (making or x[0] not in ('MINE', 'GENS') or x[0] == tab)]; sub = put(make(tk.Frame, nav), 'pack', fill='x', pady=(4, 0)); n = 3 if len(l) > 4 else len(l); columns(sub, n)
            for i, (t, text) in enumerate(l): button(sub, text, t == tab, lambda t=t: go(tab=t), i // n, i % n, False)
        if len(tabs[tab]) < 2 or st8['page'] == 'Spots': return end(nav)
        l = [p for p in tabs[tab] if p != 'Spots']; across = 3 if tab == 'MAM' else 5 if tab == 'TIERS' else len(l); sub = put(make(tk.Frame, nav), 'pack', fill='x', pady=(4, 0)); columns(sub, across)
        for i, p in enumerate(l):
            fin = tab not in ('ROUTE', 'DRIVES', 'SINK') and not groups_on(p, c, costs)[0]
            button(sub, ({'Pick': 'New route', 'Stops': 'My route', 'Waiting': f'Which to pick ({len(c.drives)})', 'Ranking': 'Best to find', 'Sink': 'SINK', 'Board': 'BUILD IT', 'Shop': 'SHOP'}.get(p) or (p if tab == 'MAM' else p.split()[1])) + (' \u2713' if fin else ''), p == st8['page'], lambda p=p: go(p), i // across, i % across, False, fin)
        end(nav)

    def line(name, have, need, depth=0, path=None, key=None):
        n = body._n; body._n += 1; rest = max(0, need - have)
        key = key or name; d = have - st8['prev'].get(key, have); st8['prev'][key] = have
        col = OK if not rest else FG if not depth else '#e6e9f5'; size = 10 if not depth else 9
        num = lambda v: f'{math.ceil(v):,}'; long = max(0, len(num(have) + num(need) + num(rest)) - 13)      # very big numbers take room from the name
        mark = '' if not path else ('\u25be ' if path in st8['open'] else '\u25b8 ')
        do = path and (lambda: (st8['open'].symmetric_difference_update({path}), r.after_idle(changed))); hand = 'hand2' if path else ''; semi = 'Segoe UI Semibold'
        for i, o in enumerate((dict(text='      ' * depth + mark + name, fg=col, font=(semi, size), anchor='w', justify='left', wraplength=int(WIDE - ((185 if lang.now == 'en' else 265) + 11 * long) * SIZES[look['size']]), cursor=hand, do=do),
                               dict(text=f'{num(have)} / {num(need)}', fg=FG, font=(semi, size), cursor=hand, do=do),
                               dict(text='done' if not rest else num(rest) + ' left', fg=LEFT if rest else col, font=('Segoe UI', size, 'bold'), cursor=hand, do=do),
                               dict(text=f'{d:+,}' if d else '', fg=OK if d > 0 else DIM, width=5 if d else 0, font=(semi, 9)))):
            put(make(tk.Label, body, **o), 'grid', row=n, column=i, sticky='w' if not i else 'e', padx=(0, 6) if i else 0)
        return not rest

    def title(text, col=None, size=9, do=None):
        col = col or OR                           # looked up now, the colours can change
        put(make(tk.Label, body, do=do, cursor='hand2' if do else '', text=text, fg=col, font=('Segoe UI', size, 'bold'), anchor='w', justify='left', wraplength=WIDE - 22), 'grid', row=body._n, columnspan=4, sticky='w', pady=(6, 0)); body._n += 1

    def picker(i):                                # under an open item: which recipe to count with
        l = st8['choices'].get(i)
        if not l: return
        now = picks.get(i) if any(x[0] == picks.get(i) for x in l) else ''; f = row(2); size = 0
        put(make(tk.Label, f, text='Made with:', fg=DIM, font=('Segoe UI Semibold', 9)), 'pack', side='left', padx=(12, 6))
        for k, name, _ in l:
            size += len(name) + 5
            if size > 34: f = row(2); size = len(name) + 5; put(make(tk.Label, f, text='', fg=DIM, font=('Segoe UI Semibold', 9), width=2), 'pack', side='left')
            def pick(k=k): picks.pop(i, None); k and picks.update({i: k}); r.after_idle(changed)
            small(f, name, pick, k == now)

    def item(c, i, have, need, path, depth=0):    # one cost line; click it to see what it is made of
        rest, rec = max(0, need - have), st8['recs'].get(i)
        parts = [x for x in rec[1] if path[0] != 'P2' or x[0] not in costs['raw']] if rec else []      # Phase 2 has ore and coal in its own list already
        can = rec if rest and depth < 4 and (parts or i in st8['choices']) else None
        ok = line(costs['names'].get(i) or i, have, need, depth, path if can else None, i)
        if can and path in st8['open']:
            picker(i)
            for k, q in parts: item(c, k, c[k], math.ceil(rest / rec[0]) * q, path + (k,), depth + 1)
        return ok

    def layout():
        mini = st8['mini']; w = SMALL if mini else WIDE
        tops['+'].config(text='\u2610' if mini else '\u2750')
        [x.grid_remove() if mini else x.grid() for x in (tops['Look'], tops['Friends'], see, asker)]; [tops[k].config(bg=SEL if st8['tab'] == t else BTN, fg=OR if st8['tab'] == t else DIM) for k, t in (('Look', 'LOOK'), ('Friends', 'FRIENDS'))]
        news.config(wraplength=w - 16, font=Z(('Segoe UI', 9 if mini else 10, 'bold'))); pwl.config(wraplength=w - 10, font=Z(('Segoe UI Semibold', 8 if mini else 9)), pady=1 if mini else 2)
        r.columnconfigure(0, minsize=w); [g.place_forget() if mini else g.place(relx=x, rely=1, anchor=a) for g, x, a in zip(grips, (0, 1), ('sw', 'se'))]
        on = glass.get(); bg, fg = (SEL, FG) if on else (BTN, DIM)
        see.config(bg=bg, fg=fg, activebackground=bg, activeforeground=fg)
        if st8.get('slim'): a = st8['atlas'].f; a.grid_remove() if mini else (box.grid(row=5), a.grid(row=4, column=0, sticky='we', pady=(2, 4)))
        for x in (nav, box, hint): x.grid_remove() if mini or x is hint and 'HINT' in look['hide'] else x.grid()
        pwl.grid_remove() if 'POWER' in look['hide'] and pwl.cget('bg') == GOOD or 'POWER' in look['hide'] and not mini and not news.winfo_manager() else pwl.grid()
        gap.grid_remove() if mini or 'HINT' not in look['hide'] else gap.grid(row=7, column=0); gap.config(bg=BG); start(strip)
        if not mini: end(strip); strip.grid_remove(); card.grid_remove(); return
        sloop.grid_remove()
        if st8['data'] and arrow(st8['data'][0]): end(strip); strip.grid_remove(); card.grid(row=3, column=0, sticky='we', pady=(2, 4)); return
        card.grid_remove(); strip.grid()
        rows = [(st8['title'] or (st8['page'] if st8['next'] else st8['page'] + ' is all done!'), None)] + st8['next'][:3]
        for n, (name, rest) in enumerate(rows):
            put(make(tk.Label, strip, do=flip, text=name, fg=OR if rest is None else FG, font=('Segoe UI', 9, 'bold') if rest is None else ('Segoe UI Semibold', 10), anchor='w'), 'grid', row=n, sticky='w')
            put(make(tk.Label, strip, do=flip, text='' if rest is None else rest if isinstance(rest, str) else f'{math.ceil(rest):,} left', fg=FG if isinstance(rest, str) else LEFT, font=('Segoe UI', 10, 'bold')), 'grid', row=n, column=1, sticky='e')
        end(strip)

    def finish(done, text):
        end(body); hint.config(text=text)
        r.update_idletasks(); show_ = st8['picked'] or bool(st8['resume'] and trip['route']); h = body.winfo_reqheight() if show_ else 0      # nothing picked yet: only the SECTION button
        box.itemconfig(inner, state='normal' if show_ else 'hidden')
        if not show_: sloop.grid_remove(); hint.config(text='Pick a section to start')
        box.config(height=min(h, TALL), scrollregion=(0, 0, WIDE, h)); layout()
        if st8.get('slim') and not st8['mini']: r.update_idletasks(); m = st8['atlas'].c; m.config(width=WIDE - 4, height=max(200, HIGH - r.winfo_reqheight() + m.winfo_reqheight()) if HIGH else int(WIDE * .72))
        elif HIGH and not st8['mini']:
            r.update_idletasks(); tall = max(40, HIGH - r.winfo_reqheight() + int(box.cget('height'))); box.config(height=tall, scrollregion=(0, 0, WIDE, max(h, tall)))
        fit()
        return done

    def row(pad=0, kind='pack'):
        f = put(make(tk.Frame, body, kind), 'grid', row=body._n, columnspan=4, sticky='we', pady=(pad, 0)); body._n += 1; return f

    def crowded(*said, room=0):                   # long words in some languages: these buttons do not fit next to each other
        w = tkfont.Font(font=('Segoe UI Semibold', 10)).measure; return room + sum(w(lang.tr(q)) + 18 for q in said) > WIDE - 24

    def small(where, text, cmd, on=False, **pack):
        bg, fg = (MAIN, '#ffffff') if on == 'main' else (SEL, FG) if on else (BTN, DIM)
        return put(make(tk.Button, where, do=cmd, text='\u2713 ' + text if on is True else text, bg=bg, fg=fg, font=('Segoe UI Semibold', 10), padx=6, pady=2), 'pack', **{'side': 'left', 'padx': (0, 4), **pack})

    def tell(where, text, fg=None, bold=False, **pack):
        fg = fg or FG; taken = sum(x.winfo_reqwidth() + 4 for x in getattr(where, '_kids', [])[:getattr(where, '_i', 0)] if x._cls is tk.Button) if pack.get('side') != 'right' else 0      # buttons that are in this row already
        w = put(make(tk.Label, where, text=text, fg=fg, font=('Segoe UI', 10, 'bold') if bold else ('Segoe UI Semibold', 10), anchor='w', justify='left', wraplength=max(90, WIDE - 22 - taken)), 'pack', **{'side': 'left', 'padx': (0, 6), **pack})
        if pack.get('side') == 'right' and where._kids[0]._cls is tk.Label:      # a long name wraps, so what stands on the right always fits
            n = where._kids[0]; room = WIDE - 28 - w.winfo_reqwidth()
            if n is not w and n.winfo_reqwidth() > room > 80: n._o.update(wraplength=room, text=flow(n._said, n._o['font'], room)); n.config(wraplength=room, text=n._o['text'])
        return w

    def step(k, way):                             # bigger or smaller amount; k None = the distance
        l = route.KM if k is None else route.STEPS[k in route.COLLECT]
        now = trip['km'] if k is None else trip['want'][k]
        way = 0 if not now and way > 0 else way; v = next((x for x in (l[:-1] if way > 0 else l[-2::-1]) if not now and way < 0 or (x > now if way > 0 else x < now)), 0 if way > 0 else l[0]) if way else 0      # from any number to the next round one, after the biggest comes no limit (0)
        if k is None: trip['km'] = v
        else: trip['want'][k] = v
        changed()

    def flick(what, k=None):
        if k and k in trip['want']: trip['want'].pop(k)
        elif k:                                   # starts with what you need now, or later, or all
            c = st8['data'][0]; i = next((a for a, b in costs['names'].items() if b == k), None); n = next((x for w in ('now', 'later') if (x := math.ceil(still_needed(c, costs, st8['recs'], w)[i] - c[i] - fresh_loot(c)[i])) > 0), 0) if i else 0; trip['want'][k] = min(n, left_on_map(c)[k])
        else: trip[what] = not trip[what]
        changed()

    def room(c, how=None):                        # what fits in the inventory: free slots, size of a stack, and space in stacks that are already there
        how = how or trip['space']
        if not c.pockets: return None
        ids = {v: k for k, v in costs['names'].items()}; ids['Crash Pod'] = 'HardDrive'; total, used = c.pockets; size = {l[0]: costs['stack'].get(ids.get(l[0]), 1) for l in LOOT}
        if how == 'empty': return {'free': total - 1, 'size': size, 'part': {}}
        part = {k: sum(max(0, n - q) for i, q in used if i == ids.get(k)) for k, n in size.items()}
        return {'free': max(0, total - len(used)), 'size': size, 'part': {k: v for k, v in part.items() if v}}

    def left_on_map(c):
        left = Counter()
        for l in LOOT:
            if l[3] not in c.taken: left[l[0]] += l[1]
        return left

    def aim(c):                                   # what the route is for: what is picked, or else what helps most now
        if trip['want'] or st8.get('zero'): return trip['want']
        new = fresh_loot(c); ids = {v: k for k, v in costs['names'].items()}; need = still_needed(c, costs, st8['recs'], 'now'); left = left_on_map(c)
        return suggest({k: need[ids.get(k)] for k in left}, {k: c[ids.get(k)] + new[ids.get(k)] for k in left}, left, {k: costs['points'].get(ids.get(k), 0) for k in left})

    def climbs(c):                                # how much a metre straight up counts for: nothing much with a jetpack, some with ramps, a lot without
        return 1 if c.fly else 3 if trip['build'] and ramps(c) else 12

    def ramps(c): return any(k in unlocked(c) for k in ('Recipe_Ramp_8x4_01_C', 'Recipe_Ramp_Concrete_8x4_C'))

    def ask_route(c, want, me, km, space, taken, home=None):
        return json.dumps({'taken': list(taken), 'me': me, 'want': want, 'km': km, 'back': trip['back'], 'nogas': trip['nogas'], 'norad': trip['norad'], 'foes': trip['foes'], 'room': space, 'home': home, 'climb': climbs(c), 'worth': True, 'grab': trip['grab']}).encode()

    def think(c):                                 # work out the route in the background
        want = aim(c); ask = json.dumps([want] + [trip[x] for x in ('km', 'back', 'nogas', 'norad', 'foes', 'space', 'grab', 'build')]) + str(st8['key']) + str(sorted(ticked()))
        if st8['calc'] == ask or not want or not c.me: return
        st8['calc'] = ask
        if st8['proc']: st8['proc'].kill()        # not needed any more
        ask_for = ask_route(c, want, list(here(c)), trip['km'], room(c), c.taken)
        def go_on():
            time.sleep(.25)                       # several quick clicks: only the last one counts
            if st8['calc'] != ask: return
            try:
                p = subprocess.Popen(ME + ['--route'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08004000)
                st8['proc'] = p; a, full, gas, near = json.loads(p.communicate(ask_for)[0])
                st8['ready'] = (ask, a, full or a, gas, near)
            except Exception as e:
                if st8['calc'] == ask: st8['ready'] = (ask, None, None, 0, repr(e))
        threading.Thread(target=go_on, daemon=True).start()

    def start_route():
        a = st8['plan'][1]; c = st8['data'][0]; want = aim(c); last = (trip['route'] or {}).get('at'); pause(); st8['resume'] = False
        trip['route'] = {'start': time.time(), 'stops': [{'pos': x['pos'], 'items': [list(i[:3]) for i in x['items']]} for x in a['stops']], 'got': [], 'back': trip['back'], 'want': dict(want), 'base': looted(c, want), 'home': list(c.me), 'km': trip['km'], 'walked': 0, 'free': room(c, 'now') and room(c, 'now')['free'], 'saw': st8['time'], 'was': list(c.me), 'full': bool(room(c, 'now') and trip['space'] == 'empty' and a.get('slots') and room(c, 'now')['free'] < a['slots'])}
        if isinstance(last, list) and len(last) == 4 and last[3] > (st8['time'] or 0): trip['route']['at'] = last      # still from the last stop of the route before
        go('Stops')

    def looted(c, kinds): n = Counter(); [n.update({l[0]: l[1]}) for l in LOOT if l[0] in kinds and l[3] in c.taken]; return {k: n[k] for k in kinds}

    def still_want(c, t):                         # what the route is still for, after what was picked up since it started
        now = looted(c, t['want']); left = left_on_map(c); return {k: a and a - max(0, now[k] - t['base'].get(k, 0)) for k, a in t['want'].items() if left[k] and (not a or a > now[k] - t['base'].get(k, 0))}

    def goes_on(c, t):                             # is there something to go for after the stops on the list?
        return not t.get('over') and still_want(c, t)

    def storage(c):                               # the closest place to empty your pockets
        l = [p for n, p in getattr(c, 'where', {}).items() if re.match(r'Build_(StorageContainer|StoragePlayer|CentralStorage|TradingPost)', n)]; return min(l, key=lambda p: math.dist(p, c.me)) if l and c.me else None

    def replan(c, by=False):                      # after every save: does the route still fit your pockets and the place where you are? by: you asked for it
        t = trip['route']; space = room(c, 'now')
        if not t or t.get('ended') or t.get('over') or not isinstance(t.get('want'), dict) or not c.me or not space or not by and t.get('planned') == st8['time']: return
        free, before = space['free'], t.get('free'); gone = by or before is not None and free - before >= 6; t['planned'], t['free'], t['why'] = st8['time'], free, None
        if gone: t['walked'], t['emptied'] = 0, True
        want, old = still_want(c, t), route_left(c); bag = Counter(); roomy = room(c, 'empty')['free']
        for _, x in old:
            for q in x['items']: bag[q[0]] += q[1]
        need = route.slots(bag, space)
        if not want: t['got'] = list(range(len(t['stops']))); t['full'] = False; return
        if free < 2: t['full'] = True; return
        if t.get('full') and not gone and min(need, roomy // 2) > free: return      # still on the way to empty them
        if old:                                   # stops never go away because of your pockets: only the order can change, and the page says where to empty them
            t['emptied'] = False
            t['full'] = False if by else free < route.slots(route.got([old[0][1]], {q[0] for q in old[0][1]['items']}), space) <= roomy
            return shorter(c, t, old, by)
        done_ = {q[2] for i in t['got'] if i < len(t['stops']) for q in t['stops'][i]['items']}      # every stop is done and there is more to get: the next part
        new = {costs['names'][i]: n for i, n in fresh_loot(c).items()}; free = max(0, free - route.slots(new, space)) if new else free; space = {**space, 'free': free, 'part': {} if new else space['part']}      # the save does not know yet what you just picked up
        if free < 2: t['full'] = True; return
        me = list(here(c)); walked = t.get('walked', 0) + math.dist(c.me, me); mark_ = (st8['world'], t['start'], st8['time']); st8['part'] = mark_
        asks = [ask_route(c, want, me, max(1, t['km'] - walked / 1000) if t.get('km') else 0, space, c.taken | done_, t.get('home'))]
        if not t.get('emptied') and roomy - free > 5: asks.append(ask_route(c, want, list(storage(c) or t.get('home') or me), t.get('km') or 0, room(c, 'empty'), c.taken | done_, t.get('home')))      # nothing now: would it help to empty your pockets?
        def go_on():
            try:
                for n, q in enumerate(asks):
                    p = subprocess.Popen(ME + ['--route'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08004000); a = json.loads(p.communicate(q)[0])[0]
                    if a['stops']: break
            except Exception as e: log_error(type(e), e); return
            st8['fresh'] = (mark_, a, n > 0)
        threading.Thread(target=go_on, daemon=True).start()

    def shorter(c, t, old, by):                   # the stops that are left in a better order from where you are, if that saves a lot of way
        mine_ = isinstance(t.get('to'), list) and t['to'][1] == 'you'; first, rest = old[:mine_], old[mine_:]; start = first[0][1]['pos'] if first else c.me      # the one you chose stays the first
        new = first + route.tidy(start, [{'pos': x['pos'], 'n': (i, x)} for i, x in rest], t['back'], t.get('home'), climbs(c)) if rest else old; new = [x['n'] if isinstance(x, dict) else x for x in new]
        far = lambda l: route.tour_len(c.me, [x for _, x in l], t['back'], t.get('home'), climbs(c))
        if [i for i, _ in new] == [i for i, _ in old] or far(new) > (.999 if by else .85) * far(old): return
        left = [i for i, _ in new]; gone_ = [i for i in range(len(t['stops'])) if i not in set(left)]; t['got'] = [n for n, i in enumerate(gone_ + left) if i in t['got']]; t['stops'] = [t['stops'][i] for i in gone_ + left]
        t['why'] = 'This way is shorter from where you are.'
        if not mine_: t['to'] = None
        if st8.get('armed'): map_copy(c)

    def new_plan(c):                              # the next part is there
        (mark_, a, later), st8['fresh'] = st8['fresh'], None; t = trip['route']      # later: only with empty pockets
        if not t or mark_ != st8.get('part') or mark_[:2] != (st8['world'], t['start']) or route_left(c): return
        if a['stops'] and later: t['full'] = True; return
        if not a['stops']: t.update(over=True, full=False); return      # nothing left in reach: the route is done
        t['stops'] += [{'pos': x['pos'], 'items': [list(q[:3]) for q in x['items']]} for x in a['stops']]; t.update(full=False, emptied=False, to=None, why='The next part, from where you are.')
        if st8.get('armed'): map_copy(c)

    def pad_(k): st8['pad'] = None if st8.get('pad') == k else k; st8['typed'] = ''; changed()

    def pad_of(k):                                # number buttons: the tracker never takes the keyboard away from the game
        if st8.get('pad') != k: return
        def press(t):
            now = st8.get('typed') or ''; st8['typed'] = now[:-1] if t == '\u232b' else (now + t).lstrip('0')[:3 if k == 'km' else 6 if k == ('goal', '') else 5]; n = int(st8['typed'] or 0); trip.update(km=n) if k == 'km' else (sinks.update({k[1]: n or 1}) if k[0] == 'sink' else board.update(goal=n) if k[0] == 'goal' else board[k[0]].update({k[1]: n or 1})) if isinstance(k, tuple) else trip['want'].update({k: n}); changed()
        f = row(2, 'grid'); columns(f, 6)
        for n, t in enumerate(('1', '2', '3', '4', '5', '\u232b', '6', '7', '8', '9', '0', 'OK')): put(make(tk.Button, f, do=(lambda: pad_(k)) if t == 'OK' else lambda t=t: press(t), text=t, bg=MAIN if t == 'OK' else BTN, fg='#ffffff' if t == 'OK' else FG, font=('Segoe UI', 11, 'bold'), pady=3), 'grid', row=n // 6, column=n % 6, sticky='we', padx=1, pady=1)

    def high_words(c, up):                        # what it takes to get up there
        n = math.ceil(sum(up) / 4) * 5; tell(row(), f"High spots: {len(up)}, {sum(up):.0f} m up in all" + ('.' if c.fly or not (trip['build'] and ramps(c)) else f". Ramps take about {n:,} Concrete, you have {c['Cement']:,}"), FG if c.fly or c['Cement'] >= n else HOT)

    def pick_page(c):
        st8['title'] = 'Open to pick your loot'; think(c)
        if unfold(('pick', 'how'), 'MAX TRIP: ' + (f"{trip['km']} km" if trip['km'] else 'No limit')):
            f = row(4); tell(f, 'MAX TRIP', OR, True); small(f, '\u2212', lambda: step(None, -1)); small(f, f"{trip['km']} km" if trip['km'] else 'No limit', lambda: pad_('km'), int(st8.get('pad') == 'km')); small(f, '+', lambda: step(None, 1)); pad_of('km')
            small(f, 'And back', lambda: flick('back'), trip['back'], side='right', padx=(4, 0))
            f = row(3); small(f, 'Skip gas', lambda: flick('nogas'), trip['nogas']); small(f, 'Skip uranium', lambda: flick('norad'), trip['norad'])
            small(f, route.FOES[trip['foes']], lambda: (trip.update(foes=(trip['foes'] - 1) % 4), changed()), trip['foes'] < 3)
            if c.pockets:
                free = c.pockets[0] - len(c.pockets[1]); f = row(3); tell(f, 'POCKETS', OR, True)
                small(f, {'now': f"{free} free slot{'s' * (free != 1)} now" if free else 'No free slots', 'empty': f'I empty them first ({c.pockets[0]})'}[trip['space']], lambda: (trip.update(space={'now': 'empty', 'empty': 'now'}[trip['space']]), changed()), True)
                if c.mates: small(row(3) if crowded('POCKETS', f'I empty them first ({c.pockets[0]})', 'Our bags together') else f, 'Our bags together', lambda: (trip.update(both=not trip.get('both')), changed()), bool(trip.get('both')))
            f = row(3); small(f, 'Take all at a stop', lambda: flick('grab'), trip['grab'])
            if c.fly: tell(f, 'You have a jetpack', DIM)
            elif ramps(c): small(row(3) if crowded('Take all at a stop', 'Ramps for high spots') else f, 'Ramps for high spots', lambda: flick('build'), trip['build'])
            else: tell(f, 'High spots come last', DIM)
        left, want = left_on_map(c), aim(c); ids_ = {v: k for k, v in costs['names'].items()}; short_, later_ = (still_needed(c, costs, st8['recs'], w) for w in ('now', 'later')) if trip['want'] else ({}, {})
        for k, a in trip['want'].items():
            f = row(3); small(f, '\u2715', lambda k=k: flick(None, k)); tell(f, k)
            small(f, '+', lambda k=k: step(k, 1), side='right', padx=(4, 0)); small(f, f'{a:,}' if a else 'All', lambda k=k: pad_(k), int(st8.get('pad') == k), side='right', padx=(4, 0)); small(f, '\u2212', lambda k=k: step(k, -1), side='right'); pad_of(k)
            i = ids_.get(k); own_ = c[i] + fresh_loot(c)[i] if i else 0; now_, then_ = (max(0, math.ceil(x.get(i, 0) - own_)) for x in (short_, later_)); f = row()      # what the plan of the player asks for, next to what is there
            have_ = f'You have {own_:,}, ' + (f'you need {now_:,} more now' if now_ else f'{then_:,} more for later' if then_ else 'enough for now'); tell(f, have_, OK if now_ else '#8ab8ea' if then_ else DIM); good_ = min(now_ or then_, left[k])
            if good_ and good_ != a: small(row(2) if crowded(have_, f'Take {good_:,}') else f, f'Take {good_:,}', lambda k=k, n=good_: (trip['want'].update({k: n}), changed()), side='right', padx=(4, 0))
        if want and not trip['want'] and c.me:
            title('SUGGESTED FOR YOU', OR, 10); f = row(3); small(f, 'Change it', lambda: (trip.update(want=dict(want)), changed())); small(f, 'Start from zero', lambda: (st8.update(zero=True), changed()))
        elif (trip['want'] or st8.get('zero')) and c.me:
            if not trip['want']: tell(row(4), 'Pick what you want in the lists below.', OR, True)
            small(row(3), 'Back to the suggestion', lambda: (trip.update(want={}), st8.update(zero=False), changed()))
        p = st8['plan']
        if not c.me: title('Your position is not in this save', HOT, 10)
        elif want and (not p or p[0] != st8['calc']): title('WORKING IT OUT...', OR, 10)
        elif want and p[1] is None: title(f'That did not work: {p[4]}', HOT, 10)
        elif want:
            _, a, full, gas, near = p
            if a['stops']:
                title(f"{a['length'] / 1000:.1f} KM, {len(a['stops'])} STOP{'S' * (len(a['stops']) != 1)}", OK, 11)
                for k, g in a['goal'].items():
                    if not trip['want'] and not a['got'][k]: continue      # only suggested, and not on this trip
                    asked = want[k] or g; tell(row(), f"{k}: {a['got'][k]:,}" + (f' of {asked:,}' if a['got'][k] < asked else ''), OK if a['got'][k] >= asked else FG)
            elif a.get('slots') is not None and not room(c)['free']: title('NO FREE SLOTS', HOT, 11); tell(row(), 'Empty some slots, or click the POCKETS button.')
            elif near is not None: title('NOTHING IN REACH', HOT, 11); tell(row(), f"The nearest is {near / 1000:.1f} km away" + (', so there and back is twice that.' if trip['back'] else '.'))
            else: title('NONE LEFT TO FIND', HOT, 11)
            if a['stops'] and a.get('slots') is not None:
                tell(row(), f"ALL SLOTS FULL after the last stop ({a['slots']} used)" if a['slots'] >= room(c)['free'] else f"Takes {a['slots']} of your {room(c)['free']} free slots." + (' The next stop does not fit anymore.' if a.get('packed') else ''), OR if a.get('packed') else FG)
            if a['stops']: small(row(4), 'START THIS ROUTE', start_route, 'main', fill='x', expand=True, padx=0)
            if a['stops'] and unfold(('pick', 'more'), 'Show all'):
                up_ = [u for u in a.get('up') or () if u] if a['stops'] else []
                if up_: high_words(c, up_)
                if a.get('cut'): tell(row(), f"Left out, too far for little: {a['cut']}", DIM)
                if a['stops'] and a.get('packed') or a.get('cut'): tell(row(), 'What does not fit comes after that: empty your pockets and the route goes on.', DIM)
                for k, a2 in want.items():
                    if a2 > full['left'][k]: tell(row(), f"Only {full['left'][k]:,} {k} left to find on the whole map.", DIM)
                if full is not a and full['stops'] and trip['want']:
                    every = all(full['got'][k] >= g for k, g in full['goal'].items())
                    tell(row(), (f"To get it all: {full['length'] / 1000:.1f} km." if every else 'It does not all fit in your pockets, however far you go.' if full.get('packed') else f"More than {route.MOST} stops needed to get it all."), DIM)
                out = [f'{n} for {k}' for k, n in (gas or {}).items() if n]
                if out: tell(row(), 'Spots left out: ' + ', '.join(out) + '.', DIM)
                if trip['foes'] < 3 and set(want) - {'Mercer Sphere', 'Somersloop', 'Crash Pod'}: tell(row(), 'Monsters are only partly known around slugs and parts.', DIM)
        for name, l in (('COLLECT', route.COLLECT), ('PARTS ON THE GROUND', sorted(k for k in left if k not in route.COLLECT))):
            l = [k for k in l if left[k]]
            if not unfold(('pick', name), name + f' ({len(l)})'): continue
            for i in range(0, len(l), 2):
                f = row(2, 'grid'); columns(f, 2)
                for j, k in enumerate(l[i:i + 2]):
                    on = k in trip['want']; bg, fg = (SEL, OR) if on else (BTN, DIM)
                    put(make(tk.Button, f, do=lambda k=k: flick(None, k), text=f'{k}  {left[k]:,}', bg=bg, fg=fg, font=('Segoe UI Semibold', 9), pady=3, wraplength=WIDE // 2 - 16), 'grid', column=j, sticky='we', padx=1)
        return set()

    def unfold(key_, text, fg=None):                # a line to click that opens what is under it. Returns if it is open
        on = key_ in st8['open']; f = row(2, 'grid'); columns(f, 1)
        def flip_(): st8['open'].symmetric_difference_update({key_}); changed()
        put(make(tk.Button, f, do=flip_, text=('\u25be  ' if on else '\u25b8  ') + text, bg=SEL if on else BTN, fg=fg or FG, font=('Segoe UI Semibold', 10), pady=6, padx=8, anchor='w', justify='left', wraplength=WIDE - 34), 'grid', sticky='we')
        return on

    def draw_flow(c, key, boxes, had, loose=(), ores=None, sink=(), empty='Pick a part to plan', cards={}):      # the drawing itself, on FLOW and under COUPONS
        pic_ = st8.get('atlas_flow')
        if not pic_: import flowwin; pic_ = st8['atlas_flow'] = flowwin.Flow(r, lang.tr, log_error, os.path.join(DATA, 'items'), lambda k: (st8.update(box=k, pad=None), changed()), remember)
        a = st8['atlas'] = pic_; D = rater.d; raw = set(D['raw']); wet = set(costs.get('fluid', ())); can = unlocked(c); nm = lambda i: lang.tr(costs['names'].get(i) or D['names'].get(i, i)); num = lambda x: f'{round(x, 1):,g}' if x < 1000 else f'{round(x):,}'
        if not gamemap.ready(DATA) and st8.get('drawn') is None: map_get()
        fast = max([x for x in range(1, 7) if f'Recipe_ConveyorBeltMk{x}_C' in can] or [1]); wide_ = 2 if 'Recipe_PipelineMK2_C' in can else 1; nodes, links = lines.graph(boxes, raw, ores, loose, sink); show_ = {}
        for k, n in nodes.items():
            if k in cards: show_[k] = cards[k]
            elif n['kind'] == 'make':
                R = D['recipes'][n['recipe']]; main = max(n['out'], key=lambda i: (R['name'] == costs['names'].get(i), n['out'][i])); m = math.ceil(n['n'] - 1e-6); there = had.get(k); part = n['share'] < .995
                show_[k] = {'kind': 'make', 'art': main, 'name': lang.tr(R['name'].removeprefix('Alternate: ')), 'more': [lang.tr(f"{m} x {D['names'].get(R['maker'], R['maker'][6:-2])}"), lang.tr(f'runs {round(n["share"] * 100)}% of the time') if part else lang.tr('You have all of them.') if there and there >= m else lang.tr(f'You have {there} of these {m}.') if there else lang.tr(f"{num(n['out'][main])} a minute")], 'edge': '#93e07a' if there and there >= m else '#fa9549' if there or part else None}
            else:
                i = n.get('item'); rate = lang.tr(f"{num(n['rate'])} a minute"); show_[k] = {'kind': n['kind'], 'art': i or 'ResourceSink', 'name': nm(i) if i else lang.tr('AWESOME Sink'), 'more': [rate]}
                if n['kind'] == 'short': show_[k]['more'] = [lang.tr(f"{num(n['rate'])} a minute short")]; show_[k]['tone'] = '#ff8d79'
                if n['kind'] == 'ore' and n.get('have') and n['have'] - n['rate'] > .05: show_[k]['more'].append(f"/ {num(n['have'])}")
                if n['kind'] == 'sink': show_[k]['more'] = [lang.tr(f"{sum(q * costs['points'].get(x, 0) for _, b, x, q in links if b == k):,.0f} points a minute")]
        def said(b, i, q): k, mk = pipes(q, 99, wide_) if i in wet else belts(q, 99, fast)[:2]; return f'{num(q)}  ' + (f'{k} x ' if k > 1 else '') + ('' if i in wet else f'Mk.{mk}')
        if st8.get('box') not in nodes: st8['box'] = None
        a.paint((BG, BTN, SEL, FG, DIM), Z); a.show(key, show_, [(x, y, said(y, i, q), i in wet, x.startswith('short:')) for x, y, i, q in links], drawing['put'].setdefault(key, {}), st8['box'], empty)
        if st8.get('drawn') == 'busy': tell(row(4), 'Getting the pictures from your game. This happens once.', OR)
        return nodes, links

    def box_words(c, nodes, links, k, by={}):            # what goes in and out of the box that was clicked
        nm = lambda i: costs['names'].get(i) or rater.d['names'].get(i, i); num = lambda x: f'{round(x, 1):,g}'; n = nodes[k]; name = lambda x: by[x]['name'] if x in by else rater.d['recipes'][nodes[x]['recipe']]['name'].removeprefix('Alternate: ') if nodes[x]['kind'] == 'make' else {'ore': 'Your miners', 'short': 'Short of', 'sink': 'AWESOME Sink', 'out': 'Left over'}[nodes[x]['kind']]
        for word, l in (('GOES IN', [(i, q, x) for x, y, i, q in links if y == k]), ('COMES OUT', [(i, q, y) for x, y, i, q in links if x == k])):
            if l: title(word, size=10)
            for i, q, x in l: f = row(1); tell(f, f'{num(q)} {nm(i)} a minute', HOT if x.startswith('short:') else None); tell(f, name(x), DIM, side='right', padx=(4, 0))

    def real_now(c, only=None):                   # the factories of the save with their real belts, worked out once for every save
        k = (id(c), only and tuple(only)); kept_ = st8.setdefault('real', {})
        if k not in kept_:
            for x in [x for x in kept_ if x[0] != id(c)]: del kept_[x]
            boxes, links = real.flow(c.net, c.alone, c.where, c.dug, rater.d['recipes'], only); kept_[k] = boxes, links, real.spots(boxes, 188, 62)
        return kept_[k]

    def real_name(b): D = rater.d; return D['recipes'][b['recipe']]['name'].removeprefix('Alternate: ') if b['recipe'] else D['names'].get(b['build'], costs['names'].get(b['build'][6:-2]) or re.sub(r'Mk\d.*|Automated|_', '', b['build'][6:-2]))
    def real_dead(c, b): return b['kind'] == 'end' and b['build'] in drives.MAKERS      # a machine that does nothing
    def real_slow(boxes, x): a, b, i, q, fits, *_ = x; return i and fits < 1e8 and q >= fits - .5 and boxes[a]['spare'].get(i, 0) > .5 and (i in boxes[b]['in'] and boxes[b]['share'] < .995)

    def real_trouble(c, boxes, links):            # [(what is wrong in words, how bad)]: what holds the factories back
        nm = lambda i: costs['names'].get(i) or rater.d['names'].get(i, i); num = lambda x: f'{round(x, 1):,g}'; out = []
        for x in links:
            if real_slow(boxes, x): a, b, i, q, fits, lo, hi = x; out.append((f"{real_name(boxes[b])}: the Mk.{lo} belt lets only {num(fits)} {nm(i)} through, {num(boxes[a]['out'][i])} could come", 1))
        for b in boxes.values():
            if real_dead(c, b): out.append((f"{b['many']} x {real_name(b)}: paused, or no recipe picked", 1))
            elif b['kind'] == 'make' and b['tied']:
                for i in b['hand']: out.append((f'{real_name(b)}: no {nm(i)} comes in on a belt', 0))
        return out

    def draw_real(c, key, only=None):
        import flowwin
        if not st8.get('atlas_flow'): st8['atlas_flow'] = flowwin.Flow(r, lang.tr, log_error, os.path.join(DATA, 'items'), lambda k: (st8.update(box=k, pad=None), changed()), remember)
        a = st8['atlas'] = st8['atlas_flow']; D = rater.d; boxes, links, at = real_now(c, only); show_ = {}; num = lambda x: f'{round(x, 1):,g}' if x < 1000 else f'{round(x):,}'; nm = lambda i: lang.tr(costs['names'].get(i) or D['names'].get(i, i))
        if not gamemap.ready(DATA) and st8.get('drawn') is None: map_get()
        for k, b in boxes.items():
            name = lang.tr(real_name(b)); many = lang.tr(f"{b['many']} x {D['names'].get(b['build'], real_name(b))}"); part_ = b['share'] < .995; art = b['build'][6:-2]
            if b['kind'] == 'make':
                art = max(b['out'], key=lambda i: (D['recipes'][b['recipe']]['name'] == costs['names'].get(i), b['out'][i])); more = [many, lang.tr(f"{num(b['out'][art] * b['share'])} a minute") + (f"  ({round(b['share'] * 100)}%)" if part_ else '')]; edge = '#fa9549' if part_ or b['hand'] and b['tied'] else '#93e07a'
            elif b['kind'] == 'ore': art = next(iter(b['out'])); name, more, edge = nm(art), [many, lang.tr(f"{num(b['out'][art] - b['spare'].get(art, 0))} a minute") + (f" / {num(b['out'][art])}" if b['spare'] and b['next'] else '')], None
            else:
                got_ = [(i, q) for x, y, i, q, *_ in links if y == k and i]; more = [many if b['many'] > 1 else '', ', '.join(f'{num(q)} {nm(i)}' for i, q in got_[:2])]; edge = '#e5533d' if real_dead(c, b) else None; more = [x for x in more if x] or [lang.tr('Paused, or no recipe') if real_dead(c, b) else '']; art = got_[0][0] if got_ else b['holds'][0] if b['holds'] else art
            show_[k] = {'kind': b['kind'] if b['kind'] in ('make', 'ore', 'sink') else 'out', 'art': art, 'name': name, 'more': more, 'edge': edge}
        if st8.get('box') not in boxes: st8['box'] = None
        def said(x): a_, b_, i, q, fits, lo, hi = x; n_ = math.ceil(q / BELTS[lo - 1] - .01) if lo else 1; return (num(q) if i else '') + (f'  {n_} x Mk.{lo}' if n_ > 1 and lo else f'  Mk.{lo}' + (f'-{hi}' if hi > lo else '') if lo else '')
        pairs = {}
        for x in links: pairs.setdefault(x[:2], []).append(x)
        a.paint((BG, BTN, SEL, FG, DIM), Z); a.show(key, show_, [(x, y, said(max(l, key=lambda v: v[3])) if len(l) == 1 else f"{num(sum(v[3] for v in l))}  Mk.{l[0][5]}", not l[0][5], any(real_slow(boxes, v) for v in l)) for (x, y), l in pairs.items()], drawing['put'].setdefault(key, {}), st8['box'], 'No machines with a recipe in this save', at)
        if st8.get('drawn') == 'busy': tell(row(4), 'Getting the pictures from your game. This happens once.', OR)
        return boxes, links

    def real_words(c, boxes, links, k):           # what goes in and out of the box that was clicked, over which belts
        nm = lambda i: costs['names'].get(i) or rater.d['names'].get(i, i); num = lambda x: f'{round(x, 1):,g}'; b = boxes[k]
        for word, side, other in (('GOES IN', 1, 0), ('COMES OUT', 0, 1)):
            l = [x for x in links if x[side] == k and x[2]]
            if l: title(word, size=10)
            for x in l: f = row(1); tell(f, f'{num(x[3])} {nm(x[2])} a minute' + (f'  Mk.{x[5]}' if x[5] else ''), HOT if real_slow(boxes, x) else None); tell(f, real_name(boxes[x[other]]), DIM, side='right', padx=(4, 0))
        if b['spare']: title('LEFT OVER', size=10); [tell(row(1), f'{num(q)} {nm(i)} a minute') for i, q in b['spare'].items()]
        for t, bad in real_trouble(c, {k: b, **{x[0]: boxes[x[0]] for x in links if x[1] == k}}, [x for x in links if x[1] == k])[:4]: tell(row(2), t, HOT if bad else OR)
        if b['pos']: f = row(2); tell(f, f"{b['pos'][0]:.0f}, {b['pos'][1]:.0f}", OR); c.me and tell(f, route.where(c.me, b['pos']), DIM)

    def flow_page(c):                             # the plan of FACTORY or the machines in the save, drawn
        st8['title'] = 'FLOW'; D = rater.d; what = drawing['what']; raw = set(D['raw']); had, loose, boxes = {}, set(), []
        if what == 'plan' and making:
            F = factory_sum(c); on = loops if 'Research_Alien_ProductionBooster_C' in c.own else []
            for (i, q, k, b, n), there in zip(F.rows, F.had): x = 'm:' + i; boxes.append(lines.box(x, k, n, D['recipes'], 1 + (i in on))); had[x] = there; loose |= {(x, a) for a, _ in D['recipes'][k]['out'] if a != i}
        site = next((g for g in sites_now(c) if g['id'] == st8.get('site')), None) if what == 'site' else None
        if what == 'site' and not site: what = drawing['what'] = 'have'
        if what == 'plan': nodes, links = draw_flow(c, what, boxes, had, loose)
        else: nodes, links = draw_real(c, what + (site['id'] if site else ''), site and site['all']); boxes = nodes
        kinds_ = [('plan', 'Factory plan'), ('have', 'My factory now')] + ([('site', site['name'])] if site else []); f = row(2, 'grid'); columns(f, len(kinds_))
        for n, (k, text) in enumerate(kinds_): put(make(tk.Button, f, do=lambda k=k: (drawing.update(what=k), st8.update(box=None), changed()), text=text, bg=SEL if k == what else BTN, fg=OR if k == what else DIM, font=('Segoe UI', 10, 'bold'), pady=2), 'grid', column=n, row=0, sticky='we', padx=1)
        if st8['box'] and what != 'plan': real_words(c, nodes, links, st8['box'])
        elif st8['box']: box_words(c, nodes, links, st8['box'])
        elif boxes and what == 'plan': tell(row(2), 'Green: stands already. Orange: only in part. Red: you are short of it.', DIM)
        elif boxes:
            tell(row(2), 'Your real belts, and every box where it stands on the map. The numbers are worked out, not measured.', DIM)
            for t, l in real_trouble(c, nodes, links)[:6]: tell(row(2), t, HOT if l else OR)
        small(row(4), 'FACTORY', lambda: go(tab='PLAN'), 'main' if not making else False); st8['next'] = [('Flow', '')]
        return set()

    def sites_now(c):                             # the machines in the save, sorted into factories by where they stand
        D = rater.d; same = (id(c), sites['far'], tuple(sorted(sites['names'].items())))
        if st8.get('sites_at', (0,))[0] == same: return st8['sites_at'][1]
        there = {k: c.stand[k] for k in getattr(c, 'alone', {}) if k in getattr(c, 'stand', {})}; out = []
        for g in route.together(there, sites['far']):
            l = Counter()
            for k in g: l[c.alone[k][0], c.alone[k][1]] += c.alone[k][2]
            spare, short_, by = drives.balance(l, D['recipes'], set(D['raw'])); top = max(spare or by, key=lambda i: (spare.get(i, 1) * rater.cost(i)[0], i), default=None); nm = costs['names'].get(top) or D['names'].get(top, '?')
            named = next((k for k in g if k in sites['names']), None); pos = tuple(sum(there[k][x] for k in g) / len(g) for x in range(3)); out.append({'id': 's:' + (named or g[0]), 'key': named or g[0], 'name': sites['names'].get(named) or nm, 'art': top, 'lines': l, 'all': g, 'many': len(g), 'spare': spare, 'short': short_, 'pos': pos})
        st8['sites_at'] = (same, out); return out

    def letters(k):                               # a name without the keyboard, that one stays with the game
        if st8.get('pad') != k: return
        def press(t):
            now = st8.get('typed') or ''; st8['typed'] = now[:-1] if t == '\u232b' else (now + (t if not now or now[-1] == ' ' else t.lower()))[:24]; name = st8['typed'].strip(); sites['names'].update({k[1]: name}) if name else sites['names'].pop(k[1], None); changed()
        f = row(2, 'grid'); columns(f, 10)
        for n, t in enumerate('1234567890QWERTYUIOPASDFGHJKL\u232bZXCVBNM-'): put(make(tk.Button, f, do=lambda t=t: press(t), text=t, bg=BTN, fg=FG, font=('Segoe UI', 10, 'bold'), pady=2), 'grid', row=n // 10, column=n % 10, sticky='we', padx=1, pady=1)
        f = row(1); small(f, 'Space', lambda: press(' ')); small(f, 'OK', lambda: pad_(k), 'main')

    def sites_page(c):                            # every factory a box, with a belt where one makes what the other is short of
        l = sites_now(c); st8['title'] = 'MY FACTORIES'; st8['next'] = [('My factories', str(len(l)))]; nm = lambda i: costs['names'].get(i) or rater.d['names'].get(i, i); num = lambda x: f'{round(x, 1):,g}'; by = {g['id']: g for g in l}
        boxes = [{'id': g['id'], 'recipe': None, 'n': g['many'], 'share': 1, 'in': {i: q for i, q in g['short'].items()}, 'out': dict(g['spare'])} for g in l]
        cards = {g['id']: {'kind': 'make', 'art': g['art'], 'name': g['name'] if g['key'] in sites['names'] else lang.tr(g['name']), 'more': [lang.tr(f"Machines: {g['many']}"), lang.tr(f"Short of: {len(g['short'])}") if g['short'] else lang.tr('Has all it needs')], 'edge': '#e5533d' if g['short'] else '#93e07a'} for g in l}
        nodes, links = draw_flow(c, 'sites', boxes, {}, empty='No machines with a recipe in this save', cards=cards); k = st8['box']
        if k in by:
            g = by[k]; f = row(4); tell(f, g['name'], OR, True); small(f, 'Name', lambda: pad_(('name', g['key'])), int(st8.get('pad') == ('name', g['key'])), side='right', padx=(4, 0)); small(f, 'FLOW', lambda: (drawing.update(what='site'), st8.update(site=g['id'], box=None, pad=None), go(tab='FLOW')), 'main', side='right', padx=(4, 0)); letters(('name', g['key']))
            f = row(1); tell(f, f"{g['pos'][0]:.0f}, {g['pos'][1]:.0f}", OR); c.me and tell(f, route.where(c.me, g['pos']), DIM); copy_one(f, g['pos'], ('site', k)); tell(row(1), ', '.join(f"{sum(1 for x in c.alone if x in c.stand and c.alone[x][0] == b and c.alone[x][1] == r_) if len(l) == 1 else math.ceil(n - 1e-6)} x {rater.d['names'].get(b, b[6:-2])}: {rater.d['recipes'].get(r_, {}).get('name', '?').removeprefix('Alternate: ')}" for (b, r_), n in g['lines'].items()), DIM)
            if g['spare']: title('LEFT OVER', size=10); [tell(row(1), f'{num(q)} {nm(i)} a minute', OK) for i, q in sorted(g['spare'].items(), key=lambda x: -x[1])]
            if g['short']:
                title('SHORT OF', size=10)
                for i, q in sorted(g['short'].items(), key=lambda x: -x[1]):
                    tell(row(1), f'{num(q)} {nm(i)} a minute', HOT); has = sorted((o for o in l if o is not g and o['spare'].get(i)), key=lambda o: route.dist(o['pos'], g['pos']))
                    for o in has[:2]: tell(row(), f"{o['name']} has {num(o['spare'][i])} left over, {route.where(g['pos'], o['pos'])}", OK)
                small(row(3), 'Plan what is short', lambda: (making.clear(), making.update({i: round(q, 1) for i, q in g['short'].items() if i in rater.std}), go(tab='PLAN')))
        elif k: box_words(c, nodes, links, k, by)
        else:
            if l: tell(row(2), 'Every box is one of your factories. A line means one makes what the other is short of.', DIM)
            for g in l:
                f = row(4); tell(f, g['name'], FG, True); c.me and tell(f, route.where(c.me, g['pos']), DIM); small(f, 'Open', lambda g=g: (st8.update(box=g['id']), changed()), side='right', padx=(4, 0))
        if l:
            tell(row(8), 'Machines closer than this are one factory', DIM); f = row(2)
            for v in (30, 60, 120, 250): small(f, f'{v} m', lambda v=v: (sites.update(far=v), st8.update(box=None), changed()), int(sites['far'] == v))
        return set()

    def plot_page(c):                             # the plan of FACTORY as a floor plan with the real sizes
        st8['title'] = 'LAYOUT'; st8['next'] = [('Layout', '')]; D = rater.d; wet = set(costs.get('fluid', ())); nm = lambda i: lang.tr(costs['names'].get(i) or D['names'].get(i, i)); num = lambda x: f'{round(x, 1):,g}'; can = unlocked(c); items, info, belts_, rows = {}, {}, [], factory_sum(c).rows if making else []
        a = st8.get('atlas_plot')
        if not a: import plotwin; a = st8['atlas_plot'] = plotwin.Plot(r, lang.tr, log_error, os.path.join(DATA, 'items'), lambda k: (st8.update(plot=k, pad=None), changed()), lambda: (remember(), changed()))
        st8['atlas'] = a; fast = max([x for x in range(1, 7) if f'Recipe_ConveyorBeltMk{x}_C' in can] or [1]); wide_ = 2 if 'Recipe_PipelineMK2_C' in can else 1
        if not gamemap.ready(DATA) and st8.get('drawn') is None: map_get()
        def said(i, q): k, mk = pipes(q, 99, wide_) if i in wet else belts(q, 99, fast)[:2]; return f'{num(q)} {nm(i)}, ' + (f'{k} x ' if k > 1 else '') + f'Mk.{mk}', i in wet
        if rows:
            boxes = [lines.box(i, k, n, D['recipes'], 1 + (i in loops and 'Research_Alien_ProductionBooster_C' in c.own)) for i, _, k, _, n in rows]; nodes, links = lines.graph(boxes, set(D['raw'])); cols, _ = lines.places(nodes, links)
            for i, q, k, b, n in rows:
                R = D['recipes'][k]; m = math.ceil(n - 1e-6); name = b[6:-2]; across = ground['across'].get(i) or plot.usual(name, m); B = plot.block(name, m, across, len(R['in']), len(R['out'])); t = ground['turn'].get(i, 0); one = next(x for x in boxes if x['id'] == i); share = 1 / B['rows']
                info[i] = B, m, b, k, q; items[i] = {'size': plot.turned((B['wide'], B['high']), t), 'turn': t, 'block': B, 'art': i, 'name': nm(i), 'more': [f"{m} x {lang.tr(D['names'].get(b, name))}"], 'lanes': {('in', j): said(x, one['in'][x] * share) for j, (x, _) in enumerate(R['in'])} | {('out', j): said(x, one['out'][x] * share) for j, (x, _) in enumerate(R['out'])}}
            at = plot.shelves([(i, cols[i][0], x['size']) for i, x in sorted(items.items(), key=lambda x: cols[x[0]][1])]); [items[i].update(at=at[i]) for i in items]
            for x, y, i, q in links:
                if x in items and y in items: belts_.append((x, next(j for j, l in enumerate(D['recipes'][info[x][3]]['out']) if l[0] == i), y, next(j for j, l in enumerate(D['recipes'][info[y][3]]['in']) if l[0] == i), i in wet))
        for n, (k, b) in enumerate(ground['own'].items()): items[k] = {'at': (-30, n * 20), 'size': plot.turned(plot.SIZE[b], ground['turn'].get(k, 0)), 'turn': ground['turn'].get(k, 0), 'block': None, 'art': b, 'name': lang.tr(D['names'].get('Build_' + b) or D['names'].get(f'Build_{b}_C') or OTHER.get(b, b)), 'more': ['']}
        if st8.get('plot') not in items: st8['plot'] = None
        a.paint((BG, BTN, SEL, FG, DIM), Z); a.show('plot', items, belts_, ground['put'], st8['plot'], 'Pick a part to plan'); k = st8['plot']
        wide, long = plot.floor([(*(ground['put'].get(i) or x['at']), *x['size']) for i, x in items.items()])
        if items: tell(row(2), f'Floor: {wide} x {long} foundations', OR, True)
        if k:
            def turn_(): t = (ground['turn'].get(k, 0) + 1) % 4; ground['turn'].update({k: t}) if t else ground['turn'].pop(k, None); changed()
            f = row(4); tell(f, items[k]['name'], FG, True); small(f, 'Turn', turn_, side='right', padx=(4, 0))
            if k in ground['own']: small(f, '\u2715', lambda: ([ground[x].pop(k, None) for x in ('own', 'put', 'turn')], changed()), side='right', padx=(4, 0))
            else:
                B, m, b, k_, q = info[k]; across = B['wide'] // B['size'][0]
                if m > 1: tell(f, f"Rows: {B['rows']}", DIM, side='right', padx=(4, 0)); [small(f, t, lambda v=v: (ground['across'].update({k: math.ceil(m / max(1, min(m, B['rows'] + v)))}), changed()), side='right', padx=(4, 0)) for t, v in (('+', 1), ('\u2212', -1))]
                tell(row(1), f"{m} x {D['names'].get(b, b[6:-2])}. One is {B['size'][0]} x {B['size'][1]} m", DIM); R = D['recipes'][k_]; one = next(x for x in boxes if x['id'] == k)
                for word, l, d in (('GOES IN', R['in'], one['in']), ('COMES OUT', R['out'], one['out'])):
                    title(word, size=10)
                    for i, _ in l: tell(row(1), f'{num(d[i])} {costs["names"].get(i) or i} a minute', '#8ab8ea' if i in wet else None)
        elif rows: tell(row(2), 'Belts go in at the bottom of a row and out at the top. Drag the rows where you want them.', DIM)
        if not making: small(row(4), 'FACTORY', lambda: go(tab='PLAN'), 'main')
        if unfold(('plot', 'add'), 'Add a building'):
            f = row(2, 'grid'); columns(f, 4); name = lambda b: D['names'].get('Build_' + b) or D['names'].get(f'Build_{b}_C') or OTHER.get(b, b)
            def add_(b):
                k = next(f'own:{n}' for n in range(1, 9999) if f'own:{n}' not in ground['own']); w, h = a.room(); ground['own'][k] = b; ground['put'][k] = [round((a.x + w / 2 / a.k) / 4) * 4, round((a.y + h / 2 / a.k) / 4) * 4]; st8['plot'] = k; changed(); a.fit = False
            for n, b in enumerate(sorted(plot.SIZE, key=name)): put(make(tk.Button, f, do=lambda b=b: add_(b), text=f'{name(b)}\n{plot.SIZE[b][0]} x {plot.SIZE[b][1]}', bg=BTN, fg=FG, font=('Segoe UI Semibold', 9), pady=3, wraplength=(WIDE - 40) // 4), 'grid', row=n // 4, column=n % 4, sticky='nswe', padx=1, pady=1)
        if any(ground.values()): small(row(6), 'Clear all', lambda: ([x.clear() for x in ground.values()], st8.update(plot=None), changed()))
        return set()

    def board_page(c):                            # a whole line to the AWESOME Sink: say how many points, or put the machines and ores there yourself
        st8['title'] = 'Coupons'; st8['next'] = [('Coupons', '')]; D = rater.d; raw = set(D['raw']); can = unlocked(c); nm = lambda i: costs['names'].get(i) or i; num = lambda x: f'{round(x, 1):,g}'; B, O = board['boxes'], board['ores']; pts = {i for i, p in costs['points'].items() if p > 0 and i not in costs['fluid']}
        share = lines.running(B, raw, O, D['recipes']); nodes, links = draw_flow(c, 'board', [lines.box(k, k, n, D['recipes'], 1, share[k]) for k, n in B.items()], {}, ores=O, sink=pts, empty='Type a number')
        rate = sum(q * costs['points'][i] for _, b, i, q in links if b == 'sink:'); (n0, more) = coupon_state(c.sunk[0])
        if rate:
            wait = more / rate; mw = sum(math.ceil(n - 1e-6) * D['watts'].get(D['recipes'][k]['maker'][:-2], D['recipes'][k]['power']) * c.energy for k, n in B.items()) + D['watts'].get('Build_ResourceSink', 30) * c.energy
            tell(row(2), f'{rate:,.0f} points a minute', OR, True); tell(row(), 'Next coupon in ' + (f'{max(1, math.ceil(wait))} min' if wait < 90 else f'{wait / 60:,.1f} hours') + f". 5 hours: {coupon_state(c.sunk[0] + rate * 300)[0] - n0:,}. {math.ceil(mw):,} MW", OK)
        slow = [k for k in B if share[k] < .995]
        if slow: tell(row(), 'Not enough goes in, so some machines wait', HOT)
        full_ = [n['item'] for n in nodes.values() if n['kind'] == 'out']
        if full_: [tell(row(), f'{nm(i)} cannot go in the sink. Use it or store it, or the machines stop.', OR) for i in full_]
        k = st8['box']; f = None
        if k and (nodes[k]['kind'] == 'make' or k.startswith('ore:')):      # the box that was clicked: how many, or away with it
            what, i = ('boxes', k) if nodes[k]['kind'] == 'make' else ('ores', k[4:]); d = board[what]; now = d.get(i) or nodes[k].get('rate', 1); by = 1 if what == 'boxes' else 30
            f = row(6); [small(f, t, lambda v=v: (d.update({i: max(1, min(99999, (math.ceil(now - 1e-6) if v > 0 else math.floor(now + 1e-6)) + v))}), changed()), side='right', padx=(4, 0)) for t, v in ((f'+{by}', by), (f'\u2212{by}', -by))]
            small(f, num(now), lambda: pad_((what, i)), int(st8.get('pad') == (what, i))); tell(f, (f"x {D['names'].get(D['recipes'][i]['maker'])}: {D['recipes'][i]['name'].removeprefix('Alternate: ')}" if what == 'boxes' else f'{nm(i)} a minute'), FG, True); pad_of((what, i)); f = row(2)
            if i in d: small(f, '\u2715' if what == 'boxes' else 'As much as needed', lambda: (d.pop(i), st8.update(pad=None), changed()))
        if k: box_words(c, nodes, links, k)
        std = {i: r_ for i, (r_, _) in rater.std.items() if r_ in can and D['builds'].get(D['recipes'][r_]['maker'], '?') in can}; mine = {i: x[0] for i, l in st8['choices'].items() for x in l if x[0] and x[0] == picks.get(i)}; std.update({i: r_ for i, r_ in mine.items() if i in std})
        title('COUPON CALCULATOR', size=10); f = row(2); own_ = board['goal'] not in (0, 1000, 5000, 20000) or st8.get('pad') == ('goal', '')
        for v in (1000, 5000, 20000): small(f, f'{v:,}', lambda v=v: (board.update(goal=v), st8.update(pad=None), changed()), int(v == board['goal'] and not own_))
        small(f, f"{board['goal']:,}" if own_ and board['goal'] else 'Type a number', lambda: pad_(('goal', '')), int(own_))
        pad_of(('goal', ''))
        if board['goal']:
            def whole(i, q):                      # what it takes to make that much of a part, all the way from ore
                rows, ore, extra, other, mw = factory({i: q}, D, rater.std, D['watts'], c.energy, mine); return None if other or not rows or any(k not in can or D['builds'].get(b, '?') not in can for _, _, k, b, _ in rows) else (sum(math.ceil(n - 1e-6) for *_, n in rows), sum(v * 10000 / drives.RARE.get(a, 10000) for a, v in ore.items() if a != 'Water'), mw)
            l = lines.for_points(board['goal'], costs['points'], [i for i in std if i in pts], whole); tell(row(2), 'Best parts for it, the easiest first', DIM)
            def use_(i, q): B.clear(); O.clear(); [B.update({k: B.get(k, 0) + n}) for _, _, k, _, n in factory({i: q}, D, rater.std, D['watts'], c.energy, mine)[0]]; st8.update(box=None, pad=None); drawing['put'].pop('board', None); changed()
            f = row(2, 'grid'); columns(f, 2)
            for n, (i, q, m, mw) in enumerate(l if st8.get('allgoal') else l[:6]): put(make(tk.Button, f, do=lambda i=i, q=q: use_(i, q), text=f'{num(q)} {nm(i)} a minute\nMachines: {m}, {math.ceil(mw):,} MW', bg=BTN, fg=OR if not n else FG, font=('Segoe UI Semibold', 9), pady=3, wraplength=WIDE // 2 - 30), 'grid', row=n // 2, column=n % 2, sticky='nswe', padx=1, pady=1)
            if len(l) > 6: small(row(3), 'Show less' if st8.get('allgoal') else f'Show all ({len(l)})', lambda: (st8.update(allgoal=not st8.get('allgoal')), changed()))
        def grid_(l, add):
            f = row(2, 'grid'); columns(f, 4)
            for n, (k, text, on) in enumerate(l): put(make(tk.Button, f, do=lambda k=k: add(k), text=text, bg=SEL if on else BTN, fg=OR if on else FG, font=('Segoe UI Semibold', 9), pady=3, wraplength=(WIDE - 40) // 4), 'grid', row=n // 4, column=n % 4, sticky='nswe', padx=1, pady=1)
        def add_box(k): B.update({k: math.floor(B.get(k, 0) + 1 + 1e-6)}); st8['box'] = k; changed()
        def add_ore(i): O.update({i: O.get(i, 0) + 60}); st8['box'] = 'ore:' + i; changed()
        if unfold(('board', 'machine'), 'Add a building'): tell(row(2), 'Belts connect by themselves', DIM); grid_(sorted(((k, nm(i), k in B) for i, k in std.items()), key=lambda x: x[1]), add_box)
        if unfold(('board', 'ore'), 'Add ore'): tell(row(2), 'An ore you do not add is always enough', DIM); grid_([(i, nm(i), i in O) for i in D['raw']], add_ore)
        if B or O: small(row(6), 'Clear all', lambda: (B.clear(), O.clear(), drawing['put'].pop('board', None), st8.update(box=None, pad=None), changed()))
        return set()

    def sink_page(c):                             # the AWESOME Sink: coupons, and what is left over to put in it
        have = c['ResourceSinkCoupon']; (n, more), (n2, more2) = (coupon_state(x) for x in c.sunk); nm = lambda i: costs['names'].get(i) or i
        st8['title'] = f'{more:,} points to the next coupon'
        title('YOUR COUPONS'); tell(row(), f'{have:,} to spend now', OK if have else FG, True)
        tell(row(), f'Next one in {more:,} points. Made so far: {n} with parts, {n2} with DNA.'); tell(row(), f'Next one with DNA capsules in {more2:,} points.', DIM)
        l = sinkable(c, costs, st8['recs']); safe, keep = [x for x in l if not x[3]], [x for x in l if x[3]]; total = sum(q * p for _, q, p, _ in safe); gain = coupon_state(c.sunk[0] + total)[0] - n
        st8['next'] = [(f'{q:,} {nm(i)}', f'{q * p:,} points') for i, q, p, _ in safe[:3]]
        spare = {i: q for i, q in drives.balance(getattr(c, 'lines', {}), rater.d['recipes'], set(rater.d['raw']))[0].items() if costs['points'].get(i, 0) > 0 and i not in costs['fluid']}      # what the machines have left over, a minute
        title('COUPON CALCULATOR', size=10); num = lambda x: f'{round(x, 1):,g}'
        def more_(i, v): q = sinks[i] + v; sinks.pop(i) if q <= 0 else sinks.update({i: min(99999, q)}); changed()
        for i, q in list(sinks.items()):
            f = row(4); small(f, '\u2715', lambda i=i: (sinks.pop(i), changed())); [small(f, t, lambda i=i, v=v: more_(i, v), side='right', padx=(4, 0)) for t, v in (('+10', 10), ('+', 1), ('\u2212', -1), ('\u221210', -10))]; small(f, num(q), lambda i=i: pad_(('sink', i)), int(st8.get('pad') == ('sink', i))); tell(f, nm(i)); pad_of(('sink', i)); tell(row(), f"{costs['points'][i]:,} points each  -  {q * costs['points'][i]:,.0f} a minute", DIM)
        rate = sum(q * costs['points'].get(i, 0) for i, q in sinks.items())
        if rate:
            wait = more / rate; say = lambda m: f'{max(1, math.ceil(m))} min' if m < 90 else f'{m / 60:,.1f} hours'
            tell(row(4), f'{rate:,.0f} points a minute', OR, True); tell(row(), f'Next coupon in {say(wait)}', OK, True)
            f = row(2, 'grid'); columns(f, 3)
            for k, (h, word) in enumerate(((1, '1 hour'), (5, '5 hours'), (24, '24 hours'))): put(make(tk.Label, f, text=f'{coupon_state(c.sunk[0] + rate * 60 * h)[0] - n:,}\n{word}', bg=BTN, fg=FG, font=('Segoe UI', 10, 'bold'), pady=4), 'grid', column=k, sticky='we', padx=1)
            tell(row(), 'Coupons you get in that time', DIM)
        lack_ = drives.balance(getattr(c, 'lines', {}), rater.d['recipes'], set(rater.d['raw']))[1]
        if rate and lack_ and any(i in spare for i in sinks): tell(row(3), 'You are short of ' + ', '.join(nm(i) for i in sorted(lack_, key=lambda i: -lack_[i])[:3]), HOT)
        f = row(4)
        if spare: small(f, 'USE MY FACTORY', lambda: (sinks.clear(), sinks.update({i: round(q, 1) for i, q in spare.items()}), changed()), 'main')
        if sinks: small(f, 'Clear all', lambda: (sinks.clear(), changed()))
        can_ = unlocked(c) if POWER_INFO else set(); l_ = sorted((i for i, (k, _) in rater.std.items() if k in can_ and costs['points'].get(i, 0) > 0 and i not in costs['fluid'] and i not in sinks), key=lambda i: -costs['points'][i])
        if l_ and unfold(('sink', 'add'), 'Add a part'):
            f = row(2, 'grid'); columns(f, 2)
            for k, i in enumerate(l_ if st8.get('allsink') else l_[:12]): r_ = rater.d['recipes'][rater.std[i][0]]; one = round(60 / r_['time'] * next(q for a, q in r_['out'] if a == i), 1); put(make(tk.Button, f, do=lambda i=i, one=one: (sinks.update({i: one}), changed()), text=f"{nm(i)}  {costs['points'][i]:,}", bg=BTN, fg=FG, font=('Segoe UI Semibold', 9), pady=3, wraplength=WIDE // 2 - 30), 'grid', row=k // 2, column=k % 2, sticky='nswe', padx=1, pady=1)
            if len(l_) > 12: small(row(3), 'Show less' if st8.get('allsink') else f'Show all ({len(l_)})', lambda: (st8.update(allsink=not st8.get('allsink')), changed()))
        small(row(4), 'BUILD IT', lambda: go('Board'))
        title('YOU CAN SINK THESE', OK)
        tell(row(2), 'Keep some for building too.' if (c.phase or 1) > 5 else f'What Phase {min(5, c.phase or 1)}, the MAM and your next tiers need is kept out of it. Keep some for building too.' if safe else 'Nothing extra right now: your phase, the MAM and your next tiers need it all.', DIM)
        def rows(l, col):
            for i, q, p, page in l:
                f = row(3); tell(f, f'{q:,}  {nm(i)}', col); tell(f, f'{q * p:,}', LEFT, True, side='right', padx=(4, 0))
                if page: tell(row(0), f'needed later: {page}', DIM)
        rows(safe, FG)
        if safe: tell(row(6), f'All of it: {total:,} points, that is {gain} more coupon' + 's' * (gain != 1) + '.', OK, True)
        if keep and unfold(('sink', 'keep'), f'Better keep these ({len(keep)})', OR): tell(row(3), 'Worth a lot of points, but hard to make now and a later tier or phase needs them.', DIM); rows(keep, FG)
        return set()

    def shop_page(c):
        have = c['ResourceSinkCoupon']; shop = costs['shop']; coupons = lambda n: f'{n:,} coupon' + 's' * (n != 1)
        def shut(x): return any(not (all if l[0] else any)(k in c.own for k in l[1:]) for l in x['first'] if l[1:])      # the game does not sell it yet
        owned = lambda x: x['id'] in c.own and not x['again']
        def good(x):                              # price, and what stands beside it
            f = row(2); tell(f, x['name'], OK if owned(x) else DIM if shut(x) else FG)
            tell(f, 'done' if owned(x) else coupons(x['price']) + (', not open yet' if shut(x) else ''), OK if owned(x) or not shut(x) and x['price'] <= have else DIM if shut(x) else LEFT, True, side='right', padx=(4, 0))
        by = {x['name']: x for x in shop}; best = [by[n] for n in USEFUL if n in by]; todo = [x for x in best if not owned(x)]; got_ = [x for x in best if owned(x)]
        st8['title'] = f'{coupons(have)} to spend'; st8['next'] = [(x['name'], coupons(x['price'])) for x in todo if not shut(x)][:3]
        title(f'YOU HAVE {coupons(have).upper()}', OK if have else OR); title('MOST USEFUL FIRST'); tell(row(2), 'My picks. Click one to see why.' if todo else 'You own all of my picks.', DIM)
        for n, x in enumerate(sorted(todo, key=shut), 1):
            if unfold(('shop', x['id']), f"{n}.  {x['name']}   {coupons(x['price'])}" + (' (not open yet)' if shut(x) else ''), DIM if shut(x) else OK if x['price'] <= have else FG): tell(row(1), USEFUL[x['name']])
        for x in got_: good(x)
        kinds = {}
        for x in shop: kinds.setdefault(x['kind'], []).append(x)
        special = {'HyperTube': 'Hypertubes', 'Equipment2': 'Cups', 'Pioneering': 'Rewards', 'CarbonSteelPaintFinish': 'Paint finishes'}
        for head_, again in (('EVERYTHING ELSE TO BUILD AND SHOW OFF', False), ('PACKS OF PARTS  -  you can buy them again', True)):
            title(head_)
            for k in sorted(kinds, key=lambda k: special.get(k, k)):
                l = kinds[k]
                if (sum(x['again'] for x in l) * 2 > len(l)) != again: continue
                name = special.get(k) or re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', k).capitalize()
                if unfold(('shop', k), name + (f'   ({sum(map(owned, l))} of {len(l)} done)' if not again else ''), OK if not again and all(map(owned, l)) else FG):
                    for x in sorted(l, key=lambda x: (owned(x), shut(x), x['price'], x['name'])): good(x)
        return set()

    def drives_page(c, page):                     # hard drives: what to take, depending on what matters to you
        wishes = [g for g in drives.GOALS if g != 'My factory']; goal = 'My factory' if page == 'Waiting' else cfg.get('goal') if cfg.get('goal') in wishes else 'Balanced'; own = c.own
        ids = {v: k for k, v in costs['names'].items() if k.startswith('SpaceElevatorPart')}; now = min(5, c.phase or 1); soon = [now] + ([now + 1] if now < 5 else [])
        if st8['rated'] != (st8['key'], goal):
            goals = [(ids[t], q) for n in soon for t, q in phase_parts(n, c)]; rater.plan_for(goals)
            left = [(ids[t], max(0, q - (c.paid[ids[t]] if n == now else 0))) for n in soon for t, q in phase_parts(n, c)]      # sent up is gone: less to make, but not in stock
            rater.plan_mine(left, dict(c), c.built, c.making, c.short)
            st8['rated'], st8['ranks'] = (st8['key'], goal), {k: rater.rank(k, goal, own) for k in rater.d['alts']}
        rank, alts = st8['ranks'], rater.d['alts']
        def side(k):                              # the normal recipe and this one next to each other, for the same amount
            v = rank[k][1]; many = 60 / rater.d['recipes'][v['std']]['time'] * next(q for a, q in rater.d['recipes'][v['std']]['out'] if a == v['item']); f = row(3, 'grid'); columns(f, 2); num = lambda x: f'{round(x, 1):,g}'
            for n, (word, rec, col) in enumerate((('NOW', v['std'], DIM), ('NEW', v['recipe'], OK))):
                m, q, mw, l = rater.beside(rec, v['item'], many); put(make(tk.Label, f, text=f'{word}\n' + '\n'.join(f'{num(x)} {a}' for a, x in l) + f'\n{num(q)} {m}, {num(mw)} MW', bg=BTN, fg=col, font=('Segoe UI Semibold', 9), anchor='nw', justify='left', wraplength=WIDE // 2 - 34, padx=8, pady=4), 'grid', column=n, sticky='nswe', padx=1)
            tell(row(), f"{num(many)} {rater.d['names'].get(v['item'], v['item'])} a minute", DIM)
        if page == 'Ranking':
            title('WHAT MATTERS TO YOU?'); f = row(3, 'grid'); columns(f, 3)
            for n, g in enumerate(wishes):
                bg, fg = (SEL, OR) if g == goal else (BTN, DIM)
                put(make(tk.Button, f, do=lambda g=g: (cfg.update(goal=g), changed()), text=g, bg=bg, fg=fg, font=('Segoe UI Semibold', 9), pady=3), 'grid', row=n // 3, column=n % 3, sticky='we', padx=1, pady=1)
            tell(row(2), f'{goal}: {drives.GOALS[goal]}.' + ('' if (c.phase or 1) > 5 else ' Parts you need for Phase ' + ' and '.join(map(str, soon)) + ' count more.'), DIM)
            best = sorted((k for k in alts if k not in own and rank[k][1] and rank[k][0] > .05), key=lambda k: -rank[k][0]); here = {k for ids_, _ in c.drives for k in ids_}
            now, find = [k for k in best if k in here], [k for k in best if k not in here][:20]
            st8['title'] = 'Best recipe to pick now' if now else 'Best recipe to look for'; st8['next'] = [(alts[k]['name'], '') for k in (now or find)[:3]]
            if not best: title('Nothing beats the normal recipes for this.', DIM, 10)

            def ranked(keys_, color):
                for n, k in enumerate(keys_, 1):
                    on = ('best', k) in st8['open']; f = row(2, 'grid'); columns(f, 1)
                    twin = next((b for b in keys_[:n - 1] if any(k in ids_ and b in ids_ for ids_, _ in c.drives)), None)      # a drive gives only one of its choices
                    def flip_(k=k): st8['open'].symmetric_difference_update({('best', k)}); changed()
                    put(make(tk.Button, f, do=flip_, text=('\u25be  ' if on else '\u25b8  ') + f"{n}.  {alts[k]['name']}" + (f"   (or {alts[twin]['name']}, same drive)" if twin else ''), bg=SEL if on else BTN, fg=color, font=('Segoe UI Semibold', 10), pady=6, padx=8, anchor='w', justify='left', wraplength=WIDE - 34), 'grid', sticky='we')
                    if on: tell(row(1), rater.why(rank[k][1])[0].upper() + rater.why(rank[k][1])[1:] + '.'); rank[k][1]['missing'] and tell(row(), 'First unlock ' + ', '.join(rank[k][1]['missing']), '#e39a80'); side(k)
            if now: title('YOU CAN PICK THESE NOW', OK); tell(row(2), 'Waiting in your MAM, best first. Click one to see why.', DIM); ranked(now, OK)
            if find: title('GOOD ONES TO FIND'); tell(row(2), 'Not found yet: scan more hard drives. Best first.', DIM); ranked(find, FG)
            return set()
        if not c.drives: title('NO HARD DRIVES WAITING', OR, 11); tell(row(), 'Scan one in the MAM and its choices show up here after the next save.'); st8['title'] = 'No hard drives to pick'; return set()
        now_, later, no = [], [], []; plain = lambda k: rater.score(rank[k][1], 'Balanced') if rank[k][1] else -9
        for ids_, used in c.drives:
            ids_ = [k for k in ids_ if k in alts]
            if not ids_: continue
            a = max(ids_, key=lambda k: rank[k][0]); b = max(ids_, key=plain)
            if rank[a][0] > .1: now_.append((-rank[a][0], a, ids_))
            elif plain(b) > .1: later.append((-plain(b), b, ids_))
            else: no.append((used, -plain(b), ids_))
        names = lambda l: '  or  '.join(alts[k]['name'] for k in l); st8['title'] = f'Drives: pick {len(now_)}, leave {len(later) + len(no)}'
        title(f'TAKE {len(now_)} NOW, LEAVE {len(later) + len(no)}', size=11); tell(row(), 'From your save and how players rate them. A drive you leave stays in your MAM.', DIM)
        def drive(say, col, best, ids_, why):     # one drive: what to do, one reason, the old and the new way side by side. The rest after a click
            key_ = ('drive', *ids_); on = key_ in st8['open']; rest = [k for k in ids_ if k != best]
            tell(row(10), say, col, True)
            if best and rank[best][1]:
                v = rank[best][1]; now = sum(n for (b, k), n in c.making.items() if k in rater.d['recipes'] and rater.d['recipes'][k]['out'][0][0] == v['item'])
                tell(row(), rater.why(v)[0].upper() + rater.why(v)[1:] + (f'. Machines that make this: {now}' if now else ''))
                if v['missing']: tell(row(), 'First unlock ' + ', '.join(v['missing']), '#e39a80')
                side(best)
            else: tell(row(), why, DIM)
            f = row(2)
            small(f, ('Show less' if on else 'or: ' + names(rest)) if best and rest else 'Show less' if on else 'Show all', lambda: (st8['open'].symmetric_difference_update({key_}), changed()))
            if not on: return
            for k in rest: tell(row(3), alts[k]['name'], FG, True); rank[k][1] and (tell(row(), rater.why(rank[k][1])[0].upper() + rater.why(rank[k][1])[1:] + '.', DIM), side(k))
        for _, a, ids_ in sorted(now_): drive('Take ' + alts[a]['name'], OK, a, ids_, ''); st8['next'].append((alts[a]['name'], 'pick'))
        if later and unfold(('drives', 'later'), f'Not yet ({len(later)})', OR):
          for _, b, ids_ in sorted(later): drive('Later: ' + alts[b]['name'], OR, b, ids_, 'A good recipe, but you cannot use it well yet. Leave the drive unpicked until then.')
        if no and unfold(('drives', 'no'), f'Not worth it ({len(no)})', '#e39a80'):
          for used, _, ids_ in sorted(no): drive(('Leave it: ' if used else 'Rescan: ') + names(ids_), '#e39a80', None, ids_, 'Neither helps much. ' + ('You already used the rescan of this drive.' if used else 'You can rescan each drive once in the MAM.'))
        st8['next'] = st8['next'][:3]
        return set()

    def ticked():                                 # what you said you have, as long as no save is newer
        return {k for k, at_ in (st8.get('ticks') or {}).items() if at_ > (st8['time'] or 0)}

    def fresh_loot(c):                            # {item id: how many} of that: it is in your pockets, but not in the save yet
        ids = {v: k for k, v in costs['names'].items()}; n = Counter(); new = (ticked() | getattr(c, 'live', set())) - getattr(c, 'kept', c.taken)
        for l in LOOT:
            if l[3] in new and l[0] in ids: n[ids[l[0]]] += l[1]
        return n

    def mark(i, got=False):                       # got: you have it, so it also goes from the list of who plays with you
        t, c = trip['route'], st8['data'][0]
        if got: new = {q[2] for q in t['stops'][i]['items']} - c.taken; st8['ticks'] = {**{k: (st8.get('ticks') or {})[k] for k in ticked()}, **dict.fromkeys(new, time.time())}; c.kept = getattr(c, 'kept', c.taken); c.taken = c.taken | new
        got and together.here(st8['world']) and together.tick([q[2] for q in t['stops'][i]['items']]); t['got'].append(i); t['at'] = [*t['stops'][i]['pos'], time.time()]; t['to'] = None
        if not route_left(c): t['planned'] = None      # that was the last one: do not wait for a save
        changed()

    def here(c):                                  # where you are as far as the tracker knows: the stop you marked last, or the last save if that is newer
        if gps.now and gps.now['world'] == st8['world']: return tuple(gps.now['me'])      # the mod knows it right now
        a = (trip['route'] or {}).get('at'); return tuple(a[:3]) if isinstance(a, list) and len(a) == 4 and a[3] > (st8['time'] or 0) else c.me

    def far(c, p): return (route.where(here(c), p) if c.me else '') + f'   {p[0]:.0f}, {p[1]:.0f}'      # how far to the next stop, and where it is

    def next_stop():                              # with the key
        if st8['data'] and trip['route'] and (l := route_left(st8['data'][0])): mark(l[0][0], True); play('done')

    def arrow(c):                                 # the small strip while you follow a route. True if there is one
        l = route_left(c) if trip['route'] and not st8['resume'] else []; me = here(c)
        if not l or not me: return False
        if trip['route'].get('full') and (p := storage(c)):      # first home
            card.config(bg=BG); mini_map(me, [(0, {'pos': p, 'items': []})]); c_what.config(text='Empty your pockets first', bg=BG, fg=FG, font=Z(('Segoe UI', 10, 'bold'))); c_way.config(text=route.where(me, p), bg=BG, fg=OR, font=Z(('Segoe UI', 11, 'bold'))); c_more.config(text='Closest storage', bg=BG, fg=DIM, font=Z(('Segoe UI Semibold', 9))); return True
        i, x = l[0]; p = x['pos']; k = key_name(st8['nextkey']) if st8.get('nextkey') else ''; card.config(bg=BG); mini_map(me, l)
        c_what.config(text=f'{i + 1}. {label(x)}', bg=BG, fg=FG, font=Z(('Segoe UI', 10, 'bold'))); c_way.config(text=route.where(me, p), bg=BG, fg=OR, font=Z(('Segoe UI', 11, 'bold')))
        c_more.config(text='From where you are now' if gps.now and gps.now['world'] == st8['world'] else 'You are going here' if trip['route'].get('to') else 'From your last stop' if me != c.me else 'From your last save', bg=BG, fg=DIM, font=Z(('Segoe UI Semibold', 9)))
        if k: c_more.config(text=f"Stop {i + 1} of {len(trip['route']['stops'])}. {k}: Next stop", bg=BG)
        return True

    def mini_map(me, l):                          # a piece of the map with the line from where you were to the next stop, north is up like on the compass
        w, h = SMALL - 24, 176; p = l[0][1]['pos']; path = map_file(); now = (path, tuple(me[:2]), tuple((i, *x['pos'][:2]) for i, x in l), w); scale_ = max(.7, abs(p[0] - me[0]) / (w - 70), abs(p[1] - me[1]) / (h - 70)); x0, y0 = (me[0] + p[0]) / 2 - w * scale_ / 2, (me[1] + p[1]) / 2 - h * scale_ / 2
        if now == st8.get('mini_at'): return
        st8['mini_at'] = now; dial.delete('all'); dial.config(width=w)
        if path:                                  # read, drawn once, and out of memory again: it only changes with the next stop
            try: a = gamemap.Picture(path); st8['mini_pic'] = tk.PhotoImage(master=dial, data=a.view(x0, y0, scale_, (w + 3) // 4 * 4, h), format='ppm'); a.close(); dial.create_image(0, 0, image=st8['mini_pic'], anchor='nw')
            except (OSError, tk.TclError) as e: log_error(type(e), e)
        elif st8.get('drawn') is None: map_get()
        at_ = lambda q: ((q[0] - x0) / scale_, (q[1] - y0) / scale_); line_ = [v for q in [me] + [x['pos'] for _, x in l] for v in at_(q)]
        if len(line_) > 4: dial.create_line(*line_[2:], fill='#0b0d12', width=5); dial.create_line(*line_[2:], fill='#c98a58', width=2, dash=(6, 4))
        dial.create_line(*line_[:4], fill='#0b0d12', width=8); dial.create_line(*line_[:4], fill='#fa9549', width=4, arrow='last', arrowshape=(16, 18, 7))
        for i, x in reversed(l):
            a, b = at_(x['pos']); z = 11 if i == l[0][0] else 8; dial.create_oval(a - z, b - z, a + z, b + z, fill='#ffffff' if z > 8 else '#fa9549', outline='#fa9549' if z > 8 else '#0b0d12', width=2); dial.create_text(a, b, text=i + 1, fill='#0b0d12', font=('Segoe UI', 9 if z > 8 else 8, 'bold'))
        a, b = at_(me); dial.create_oval(a - 7, b - 7, a + 7, b + 7, fill='#3d9bff', outline='#ffffff', width=2)
        m = next(v for v in (50, 100, 200, 500, 1000, 2000) if v / scale_ > 34 or v == 2000); dial.create_line(8, h - 9, 8 + m / scale_, h - 9, fill='#ffffff', width=2); dial.create_text(12 + m / scale_, h - 9, text=f'{m} m', anchor='w', fill='#ffffff', font=('Segoe UI', 8, 'bold')); dial.create_text(w - 12, 11, text='N \u2191', anchor='e', fill='#ffffff', font=('Segoe UI', 9, 'bold'), tags='north'); dial.tag_lower(dial.create_rectangle(w - 34, 2, w - 4, 21, fill='#0b0d12', outline=''), 'north')

    def ear_next():                               # the key for the next stop only works while there is a route
        on = bool(st8['shown'] and trip['route'] and st8['data'] and route_left(st8['data'][0]))
        if on != bool(st8.get('hears')): st8['hears'] = on; st8.get('ear') and u.PostThreadMessageW(st8['ear'], 0x8001, 0, 0)

    def route_left(c, t=None):                            # [(number, stop with only what is still there)]
        info = {l[3]: l for l in LOOT}; todo = []; t = t or trip['route'] or {'stops': [], 'got': []}; on = set(stops_left(t, c.taken))
        for i, x in enumerate(t['stops']):
            left = [(info[q[2]][0], *info[q[2]][1:2], *info[q[2]][3:]) for q in x['items'] if q[2] not in c.taken and q[2] in info]
            if left and i in on: todo.append((i, {'pos': x['pos'], 'items': left}))
        to = t.get('to')                          # the one you are going to comes first
        if isinstance(to, list) and to: todo.sort(key=lambda x: not any(q[2] == to[0] for q in t['stops'][x[0]]['items']))
        return todo

    def going_to(t, x, by='you'): t['to'] = [x['items'][0][2], by]

    def follow(c):                                # after every save: which stop are you going to?
        t = trip['route']
        if not t or not c.me or t.get('saw') == st8['time']: return
        if isinstance(t.get('was'), list): t['walked'] = t.get('walked', 0) + math.dist(t['was'], c.me)
        was, at_ = t.get('was'), t.get('at'); was = at_[:3] if isinstance(at_, list) and len(at_) == 4 and at_[3] > (t.get('saw') or 0) else was if isinstance(was, list) and len(was) == 3 else None
        t['saw'], t['was'] = st8['time'], list(c.me); l = route_left(c); to = t.get('to') if isinstance(t.get('to'), list) else None
        if to and not any(q[2] == to[0] for i, _ in l for q in t['stops'][i]['items']): to = t['to'] = None      # looted or skipped
        if to and to[1] == 'you' or not l: return      # you said so yourself
        n = route.heading(was, c.me, [x['pos'] for _, x in l]); t['to'] = None
        if n is not None: going_to(t, t['stops'][l[n][0]], 'seen')

    def go_here(i): t = trip['route']; going_to(t, t['stops'][i]); changed()

    def map_copy(c):                              # made again after every new save until the game has loaded one
        todo = [x for _, x in route_left(c)]
        if not todo or not st8['key']: st8['armed'] = False; return
        st8['made'], st8['armed'] = 'busy', True; p, before = st8['key'][0], st8['copy']
        def go_on():
            try:
                out = route.add_markers(p, [{'pos': x['pos'], 'label': label(x)} for x in todo], unpack, objects, MAGIC, before)
                st8['copy'] = out
                st8['made'] = (True, os.path.basename(out)[:-4])
            except Exception as e: st8['made'] = (False, str(e) or repr(e))
        threading.Thread(target=go_on, daemon=True).start()

    def loaded():                                 # did the game load the copy?
        return b'_ROUTE_' in ((_log['line'] or b'').split(b'?loadgame=') + [b''])[1].split(b'?')[0]

    def label(x):
        n = Counter()
        for k, q, *_ in x['items']: n[k] += q
        (k, q), *more = n.most_common()
        return f'{q} {k}' + (f' +{len(more)}' if more else '')

    def summary(t):                               # '3 Somersloop, 2 Crash Pod'
        n = Counter()
        for x in t['stops']:
            for q in x['items']: n[q[0]] += q[1]
        return ', '.join(f'{q} {k}' for k, q in n.most_common(4)) + (' ...' if len(n) > 4 else '')

    def pause():                                  # keep a route that is not finished
        t = trip['route']
        if t and not t.get('ended'): routes['half'] = ([t] + routes['half'])[:5]
        trip['route'] = None; st8.update(armed=False, made=None)

    def carry_on(t):
        routes['half'].remove(t); pause(); trip['route'] = t; st8['resume'] = False; go('Stops')

    def route_check(c):                           # after every save: is the route finished?
        t = trip['route']
        if t and not t.get('ended') and not route_left(c) and not (isinstance(t.get('want'), dict) and goes_on(c, t) and c.pockets):
            main = aims(t); t['ended'] = time.time(); routes['done'] = ([{'when': t['ended'], 'stops': len(t['stops']), 'skipped': sum(any(q[2] not in c.taken for q in t['stops'][i]['items'] if q[2] in main or not main) for i in t['got'] if i < len(t['stops'])), 'loot': summary(t)}] + routes['done'])[:50]; remember()

    def old_routes(c):
        if routes['half']: title('STOPPED HALFWAY')
        for t in list(routes['half']):
            left = len(route_left(c, t)); f = row(3); small(f, 'CONTINUE', lambda t=t: carry_on(t), 'main'); tell(f, f"{len(t['stops']) - left} of {len(t['stops'])} stops done", bold=True); small(f, '\u2715', lambda t=t: (routes['half'].remove(t), changed()), side='right'); tell(row(), summary(t), DIM)
        if routes['done']: title(f"ROUTES DONE  -  {len(routes['done'])}")
        for d in routes['done'][:10]:
            tell(row(3), time.strftime('%d/%m %H:%M', time.localtime(d['when'])) + f"   {d['stops']} stops" + (f", {d['skipped']} skipped" if d['skipped'] else ''), OK); tell(row(), d['loot'], DIM)

    def stops_page(c):
        route_check(c); d = stops_list(c)
        if (routes['half'] or routes['done']) and (not trip['route'] or unfold(('route', 'old'), 'Other routes')): old_routes(c)
        return d

    def meter(part, colour=None):                 # a thin bar: how far along
        f = put(make(tk.Frame, body, 'bar', bg=SEL, height=6), 'grid', row=body._n, columnspan=4, sticky='we', pady=(4, 2)); body._n += 1
        x = make(tk.Frame, f, 'bar', bg=colour or OK, height=6); x.place(relwidth=max(.01, min(1, part)), relheight=1); x._at = None

    def card_(head_, big, sub='', do=None, colour=None, pad=6, warn=''):      # one thing in a box: small title, the thing itself, one line under it. Click it to open more
        f = put(make(tk.Frame, body, 'card', bg=BTN), 'grid', row=body._n, columnspan=4, sticky='we', pady=(pad, 0)); body._n += 1; hand = 'hand2' if do else ''; colour = colour or OR
        def words(text, font, fg, top=0, low=0): put(make(tk.Label, f, do=do, text=text, bg=BTN, fg=fg, font=font, anchor='w', justify='left', padx=12, cursor=hand, wraplength=WIDE - 48), 'pack', fill='x', pady=(top, low))
        words(head_ + ('   \u203a' if do else ''), ('Segoe UI', 9, 'bold'), colour, 7)
        if big: words(big, ('Segoe UI', 13, 'bold'), FG, 0, 0 if sub else 8)
        if sub: words(sub, ('Segoe UI Semibold', 10), DIM, 0, 0 if warn else 8)
        if warn: words(warn, ('Segoe UI Semibold', 10), '#e39a80', 0, 8)

    def door(text, sub, do, colour=None):         # a line of a list: name, what is going on there, and an arrow
        f = put(make(tk.Frame, body, 'door', bg=BTN), 'grid', row=body._n, columnspan=4, sticky='we', pady=(4, 0)); body._n += 1
        put(make(tk.Label, f, do=do, text='\u203a', bg=BTN, fg=DIM, font=('Segoe UI', 16, 'bold'), padx=12, cursor='hand2'), 'pack', side='right', fill='y')
        put(make(tk.Label, f, do=do, text=text, bg=BTN, fg=FG, font=('Segoe UI', 11, 'bold'), anchor='w', justify='left', padx=12, cursor='hand2', wraplength=WIDE - 80), 'pack', fill='x', pady=(7, 0 if sub else 7))
        if sub: put(make(tk.Label, f, do=do, text=sub, bg=BTN, fg=colour or DIM, font=('Segoe UI Semibold', 9), anchor='w', justify='left', padx=12, cursor='hand2', wraplength=WIDE - 80), 'pack', fill='x', pady=(0, 7))

    def show_page(tab, page): st8['tab'] = tab; go(page)
    def seen(t): return t not in look['hide']

    def goal_now(c):                              # (phase, part of it done, [what is short])
        n = min(5, c.phase or 1); todo_ = groups_on(f'Phase {n}', c, costs)[0]
        if not todo_: return n, 1, []
        rows = todo_[0][1]; return n, sum(min(1, h / q) for _, h, q in rows) / len(rows), [(costs['names'].get(i, i), q - h) for i, h, q in rows if h < q]

    def tasks(c):                                 # [(name, 'mam' or 'tier', part, how many still, can it be unlocked now)]
        out = []
        for p in costs['pages']:
            if p == 'FICSMAS': continue
            ids = {m['name']: m['id'] for m in costs['pages'][p]}; tier = p.startswith('Tier')
            for name, rows in groups_on(p, c, costs)[0]:
                now = TIER_NEEDS.get(int(p[5:]), 0) < (c.phase or 1) if tier else can_research(ids[name], c)
                out += [(name, 'tier' if tier else 'mam', i, q - (h - c[i]), now) for i, h, q in rows]
        return out

    def can_unlock(l, c):
        by = {}
        for name, page, i, q, now in l: now and by.setdefault((name, page), []).append(c[i] >= q)
        return sorted(k for k, v in by.items() if all(v))

    def now_page(c):                              # the overview: the next stop, the goal, what is ready. Everything opens with a click
        t = trip['route']; todo_ = route_left(c) if t else []; ready_ = can_unlock(tasks(c), c); st8['title'] = 'Now'; st8['next'] = []
        if todo_ and seen('ROUTE'):
            x = todo_[0][1]; at = here(c); st8['next'].append((label(x), route.where(at, x['pos']) if at else '')); left_ = f"{len(t['stops']) - len(todo_)} of {len(t['stops'])} stops done"
            card_('NEXT STOP', label(x), (route.where(at, x['pos']) + '     ' if at else '') + left_, lambda: show_page('ROUTE', 'Stops'))
        elif routes['half'] and seen('ROUTE'): h = routes['half'][0]; card_('STOPPED HALFWAY', summary(h), f"{len(route_left(c, h))} stops", lambda: show_page('ROUTE', 'Stops'))
        n, part, short = goal_now(c); st8['next'] += short
        card_(f'PHASE {n}' + (f'   {part * 100:.0f}%' if part < 1 else ''), '\n'.join(f'{math.ceil(q):,} {k}' for k, q in short[:2]) or 'READY!', (f"{len(short) - 2} more thing{'s' * (len(short) != 3)}" if len(short) > 2 else '') if short else '', lambda: show_page('PHASES', f'Phase {n}'), OR if short else OK); meter(part)
        if ready_:
            p_ = 'MAM' if ready_[0][1] == 'mam' and seen('MAM') else 'TIERS'; card_('YOU CAN UNLOCK', '\n'.join(k for k, _ in ready_[:2]), f"{len(ready_) - 2} more thing{'s' * (len(ready_) != 3)}" if len(ready_) > 2 else '', lambda: put_question('What can I research now?'), OK)
        if c.drives and seen('DRIVES'): door('Hard Drives', f'Which to pick ({len(c.drives)})', lambda: show_page('DRIVES', 'Waiting'), OK)
        return set()

    def find_page(c):
        t = trip['route']; left_ = len(route_left(c)) if t else 0; st8['title'] = 'Find'; st8['next'] = []
        if seen('ROUTE'):
            if left_: door('My route', f'{left_} stops', lambda: show_page('ROUTE', 'Stops'), OK)
            elif routes['half']: door('My route', 'STOPPED HALFWAY', lambda: show_page('ROUTE', 'Stops'), OR)
            door('New route', 'Pick loot', lambda: show_page('ROUTE', 'Pick'))
        if seen('MAP'): door('Map', 'Nodes, My buildings, Loot still out there', lambda: go(tab='MAP'))
        if seen('ROUTE'): door('Best place to build', 'Iron, Copper, Oil, Coal', lambda: show_page('ROUTE', 'Spots'))
        return set()

    def make_page(c):
        w = getattr(c, 'watt', None) or {}; made, total = w.get('made', 0), w.get('total', 0); st8['title'] = 'Factory'; st8['next'] = []; nm = lambda i: lang.tr(costs['names'].get(i, i))
        if seen('PLAN'): door('Factory plan', ', '.join(f'{round(q, 1):g} {nm(i)}' for i, q in list(making.items())[:2]) + ' a minute' if making else 'Pick a part to plan', lambda: go(tab='PLAN'), OK if making else None)
        if seen('WATT'): door('Power', f'You make {made:,} MW now', lambda: go(tab='WATT'), HOT if total > made else None)
        if seen('SITES'): door('MY FACTORIES' if lang.now != 'en' else 'My factories', 'what they make' if lang.now != 'en' else 'What they make', lambda: go(tab='SITES'))
        door('Build list', f"{len(todo)} thing{'s' * (len(todo) != 1)}" if todo else 'Parts to build it', lambda: go(tab='LIST'), OK if todo else None)
        return set()

    def grow_page(c):
        n, part, _ = goal_now(c); l = can_unlock(tasks(c), c); mam_, hub = (sum(p == x for _, p in l) for x in ('mam', 'tier')); st8['title'] = 'Progress'; st8['next'] = []; made = coupon_state(c.sunk[0])[0]
        door('Space Elevator', f'Phase {n}: {part * 100:.0f}%', lambda: show_page('PHASES', f'Phase {n}'))
        if seen('TIERS'): door('Milestones', f'READY: {hub}' if hub else '', lambda: go(tab='TIERS'), OK if hub else None)
        if seen('MAM'): door('MAM', f'READY: {mam_}' if mam_ else '', lambda: go(tab='MAM'), OK if mam_ else None)
        if seen('DRIVES'): door('Hard Drives', f'Which to pick ({len(c.drives)})' if c.drives else 'Best recipe to look for', lambda: go(tab='DRIVES'), OK if c.drives else None)
        if seen('SINK'): door('COUPONS' if lang.now != 'en' else 'Coupons', '', lambda: go(tab='SINK'))
        return set()

    def world(c):                                 # what the question box may look at
        D = rater.d; info = POWER_INFO or POWER_INFO.update(load_drives()) or POWER_INFO; names = costs['names']; ids = {}; rec = {i: v for i, v in st8['recs'].items() if i not in costs['raw']}; l = tasks(c)
        for i in [*costs['raw'], *costs['fluid'], *rec, *costs['points'], *(x[2] for x in l), *(i for i in c if c[i] > 0), *(i for l_ in costs['pages'].values() for m in l_ for i, _ in m['cost'])]: names.get(i) and ids.setdefault(names[i], i)
        back_ids = {v: k for k, v in names.items()}; [ids.setdefault(k, back_ids.get(k)) for k in {x[0] for x in LOOT}]; ids.setdefault('Geyser', 'Geyser'); loot, nodes = {}, {}
        for x in LOOT: x[3] not in c.taken and loot.setdefault(x[0], []).append((x[3], x[1], x[2]))
        for k, q, p in c.nodes: nodes.setdefault(names.get(k, k), []).append((q, p))
        def lies(where):                          # what it lies in, in words, and the place
            if where in ('depot', 'belt'): return {'depot': 'Dimensional Depot', 'belt': 'On conveyors'}[where], None
            if 'Char_Player' in where: return ('Your pockets' if not c.mates or c.who and c.who in where else 'POCKETS' if not c.who else 'Pockets of your friend'), None
            k = re.sub(r'_C_\d+$', '', where); return info['names'].get(k + '_C') or ('a crate' if 'Crate' in where else re.sub(r'^Build_|^BP_', '', k)), c.where.get(where)
        alt = {i: costs['names'].get(i) for i in ids.values()}; w = types.SimpleNamespace(kinds={x[0] for x in LOOT}, items=ids, names=names, have=c, me=here(c), loot=loot, nodes=nodes, boxes=[(i, n, x) for i, n, x in c.boxes], recipes=rec, raw={*costs['raw'], *costs['fluid']}, tr=lang.tr, last=st8.get('about'), costs=l, tasks=sorted({m['name'] for p in costs['pages'] if p != 'FICSMAS' for m in costs['pages'][p]}), plannable=set(rater.std),
            maker={r['out'][0][0]: info['names'].get(r['maker'], '') for r in D['recipes'].values() if not r['alt'] and r['out']}, power=st8['power'].partition('\n')[0], next=None)
        cache = {}; w.boxes = [(i, n, cache.get(x) or cache.setdefault(x, lies(x))) for i, n, x in w.boxes]; w.way = lambda p: route.where(w.me, p); left_ = route_left(c) if trip['route'] else []
        if left_: w.next = f'{label(left_[0][1])}' + (f", {w.way(left_[0][1]['pos'])}" if w.me else '')
        return w

    def put_question(text): asker.delete(0, 'end'); asker.insert(0, text); asker.config(fg=FG); st8['asked'] = text; changed()

    def answer_page(c):                           # the answer, or while the box is empty what you can ask
        st8['title'] = 'Answer'; st8['next'] = []; text = st8['asked']
        if not text:
            title('Try one of these', DIM)
            for x in ask.EXAMPLES: door(x, '', lambda x=x: put_question(x))
            return set()
        w = world(c); a = ask.answer(text, w) or {'title': 'I did not get that', 'lines': [], 'do': []}; st8['about'] = w.last; col = {'big': FG, 'text': FG, 'dim': DIM, 'good': OK, 'hot': HOT}
        f = row(6); tell(f, a['title'], OR, True); small(f, '\u2715', ask_close, side='right')
        for kind, x in a['lines']:
            if kind == 'big': put(make(tk.Label, body, text=x, fg=FG, font=('Segoe UI', 14, 'bold'), anchor='w', justify='left', wraplength=WIDE - 22), 'grid', row=body._n, columnspan=4, sticky='w', pady=(2, 2)); body._n += 1
            else: tell(row(2), x, col[kind])
        def do_(x):
            what, k = x[1], x[2]
            if what == 'ask': put_question(k)
            elif what == 'go': go(tab=k)
            elif what == 'page': show_page(k, x[3])
            elif what == 'route': n = sum(q for _, q, _ in w.loot.get(k, ())); i = w.items.get(k); lack = max(0, sum(q for _, _, j, q, now in w.costs if j == i and now) - c[i]) if i else 0; trip['want'] = {k: min(n, math.ceil(lack) or (5 if n > 5 else n))}; st8['zero'] = False; show_page('ROUTE', 'Pick')
            elif what == 'map':
                key = k if k in [a for a, _ in LOOTS] else w.items.get(k) if w.items.get(k) in ORES else 'parts'; key in chart['on'] or chart['on'].append(key); go(tab='MAP')
            elif what == 'spots': spot['kind'] = k; show_page('ROUTE', 'Spots')
            elif what == 'plan': making.setdefault(k, 5); go(tab='PLAN')
        for n, x in enumerate(a['do']): small(row(6 if not n else 2), x[0], lambda x=x: do_(x), 'main' if not n and x[1] != 'ask' else False, fill='x', expand=True, padx=0)
        return set()

    def ask_close(): st8['asked'] = None; asker.delete(0, 'end'); ask_end(); changed()

    HOLD = lambda: 'Ask me:  closest caterium...' if lang.now == 'en' else lang.tr('Ask me') + '...'
    def ask_start(e=None):                        # typing: only now the tracker takes the keyboard, the game gets it back after Enter or Esc
        if st8['asking']: return
        st8['front'] = u.GetForegroundWindow(); st8['asking'] = True; st8['asked'] = None; asker.delete(0, 'end'); asker.config(fg=FG)
        u.SetWindowLongPtrW(hwnd, -20, u.GetWindowLongPtrW(hwnd, -20) & ~0x08000000); u.SetForegroundWindow(wintypes.HWND(hwnd)); asker.focus_force(); changed(); return 'break'

    def ask_end():
        if not st8['asking']: return st8['asked'] or (asker.delete(0, 'end'), asker.insert(0, HOLD()), asker.config(fg=DIM))
        st8['asking'] = False; u.SetWindowLongPtrW(hwnd, -20, u.GetWindowLongPtrW(hwnd, -20) | 0x08000000); r.focus_set(); st8.get('front') and st8['front'] != hwnd and u.SetForegroundWindow(wintypes.HWND(st8['front']))
        if not st8['asked']: asker.delete(0, 'end'); asker.insert(0, HOLD()); asker.config(fg=DIM)

    def ask_go(e=None):
        text = asker.get().strip()
        if text: st8['asked'] = text
        ask_end(); changed(); return 'break'
    asker.insert(0, HOLD()); asker.bind('<Button-1>', ask_start); asker.bind('<Return>', ask_go); asker.bind('<Escape>', lambda e: ask_close()); r.ask = put_question

    def friends_page(c):                          # MULTIPLAYER: everything for two or more
        st8['title'] = 'Multiplayer'; st8['next'] = [('Multiplayer', '')]; share_box(c)
        if c.mates: small(row(6), 'Our bags together', lambda: (trip.update(both=not trip.get('both')), changed()), bool(trip.get('both')))
        if not together.here(st8['world']): return set()
        D = rater.d; nm = lambda i: lang.tr(costs['names'].get(i) or D['names'].get(i, i)); num = lambda q: f'{round(q, 1):,g}'
        title('FACTORY PLAN', size=10)
        if making: small(row(2), 'Share my factory plan', lambda: (together.on.update(plan=not together.on.get('plan')), together_tick(), changed()), bool(together.on.get('plan')))
        else: small(row(2), 'Factory plan', lambda: go(tab='PLAN'))
        for who, n in sorted(together.friends.items()):
            l = {i: q for i, q in n['plan'].items() if i in rater.std}
            if not l: continue
            tell(row(6), 'The factory plan of your friend', OK, True)
            for i, q in l.items(): tell(row(), f'{num(q)} {nm(i)} a minute', LEFT)
            if any(making.get(i, 0) < q for i, q in l.items()): small(row(3), 'Add it to my plan', lambda l=l: (making.update({i: max(q, making.get(i, 0)) for i, q in l.items()}), go(tab='PLAN')), 'main')
        return set()

    def share_box(c):                             # PLAY TOGETHER: the code, who is there, their route
        on, here_ = together.on, together.here(st8['world'])
        if on and together.why: tell(row(4), together.why, HOT)
        for who, n in sorted(together.friends.items()) if here_ else ():
            left = [x for x in n['stops'] if any(q[2] not in c.taken for q in x['items'])]
            if not left or n['with'] or trip['route'] and trip['route'].get('with') == who: continue
            f = row(4); words = f'The route of your friend: {len(left)} stops'; tell(f, words, OK, True); f = row(2) if crowded(words, 'Take the same route') else f; small(f, 'Take the same route', lambda who=who: same_route(who), 'main', side='right', padx=(4, 0))
        title('Play together' + (f": {on['world'] or 'on'}" if on else ''), OK if on else None, size=10)
        if not on:
            tell(row(3), "See the same world and each other's routes. What one of you takes disappears for both."); f = row(4)
            small(f, 'Share this world', lambda: (together.start(st8['world']), changed()), 'main') if st8['world'] else None
            small(row(3), 'Join with the code you copied', join_copied)
            if st8.get('no_code'): tell(row(2), 'There is no code in what you copied', HOT)
            tell(row(3), 'It goes over the internet, locked with your code. Give the code only to friends: it shows them this world.', DIM); return
        if on['host']: f = row(4); tell(f, 'Your code:'); tell(f, on['code'], OR, True); copy = time.time() - st8['copied'] < 2 and st8['which'] == 'share'; small(f, 'Copied!' if copy else 'Copy', lambda: copy_text(on['code'], 'share'), copy and 'main', side='right', padx=(4, 0))
        if not together.why: tell(row(3), 'Connected' if together.friends else 'Waiting for your friend...', OK if together.friends else DIM)
        if on['host'] and not is_open('PioneerTrackerKeep'): tell(row(3), 'Keep the tracker open while you play. Your friend gets no new saves without it.', DIM)
        small(row(4), 'Stop sharing', lambda: (together.stop(), changed()))

    def join_copied():                            # the window never takes the keyboard, so the code comes from what was copied
        try: code = share.clean(r.clipboard_get())
        except tk.TclError: code = None
        st8['no_code'] = not code
        if code: together.join(code); remember()
        if st8['data']: changed()
        elif not code: news.config(text=lang.tr('There is no code in what you copied'), bg=HOT); st8['no_until'] = time.time() + 4
        else: news.config(text=lang.tr('Waiting for your friend...'), bg=GOOD)

    def same_route(who):
        n = together.friends.get(who); c = st8['data'][0]
        if not n or not n['stops']: return
        pause(); st8['resume'] = False; trip['route'] = {'start': time.time(), 'stops': json.loads(json.dumps(n['stops'])), 'got': [], 'back': n['back'], 'main': n['main'], 'with': who, 'walked': 0, 'saw': st8['time'], 'was': list(c.me) if c.me else None}; go('Stops')

    def together_tick():                          # what the others have, and what they see of you
        if together.on and not together.on['world'] and together.file() and (n := session(together.file())): together.on['world'] = n; remember()
        if not st8['data']: return
        c, t = st8['data'][0], trip['route']; here_ = together.here(st8['world']); on_way = here_ and t and not t.get('ended') and not st8['resume']
        if here_: together.tell([x for x in ({'pos': x['pos'], 'items': [q for q in x['items'] if q[2] not in c.taken]} for x in (t['stops'][i] for i in stops_left(t, c.taken))) if x['items']] if on_way else [], bool(t and t['back']), bool(on_way and t.get('with') in together.friends), sorted(aims(t)) if on_way else [], making)
        if together.friends and here_ and 'both' not in trip: trip['both'] = True; together.changed = True      # two people carry more; can be turned off under Pick loot
        if not together.changed: return
        together.changed = False; n = together.friends.get(t.get('with')) if on_way else None
        if n and n['stops']:                      # you walk the same route: when it is planned again, so is yours
            left = {i for i, _ in route_left(c)}; skipped = {q[2] for i in t['got'] if i < len(t['stops']) for q in t['stops'][i]['items']}; ids = lambda l: [{q[2] for q in x['items']} - c.taken for x in l]
            new = [x for x in n['stops'] if not {q[2] for q in x['items']} <= skipped | c.taken]
            if new and ids(new) != ids([x for i, x in enumerate(t['stops']) if i in left]):
                t['got'] = [m for m, i in enumerate(i for i in range(len(t['stops'])) if i not in left) if i in t['got']]; t['stops'] = [x for i, x in enumerate(t['stops']) if i not in left] + json.loads(json.dumps(new)); t['main'], t['to'] = sorted({*(t.get('main') or ()), *n['main']}), None
        gps_taken(c); remember(); draw(*st8['data'])

    def copy_one(f, pos, which):                  # the coordinates of one place, the way the map shows them
        on = time.time() - st8['copied'] < 2 and st8['which'] == which
        small(f, 'Copied!' if on else 'Copy', lambda: copy_text(f'{pos[0]:.0f}, {pos[1]:.0f}', which), on and 'main', side='right', padx=(4, 0))

    def copy_text(text, which):
        r.clipboard_clear(); r.clipboard_append(text); st8['copied'], st8['which'] = time.time(), which; changed()
        r.after(2100, lambda: st8['data'] and draw(*st8['data']))

    PURE = (('impure', '#d23430'), ('normal', '#f29a18'), ('pure', '#5fbf3a'))      # the colours the map sites use
    ORES = {'OreIron': ('Iron', '#d64933'), 'OreCopper': ('Copper', '#f08a2c'), 'Stone': ('Limestone', '#f4ead0'), 'Coal': ('Coal', '#5d6370'), 'OreGold': ('Caterium', '#ffd23c'), 'RawQuartz': ('Quartz', '#f58fd0'), 'Sulfur': ('Sulfur', '#d9f03a'), 'OreBauxite': ('Bauxite', '#8a4a2b'), 'OreUranium': ('Uranium', '#35d04a'), 'SAM': ('SAM', '#8e5bff'), 'LiquidOil': ('Oil', '#15171d'), 'Geyser': ('Geysers', '#ffffff')}

    LOOTS = (('Somersloop', '#e2483d'), ('Mercer Sphere', '#a14be0'), ('Crash Pod', '#e08a3c'), ('Blue Power Slug', '#5fb6e8'), ('Yellow Power Slug', '#f2c94c'), ('Purple Power Slug', '#c06be8'))

    def map_page(c):                              # the map, and under it what to show on it. It starts with only you and your route
        st8['title'] = 'Map'; on = chart['on']; st8['next'] = [('Map', '')]; stops = route_left(c) if trip['route'] else []
        def flip_(k): on.remove(k) if k in on else on.append(k); changed()
        def all_(l): off = all(k in on for k in l); on[:] = [x for x in on if x not in l] + ([] if off else list(l)); changed()
        def chips(l, across=4):                   # [(key, words, picture)]
            f = row(3, 'grid'); columns(f, across)
            for i, (k, text, art) in enumerate(l):
                lit = k in on; art = art and st8['atlas'].picture(art)
                put(make(tk.Button, f, 'art' if art else '', do=lambda k=k: flip_(k), text=text, bg=SEL if lit else BTN, fg=OR if lit else DIM, font=('Segoe UI Semibold', 9), pady=2, padx=4, wraplength=(WIDE - 40) // across - 34, **({'image': art, 'compound': 'left'} if art else {})), 'grid', row=i // across, column=i % across, sticky='nswe', padx=1, pady=1)
        map_open(c, stops); chips([('me', 'You', None), ('route', f'My route ({len(stops)})' if stops else 'My route', None), ('built', 'My buildings', None), ('bases', 'Build spots', None)])
        if stops: x = stops[0]; tell(row(4), f"You are going here: {label(x[1])}" if trip['route'].get('to') else f"Next stop: {label(x[1])}", OR, True); st8['far'] = tell(row(), far(c, x[1]['pos']), DIM), x[1]['pos']
        else: st8['far'] = None
        if stops: small(row(3), 'SMALL MAP', lambda: (st8.update(mini=True), changed()), 'main')
        elif 'route' in on: small(row(4), 'Pick loot', lambda: go(tab='ROUTE'))
        n_ = sum(k in on for k in ORES)
        if unfold(('map', 'ore'), 'Nodes' + (f' ({n_})' if n_ else '')):
            chips([(k, f'{name} ({sum(n[0] == k for n in c.nodes + c.busy)})', k) for k, (name, _) in ORES.items()]); small(row(3), 'All on or off', lambda: all_(list(ORES))); f = row(3, 'grid'); columns(f, 3)
            for i, (word, colour) in enumerate(PURE): lit = 'no ' + word not in on; put(make(tk.Button, f, do=lambda w=word: flip_('no ' + w), text='\u25cf ' + word.capitalize(), bg=SEL if lit else BTN, fg=colour if lit else DIM, font=('Segoe UI', 10, 'bold'), pady=2), 'grid', column=i, sticky='we', padx=1)
        kinds = [k for k, _ in LOOTS]; n_ = sum(k in on for k in kinds + ['parts'])
        if unfold(('map', 'loot'), 'Loot still out there' + (f' ({n_})' if n_ else '')): left = Counter(l[0] if l[0] in kinds else 'parts' for l in LOOT if l[3] not in c.taken); chips([(k, f'{k} ({left[k]})', k) for k in kinds] + [('parts', f"Parts ({left['parts']})", None)], 3); small(row(3), 'All on or off', lambda: all_(kinds + ['parts']))
        if not c.me: tell(row(2), 'Your position is not in this save', HOT)
        if st8.get('drawn') == 'busy': tell(row(4), 'Getting the pictures from your game. This happens once.', OR)
        elif st8.get('drawn') == 'none': tell(row(4), 'The map could not be read from your game', HOT)
        return set()

    def map_layers(c):
        on, out, say = chart['on'], [], lambda name, p, more='': f'{name}{more}\n{p[0]:.0f}, {p[1]:.0f}' + (f'\n{lang.tr(route.where(c.me, p))}' if c.me else ''); at_ = lambda name, p, more='': (p[0], p[1], say(name, p, more))
        if 'built' in on:
            for k, colour in (('Machines', '#e8eaf0'), ('Generators', '#ffe14d'), ('Miners and pumps', '#7fd8c4'), ('Stations', '#6fa8ff')): out.append((None, colour, '#0b0d12', [at_(POWER_INFO.get('names', {}).get(b, b[6:-2]), p) for b, p in getattr(c, 'places', {}).get(k, ())]))
        for k, (name, colour) in ORES.items():
            if k in on: out += [(k, colour, ring, [at_(lang.tr(name), n[2], ', ' + lang.tr(word) + (f"\n\u2713 {lang.tr('Your miners')}" if busy else '')) for n in l if n[0] == k and n[1] == p], busy) for busy, l in ((False, c.nodes), (True, c.busy)) for p, (word, ring) in enumerate(PURE) if 'no ' + word not in on]
        for k, colour in LOOTS:
            if k in on: out.append((k, colour, '#e8eaf0', [at_(lang.tr(k), l[2]) for l in LOOT if l[0] == k and l[3] not in c.taken]))
        if 'parts' in on: kinds = {k for k, _ in LOOTS}; out.append((None, '#b9c2d6', '#0b0d12', [at_(f'{l[1]} {lang.tr(l[0])}', l[2]) for l in LOOT if l[0] not in kinds and l[3] not in c.taken]))
        if 'bases' in on and c.me: out.append((None, '#93e07a', '#ffffff', [at_(b['name'], b['pos']) for b in route.base_spots(c.nodes, c.me, 'Best')]))
        return out

    def map_open(c, stops):
        a = st8['atlas'] = st8.get('atlas_map')
        if not a: import mapwin; a = st8['atlas'] = st8['atlas_map'] = mapwin.Map(r, chart, lang.tr, map_kept, log_error, lambda t: (r.clipboard_clear(), r.clipboard_append(t)))
        path = map_file()
        if st8.get('drawn') is None and (not path or not chart['plain'] and not land.ready(DATA)): map_get()
        a.paint((BG, BTN, SEL, FG, DIM), Z); a.now = gps.now; a.show(path, map_layers(c), here(c) if 'me' in chart['on'] else None, [(i + 1, x['pos'][0], x['pos'][1], f"{i + 1}. {label(x)}\n{x['pos'][0]:.0f}, {x['pos'][1]:.0f}") for i, x in stops] if 'route' in chart['on'] else [])

    def gps_taken(c):                             # what is gone in the running game, before it is in a save. True if that is news
        live_ = gps.taken(GPS_KINDS) - c.kept if gps.now and gps.now['world'] == st8['world'] else set(); new = c.kept | live_ | ticked(); c.live = live_; had = trip['route'] and route_left(c)
        if together.here(st8['world']):
            fresh_ = live_ - set(together.on['ticks']); fresh_ and together.tick(fresh_); new = new | together.gone(st8['time'])
        was_, c.taken = c.taken, new
        if had and not route_left(c): trip['route']['planned'] = None      # the last stop, and the mod saw it: do not wait for a save
        return was_ != new

    def gps_tick():                               # every two seconds at most, that is how often the mod writes
        if time.time() < st8.get('gps_at', 0): return
        st8['gps_at'] = time.time() + 2
        if not st8['data']: return
        c = st8['data'][0]; new = gps.read()
        gps.send(st8['world'] or '', [x['pos'] for _, x in route_left(c)] if trip['route'] and not trip['route'].get('ended') and not st8['resume'] else [])
        if not new: return
        if gps_taken(c): return draw(*st8['data'])
        if not st8['shown']: return
        if st8['mini']: arrow(c)
        elif st8.get('atlas_map') and st8['atlas_map'].on:
            st8['atlas_map'].live(gps.now, here(c) if 'me' in chart['on'] else None)
            if st8.get('far'): w = st8['far'][0]; w._o['text'] = lang.tr(far(c, st8['far'][1])); w.config(text=w._o['text'])

    def map_kept(at): chart['at'] = [round(v, 3) for v in at]; st8.get('atwait') and r.after_cancel(st8['atwait']); st8['atwait'] = r.after(1500, lambda: (st8.update(atwait=None), remember()))

    def map_size():                               # the MAP page has a size of its own: a map needs more room than a list
        nonlocal WIDE, HIGH
        m = (st8['tab'] if st8['tab'] in ('MAP', 'PLOT') else 'FLOW' if st8['tab'] in ('FLOW', 'SITES') or st8['tab'] == 'SINK' and st8['page'] == 'Board' else None) if not (st8['asked'] or st8['asking']) else None
        if m == st8.get('slim_is'): return
        was_, st8['slim_is'] = st8.get('slim_is'), m
        if was_: st8['atlas'].hide(); st8['atlas'].f.grid_remove()
        if m and was_: return                     # from the map to a drawing: the same size
        if m:
            st8['slim'] = (WIDE, HIGH); WIDE, HIGH = max(420, min(900, chart['wide'])), chart['high']; s = under(st8['left'] + 40, st8.get('top', 0) + 15)
            if s and st8['pin'] is None: WIDE = max(420, min(WIDE, s.right - st8['left'] - 30))
        else: chart.update(wide=WIDE, high=HIGH); WIDE, HIGH = st8.pop('slim'); box.grid(row=4)
        box.config(width=WIDE); box.itemconfig(inner, width=WIDE - 12)

    def map_file(): return not chart['plain'] and land.ready(DATA) or gamemap.ready(DATA)

    def map_get(): st8['drawn'] = 'busy'; threading.Thread(target=map_fetch, daemon=True).start(); r.after(300, map_wait)

    def map_fetch():                              # in a program of its own that only works when nothing else wants the processor, so the game does not feel it
        try: subprocess.run(ME + ['--map'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000040, timeout=1800)
        except (OSError, subprocess.SubprocessError): pass
        st8['mapped'] = True

    def map_wait():
        if not st8.pop('mapped', None): return r.after(300, map_wait)
        st8['drawn'] = 'done' if gamemap.ready(DATA) else 'none'; changed()

    def spots_page(c):                            # where to build: free nodes, for ore and for power
        can = {x for k in c.own for x in rater.d['gives'].get(k, ())}; nice = {'LiquidOil': 'Oil', 'Geyser': 'Geysers', 'OreIron': 'Iron', 'OreCopper': 'Copper', 'Stone': 'Limestone', 'OreGold': 'Caterium', 'RawQuartz': 'Quartz', 'OreBauxite': 'Bauxite', 'OreUranium': 'Uranium'}
        kind = spot['kind'] or ('LiquidOil' if 'Recipe_OilPump_C' in can else 'Coal' if 'Recipe_GeneratorCoal_C' in can else 'OreIron'); st8['title'] = 'Best place to build'
        base = kind == 'Base'; f = row(6, 'grid'); columns(f, 1); put(make(tk.Button, f, do=lambda: (spot.update(kind='Base'), changed()), text='WHERE TO BUILD A BASE', bg=SEL if base else BTN, fg=OR if base else FG, font=('Segoe UI', 10, 'bold'), pady=3), 'grid', sticky='we', padx=1)
        for l in (('LiquidOil', 'Coal', 'Geyser', 'OreUranium'), ('OreIron', 'OreCopper', 'Stone', 'OreGold'), ('RawQuartz', 'Sulfur', 'OreBauxite', 'SAM')):
            f = row(2, 'grid'); columns(f, 4)
            for n, k in enumerate(l):
                on = k == kind; put(make(tk.Button, f, do=lambda k=k: (spot.update(kind=k), changed()), text=nice.get(k, k), bg=SEL if on else BTN, fg=OR if on else FG, font=('Segoe UI Semibold', 10), pady=2, wraplength=(WIDE - 40) // 4), 'grid', column=n, sticky='we', padx=1)
        if not c.me: title('Your position is not in this save', HOT, 10); return set()
        if base: return bases_list(c, nice)
        l = route.build_spots(c.nodes, kind, c.me, spot['sort'])[:10]; mk = 3 if 'Recipe_MinerMk3_C' in can else 2 if 'Recipe_MinerMk2_C' in can else 1; each = 60 * 2 ** (mk - 1)
        f = row(8)
        small(f, 'Sort: ' + spot['sort'], lambda: (spot.update(sort=route.SORTS[(route.SORTS.index(spot['sort']) + 1) % 3]), changed()), 'main')
        need = {'LiquidOil': ('Recipe_OilPump_C', 'Oil Processing (Tier 5)'), 'Coal': ('Recipe_GeneratorCoal_C', 'Coal Power (Tier 3)'), 'Geyser': ('Recipe_GeneratorGeoThermal_C', 'Geothermal Generator (MAM, Caterium)')}.get(kind)
        if need and need[0] not in can: tell(row(4), f'You still have to unlock {need[1]}.', HOT)
        if kind == 'Coal': tell(row(4), 'Coal Generators need water, so spots next to water come first. Best: the most coal in total.', DIM)
        if c.odd: tell(row(4), 'This world has its own nodes. They are read from your save.', DIM)
        if not l: title('None left', OK, 11)
        for i, x in enumerate(l):
            f = row(8); tell(f, f"{i + 1}.  {x['pos'][0]:.0f}, {x['pos'][1]:.0f}", OR, True); tell(f, route.where(c.me, x['pos']), DIM); copy_one(f, x['pos'], i)
            tell(row(), about(x)); n = x['size']
            if kind == 'LiquidOil': text = f"{n * 120:,.0f} oil a minute, about {n * 120 / 30 * 250 - n * 60 - sum(x['pure']) * 40:,.0f} MW with Fuel Generators"
            elif kind == 'Coal': text = f"{n * each:,.0f} a minute with Miner Mk.{mk}, enough for {n * each / 15 * 75:,.0f} MW"
            elif kind == 'Geyser': text = f"{n * 200:,.0f} MW on average, needs no fuel"
            else: text = f"{n * each:,.0f} a minute with Miner Mk.{mk}"
            tell(row(), text, OK)
            if kind == 'Coal': a = x['water']; tell(row(), f"Water {max(10, round(a[0], -1)):.0f} m away" + (f", {a[1]:.0f} m lower" if a[1] >= 5 else f", {-a[1]:.0f} m higher" if a[1] <= -5 else '') if a else 'No water close by', '#8ab8ea' if x['wet'] else '#e39a80')
            if not i: st8['next'] = [(f"{x['pos'][0]:.0f}, {x['pos'][1]:.0f}", route.where(c.me, x['pos'])), (nice.get(kind, kind) + ': ' + about(x), '')]
        return set()

    def bases_list(c, nice):                      # places for a main base, from guides and players, with what is around them in this world
        by = spot.get('by', 'Best'); by = by if by in route.BASE_SORTS else 'Best'; l = route.base_spots(c.nodes, c.me, by); f = row(8)
        def sort_(): spot['by'] = route.BASE_SORTS[(route.BASE_SORTS.index(by) + 1) % len(route.BASE_SORTS)]; changed()
        small(f, 'Sort: ' + by, sort_, 'main')
        for i, b in enumerate(l):
            f = row(10); tell(f, f"{i + 1}.  {b['name']}", OR, True); tell(f, b['area'], DIM); copy_one(f, b['pos'], i)
            tell(row(), f"{b['pos'][0]}, {b['pos'][1]}   {route.where(c.me, b['pos'])}", DIM); tell(row(), b['good'] + '.')
            tell(row(), 'Close by: ' + ', '.join(f'{n} {nice.get(k, k)}' for k, n in sorted(b['near'].items(), key=lambda a: -a[1])[:6]), OK); tell(row(), b['bad'] + '.', '#e39a80')
            if by == 'Popular': tell(row(), f"In {b['guides']} of 3 guides" + (f", {b['players']} player{'s' * (b['players'] != 1)} on Steam" if b['players'] else ''), DIM)
            if not i: st8['next'] = [(b['name'], route.where(c.me, b['pos'])), (f"{b['pos'][0]}, {b['pos'][1]}", '')]
        return set()

    def about(x): return ', '.join(f'{n} {w}' for n, w in zip(x['pure'][::-1], ('pure', 'normal', 'impure')) if n)

    def stops_list(c):
        t = trip['route']; done = set()
        if not t: st8['title'] = 'No route yet'; title('NO ROUTE YET', OR, 11); tell(row(), 'Pick what you want under "1. Pick loot", then press START THIS ROUTE.'); return done
        have = {v: c[k] for k, v in costs['names'].items() if k in c}; todo = route_left(c)
        done = {f'Stop {i + 1}' for i in range(len(t['stops']))} - {f'Stop {i + 1}' for i, _ in todo}
        live = isinstance(t.get('want'), dict) and bool(c.pockets)
        if live and t.get('full'):
            near_ = storage(c); st8['title'] = 'Empty your pockets first'; title('EMPTY YOUR POCKETS FIRST', HOT, 13); tell(row(), f"{len(c.pockets[1])} of {c.pockets[0]} slots are used. Empty them and save, then the route goes on from there."); st8['next'] = [('Empty your pockets first', route.where(c.me, near_) if near_ and c.me else '')]
            if near_ and c.me: f = row(2); tell(f, 'Closest storage:', DIM); tell(f, route.where(c.me, near_), OR, True)
            small(row(3), 'Plan again from here', lambda: (t.update(full=False), replan(c, True), changed()))
        if not todo and live and goes_on(c, t):
            if not t.get('full'): title('PLANNING THE NEXT PART...', OR, 11); small(row(4), 'Plan again from here', lambda: (replan(c, True), changed())); small(row(3), 'Stop route', lambda: (pause(), go('Pick')))
            return done
        if not todo:
            st8['title'] = 'Route is done!'; title('ROUTE IS DONE!', OK, 16); t.get('over') and title('NOTHING IN REACH', DIM, 10); small(row(6), 'Plan a new one', lambda: go('Pick')); return done
        me = here(c) or todo[0][1]['pos']; km = route.tour_len(me, [x for _, x in todo], t['back']) / 1000
        f = row(4); tell(f, f"{len(done)} of {len(t['stops'])} done", OK, True); tell(f, f'{km:.1f} km', DIM, side='right'); meter(len(done) / len(t['stops']))
        path = [me] + [x['pos'] for _, x in todo] + ([me] if t['back'] else [])
        pods = route.passing(path, LOOT, c.taken | {q[2] for x in t['stops'] for q in x['items']}, trip) if trip['pods'] else {}
        space = room(c, 'now'); bag = Counter()
        if space:
            for _, x in todo:
                for q in x['items']: bag[q[0]] += q[1]
            need = route.slots(bag, space); slots_ = f"Needs {need} slot{'s' * (need != 1)}, " + (f"you have {space['free']} free." if space['free'] else 'no free slots.'); bag = Counter()
        def options_():                           # what you rarely need, behind one line at the bottom
            if not unfold(('route', 'more'), 'Options') and not st8['made']: return
            if space: tell(row(3), slots_, DIM)
            if t.get('why') and not t.get('full'): tell(row(), 'PLANNED AGAIN: ' + t['why'], DIM)
            f = row(4); small(f, 'Making the copy...' if st8['made'] == 'busy' else 'ADD STOPS TO MY MAP', lambda: st8['made'] == 'busy' or (map_copy(c), changed())) if st8['key'][0] != together.file() else None      # not in the world of a friend: the copy would go nowhere
            if live and not t.get('full'): small(row(4), 'Plan again from here', lambda: (replan(c, True), changed()))
            f = row(4); small(f, 'Crash pods on the way', lambda: flick('pods'), trip['pods']); f = row(3) if crowded('\u2713 Crash pods on the way', 'Stop route') else f; small(f, 'Stop route', lambda: (pause(), go('Pick')), side='right', padx=(4, 0))
            if st8['made'] == 'in': tell(row(4), 'Loaded! Your stops are on your map and compass, called R1, R2 and so on.', OK)
            elif st8['made'] and st8['made'] != 'busy':
                ok, text = st8['made']
                if ok:
                    tell(row(4), 'READY. Now in the game:', OK, True); tell(row(), '1.  Save, then quit to the main menu'); tell(row(), '2.  Press Continue')
                    tell(row(), f'If Continue does not take it: Load Game, then {text}. Each time you save, this copy is remade, so nothing gets lost.', DIM)
                else: tell(row(4), f'Could not make the copy: {text}. Your saves are untouched.', HOT)
        leave = t.setdefault('leave', [])         # crash pods on the way that you do not want
        def choose(name): leave.remove(name) if name in leave else leave.append(name); changed()
        def add_stops(new):                       # [(before which stop, stop)] in order: the ones after them move up
            for at_, st in reversed(new):
                t['got'] = [g + (g >= at_) for g in t['got']]; t['stops'].insert(at_, {'pos': st['pos'], 'items': [list(q[:3]) for q in st['items']]})
            changed()
        extra_ = t.setdefault('extra', [])        # other things around a stop that you want too
        mine = {q[2] for x in t['stops'] for q in x['items']} - set(extra_); shown_ = {p[3] for l in pods.values() for _, p in l}
        by_stop = {i: [a for a in route.nearby(x['pos'], LOOT, c.taken | mine | shown_, trip) if a[1][3] not in extra_ or any(q[2] == a[1][3] for q in t['stops'][i]['items'])] for i, x in todo}
        at_stops = {l[3] for v in by_stop.values() for _, l in v}
        def take(i, l):                           # put it on the stop, or take it off again
            items = t['stops'][i]['items']
            if l[3] in extra_: extra_.remove(l[3]); items[:] = [q for q in items if q[2] != l[3]]
            else: extra_.append(l[3]); items.append([l[0], l[1], l[3]])
            changed()
        ids_ = {v: k for k, v in costs['names'].items()}; kinds_ = {l[0] for l in LOOT}
        def lack(now): need_ = still_needed(c, costs, st8['recs'], 'now' if now else 'later'); return {k: n for k in kinds_ if (n := math.ceil(need_[ids_.get(k)] - c[ids_.get(k)])) > 0}      # parts you do not have enough of
        short, later = lack(True), lack(False); LATER = '#8ab8ea'      # green: of use now, blue: for something that is still locked
        def also(key_, pos, l, known, i=None):    # drop-down with what else lies around a place, what you need first. known: warnings that are already there
            use = sum(p[0] in short for _, p in l); soon = sum(p[0] in later and p[0] not in short for _, p in l); rank = lambda k: 0 if k in short else 1 if k in later else 2
            if not l or not unfold(('also', key_), f'Also here ({len(l)})' + (f', {use} you need now' if use else ''), OK if use else LATER if soon else DIM): return
            for off, p in sorted(l, key=lambda a: rank(a[1][0])):
                yes = p[3] in extra_; f = row(3); tell(f, f'{p[1]} {p[0]}', (OK, LATER, FG)[rank(p[0])], True)
                if i is not None: small(f, 'Take it', lambda p=p: take(i, p), yes, side='right', padx=(4, 0))
                copy_one(f, p[2], p[3]); note = [w for w in route.warnings({'items': [(p[0], p[1], p[3], p[4])]}, have) if w not in known]
                g = row(); tell(g, f'{p[2][0]:.0f}, {p[2][1]:.0f}', FG); off >= 10 and tell(g, route.where(pos, p[2]), DIM)
                if rank(p[0]) < 2: tell(g, f'you need {short[p[0]]:,} more now' if p[0] in short else f'{later[p[0]]:,} more for later', (OK, LATER)[rank(p[0])])
                if note: tell(row(), ', '.join(note), '#e39a80')
        def on_the_way(j):
            for off, p in sorted(pods.get(j, ()), key=lambda a: math.dist(path[j], a[1][2])):
                yes = p[3] not in leave; f = row(8); tell(f, f"+  {p[2][0]:.0f}, {p[2][1]:.0f}", OK if yes else DIM, True); small(f, 'Take it', lambda n=p[3]: choose(n), yes, side='right', padx=(4, 0)); copy_one(f, p[2], p[3]); tell(row(), 'Crash Pod on the way' + (f', {round(off, -1):.0f} m aside' if off >= 15 else ''), DIM)
                note = route.warnings({'items': [(p[0], p[1], p[3], p[4])]}, have); tell(row(), ', '.join(note) if note else 'opens for free', DIM if not yes else '#e39a80' if note else FG)
                if yes: also(p[3], p[2], [a for a in route.nearby(p[2], LOOT, c.taken | mine | shown_ | at_stops, trip) if a[1][3] not in extra_], note)
        parts, power_ = route.to_pack([q[3] for _, x in todo for q in x['items'] if q[0] == 'Crash Pod'] + [p[4] for l in pods.values() for _, p in l if p[3] not in leave])
        def packing_():
            if not (parts or power_) or not unfold(('route', 'pack'), 'PACK THIS FOR THE CRASH PODS'): return
            line = [(me, None)]                   # everything in the order you get there: (position, crash pod on the way or None for a stop)
            for j in range(len(path) - 1):
                line += [(p[2], p) for _, p in sorted(pods.get(j, ()), key=lambda a: math.dist(path[j], a[1][2])) if p[3] not in leave]
                if j < len(todo): line.append((todo[j][1]['pos'], None))
            if t['back']: line.append((me, None))
            asks = lambda info, k: (info.get('cost') or [0])[0] == k; at_stop = lambda m: sum(p is None for _, p in line[1:m + 1])      # stops up to point m of the line
            for k, n in sorted(parts.items(), key=lambda a: -a[1]):
                first = min([m for m, (_, p) in enumerate(line) if p and asks(p[4], k)] + [m for m, (_, p) in enumerate(line) if m and p is None and at_stop(m) <= len(todo) and any(q[0] == 'Crash Pod' and asks(q[3], k) for q in todo[at_stop(m) - 1][1]['items'])])      # the first pod that wants it
                own = have.get(k, 0); way = sum(q[1] for _, x in todo[:at_stop(first - 1)] for q in x['items'] if q[0] == k); enough = own + way >= n
                tell(row(), f'{n} {k}  (you have {own:,}'.replace('have 0', 'have none') + (f', {way} on your route' if way else '') + ')', FG if enough else HOT)
                spot_ = route.pick_up([a for a, _ in line], LOOT, c.taken | {q[2] for x in t['stops'] for q in x['items']}, k, max(1, n - own - way), first - 1, trip)
                if spot_ and spot_[0] <= (200 if enough else 1000):      # only if it is worth the way
                    extra, leg, st = spot_; f = row(); tell(f, f"{sum(q[1] for q in st['items'])} at {st['pos'][0]:.0f}, {st['pos'][1]:.0f}, {max(10, round(extra, -1)):.0f} m extra", DIM if enough else OK)
                    new = [(leg + .5, leg, st)] + ([] if enough else [(m, m, {'pos': p[2], 'items': [(p[0], p[1], p[3], p[4])]}) for m, (_, p) in enumerate(line) if p and asks(p[4], k)])      # the pods it is for become stops too, so they come after it
                    small(f, 'Add stop', lambda new=new: add_stops([(todo[at_stop(m)][0] if at_stop(m) < len(todo) else len(t['stops']), x) for _, m, x in sorted(new, key=lambda a: a[0])]), side='right', padx=(4, 0)); copy_one(f, st['pos'], k)
                elif not enough: tell(row(), 'None close to your route.', DIM)
            if power_: n = max(math.ceil(p / 30) for p in power_); tell(row(), f"{n} Biomass Burner{'s' * (n > 1)}, fuel and some Cable: {len(power_)} pod{'s need' if len(power_) > 1 else ' needs'} power, up to {max(power_)} MW")
        at = me; empty_at = route.empties([x for _, x in todo], space, room(c, 'empty')) if space else set()
        for j, (i, x) in enumerate(todo):
            if j == 1:
                packing_()
                if not unfold(('route', 'all'), f'All stops ({len(todo)})'): break
            if j: on_the_way(j)
            if j in empty_at:                     # what comes after this does not fit any more: come back for it, it stays on the list
                space, bag = room(c, 'empty'), Counter()
                if j or not t.get('full'): title('EMPTY YOUR POCKETS FIRST', HOT, 11)
            if j: f = row(8); tell(f, f"{i + 1}.  {x['pos'][0]:.0f}, {x['pos'][1]:.0f}", OR, True); tell(f, route.where(at, x['pos']), DIM); f = row(2) if crowded(f"{i + 1}.  {x['pos'][0]:.0f}, {x['pos'][1]:.0f}", route.where(at, x['pos']), 'Skip', 'Copy', 'Go here') else f; small(f, 'Skip', lambda i=i: mark(i), side='right', padx=(4, 0)); copy_one(f, x['pos'], f'stop{i}'); small(f, 'Go here', lambda i=i: go_here(i), side='right', padx=(4, 0))
            n = Counter()
            for q in x['items']: n[q[0]] += q[1]
            was_ = route.slots(bag, space) if space else 0; bag.update(n); more = route.slots(bag, space) - was_ if space else 0
            if not j:                             # one big card, like the next turn in a navigation app
                card_('YOU ARE GOING HERE' if t.get('to') else 'NEXT STOP', '\n'.join(f'{q} {k}' for k, q in n.most_common()), route.where(at, x['pos']) + f"     {x['pos'][0]:.0f}, {x['pos'][1]:.0f}", None, OR, warn=', '.join(route.warnings(x, have))); f = row(4); small(f, 'SMALL MAP', lambda: (st8.update(mini=True), changed()), 'main'); small(f, 'Skip', lambda i=i: mark(i), side='right', padx=(4, 0)); copy_one(f, x['pos'], f'stop{i}'); small(f, 'Got it', lambda i=i: mark(i, True), side='right', padx=(4, 0))
            else: tell(row(), ',  '.join(f'{q} {k}' for k, q in n.most_common()) + (f"   ({more} slot{'s' * (more != 1)})" if more else ''))
            warn = route.warnings(x, have)
            if warn and j: tell(row(), ', '.join(warn), '#e39a80')
            also(f'stop{i}', x['pos'], by_stop[i], warn, i)
            if not j:
                on_the_way(0); st8['title'] = f"Stop {i + 1} of {len(t['stops'])}"
                st8['next'] = [(f"{x['pos'][0]:.0f}, {x['pos'][1]:.0f}", route.where(at, x['pos'])), (label(x), warn[0] if warn else '')]
            at = x['pos']
        else: on_the_way(len(todo)) if len(todo) > 1 else packing_()
        options_()
        return done

    def draw(c, phase):                           # hold the picture still while everything is rebuilt, so nothing flashes white
        if st8['shown']: u.LockWindowUpdate(wintypes.HWND(hwnd))
        try: return draw_all(c, phase)
        finally:
            u.LockWindowUpdate(None); frost(); fit(); ear_next()      # Windows ignores the order of the two windows while the picture is held still

    def sloop_button():
        c = st8['data'][0]
        if dbl.get(): tell(row(6), 'Somersloops to double it: 1 in a Smelter or Constructor, 2 in an Assembler or Foundry, 4 in a Manufacturer. Uses 4x the power: ' + ', '.join(f'{n} {w * c.energy:g} to {w * c.energy * 4:g}{u}' for n, w, u in (('Assembler', 15, ' MW'), ('Foundry', 16, ''), ('Constructor', 4, ''))) + '.' + (f" You have {c['WAT1']}." if c['WAT1'] else ''), DIM)
        on = dbl.get(); bg, fg = (SEL, OK) if on else (BTN, FG)
        sloop.config(text='\u2611  SOMERSLOOP PLAN: ON' if on else '\u2610  SOMERSLOOP PLAN: OFF (click)', bg=bg, fg=fg, activebackground=bg, activeforeground=fg)
        sloop.grid(row=5, column=0, sticky='we', pady=(10, 4))

    def draw_all(c, phase):
        st8['next'], st8['title'] = [], None; map_size()
        if scale(costs, rater.d, c.parts): rater.__init__(rater.d); st8['rated'] = None      # another world, other amounts
        st8['choices'] = options(c, costs, rater.d); st8['recs'] = chosen(st8['choices'], costs, picks, c.boost)
        draw_nav(c)
        start(body)
        c.own_bag = getattr(c, 'own_bag', c.pockets); c.pockets = bags(c.own_bag, c.mates, trip.get('both')); page, done = st8['page'], set(); follow(c); replan(c); route_check(c)
        if st8['asked'] or st8['asking']: sloop.grid_remove(); return finish(answer_page(c), 'From your last save')
        if st8['tab'] in HOMES: sloop.grid_remove(); return finish({'NOW': now_page, 'FIND': find_page, 'MAKE': make_page, 'GROW': grow_page}[st8['tab']](c), 'From your last save')
        if st8['tab'] == 'ROUTE': sloop.grid_remove(); return finish(pick_page(c) if page == 'Pick' else spots_page(c) if page == 'Spots' else stops_page(c), 'Straight line distances, from where you were at the last save')
        if st8['tab'] == 'MAP': sloop.grid_remove(); return finish(map_page(c), 'From your last save')
        if st8['tab'] == 'FRIENDS': sloop.grid_remove(); return finish(friends_page(c), 'From your last save')
        if st8['tab'] == 'FLOW': sloop.grid_remove(); return finish(flow_page(c), 'Uses your recipes and the costs of this world')
        if st8['tab'] == 'SITES': sloop.grid_remove(); return finish(sites_page(c), 'From your last save')
        if st8['tab'] == 'PLOT': sloop.grid_remove(); return finish(plot_page(c), 'Uses your recipes and the costs of this world')
        if st8['tab'] == 'WATT': sloop.grid_remove(); return finish(power_page(c), 'Counted for everything running at the same time')
        if st8['tab'] == 'HELP': sloop.grid_remove(); return finish(welcome_page(), 'You find this page again under ABOUT')
        if st8['tab'] == 'PLAN': sloop.grid_remove(); return finish(factory_page(c), 'Uses your recipes and the costs of this world')
        if st8['tab'] == 'GENS': sloop.grid_remove(); return finish(gens_page(c), 'Uses your recipes and the costs of this world')
        if st8['tab'] == 'LIST': sloop.grid_remove(); return finish(list_page(c), 'Uses your recipes and the costs of this world')
        if st8['tab'] == 'MINE': sloop.grid_remove(); return finish(mine_page(c), 'Uses your recipes and the costs of this world')
        if st8['tab'] == 'LOOK': sloop.grid_remove(); return finish(look_page(), 'Changes are saved right away')
        if st8['tab'] == 'DRIVES': sloop.grid_remove(); return finish(drives_page(c, page), 'Compared with the normal recipe, all the way from ore')
        if st8['tab'] == 'SINK': sloop.grid_remove(); return finish(sink_page(c) if page == 'Sink' else board_page(c) if page == 'Board' else shop_page(c), 'Prices and points come from the game files')
        two = page == 'Phase 2' and not (phase and phase > 2)
        if two:
            groups = []                           # each section: what is still short first, what is done at its bottom
            for n, have, need, i in plan(c, costs, st8['recs'], picks, dbl.get()):
                if have is None: groups.append((n, []))
                else: groups[-1][1].append((n, have, need, i))
            for head_, rows in groups:
                if rows: title(head_)
                for n, have, need, i in sorted(rows, key=lambda x: x[1] >= x[2]):
                    rec = st8['recs'].get(i) if have < need or i in st8['choices'] else None; path = ('P2', i) if rec else None
                    if line(n, have, need, 0, path): done.add(n)
                    else: st8['next'].append((n, need - have))
                    if path in st8['open']:
                        picker(i)
                        for k, q in rec[1] if have < need else ():
                            many = doubling(c, i, picks, dbl.get())
                            item(c, k, c[k], math.ceil(round((need - have) / rec[0] / many * q, 6)), path + (k,), 1)
            if dbl.get(): title('Parts are halved because 1 craft with 2 Somersloops gives double: 500 Rotors make 1,000 Smart Plating.', DIM)
            sloop_button()
        else:
            todo, fin = groups_on(page, c, costs)
            if not todo: sloop.grid_remove()
            elif dbl.get(): st8['recs'] = all_doubled(st8['choices'], costs, picks, rater.d)
            need = TIER_NEEDS.get(int(page[5:])) if page.startswith('Tier') else int(page[-1]) - 1 if page.startswith('Phase') else 0
            if need and phase and phase <= need and todo: title(f'You can collect for this already. It opens in the game after Phase {need}.', DIM)
            if todo:                              # everything on this page added up, or broken down to simple parts
                add, have = Counter(), {}
                for _, rows in todo:
                    for i, h, q in rows: add[i] += q; have[i] = have.get(i, c[i]) + h - c[i]      # stock once, plus what each one already got
                short = [i for i in add if have[i] < add[i]]; views = (['TOTAL'] if len(todo) > 1 else []) + ['BASIC CRAFTS']
                f = row(6, 'grid'); columns(f, len(views))
                for n, v in enumerate(views):
                    on = (page, v) in totals; bg, fg = (SEL, OR) if on else (BTN, FG)
                    def flip_view(v=v, on=on): totals.clear(); on or totals.add((page, v)); changed()
                    put(make(tk.Button, f, do=flip_view, text=('\u25be ' if on else '\u25b8 ') + v + (f'  ({len(short)} short)' if v == 'TOTAL' else ''), bg=bg, fg=fg, font=('Segoe UI', 11, 'bold'), pady=8), 'grid', column=n, sticky='we', padx=1)
                if (page, 'TOTAL') in totals:
                    title('EVERYTHING ADDED UP')
                    for i in sorted(short, key=lambda i: have[i] / add[i], reverse=True): item(c, i, have[i], add[i], ('TOTAL', i))
                    for i in add:
                        if i not in short: line(costs['names'].get(i) or i, have[i], add[i], key=i)
                if (page, 'BASIC CRAFTS') in totals:
                    for head_, rows in basic_parts([(i, have[i], add[i]) for i in add], c, costs, st8['recs']):
                        less = sorted((x for x in rows if x[1] < x[2]), key=lambda x: x[1] / x[2], reverse=True); enough = [x for x in rows if x[1] >= x[2]]
                        def list_(l):
                            for i, h, q in l: line(costs['names'].get(i) or i, h, q, key=i)
                        if head_ == 'INGOTS AND ORE':      # the steps before the parts above: only for who wants to see them
                            if rows and unfold(('basic', head_), f'Ingots and ore ({len(rows)})', DIM): list_(less + enough)
                            continue
                        if less: title(head_); list_(less)
                        if enough and unfold(('basic', head_), f'You have enough ({len(enough)})', OK): list_(enough)
                if totals: title('EACH ONE' if len(todo) > 1 else 'THE PHASE ITSELF', DIM)
            all_in = {m['name'] for m in costs['pages'].get(page, []) if m['id'] in c.put and all(c.put[m['id']][i] >= q for i, q in m['cost'])}      # paid, but the ship was not sent
            for name, rows in todo:
                ready = all(h >= q for _, h, q in rows)
                title(name.upper() + ('  -  ALL PARTS ARE IN, LAUNCH IT AT THE HUB' if name in all_in else '  -  READY!' if ready else ''), OK if ready else OR, 10)
                st8['next'] += [(costs['names'].get(i) or i, q - h) for i, h, q in rows if h < q]
                got = [costs['names'].get(i) or i for i, h, q in rows if item(c, i, h, q, (name, i))]
                done |= {'READY: ' + name} if ready else {f'{x} for {name}' for x in got}
            if todo:
                if dbl.get(): title('BASIC CRAFTS and the parts you click are halved: everything from an Assembler or Manufacturer comes out double.', DIM)
                sloop_button()
            if not todo: title(f'{page.upper()} IS ALL DONE!', OK, 16)
            elif fin and unfold(('page', 'fin'), f'Finished: {len(fin)}', DIM): title(', '.join(fin), DIM)
        return finish(done, (keys['hide'] + ' shows or hides this' if keys['hide'] else 'Hide closes this until something happens') + '   -   click an item to see its parts')

    def other_world(name):                        # another world is being played: its own route, and nothing from the last one is news here
        if st8['world']: worlds[st8['world']] = json.loads(json.dumps({'route': trip['route'], 'routes': routes, 'plan': planned()}))
        mine = worlds.get(name) or {}; first = not st8['world'] and not any('plan' in w for w in worlds.values()); st8['world'] = name      # before 0.1.33 there was one plan for all: it stays with the world that is open
        if 'plan' in mine or not first:
            p = json.loads(json.dumps(mine.get('plan') or good_plan({})))
            for now, k in ((making, 'factory'), (todo, 'todo'), (adds, 'adds'), (ores, 'ores'), (node_n, 'nodes'), (picks, 'picks')): now.clear(); now.update(p[k])
            loops[:] = p['loops']; shards[0] = p['shards']; trip['want'] = p['want']; st8.update(zero=p['zero'], gen=p['gen'])
        trip['route'] = mine.get('route'); routes.clear(); routes.update(mine.get('routes') or {'done': [], 'half': []})
        st8.update(ticks={}, done=None, pw=None, near=None, last=None, fuel=None, warned=False, alert=False, prev={}, plan=None, calc=None, made=None, armed=False, copy=None, resume=False)
        news.grid_forget()

    def update():
        key, c, ph, pw = st8['new']; st8['new'] = None; name = session(key[0])
        if name and name != st8['world']: other_world(name)
        st8['key'] = key; st8['time'] = key[1]
        c.kept = c.taken; gps_taken(c); st8['data'] = (c, ph)
        done, was = draw(c, ph), st8['pw']
        near = pw[0] == 'ok' and len(pw) > 3 and bool(pw[3].get('near'))
        say_power(pw[1]); pwl.config(bg=HOT if near else {'ok': GOOD, 'low': HOT, 'risk': HOT, 'empty': RED, 'off': RED}.get(pw[0], DIM))
        if not near: st8['tight'] = None
        elif not st8['tight'] or pw[3]['room'] < st8['tight'][0]: st8['tight'] = (pw[3]['room'], time.time(), pw[3]['calm'])
        else: st8['tight'] = (*st8['tight'][:2], pw[3]['calm'])
        fresh = sorted(done - st8['done']) if st8['done'] is not None else []
        st8['done'] = done | (st8['done'] or set())       # each thing is announced once
        st8['pw'] = pw[0]
        full = False
        st8['fuel'] = pw[2] if len(pw) > 2 else None
        if st8['fuel'] is not None:
            if st8['last'] is not None and st8['fuel'] > max(st8['last'] + 1, FUEL_WARN):     # only refuelling makes it go up
                full, st8['alert'], st8['warned'] = st8['alert'], False, False
            st8['last'] = st8['fuel']
        msg = []
        if pw[0] == 'off' and was != 'off': msg.append('BREAKER TRIPPED: TOO MUCH POWER USED' if 'TRIPPED' in pw[1] else 'POWER IS OFF')
        if pw[0] == 'empty' and was not in ('empty', 'off'): msg.append('A GENERATOR IS OUT OF FUEL')
        if pw[0] == 'low' and was not in ('low', 'empty', 'off'): msg.append('CHECK YOUR POWER')
        if pw[0] == 'risk' and was not in ('risk', None): msg.append('YOUR POWER CAN OVERLOAD')
        warn = near and was == 'ok' and st8['near'] is False      # once, when it gets there while playing
        if warn: msg.append('POWER ALMOST FULL')
        st8['near'] = near
        if pw[0] in ('ok', 'risk') and was == 'off': msg.append('Power is back on')
        if quiet: msg = []
        alarm = [x for x in msg if x != 'Power is back on']      # only power news makes the bar red or orange, not a finished part
        ready, parts = [x[7:] for x in fresh if x.startswith('READY: ')], [x for x in fresh if not x.startswith('READY: ')]
        if ready: msg.append('You can unlock: ' + ', '.join(ready[:4]))
        if parts: msg.append('Done: ' + ', '.join(parts[:4]) + (f' +{len(parts) - 4} more' if len(parts) > 4 else ''))
        if (full or was == 'empty') and pw[0] in ('ok', 'risk') and st8['shown'] and not quiet: msg.append('Fuel is good again')
        if msg:
            news.config(text='\n'.join(msg), bg=GOOD if not alarm else RED if pw[0] in ('off', 'empty') else HOT)
            if msg in (['POWER ALMOST FULL'], ['POWER IS OFF'], ['BREAKER TRIPPED: TOO MUCH POWER USED'], ['YOUR POWER CAN OVERLOAD'], ['A GENERATOR IS OUT OF FUEL']): news.grid_forget()      # the power bar right below already says so
            else: news.grid(row=1, column=0, sticky='we', pady=(6, 0))
            if st8['alert'] and pw[0] in ('ok', 'risk'): news.config(text='REFUEL YOUR GENERATORS\n' + news.english, bg=HOT)
            mine = st8['shown'] and not st8['until']      # already open because you opened it: then only the message goes away again
            st8['said'] = time.time() + 25 if mine and not st8['alert'] else None
            show(None if mine or not quiet and pw[0] in ('off', 'empty') or st8['alert'] else 25)
            if was is not None: play('alert' if alarm else 'done')      # not when it only just opened: you see it then

    def calm_down():                              # almost full: said long enough, back to the normal bar
        if st8['tight'] and time.time() > st8['tight'][1] + CALM and st8['power'].startswith('POWER ALMOST FULL'):
            say_power(st8['tight'][2]); pwl.config(bg=GOOD)
            if 'POWER' in look['hide']: draw(*st8['data'])

    def fuel_check():                             # counts down between saves, so the warning is not late
        if st8['fuel'] is None or not st8['time']: return
        left = st8['fuel'] - (time.time() - st8['time']) / 60
        if left > FUEL_WARN: return
        say_power(f'LOW FUEL - about {max(0, math.ceil(left))} min left'); pwl.config(bg=HOT)
        if not st8['warned'] and not quiet:
            st8['warned'] = st8['alert'] = True
            news.config(text='REFUEL YOUR GENERATORS', bg=HOT); news.grid(row=1, column=0, sticky='we', pady=(6, 0))
            show(); play('alert')                 # stays up until refuelled or hidden

    def tick():
        try:
            if os.path.exists(bye): os.remove(bye); r.after(1, quit_); return
            if st8.pop('step', None): next_stop()
            if st8.pop('heard', None) and st8['mini'] and st8['data']: layout(); fit()
            if st8['flip']:
                st8['flip'] = False; flip(); st8['shown'] or show()
            if st8['hot'] or os.path.exists(flag):
                hot, st8['hot'] = st8['hot'], False
                if os.path.exists(flag): os.remove(flag)
                hide() if hot and st8['shown'] else show()
            if st8['new']:
                update()
                if st8['armed'] and st8['made'] != 'busy' and st8['key'][0] != st8['copy']: map_copy(st8['data'][0])
            if st8.get('fresh') and st8['data']: new_plan(st8['data'][0]); draw(*st8['data'])
            if st8['ready'] and st8['ready'][0] == st8['calc']: st8['plan'], st8['ready'] = st8['ready'], None; again = True
            else: again = False
            if again and st8['page'] == 'Pick' or isinstance(st8['made'], tuple) and len(st8['made']) == 2 and st8['made'] is not st8.get('told'):
                st8['told'] = st8['made'] if isinstance(st8['made'], tuple) else None; draw(*st8['data'])
            calm_down(); fuel_check(); gps_tick(); together_tick()
            if newer.changed: newer.changed = False; st8['data'] and st8['tab'] == 'LOOK' and draw(*st8['data'])
            if st8['shown']:
                fit(); on_top()
                if glass.get() and not st8['live']: adapt()
            for w in (news, pwl): w.config(fg={RED: '#ffffff', HOT: '#ffffff', GOOD: '#b5dcb9'}.get(w.cget('bg'), INK))
            if st8['shown'] and st8['until'] and time.time() > st8['until']: hide()
            if st8['said'] and time.time() > st8['said']:
                st8['said'] = None
                if not st8['alert']: news.grid_forget()
            p = newest(friend=together.file())
            if not p and not st8['time']: head.config(text='No save yet'); time.time() > st8.get('no_until', 0) and news.config(text=lang.tr('Waiting for your friend...') if together.on else lang.tr('Play a bit and save once. This fills in by itself.') + '\n\n' + lang.tr('To play with a friend, copy the code and click here.'), bg=GOOD, cursor='hand2'); news.bind('<Button-1>', lambda e: st8['data'] or join_copied()); news.grid(row=1, column=0, sticky='we', pady=(6, 0))
            if p and not st8['busy']:
                st = os.stat(p); key = (p, st.st_mtime, st.st_size)
                if key != st8['key'] and time.time() - st.st_mtime > (1 if st8['armed'] else 3):
                    st8['busy'] = True; threading.Thread(target=work, args=(p, key), daemon=True).start()
            if st8['time']:
                m = int((time.time() - st8['time']) // 60); ago_ = '' if m < 5 else f'{m} min' if m < 60 else f'{m // 60} h' if m < 2880 else f'{m // 1440} days'; long = lang.tr(f'Saved {ago_} ago')      # hover it for the exact time
                head.config(text='Saved' if not ago_ else long if tkfont.Font(font=head.cget('font')).measure(long) < head.winfo_width() - 4 else ago_ + ' old')
                if tip.winfo_viewable() and tip.words is saved: said.config(text=saved())
        finally: r.after(400, tick)

    def game_check():                             # close when the world is left or the game closes
        try: here = world_open()
        except Exception: here = st8['seen']
        if st8['armed'] and st8['made'] != 'busy' and loaded():
            st8['armed'], st8['made'], st8['copy'] = False, 'in', None
            draw(*st8['data'])
        if here or '--with-world' not in sys.argv and game_started(): st8['seen'], st8['gone'] = True, 0
        elif st8['armed'] and st8['gone'] < 150 and game_started(): st8['gone'] += 1      # in the menu to load the copy: stay for up to 10 minutes
        elif st8['seen']:
            st8['gone'] += 1
            if st8['gone'] >= 2: quit_(); return
        r.after(4000, game_check)

    def hotkey():
        if os.environ.get('TRACKER_TEST'): return      # tests must not take the key away from the real one
        def take():
            [u.UnregisterHotKey(None, x) for x in (1, 2, 3)]; k = cfg['keys']['hide']
            held, code = key_code(k)
            if u.RegisterHotKey(None, 1, 0x4000 | held, code): keys['hide'] = key_name(k)
            elif u.RegisterHotKey(None, 1, 0x4003, 0x50): keys['hide'] = 'Ctrl+Alt+P'      # another program has it
            else: keys['hide'] = ''
            keys['size'] = 'Shift+' + key_name(k) if not held & 4 and u.RegisterHotKey(None, 2, 0x4004 | held, code) else ''
            n = next(x for x in (cfg.get('next') or 'F10', 'F10', 'F11') if x not in cfg['keys'].values()); st8['nextkey'] = n if st8.get('hears') and u.RegisterHotKey(None, 3, 0x4000 | key_code(n)[0], key_code(n)[1]) else ''; st8['heard'] = True
        st8['ear'] = k32.GetCurrentThreadId(); take(); m = wintypes.MSG()
        while u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
            if m.message == 0x0312 and not choosing(): st8[{1: 'hot', 2: 'flip'}.get(m.wParam, 'step')] = True
            elif m.message == 0x8001: take()

    hwnd = hback = 0; back.attributes('-topmost', True); back.attributes('-alpha', 0.0); back.geometry('+-9000+-9000'); back.deiconify(); back.update(); r.attributes('-topmost', True); r.geometry('+-9000+-9000'); r.update_idletasks(); r.deiconify(); r.update()      # made off the screen, so nothing flashes
    hwnd = u.GetParent(r.winfo_id()) or r.winfo_id()
    hback = u.GetParent(back.winfo_id()) or back.winfo_id()
    for h in (hwnd, hback): u.SetWindowLongPtrW(h, -20, u.GetWindowLongPtrW(h, -20) | 0x08000000 | 0x80)      # never take focus, no taskbar button
    u.SetWindowLongPtrW(hwnd, -8, hback)          # the text belongs to the panel: Windows then always keeps it in front, also when the panel is clicked
    hide()
    threading.Thread(target=hotkey, daemon=True).start()
    r.pressed = lambda: [x for x in range(8, 255) if u.GetAsyncKeyState(x) & 0x8000]      # every key that is down now
    r.go, r.st8, r.back, r.eyes = go, st8, back, eyes; game_check(); show(); tick(); mouse(); r.report_callback_exception = log_error; r.mainloop()


if __name__ == '__main__':
    sys.excepthook = log_error; threading.excepthook = lambda a: log_error(a.exc_type, a.exc_value, a.exc_traceback)
    if not {'--once', '--route', '--map', '--with-world'} & set(sys.argv) and not is_open() and renew.start(NEW, VERSION, os.path.dirname(sys.executable), sys.argv[1:]): sys.exit()      # not while Steam runs it from the same folder
    if '--once' in sys.argv:
        p = newest(); t = time.time(); c, ph, pw = read(p); print(pw, os.path.basename(p), 'phase', ph, 'secs %.1f' % (time.time() - t))
        print('somersloops in:', c.boost)
        costs = load_costs(); scale(costs, {'recipes': {}}, c.parts)
        for row, two in zip(plan(c, costs), plan(c, costs, double=True)): print(*row[:3], '| doubled:', two[2])
    elif '--steam' in sys.argv: watch(sys.argv[sys.argv.index('--steam') + 1:])
    elif '--route' in sys.argv: route.main()
    elif '--map' in sys.argv: gamemap.fetch(DATA, art_names(load_drives())); land.make(DATA, os.path.join(HERE, 'biomes.txt'))
    else:
        try: gui()
        except Exception as e:
            import ctypes
            log_error(type(e), e, e.__traceback__); ctypes.windll.user32.MessageBoxW(None, f'The tracker could not start.\n\nWhat went wrong is in:\n{ERRORS}\n\nIf it keeps happening, please report it at\n{PAGE}/issues', 'Pioneer Tracker', 0x10); sys.exit(1)
