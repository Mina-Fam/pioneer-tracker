"""Hard drives for the Satisfactory tracker: which alternate recipe suits which wish. Numbers come from the game's own files."""
import json, math, re, struct
from collections import Counter

GOALS = {'My factory': 'fits the machines you built, what they make and what you have stored', 'Balanced': 'a bit of everything', 'Less ore': 'uses less raw material', 'Save time': 'fewer machines, so more parts per minute',
         'Simple': 'one material if possible, or else the fewest', 'Less power': 'uses less electricity'}
MAKERS = {'Build_ConstructorMk1_C': 4, 'Build_AssemblerMk1_C': 15, 'Build_ManufacturerMk1_C': 55, 'Build_FoundryMk1_C': 16, 'Build_SmelterMk1_C': 4,
          'Build_OilRefinery_C': 30, 'Build_Packager_C': 10, 'Build_Blender_C': 75, 'Build_HadronCollider_C': 500, 'Build_QuantumEncoder_C': 1000, 'Build_Converter_C': 250}
# ore per minute the whole map can give; rarer ore counts for more (satisfactory.wiki.gg/wiki/Resource_Node)
RARE = {'OreIron': 92100, 'OreCopper': 36900, 'Stone': 69300, 'Coal': 42300, 'OreGold': 15000, 'RawQuartz': 13500, 'Sulfur': 10800,
        'OreBauxite': 12300, 'OreUranium': 2100, 'SAM': 10200, 'LiquidOil': 12600, 'NitrogenGas': 12000}

# what the build gun can make, sorted for the BUILD LIST. The game has 46 small groups, what is not named here is floors, walls and roofs
GROUPS = {'Vehicles and stations': 'Vehicles Trains HyperTubes Portal Elevators JumpPads', 'Machines': 'Manufacturers Smelters Miners OilProduction AWESOME Workstations Progression Storage BlueprintDesigners Towers',
          'Power and lights': 'Generators PowerPoles WallPoles Lights', 'Belts and pipes': 'ConveyorBelts ConveyLift ConveyorAttachments ConverPole Monitoring Pipes PipeSupport', 'Floors, walls and roofs': '', 'Signs and decoration': 'Signs Event Utility'}


def build(groups):
    """The part of the game's own files this page needs."""
    every = {x['ClassName']: x for g in groups for x in g['Classes']}
    short = lambda k: k[5:-2] if k.startswith('Desc_') else k
    fluid = {short(k) for k, x in every.items() if x.get('mForm') in ('RF_LIQUID', 'RF_GAS')}
    raw = {short(x['ClassName']) for g in groups if 'FGResourceDescriptor' in g['NativeClass'] for x in g['Classes']}
    items = lambda t: [[short(a), int(n) / (1000 if short(a) in fluid else 1)] for a, n in re.findall(r"\.(\w+_C)'?\"?,Amount=(\d+)", t or '')]
    recipes = {}
    for k, x in every.items():
        if not k.startswith('Recipe_') or 'mIngredients' not in x: continue
        made = next((m for m in MAKERS if m in x.get('mProducedIn', '')), None)
        if not made: continue
        power = float(every.get(made, {}).get('mPowerConsumption') or 0) or MAKERS[made]
        if made in ('Build_HadronCollider_C', 'Build_QuantumEncoder_C', 'Build_Converter_C'):
            power = float(x.get('mVariablePowerConsumptionConstant') or 0) + float(x.get('mVariablePowerConsumptionFactor') or 0) / 2
        recipes[k] = {'name': x['mDisplayName'].replace('Alternate: ', '').strip(), 'in': items(x['mIngredients']), 'out': items(x['mProduct']),
                      'time': float(x['mManufactoringDuration']), 'maker': made, 'power': power, 'alt': 'Alternate' in k or x['mDisplayName'].startswith('Alternate')}
    gives, alts, builds = {}, {}, {}
    for k, x in every.items():
        if 'mUnlocks' not in x: continue
        gives[k] = re.findall(r'\.(Recipe_[\w\-]+_C)', str(x['mUnlocks']))
        if x.get('mType') == 'EST_Alternate':
            alts[k] = {'name': x['mDisplayName'].replace('Alternate: ', '').strip(), 'recipes': gives[k]}
    for k, x in every.items():
        if k.startswith('Recipe_') and 'mProduct' in x:
            m = re.search(r'\.Desc_(\w+)_C', x['mProduct'])
            if m and 'Build_%s_C' % m.group(1) in MAKERS: builds['Build_%s_C' % m.group(1)] = k
    watts = {k[:-2]: float(x['mPowerConsumption']) for k, x in every.items() if k.startswith('Build_') and float(x.get('mPowerConsumption') or 0) > 0}
    for k, x in every.items():                    # machines whose power goes up and down: count the most they take
        if k.startswith('Build_') and float(x.get('mEstimatedMaximumPowerConsumption') or 0) > 0: watts[k[:-2]] = float(x['mEstimatedMaximumPowerConsumption'])
    m = re.search(r'Max=([\d.]+)', str(every.get('Desc_Locomotive_C', {}).get('mPowerConsumption'))); watts['Train'] = float(m.group(1)) if m else 110.0
    slots = {k[:-2]: int(float(x.get('mProductionShardSlotSize') or 0)) or 1 for k, x in every.items() if k.startswith('Build_') and k in MAKERS and x.get('mCanChangeProductionBoost') == 'True'}      # the Smelter has 1 slot in the game, its file says 0
    kit, unlock = {}, {}                          # what a building costs, and the recipe that has to be unlocked for it
    for k, x in every.items():
        m = re.search(r'\.Desc_(\w+)_C', x.get('mProduct') or '') if k.startswith('Recipe_') else None; b = m and ('Train' if m.group(1) == 'Locomotive' else 'Build_' + m.group(1))
        if b and (b in watts or b.startswith('Build_Generator') or b == 'Build_AlienPowerBuilding'): kit[b], unlock[b] = dict(items(x['mIngredients'])), k
    make = {k[:-2]: float(x['mPowerProduction']) for k, x in every.items() if k.startswith('Build_Generator') and float(x.get('mPowerProduction') or 0) > 0}
    energy = {short(k): float(x['mEnergyValue']) for k, x in every.items() if float(x.get('mEnergyValue') or 0) > 0}      # MJ in one piece, or in one litre
    water = {k[:-2]: float(x['mSupplementalToPowerRatio']) for k, x in every.items() if k.startswith('Build_Generator') and float(x.get('mSupplementalToPowerRatio') or 0) > 0}      # litres for each MJ
    given, gun, cars = {r for l in gives.values() for r in l}, {}, {}; group = {g: t for t, l in GROUPS.items() for g in l.split()}
    for k, x in every.items():
        m = re.search(r'\.(Desc_\w+_C)', x.get('mProduct') or '') if k in given and 'BuildGun' in (x.get('mProducedIn') or '') else None; cost = dict(items(x['mIngredients'])) if m else {}
        if not cost or x['mDisplayName'] in ('', 'N/A'): continue
        d, b = every.get(m.group(1), {}), every.get('Build_' + m.group(1)[5:], {}); sub = re.search(r'\.SC_(\w+?)_C', d.get('mSubCategories') or '')
        long = float(b.get('mMeshLength') or b.get('mMeshHeight') or b.get('mLengthPerCost') or 0) / 100      # belts, pipes, rails and lines cost this for every so many metres
        gun[k] = [x['mDisplayName'].strip(), group.get(sub.group(1) if sub else '', 'Floors, walls and roofs'), cost, long]
        if float(d.get('mManualFuelConsumption') or 0) > 0: cars[k] = [float(d['mManualFuelConsumption']), float(d.get('mAutopilotFuelConsumption') or 0) * 100]      # MW with the player at the wheel, MJ a metre when it drives itself
    return {'fluid': sorted(fluid), 'gun': gun, 'cars': cars, 'watts': watts, 'slots': slots, 'kit': kit, 'unlock': unlock, 'makes_power': make, 'energy': energy, 'water': water, 'recipes': recipes, 'gives': gives, 'alts': alts, 'builds': builds, 'raw': sorted(raw), 'names': {short(k): x.get('mDisplayName') or k for k, x in every.items() if k.startswith(('Desc_', 'BP_', 'Build_'))}}


def waiting(objs):
    """[(schematic ids, rescans used)] for hard drives that are scanned but not picked from."""
    d = next((d for n, _, d in objs if n.endswith(b'.ResearchManager')), b''); i = d.find(b'mUnclaimedHardDriveData\0')
    if i < 0: return []
    d = d[i:]; j = d.find(b'mLastUsedHardDriveID\0'); d = d[:j] if j > 0 else d; out = []
    for p in d.split(b'HardDriveID\0')[1:]:
        m = re.search(rb'RerollsExecuted\0\x0c\0\0\0IntProperty\0.{9}(.)', p, re.S)
        ids = [x.decode() for x in re.findall(rb'\.(Schematic_[\w\-]+_C)\0', p)]
        if ids: out.append((ids, m.group(1)[0] if m else 0))
    return out


def lines(objs):
    """{(machine, recipe set in it): machines at normal speed}: overclocked ones and Somersloops count for more. Paused machines are left out."""
    out = Counter()
    for b, k, n in running(objs).values(): out[b, k] += n
    return out


def running(objs):
    """{name of the machine: (machine, recipe set in it, how many at normal speed it counts for)}."""
    out = {}
    def num(d, key):
        i = d.find(b'\0' + key + b'\0'); j = d.find(b'\x04\0\0\0\0', i, i + 90) if i >= 0 else -1; v = struct.unpack_from('<f', d, j + 5)[0] if j > 0 else 1; return v if 0 < v < 10 else 1
    for n, a, d in objs:
        i = n.rfind(b'.Build_')
        if i < 0 or not a or b'\0mIsProductionPaused\0' in d: continue
        b = re.sub(r'_\d+$', '', n[i + 1:].decode('latin1')); m = re.search(rb'mCurrentRecipe\0.{0,120}?\.(Recipe_\w+_C)\0', d, re.S) if b in MAKERS else None
        if m: out[re.search(r'Build_\w+$', n.decode('latin1')).group()] = b, m.group(1).decode(), num(d, b'mPendingPotential') * num(d, b'mPendingProductionBoost')
    return out


def balance(lines, recipes, raw):
    """What these machines give at full speed: ({part: a minute left over}, {part: a minute they are short}, {part: the recipe most of it is made with})."""
    net, by = Counter(), {}
    for (b, k), n in lines.items():
        r = recipes.get(k)
        if not r: continue
        runs = n * 60 / r['time']
        for a, q in r['out']: net[a] += q * runs; by.setdefault(a, Counter())[k] += q * runs
        for a, q in r['in']: net[a] -= q * runs
    return {a: q for a, q in net.items() if q > .05 and a not in raw}, {a: -q for a, q in net.items() if q < -.05 and a not in raw}, {a: c.most_common(1)[0][0] for a, c in by.items()}


def factory(objs):
    """(machines built, {(machine, recipe set in it): how many}, number of miners)"""
    built, making = Counter(), Counter()
    for n, a, d in objs:
        i = n.rfind(b'.Build_')
        if i < 0: continue
        b = re.sub(r'_\d+$', '', n[i + 1:].decode('latin1'))
        if b in MAKERS:
            built[b] += 1; m = re.search(rb'mCurrentRecipe\0.{0,120}?\.(Recipe_\w+_C)\0', d, re.S)
            if m: making[b, m.group(1).decode()] += 1
    return built, making


# how players rate them, as the Dexerto list of February 2026 has it (it follows a Reddit ranking for 1.1): a nudge on top of the numbers. What is not here is in the middle
PLAYERS = {x: v for v, l in {
    .45: 'Caterium Circuit Board, Copper Alloy Ingot, Crystal Computer, Dark Matter Trap, Heavy Encased Frame, Heavy Flexible Frame, Insulated Crystal Oscillator, Oil-Based Diamonds, Pure Aluminum Ingot, Silicon Circuit Board, Sloppy Alumina',
    .3: 'Aluminum Beam, Aluminum Rod, Automated Speed Wiring, Cast Screw, Caterium Computer, Diluted Fuel, Electrode Aluminum Scrap, Heat-Fused Frame, Iron Wire, Plastic AI Limiter, Rigor Motor, Rubber Concrete, Steel Rod, Steel Screw, Super-State Computer, Turbo Diamonds, Turbo Pressure Motor, Uranium Fuel Unit, Wet Concrete',
    .15: 'Adhered Iron Plate, Bolted Iron Plate, Caterium Wire, Coated Cable, Coke Steel Ingot, Copper Rotor, Electric Motor, Fine Concrete, Fused Wire, Heavy Oil Residue, Infused Uranium Cell, Insulated Cable, Plastic Smart Plating, Polymer Resin, Quickwire Cable, Radio Control System, Silicon High-Speed Connector, Solid Steel Ingot, Steeled Frame, Stitched Iron Plate, Tempered Caterium Ingot, Turbo Electric Motor',
    -.15: 'Basic Iron Ingot, Cheap Silica, Compacted Steel Ingot, Distilled Silica, Electrode Circuit Board, Encased Industrial Pipe, Fused Quartz Crystal, Instant Plutonium Cell, Iron Pipe, Molded Steel Pipe, Pink Diamonds, Plutonium Fuel Unit, Pure Caterium Ingot, Quartz Purification',
    -.3: 'Cloudy Diamonds, Dark-Ion Fuel, Dark Matter Crystallization, Fertile Uranium, Instant Scrap, Leached Copper Ingot, Petroleum Diamonds, Pure Copper Ingot, Radio Connection Unit, Tempered Copper Ingot'}.items() for x in l.split(', ')}


class Rater:
    def __init__(self, data):
        self.d = data; self.raw = set(data['raw']); self.std = {}; self.memo = {}; self.rated = {}
        for k, r in data['recipes'].items():      # the normal way to make each part
            i = r['out'][0][0] if r['out'] else None
            if r['alt'] or not i or i in self.raw or 'Unpackage' in k or r['maker'] == 'Build_Converter_C': continue
            good = r['name'] == data['names'].get(i)
            if i not in self.std or good and not self.std[i][1]: self.std[i] = (k, good)

        for k, r in data['recipes'].items():      # parts that only an alternate can make
            i = r['out'][0][0] if r['out'] else None
            if i and i not in self.std and i not in self.raw and 'Unpackage' not in k: self.std[i] = (k, False)

    def cost(self, i, seen=()):
        """For one part, the whole way from ore: (machine seconds, power, weighted ore, {ore: amount})."""
        if i in self.memo: return self.memo[i]
        if i in self.raw or i not in self.std or i in seen:
            w = 0 if i == 'Water' else 10000 / RARE.get(i, 10000); return (0, 0, w, {} if i == 'Water' else {i: 1})
        v = self.through(self.std[i][0], i, seen + (i,))
        if not seen: self.memo[i] = v
        return v

    def through(self, k, i, seen=()):
        r = self.d['recipes'][k]; n = next(q for a, q in r['out'] if a == i)
        t, p, w, ore = r['time'] / n, r['time'] * r['power'] / n, 0, Counter()
        for a, q in r['in']:
            t2, p2, w2, o2 = self.cost(a, seen); q /= n; t += t2 * q; p += p2 * q; w += w2 * q
            for o, x in o2.items(): ore[o] += x * q
        return t, p, w, dict(ore)

    def rate(self, sid):
        """How an alternate compares with the normal recipe, as fractions (-.4 = 40% less). None if it is not a recipe."""
        for k in self.d['alts'][sid]['recipes']:
            r = self.d['recipes'].get(k)
            if not r or not r['out'] or r['out'][0][0] not in self.std: continue
            i = r['out'][0][0]; a, b = self.through(k, i, (i,)), self.cost(i); s = self.d['recipes'][self.std[i][0]]
            f = lambda x, y: (x / y - 1) if y else 0
            solid = lambda rec: [q for q, _ in rec['in']]
            return {'liked': PLAYERS.get(self.d['alts'][sid]['name'].removesuffix('s'), PLAYERS.get(self.d['alts'][sid]['name'], 0)), 'item': i, 'recipe': k, 'std': self.std[i][0], 'time': f(a[0], b[0]), 'power': f(a[1], b[1]), 'ore': f(a[2], b[2]),
                    'speed': (dict(map(tuple, r['out']))[i] / r['time']) / (dict(map(tuple, s['out']))[i] / s['time']),
                    'kinds': (len(a[3]), len(b[3])), 'parts': (len(solid(r)), len(solid(s))), 'ores': sorted(a[3])}

    def score(self, v, goal):
        """Higher is better, 0 = same as the normal recipe."""
        g = lambda x: -math.log2(max(.05, 1 + x))        # half as much = +1, twice as much = -1
        simple = .9 * (v['kinds'][1] - v['kinds'][0]) + .6 * (v['parts'][1] - v['parts'][0])
        ore, time, power = g(v['ore']), g(v['time']), g(v['power'])
        even = .4 * ore + .25 * time + .15 * power + .15 * simple + v.get('liked', 0); mine, normal = v['parts']
        one = (.5 if mine == 1 else -.5 * (mine - 1)) + .6 * (normal - mine) + .3 * (v['kinds'][1] - v['kinds'][0]) + .25 * even
        return {'Less ore': ore + .1 * time, 'Save time': time + .1 * ore, 'Less power': power + .1 * time, 'Simple': one,
                'Balanced': even}[goal]

    def plan_for(self, targets):
        """Remember how much each part matters for these goals [(item, amount)]: its share of all the machine time."""
        use = Counter()
        def walk(i, q, seen):
            use[i] += q
            if i in self.raw or i not in self.std or i in seen: return
            r = self.d['recipes'][self.std[i][0]]; n = next(x for a, x in r['out'] if a == i)
            for a, x in r['in']: walk(a, q * x / n, seen + (i,))
        for i, q in targets: walk(i, q, ())
        total = sum(self.cost(i)[0] * q for i, q in targets) or 1
        self.share = {i: self.cost(i)[0] * q / total for i, q in use.items()}

    def plan_mine(self, targets, stock, built, making, short=False):
        """The same, but only for what is still to be made after using up what is in store."""
        store = Counter({k: max(0, v) for k, v in stock.items()}); use = Counter(); full = Counter()
        def walk(i, q, seen, count):
            count[i] += q
            if count is use:
                t = min(q, store[i]); store[i] -= t; q -= t; use[i] -= t
            if q <= 0 or i in self.raw or i not in self.std or i in seen: return
            r = self.d['recipes'][self.std[i][0]]; n = next(x for a, x in r['out'] if a == i)
            for a, x in r['in']: walk(a, q * x / n, seen + (i,), count)
        for i, q in targets: walk(i, q, (), use); walk(i, q, (), full)
        total = sum(self.cost(i)[0] * max(0, use[i]) for i, _ in targets) or 1
        self.mine = {i: self.cost(i)[0] * max(0, q) / total for i, q in use.items()}; self.full = full; self.stock = stock; self.built = built; self.making = making; self.short = short
        self.made_now = {a for (_, k) in making if k in self.d['recipes'] for a, _ in self.d['recipes'][k]['out']}
        self.dug = {a for (_, k) in making if k in self.d['recipes'] for a, _ in self.d['recipes'][k]['in'] if a in self.raw}

    def fit(self, v):
        """(how well it fits the factory as it stands, 0-1.3; what to say about it: [(good or bad, words)])"""
        name = lambda i: self.d['names'].get(i, i); r = self.d['recipes'][v['recipe']]; i = v['item']; f, say = 1, []
        have, need = self.stock.get(i, 0), self.full.get(i, 0)
        if have and have >= need: say.append((False, f'You already have {have:,} {name(i)}' + (', all you need for these phases' if need else '')))
        now = sum(n for (b, k), n in self.making.items() if k in self.d['recipes'] and self.d['recipes'][k]['out'][0][0] == i)
        maker = name('Build_' + r['maker'][6:-2]); maker = self.d['names'].get(r['maker'], maker); n = self.built.get(r['maker'], 0)
        if now: say.append((True, f'{now} of your machines ' + ('makes' if now == 1 else 'make') + f' {name(i)} now')); f *= 1.3 if self.making.get((r['maker'], v['std'])) else 1.1
        if n: say.append((True, f'you have {n} {maker}' + ('s' if n > 1 else '')))
        else: say.append((False, f'you have no {maker} built')); f *= .65
        gone = [a for a, _ in r['in'] if a not in self.made_now and a not in self.dug and self.stock.get(a, 0) < 500]
        for a in gone: f *= .7
        if gone: say.append((False, 'not made or stored yet: ' + ' and '.join(map(name, gone))))
        if self.short and v['power'] > .05: say.append((False, 'uses more power, and your machines can already overload it')); f *= .75
        return f, say

    def rank(self, sid, goal, own):
        """(points, facts) for one hard drive option: how good the recipe is, times how much the part matters soon."""
        if sid not in self.rated: self.rated[sid] = self.rate(sid)      # does not depend on the goal
        v = self.rated[sid]
        if not v: return 0, None
        v = {**v, 'share': self.share.get(v['item'], 0), 'missing': self.missing(v, own)}
        f, v['say'] = self.fit(v)
        if goal == 'My factory':
            p, part = self.score(v, 'Balanced'), self.mine.get(v['item'], 0)
            if p > 0: p *= (min(1, 1.6 * math.sqrt(part)) if part > 0 else 0) * f * (.5 if v['missing'] else 1)
            return p, v
        p = self.score(v, goal)
        if p > 0: p *= (.4 + min(.6, 1.5 * math.sqrt(v['share']))) * (.7 if v['missing'] else 1)
        return p, v

    def missing(self, v, own):
        """What still has to be unlocked before the recipe is of any use: a machine or a part."""
        have = {r for s in own for r in self.d['gives'].get(s, [])}; r = self.d['recipes'][v['recipe']]; out = []
        b = self.d['builds'].get(r['maker'])
        if b and b not in have: out.append(self.d['names'].get('Build_%s' % r['maker'][6:-2], self.d['names'].get(r['maker'], r['maker'])))
        makes = {a for k in have if k in self.d['recipes'] for a, _ in self.d['recipes'][k]['out']} | self.raw
        out += [self.d['names'].get(a, a) for a, _ in r['in'] if a not in makes and a in self.std]
        return out

    def why(self, v):
        """The best reason for a recipe in a few words, counted all the way from ore."""
        l = sorted((v[k], w) for k, w in (('ore', 'less ore'), ('time', 'fewer machines'), ('power', 'less power'))); mine, normal = v['parts']
        good = [f'{abs(round(100 * x))}% {w}' for x, w in l if x <= -.08][:2]; bad = [f'{round(100 * x)}% {w}' for x, w in ((v['ore'], 'more ore'), (v['time'], 'more machines'), (v['power'], 'more power')) if x >= .15][:1]
        if mine < normal: good.append(f"{normal - mine} part{'s' * (normal - mine > 1)} fewer to bring in")
        return (', '.join(good) or 'about the same as the normal recipe') + (', but ' + bad[0] if bad else '')

    def beside(self, k, i, a_minute):
        """What it takes to make this much of a part with one recipe: (machine, how many, MW, [(part, a minute)])."""
        r = self.d['recipes'][k]; runs = a_minute / next(q for a, q in r['out'] if a == i); n = runs * r['time'] / 60
        return self.d['names'].get(r['maker'], r['maker'][6:-2]), n, n * r['power'], [(self.d['names'].get(a, a), q * runs) for a, q in r['in']]

    def words(self, v):
        """The facts of one option in a few plain words."""
        if not v: return ''
        out, r = [], self.d['recipes'][v['recipe']]; pc = lambda x: f'{abs(round(100 * x))}%'
        for key, less, more in (('ore', 'less ore', 'more ore'), ('time', 'less machine time', 'more machine time'), ('power', 'less power', 'more power')):
            if abs(v[key]) >= .03: out.append(pc(v[key]) + ' ' + (less if v[key] < 0 else more) if v[key] < 1 else f'{1 + v[key]:.1f}x the {key.replace("time", "machine time")}')
        return ', '.join(out) or 'about the same as the normal recipe'

    def made(self, v):
        r = self.d['recipes'][v['recipe']]; name = lambda a: self.d['names'].get(a, a)
        return f"{name(v['item'])} from " + ' + '.join(name(a) for a, _ in r['in'])
