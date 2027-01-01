"""Checks that need no game and no save. Run: python tests/test_tracker.py"""
import json, os, re, struct, sys, tempfile, types, unittest
from collections import Counter
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
os.environ['TRACKER_DATA'] = DATA = tempfile.mkdtemp()
T = SourceFileLoader('tracker', os.path.join(HERE, 'tracker.pyw')).load_module()
route = T.route
COSTS, DRIVES = (json.load(open(os.path.join(HERE, f), encoding='utf-8')) for f in ('costs.json', 'drives.json'))
ROUTE = {'start': 1.5, 'stops': [{'pos': [1, 2, 3.5], 'items': [['Steel Beam', 50, 'a']]}], 'got': [0], 'back': True}


class Asking(unittest.TestCase):
    """The question box answers from the save, takes typing mistakes and never makes something up."""
    def ask(self, text):
        names = {'CopperSheet': 'Copper Sheet', 'OreGold': 'Caterium Ore', 'Cable': 'Cable', 'Wire': 'Wire', 'HardDrive': 'Hard Drive', 'Fabric': 'Fabric'}; w = self.w = getattr(self, 'w', None) or types.SimpleNamespace(
            items={**{v: k for k, v in names.items()}, 'Crash Pod': None}, names=names, have=Counter({'CopperSheet': 100, 'Fabric': 21, 'Wire': 3}), me=(0, 0, 0), loot={'Crash Pod': [('a', 1, (0, -300, 0)), ('b', 1, (900, 0, 0))]},
            nodes={'Caterium Ore': [(1, (100, 0, 0)), (2, (500, 0, 0))]}, boxes=[('CopperSheet', 60, ('Storage Container', (0, 50, 0))), ('CopperSheet', 40, ('Your pockets', None))], recipes={'Cable': [1, [['Wire', 2]]]}, raw={'OreGold'}, tr=lambda t: t,
            last=None, costs=[('Rope', 'mam', 'Fabric', 25, True), ('Gift', 'tier', 'CopperSheet', 50, True)], tasks=['Rope', 'Gift', 'Old one'], plannable={'Cable'}, maker={'Cable': 'Constructor'}, power='POWER OK', next=None, kinds={'Crash Pod'}, way=lambda p: route.where((0, 0, 0), p))
        a = T.ask.answer(text, w); return a['title'] + ' | ' + ' | '.join(x for _, x in a['lines']), a['do']

    def test_answers(self):
        for q, l in {'where are my copper sheets?': ('You have 100', '60  Storage Container  -  50 m S', '40  Your pockets'), 'closet caterium': ('Normal: 100 m E', 'Pure: 500 m E'), 'nearest hard drive': ('300 m N', 'out there: 2'), 'how do i make cables': ('1 from 2 Wire', 'Constructor', 'You can make 1 with'),
                     'fabric for the mam': ('21 / 25', '4 left', '25  Rope'), 'what can i research now': ('Gift  (HUB)', 'Rope: 4 Fabric'), 'what do i need for rope': ('ROPE', '21 / 25  Fabric'), 'old one': ('already',), 'how is my power': ('POWER OK',), 'do i have any cable': ('You have 0', '1 from')}.items():
            text = self.ask(q)[0]
            for x in l: self.assertIn(x, text, q)

    def test_the_last_thing_is_kept(self):
        self.ask('nearest hard drive'); self.assertIn('CRASH POD', self.ask('how many are on the ground')[0])

    def test_unknown_words_give_no_answer(self):
        text, do = self.ask('blorp zzz'); self.assertIn('did not get that', text); self.assertTrue(do)
        self.assertIsNone(T.ask.answer('?!', self.w))


class Settings(unittest.TestCase):
    def read(self, text):
        self.f = os.path.join(DATA, 'window.json')
        with open(self.f, 'w', encoding='utf-8') as f: f.write(text if isinstance(text, str) else json.dumps(text))
        return T.settings(self.f)

    def test_broken_file_is_kept_aside(self):
        self.assertEqual(self.read('{"place": [1, nul'), {})
        self.assertTrue(os.path.exists(os.path.join(DATA, 'window.broken.json')))

    def test_odd_values_are_left_out(self):
        c = self.read({'place': 'left', 'trip': 5, 'worlds': [1], 'look': 7, 'wide': 'x'})
        self.assertFalse({'place', 'look', 'wide'} & set(c)); self.assertEqual((c['trip'], c['worlds']), ({}, {}))

    def test_good_values_stay(self):
        trip = {'want': {'Steel Beam': 0}, 'km': 5, 'back': True, 'nogas': True, 'norad': False, 'foes': 3, 'space': 'now', 'pods': True}
        c = self.read({'trip': trip, 'place': [-2040, 0, None], 'worlds': {'A': {'route': ROUTE, 'routes': {'done': [], 'half': [ROUTE]}}}})
        self.assertEqual((c['trip'], c['place'], c['worlds']['A']['route']), (trip, [-2040, 0, None], ROUTE))

    def test_every_world_keeps_its_plan(self):
        plan = {'factory': {'Motor': 20}, 'adds': {'Build_SmelterMk1': [2, False]}, 'ores': {'OreIron': 'Pure'}, 'nodes': {'OreIron': 3}, 'picks': {'Motor': 'x'}, 'want': {'Steel Beam': 0}, 'todo': {'Recipe_Truck_C': 2}, 'loops': ['Motor'], 'shards': True, 'zero': False, 'gen': 'coal'}
        w = self.read({'worlds': {'A': {'plan': plan}, 'B': {'plan': {'factory': [1], 'adds': {'x': 5}, 'nodes': {'y': -1}, 'want': {'nothing': 1}, 'loops': 3, 'gen': 4}}, 'C': {}}})['worlds']
        self.assertEqual(w['A']['plan'], plan); self.assertEqual(w['B']['plan'], T.good_plan({})); self.assertNotIn('plan', w['C'])

    def test_failed_save_keeps_the_old_file(self):
        self.read({'wide': 400})
        with self.assertRaises(TypeError): T.save_json(self.f, {'a': object()})
        self.assertEqual(T.settings(self.f)['wide'], 400)

    def test_error_report_has_no_personal_things(self):
        home = os.path.expanduser('~')
        try: open(home + '\\nothing\\SaveGames\\76561190000000000\\x.sav')
        except OSError as e: T.log_error(type(e), e, e.__traceback__)
        with open(T.ERRORS, encoding='utf-8') as f: text = f.read()
        self.assertIn(T.VERSION, text); self.assertNotIn('7656119', text); self.assertNotIn(repr(home)[1:-1].lower(), text.lower())


class World(unittest.TestCase):
    def test_game_modes(self):
        def number(name, v): return struct.pack('<i', len(name) + 1) + name + b'\0\x0e\0\0\0FloatProperty\0\0\0\0\0\x04\0\0\0\0' + struct.pack('<f', v)
        self.assertEqual(T.world_costs(b'nothing about costs'), [1, 1, 1])
        self.assertEqual(T.world_costs(b'\0\0' + number(b'mEnergyCostMultiplier', 5) + number(b'mPartsCostMultiplier', .5) + number(b'mSpacePartsCostMultiplier', 2)), [2, .5, 5])

    def test_switches(self):
        def switch(name, on): return struct.pack('<i', len(name) + 1) + name + b'\0\x0d\0\0\0BoolProperty\0' + bytes(8) + (b'\x10' if on else b'\0')
        self.assertTrue(T.rule(b'..' + switch(b'mCheatNoPower', True), b'mCheatNoPower')); self.assertFalse(T.rule(b'..' + switch(b'mCheatNoPower', False), b'mCheatNoPower')); self.assertFalse(T.rule(b'nothing', b'NoBuildCost'))

    def test_no_unlock_cost(self):
        c = Counter(); c.phase, c.space, c.paid, c.own, c.put, c.gift = 1, 25, Counter(), set(), {}, True
        self.assertEqual({len(rows) for _, rows in T.groups_on('Tier 1', c, COSTS)[0]}, {0})
        self.assertEqual(T.groups_on('Phase 1', c, COSTS)[0][0][1][0][2], 1250)      # the Space Elevator still asks for its parts

    def test_factory(self):
        std = T.drives.Rater(DRIVES).std; rows, ore, extra, other, mw = T.factory({'Motor': 10}, DRIVES, std, DRIVES['watts'])
        n = {i: round(x, 3) for i, _, _, _, x in rows}; self.assertEqual((n['Motor'], n['Stator'], n['Rotor'], n['SteelPipe']), (2, 4, 5, 3))      # as in the game: 5, 5, 4 and 20 a minute for each machine
        self.assertEqual({k: round(v, 3) for k, v in ore.items()}, {'OreIron': 315, 'Coal': 90, 'OreCopper': 80}); self.assertFalse(extra or other)
        rows, ore, extra, other, mw = T.factory({'Plastic': 30}, DRIVES, std, DRIVES['watts'], 2)
        self.assertEqual((round(ore['LiquidOil'], 3), round(extra['HeavyOilResidue'], 3)), (45, 15)); self.assertAlmostEqual(mw, 2 * 30 * (1 + .5 ** 1.321929), 3)
        for i in std: T.factory({i: 7}, DRIVES, std, DRIVES['watts'])      # every part can be planned

    def test_keys(self):
        d = {'open': 'F8', 'close': 'F8', 'hide': 'F9'}; self.assertEqual([T.good_keys(k) for k in (None, {'hide': 'F8'}, {'open': 'F9', 'hide': 'F9'}, {'open': 'Esc'}, {'open': 'Ctrl+'}, {'open': 'Ctrl+Ctrl+A'}, 5)], [d] * 7)
        two = {'open': 'F8', 'close': 'F7', 'hide': 'F9'}; self.assertEqual(T.good_keys(two), two); self.assertEqual(T.good_keys({'open': 'F6', 'hide': 'F10'})['close'], 'F6')
        self.assertEqual(Settings.read(self, {'keys': {'open': 'F7', 'hide': 'F8'}})['keys'], d)      # the standard keys of 0.1.23 make place for the new ones
        self.assertEqual(T.new_keys(d, 'close', 'F7'), two); self.assertEqual(T.new_keys(d, 'hide', 'F8'), {'open': 'F9', 'close': 'F9', 'hide': 'F8'})
        some = ['F6', 'F8', 'F9', 'Q', 'Ctrl+Home', 'Key 219', 'Num Plus']
        self.assertEqual([T.key_code(k) for k in some[3:]], [(0, 81), (2, 36), (0, 219), (0, 107)]); self.assertEqual(T.key_name('Shift+F8'), 'Shift+F8'); self.assertEqual(len(T.key_name('Ctrl+Key 219')), 6)
        for a in some:                          # whatever is picked, in any order, hide never shares a key
            for b in some:
                for w in ('open', 'close', 'hide'):
                    for v in ('open', 'close', 'hide'): k = T.new_keys(T.new_keys(d, w, a), v, b); self.assertEqual(k[v], b); self.assertEqual(T.good_keys(k), k)

    def test_recipes_go_back_to_normal(self):
        before = json.dumps([COSTS['recipes'], DRIVES['recipes']])
        self.assertTrue(T.scale(COSTS, DRIVES, 2)); self.assertEqual(COSTS['recipes']['IronPlateReinforced'][1], [['IronPlate', 12], ['IronScrew', 24]])
        T.scale(COSTS, DRIVES, 1); self.assertEqual(json.dumps([COSTS['recipes'], DRIVES['recipes']]), before)

    def test_mam_order(self):
        known = {m['id'] for p in COSTS['pages'].values() for m in p}
        for k, (_, before) in T.MAM_ORDER.items(): self.assertTrue({k, *before} <= known, k)
        c = T.Counter(); c.trees, c.own = {'Quartz'}, {'Research_Quartz_0_C'}
        self.assertTrue(T.can_research('Research_Quartz_1_1_C', c)); self.assertFalse(T.can_research('Research_Quartz_2_C', c)); self.assertFalse(T.can_research('Research_Caterium_0_C', c))


class Sharing(unittest.TestCase):
    def test_code(self):
        c = T.share.new_code(); self.assertEqual(T.share.clean(f'here: {c.lower()}, ok'), c); self.assertIsNone(T.share.clean('hello there my dear friend')); self.assertNotEqual(T.share.keys(c)[0], T.share.keys(T.share.new_code())[0])

    def test_lock(self):
        k = T.share.keys('ABCD-EFGH-2345-WXYZ')[1]; b = T.share.lock(k, b'save', b'hello' * 99); self.assertNotIn(b'hello', b); self.assertEqual(T.share.unlock(k, b'save', b), b'hello' * 99)
        for what, x in ((b'note', b), (b'save', b[:-1] + bytes([b[-1] ^ 1])), (b'save', b[:9])): self.assertRaises(ValueError, T.share.unlock, k, what, x)

    def test_only_good_things_come_in(self):
        self.assertIsNone(T.share.good_note([])); n = T.share.good_note({'gone': {'a': 5, 'b': 'x', 'c': -1}, 'stops': [{'pos': [1, 2, float('nan')], 'items': [['a', 1, 'b']]}, ROUTE['stops'][0], 7]})
        self.assertEqual((n['gone'], len(n['stops']), n['with']), ({'a': 5}, 1, False)); self.assertEqual(T.share.good({'code': '../..', 'world': 'x', 'host': True}), {})

    def test_factory_plan(self):
        n = T.share.good_note({'plan': {'Rotor': 5, 'bad name': 1, 'Wire': -3, 'Cable': 'x', 'Steel': True, 'Motor': 2.5}}); self.assertEqual(n['plan'], {'Rotor': 5, 'Motor': 2.5}); self.assertEqual(T.share.good_note({'plan': [1]})['plan'], {}); self.assertEqual(T.share.good_note({})['plan'], {})
        d = {'code': T.share.new_code(), 'world': 'A', 'host': False, 'me': 'a' * 12}; self.assertNotIn('plan', T.share.good(d)); self.assertTrue(T.share.good({**d, 'plan': True})['plan'])
        s = types.SimpleNamespace(on={}, note=None, wake=types.SimpleNamespace(set=lambda: 0)); tell = T.share.Share.tell
        tell(s, [], False, False, (), {'Rotor': 5}); self.assertEqual(s.note['plan'], {}); s.on = {'plan': True}; tell(s, [], False, False, (), {'Rotor': 5}); self.assertEqual(s.note['plan'], {'Rotor': 5})      # only when it was turned on


class Done(unittest.TestCase):
    T_ = {'stops': [{'pos': [0, 0, 0], 'items': [['Somersloop', 1, 's'], ['Wire', 50, 'w']]}, {'pos': [9, 0, 0], 'items': [['Wire', 9, 'x']]}], 'got': [], 'want': {'Somersloop': 0}, 'back': True}
    def test_rest_may_stay(self):
        self.assertEqual(T.stops_left(self.T_, set()), [0, 1]); self.assertEqual(T.stops_left(self.T_, {'w'}), [0, 1]); self.assertEqual(T.stops_left(self.T_, {'s'}), [1]); self.assertEqual(T.stops_left(self.T_, {'s', 'x'}), [])

    def test_added_by_hand_counts(self): self.assertEqual(T.stops_left({**self.T_, 'extra': ['w']}, {'s'}), [0, 1])
    def test_route_of_a_friend(self): t = {**self.T_, 'main': ['s']}; del t['want']; self.assertEqual(T.stops_left(t, {'s'}), [1])
    def test_older_routes(self): t = dict(self.T_); del t['want']; self.assertEqual(T.stops_left(t, {'s'}), [0, 1]); self.assertEqual(T.stops_left({**t, 'got': [0]}, set()), [1])


class Bags(unittest.TestCase):
    def test_together(self):
        a, b = (10, [('Rotor', 5)]), (20, [('Wire', 9), ('Rotor', 2)])
        self.assertEqual(T.bags(a, [b], True), (30, [('Rotor', 5), ('Wire', 9), ('Rotor', 2)])); self.assertEqual(T.bags(a, [b], None), a); self.assertIsNone(T.bags(None, [b], True)); self.assertEqual(T.bags(a, [], True), a)


class Keeping(unittest.TestCase):
    def test_only_with_the_window_closed(self):
        import tempfile
        S, sent, window = T.share, [], [False]; old = S.ask; S.ask = lambda *a: sent.append(a)
        on = {'code': S.new_code(), 'world': 'A', 'host': True, 'me': 'a' * 12, 'owner': 'b' * 32}
        try:
            with tempfile.TemporaryDirectory() as d:
                f = os.path.join(d, 'a.sav'); open(f, 'wb').write(b'one'); os.utime(f, (1e9, 1e9)); now = [on]
                k = S.Keep(lambda: now[0], lambda w: f if w == 'A' else None, lambda: window[0])
                self.assertTrue(k.step()); self.assertFalse(k.step()); self.assertEqual(S.unlock(S.keys(on['code'])[1], b'save', sent[0][2]), b'one'); self.assertEqual(sent[0][3], on['owner'])
                os.utime(f, (1e9 + 9, 1e9 + 9)); window[0] = True; self.assertFalse(k.step()); window[0] = False; self.assertTrue(k.step())
                os.utime(f, (1e9 + 20, 1e9 + 20))
                for x in (None, {}, {**on, 'host': False}, {**on, 'world': 'B'}): now[0] = x; self.assertFalse(k.step(), x)
                self.assertEqual(len(sent), 2)
        finally: S.ask = old


class Updates(unittest.TestCase):
    def rel(self, v, **k): return {'tag_name': v, 'assets': [{'name': 'PioneerTracker.zip', 'size': 9, 'digest': 'sha256:' + 'a' * 64, 'browser_download_url': T.renew.FROM + v + '/PioneerTracker.zip', **k}]}

    def test_newest(self):
        l = [self.rel('v0.1.9'), self.rel('v0.1.40'), self.rel('v0.1.39')]; self.assertEqual(T.renew.pick(l, '0.1.39')[0], (0, 1, 40)); self.assertIsNone(T.renew.pick(l, '0.1.40'))

    def test_only_from_the_page(self):
        for k in ({'browser_download_url': 'https://example.com/x.zip'}, {'digest': None}, {'size': 9 ** 12}, {'name': 'other.zip'}): self.assertIsNone(T.renew.pick([self.rel('v9.0.0', **k)], '0.1.39'), k)


class Languages(unittest.TestCase):
    def tearDown(self): T.lang.use('en')

    def test_files_are_complete(self):
        lines = {c: [l.rstrip('\n').split(' = ', 1) for l in open(os.path.join(HERE, 'lang', c + '.txt'), encoding='utf-8')] for c in T.lang.full() if c != 'en'}
        first = {k for k, _ in lines['fr']}
        for c, l in lines.items():
            self.assertIn(c, T.lang.NAMES); self.assertEqual({k for k, _ in l}, first, c)
            for k, v in l: self.assertEqual(k.count('{}'), len(__import__('re').findall(r'\{\d?\}', v)), (c, k)); self.assertTrue(v.strip(), (c, k))

    def test_sentences(self):
        T.lang.use('fr')
        self.assertEqual(T.lang.tr('You need 40 MW more, see POWER.'), 'Il te manque 40 MW, voir \u00c9NERGIE.')
        self.assertEqual(T.lang.tr('\u25b8  Better keep these (9)'), '\u25b8  Mieux vaut garder (9)')
        self.assertEqual(T.lang.tr('FIX: Fuel 9 of your 11 generators'), 'SOLUTION: Remplis 9 de tes 11 g\u00e9n\u00e9rateurs')
        self.assertEqual(T.lang.tr('Something nobody translated'), 'Something nobody translated')

    def test_english_is_untouched(self):
        T.lang.use('en'); self.assertEqual(T.lang.tr('Saved'), 'Saved')


class Land(unittest.TestCase):
    """The realistic look of the map, on a map of 64 x 64: left water, right land, the lowest rows nothing."""
    def setUp(self): self.n = T.land.N; T.land.N = 64
    def tearDown(self): T.land.N = self.n

    def test_paint(self):
        plain = b''.join(bytes((20, 22, 28) if y > 50 else (70, 100, 130) if x < 32 else (140, 138, 130)) for y in range(64) for x in range(64))
        out = T.land.paint(plain, ['J' * 8 + 'O' * 8] * 16); at = lambda x, y: tuple(out[(y * 64 + x) * 3:][:3])
        self.assertEqual(len(out), len(plain)); r, g, b = at(4, 20); self.assertGreater(b, r + 40)
        r, g, b = at(58, 20); self.assertGreater(g, b); r, g, b = at(58, 62); self.assertGreater(b, r)

    def test_biomes(self):
        l = T.land.read(os.path.join(HERE, 'biomes.txt')); self.assertEqual((len(l), {len(x) for x in l}), (T.land.GRID, {T.land.GRID}))
        self.assertLessEqual(set(''.join(l)), set('.') | {chr(65 + i) for i in range(len(T.land.LAND))}); self.assertGreater(len(set(''.join(l))), 12)


class RightToLeft(unittest.TestCase):
    def tearDown(self): T.lang.now = 'en'

    def test_every_line_gets_its_mark(self):
        a, b, f = '\u202b', '\u202c', T.lang.flow; T.lang.now = 'he'
        self.assertEqual(f('\u05d0\u05d1 (11)'), a + '\u05d0\u05d1 (11)' + b)
        self.assertEqual(f('\u25b8  \u05d0 5  \u25be'), '\u25b8  ' + a + '\u05d0 5' + b + '  \u25be')       # arrows stay outside
        self.assertEqual(f('\u05d0\u05d0\u05d0 \u05d1\u05d1 \u05d2', len, 6), f'{a}\u05d0\u05d0\u05d0 \u05d1\u05d1{b}\n{a}\u05d2{b}')
        self.assertEqual(f('52 / 142'), '52 / 142'); T.lang.now = 'de'; self.assertEqual(f('Gr\u00f6\u00dfe'), 'Gr\u00f6\u00dfe')


class Routes(unittest.TestCase):
    def test_route_stays_in_reach(self):
        me, want = (109, 1586, 0), {'Steel Beam': 0}
        stops, _ = route.stops_for(route.load(), set(), want, True); a = route.best_route(stops, want, me, 6000, True)
        self.assertTrue(a['stops']); self.assertLessEqual(a['length'], 6000); self.assertAlmostEqual(a['length'], route.tour_len(me, a['stops'], True))

    def test_everything_at_a_stop_counts(self):
        loot = [('Rotor', 5, (100, 0, 0), 'a', {}), ('Wire', 200, (110, 0, 0), 'b', {}), ('Cable', 50, (900, 0, 0), 'c', {})]
        one, both = (route.stops_for(loot, set(), {'Rotor': 0}, False, grab=g)[0] for g in (False, True))
        self.assertEqual([[i[0] for i in s['items']] for s in one + both], [['Rotor'], ['Rotor', 'Wire']])
        space = {'free': 1, 'size': {'Rotor': 100, 'Wire': 100, 'Cable': 100}, 'part': {}}
        self.assertTrue(route.best_route(one, {'Rotor': 0}, (0, 0, 0), None, True, space)['stops']); self.assertFalse(route.best_route(both, {'Rotor': 0}, (0, 0, 0), None, True, space)['stops'])

    def test_nodes_in_use_are_known(self):
        d = lambda k: b'mExtractableResource\0....Persistent_Level:PersistentLevel.' + k + b'\0'; N = {'A1': ('OreIron', 1, (0, 0, 0)), 'A2': ('Coal', 0, (1, 0, 0))}
        up = b'mPurityOverride\0..EResourcePurity\0..RP_Pure\0'
        self.assertEqual(route.world_nodes([(b'x.Miner', True, d(b'A1')), (b'x.A1', True, up)], N), ([N['A2']], 1, [('OreIron', 2, (0, 0, 0))]))

    def test_full_pockets_keep_every_stop(self):
        stop = lambda *l: {'pos': (0, 0, 0), 'items': [(k, n, k, {}) for k, n in l]}; empty = {'free': 5, 'size': {'Rotor': 100, 'Wire': 100}, 'part': {}}; l = [stop(('Rotor', 200)), stop(('Wire', 100)), stop(('Rotor', 250), ('Wire', 50)), stop(('Wire', 900)), stop(('Wire', 100))]
        self.assertEqual(route.empties(l, {**empty, 'free': 3}, empty), {2, 3, 4}); self.assertEqual(route.empties(l[:2], {**empty, 'free': 1}, empty), {0}); self.assertEqual(route.empties(l[:3], empty, {**empty, 'free': 40}), {2})
        self.assertEqual(route.empties(l[3:4], empty, empty), set())      # never fits: take what you can

    def test_climbs_and_far_stops(self):
        stop = lambda x, z, n: {'pos': (x, 0, z), 'items': [('Rotor', n, f'{x}{z}', {})]}; me = (0, 0, 0)
        self.assertEqual(route.way(me, (100, 0, 25), 5), route.dist(me, (100, 0, 25))); self.assertGreater(route.way(me, (100, 0, 90), 5), 400)      # a normal slope, a cliff
        flat = route.best_route([stop(300, 0, 10), stop(-250, 200, 10)], {'Rotor': 10}, me, None, True, climb=12)['stops']; self.assertEqual([s['pos'][0] for s in flat], [300])
        near = [stop(100 * i, 0, 50) for i in range(1, 5)]; a = route.best_route(near + [stop(-4000, 0, 1)], {'Rotor': 0}, me, None, True, worth=True); self.assertEqual((len(a['stops']), a['cut']), (4, 1))

    def test_which_player(self):
        sid = 76561190000000001; o = lambda who, i: (b'P.BP_PlayerState_C_' + who, True, b'x' + i.to_bytes(8, 'little') + b'mOwnedPawn\0' + b'Map.PersistentLevel.Char_Player_C_' + who + b'\0')
        two = [o(b'11', sid + 1), o(b'22', sid)]; self.assertEqual(route.mine(two, str(sid)), 'Char_Player_C_22'); self.assertIsNone(route.mine(two, str(sid + 5))); self.assertIsNone(route.mine(two, None))

    def test_real_belts(self):
        rec = DRIVES['recipes']; net = {'belts': [('Build_MinerMk1_C_1', 'Build_SmelterMk1_C_1', 1), ('Build_SmelterMk1_C_1', 'Build_StorageContainerMk1_C_1', 2)], 'pipes': [], 'dig': {'Build_MinerMk1_C_1': ('n', 2)}}
        std = next(k for k, v in rec.items() if [i for i, _ in v['out']] == ['IronIngot'] and [i for i, _ in v['in']] == ['OreIron']); where = {n: (i * 20, 0, 0) for i, n in enumerate(('Build_MinerMk1_C_1', 'Build_SmelterMk1_C_1', 'Build_StorageContainerMk1_C_1'))}
        boxes, links = T.real.flow(net, {'Build_SmelterMk1_C_1': ('Build_SmelterMk1_C', std, 1)}, where, {'n': ('OreIron', 1, (0, 0, 0))}, rec)
        self.assertEqual(sorted(b['kind'] for b in boxes.values()), ['end', 'make', 'ore']); self.assertEqual({(x[2], x[5]) for x in links}, {('OreIron', 1), ('IronIngot', 2)}); self.assertAlmostEqual(next(x[3] for x in links if x[2] == 'IronIngot'), 30)

    def test_somersloops_in_a_factory(self):
        std = T.drives.Rater(DRIVES).std; f = lambda loops: T.factory({'IronPlateReinforced': 10}, DRIVES, std, DRIVES['watts'], loops=loops); a, b = f(()), f(['IronPlateReinforced'])
        self.assertAlmostEqual(b[1]['OreIron'], a[1]['OreIron'] / 2); self.assertAlmostEqual(b[0][0][4], a[0][0][4] / 2)      # half the ore, half the machines
        self.assertAlmostEqual(T.goes_to(b[0], DRIVES['recipes'], ['IronPlateReinforced'])['IronPlate'][0][1], 30)
        one = lambda loops: T.factory({'IronIngot': 60}, DRIVES, std, DRIVES['watts'], loops=loops)[4]; self.assertAlmostEqual(one(['IronIngot']), one(()) * 2)      # half the machines at 4x the power

    def test_somersloops_still_needed(self):
        rows = T.factory({'IronPlateReinforced': 10}, DRIVES, T.drives.Rater(DRIVES).std, DRIVES['watts'], loops=['IronPlateReinforced', 'IronPlate'])[0]; slots = DRIVES['slots']; left = lambda loops, inside={}: T.sloops_left(rows, slots, loops, inside)
        i, q, k, b, n = next(x for x in rows if x[0] == 'IronPlateReinforced'); full = slots[b[:-2]] * T.math.ceil(n - 1e-6)
        self.assertEqual((left([]), left([i])), (0, full)); self.assertGreater(left([i, 'IronPlate']), full)
        self.assertEqual(left([i], {(b, k): [1]}), full - 1); self.assertEqual(left([i], {(b, k): [9] * 50}), 0); self.assertEqual(left([i], {(b, 'Recipe_Other_C'): [2]}), full)

    def test_belts(self):
        self.assertEqual(T.belts(60, 1, 1), (1, 1, 0)); self.assertEqual(T.belts(60, 3, 1), (1, 1, 1)); self.assertEqual(T.belts(90, 5, 2), (1, 2, 4))
        self.assertEqual(T.belts(200, 8, 2), (2, 2, 6)); self.assertEqual(T.belts(270, 9, 6), (1, 3, 8)); self.assertEqual(T.belts(120, 4, 6), (1, 2, 3))
        rows = T.factory({'IronPlateReinforced': 10}, DRIVES, T.drives.Rater(DRIVES).std, DRIVES['watts'])[0]; to = T.goes_to(rows, DRIVES['recipes'])
        self.assertAlmostEqual(dict(to['IronPlate'])['IronPlateReinforced'], 60); self.assertAlmostEqual(sum(x for _, x in to['IronIngot']), next(q for i, q, *_ in rows if i == 'IronIngot'))      # all that is made is used

    def test_ore_plan(self):
        nodes = [('OreIron', 1, (100, 0, 0)), ('OreIron', 2, (150, 0, 0)), ('OreIron', 0, (900, 0, 0)), ('OreIron', 2, (5000, 0, 0)), ('Coal', 2, (10, 0, 0))]; R = [30, 60, 120]; plan = lambda n, count=None, r=R: route.ore_plan(nodes, 'OreIron', (0, 0, 0), n, r, count)
        self.assertEqual(plan(100)[:2], ([((125, 0, 0), [0, 0, 1])], 0)); self.assertEqual(plan(150)[:2], ([((125, 0, 0), [0, 1, 1])], 0))      # the pure one first
        there, short, _ = plan(200); self.assertEqual([u for _, u in there], [[0, 1, 1], [1, 0, 0]]); self.assertEqual(short, 0)
        self.assertEqual(plan(1000)[1], 1000 - 180 - 30 - 120); self.assertEqual(route.ore_plan(nodes, 'Stone', (0, 0, 0), 50, R), ([], 50, 0))
        self.assertEqual(plan(1000, 1)[1:], (880, 120)); self.assertEqual(plan(1000, 2)[1:], (820, 180)); self.assertEqual(plan(1000, 9)[1:], (670, 330))      # never more than the picked nodes, or than there are
        there, short, give = plan(50, 3); self.assertEqual((sum(map(sum, (u for _, u in there))), short, give), (1, 0, 210))      # picked more than needed: only what is needed is built
        self.assertEqual(plan(150, None, [30, 60, 60])[1], 0); self.assertEqual(plan(150, 2, [30, 60, 60])[1:], (30, 120))      # a slow belt holds a pure node back

    def test_suggestion(self):
        left = {'Rotor': 40, 'Motor': 30, 'Iron Plate': 90, 'Wire': 10, 'Somersloop': 9, 'Mercer Sphere': 0, 'Crash Pod': 5}; worth = {'Rotor': 140, 'Motor': 1520, 'Iron Plate': 6, 'Wire': 6}
        want = T.suggest({'Rotor': 60, 'Motor': 20, 'Iron Plate': 50, 'Wire': 9000}, {'Rotor': 20, 'Iron Plate': 10}, left, worth)
        self.assertEqual(want, {'Motor': 20, 'Rotor': 40, 'Somersloop': 2, 'Crash Pod': 2})      # the two worth most, nothing the map is out of
        self.assertEqual(T.suggest({}, {}, {'Rotor': 40}, worth), {})

    def test_nearby(self):
        loot = route.load(); pod = next(l for l in loot if l[0] == 'Crash Pod'); near = route.nearby(pod[2], loot, {pod[3]}, {})
        self.assertNotIn(pod[3], [l[3] for _, l in near]); self.assertTrue(all(d <= 80 for d, _ in near)); self.assertEqual([d for d, _ in near], sorted(d for d, _ in near))


    def test_coal_next_to_water(self):
        nodes = [('Coal', 2, (-1484, 563, 31)), ('Coal', 2, (1227, -270, 80)), ('Coal', 1, (-2755, -1659, -16)), ('Coal', 1, (-2755, -1640, -16)), ('Coal', 1, (-2740, -1659, -16))]
        l = route.build_spots(nodes, 'Coal', (-1484, 563, 31))      # three normal nodes beat one pure one, and dry coal is last, even when you stand on it
        self.assertEqual([x['pure'] for x in l], [[0, 3, 0], [0, 0, 1], [0, 0, 1]]); self.assertEqual([x['wet'] for x in l], [True, True, False])


class Power(unittest.TestCase):
    def setUp(self):
        T.POWER_INFO.update(DRIVES); self.c = T.Counter(); self.c.own, self.c.me, self.c.energy, self.c.making = {'Schematic_1-1_C'}, (-1115, -490, 160), 1, {}
        self.c.nodes = [('Coal', 2, (-1484, 563, 31)), ('Coal', 2, (-1136, -504, 163)), ('Coal', 2, (-1076, -524, 162))]
        self.facts = {'made': 100, 'most': 400, 'users': [], 'dry': [], 'loose': [], 'hub': 0, 'all': 0}

    def test_what_to_add(self):
        l = T.adding(self.c, {'Build_FoundryMk1': [3, True], 'Train': [2, False], 'Build_WaterPump': [1, True], 'Nonsense': [1, False]})
        self.assertEqual(l, [('Build_FoundryMk1', 3, True, 192), ('Train', 2, False, 220), ('Build_WaterPump', 1, False, 20)])

    def test_only_what_is_unlocked(self):
        self.assertNotIn('coal', [x[0] for x in T.power_fix(self.c, self.facts)]); self.c.own.add('Schematic_3-1_C')
        coal = next(x for x in T.power_fix(self.c, self.facts) if x[0] == 'coal'); self.assertIn('Closest coal next to water: -1106, -514', coal[2])

    def test_enough_for_now_still_shows_what_lasts(self):
        self.c.own.add('Schematic_3-1_C'); l = T.power_fix(self.c, {**self.facts, 'dry': [30] * 20, 'all': 20}); kinds = [x[0] for x in l]
        self.assertEqual(kinds[0], 'use'); self.assertIn('coal', kinds); self.assertNotIn('burn', kinds); self.assertEqual(l[T.lasting(l)][0], 'coal')
        self.assertIsNone(T.lasting(T.power_fix(self.c, {**self.facts, 'dry': [30]})))

    def test_everything_a_way_takes(self):
        self.c.own.add('Schematic_3-1_C'); self.c.parts = before = {}; l = T.power_fix(self.c, self.facts)
        self.assertEqual(set(self.c.needs), {x[0] for x in l}); self.assertIs(self.c.parts, before)      # c.parts is the cost setting of the world
        self.assertTrue(all(q > 0 for q in self.c.needs['coal'].values())); self.assertTrue(self.c.needs['coal'])

    def test_burners_are_replaced(self):
        f = {**self.facts, 'bio': 100, 'burners': 4}; self.assertIn('burn', [x[0] for x in T.power_fix(self.c, f)])      # nothing better yet
        size = lambda l: int(next(x for x in l if x[0] == 'coal')[1].split()[0]); self.c.own.add('Schematic_3-1_C')
        l = T.power_fix(self.c, f); self.assertNotIn('burn', [x[0] for x in l]); self.assertGreater(size(l), size(T.power_fix(self.c, {**f, 'bio': 0})))
        self.assertIn('take down your Biomass Burners', next(x for x in l if x[0] == 'coal')[2])
        self.assertEqual(T.power_fix(self.c, {**f, 'dry': [30] * 20, 'all': 24})[0][0], 'use')            # tripped now: fuel is still the quickest
        self.assertNotIn('use', [x[0] for x in T.power_fix(self.c, {**f, 'dry': [30] * 20, 'all': 24, 'ahead': True})])
        self.assertTrue(T.power_fix(self.c, {**f, 'most': 90, 'ahead': True})); self.assertFalse(T.power_fix(self.c, {**f, 'most': 90}))

    def test_alien_power_augmenter(self):
        way = lambda **f: next((x for x in T.power_fix(self.c, {**self.facts, **f}) if x[0] == 'alien'), None); self.assertIsNone(way())      # not unlocked
        self.c.own.add('Research_Alien_PowerBooster_C'); x = way(made=5000, most=6050); self.assertTrue(x[1].startswith('1 x')); self.assertIn('Adds 1050 MW', x[2])
        x = way(made=5000, most=7200); self.assertTrue(x[1].startswith('2 x')); self.assertIn('Adds 2200 MW', x[2]); self.assertEqual(x[3]['WAT1'], 20)      # the examples of the wiki
        x = way(made=6050, most=7200, boost=.1); self.assertTrue(x[1].startswith('1 x')); self.assertIn('Adds 1150 MW', x[2])                # the second one, next to one that stands there
        self.assertTrue(way(made=0, most=90000)[1].startswith('10 x')); self.assertNotIn('Alien', ' '.join(T.locked_power(T.unlocked(self.c))))
        self.c.update(WAT1=10, SAMFluctuator=50, Cable=100, SteelPlateReinforced=50, Motor=25, Computer=10); self.assertEqual(T.power_fix(self.c, self.facts)[0][0], 'alien')

    def test_augmenter_that_stands_there(self):
        P = b'Persistent_Level:PersistentLevel.'; was = T.objects
        def look(gens, fed=False, matrix=False, machine=False):      # a power line with an augmenter, empty or running Fuel Generators and a Foundry
            l = [(P + b'Build_AlienPowerBuilding_C_1', b'\0'), (P + b'Build_AlienPowerBuilding_C_1.FuelInventory', b'.Desc_AlienPowerFuel_C\0' if matrix else b'\0')]
            for i in range(gens): l += [(P + b'Build_GeneratorFuel_C_%d' % (5 + i), b'\0mIsProducing\0' if fed else b'\0')]
            if machine: l += [(P + b'Build_ResourceSink_C_9', b'\0')]
            l.append((P + b'CircuitSubsystem.FGPowerCircuit_3', b'\0'.join(n + b'.PowerConnection\0' for n, _ in l if b'Inventory' not in n)))
            T.objects = lambda s: [(n, None, x) for n, x in l]
            try: return T.power(b'')
            finally: T.objects = was
        x = look(3); self.assertEqual((x[0], x[3]['made'], len(x[3]['dry'])), ('empty', 550, 3)); self.assertIn('OUT OF FUEL - 3 of 3', x[1])      # as in a real world: no fuel, but the power is on
        x = look(0); self.assertEqual((x[0], x[3]['made']), ('ok', 550)); self.assertIn('POWER ON', x[1])
        self.assertEqual([round(look(*a)[3]['made']) for a in ((1, True), (1, True, True), (2, True, True))], [825, 975, 1300]); self.assertEqual(look(0, machine=True)[3]['most'], 30)

    def test_no_fuel_is_for_vehicles(self):
        P = b'Persistent_Level:PersistentLevel.'; was = T.objects; line = lambda i, *l: (P + b'CircuitSubsystem.FGPowerCircuit_%d' % i, b'\0'.join(P + x + b'.PowerConnection\0' for x in l))
        l = [(P + b'Build_GeneratorNuclear_C_1', b'\0'), (P + b'Build_GeneratorFuel_C_2', b'\0mIsProducing\0'), (P + b'Build_ResourceSink_C_3', b'\0'), line(1, b'Build_GeneratorNuclear_C_1'), line(2, b'Build_GeneratorFuel_C_2', b'Build_ResourceSink_C_3')]
        T.objects = lambda s: [(n, None, x) for n, x in l]
        try:
            x = T.power(b'\0mCheatNoFuel\0\x0d\0\0\0BoolProperty\0' + b'\0' * 8 + b'\x10'); self.assertEqual((x[0], x[3]['made'], x[3]['most']), ('empty', 250, 30))      # the empty plant does not run
            l[0] = (l[0][0], b'\0mIsProducing\0'); x = T.power(b''); self.assertEqual((x[3]['made'], x[3]['most']), (250, 30))      # 2,500 MW on a line without machines does not count for the factory
        finally: T.objects = was

    def test_better_fuels(self):
        can = {r for k, l in DRIVES['gives'].items() if 'Alternate' not in k for r in l}; plan = lambda i, by=1, gap=3000: T.fuel_plan(i, can, gap, 1, T.recipes_here(by))
        n, net, build, raw = plan('LiquidTurboFuel'); self.assertGreaterEqual(net, 3000); self.assertEqual(set(raw), {'LiquidOil', 'Coal', 'Sulfur'}); self.assertIn('Build_OilRefinery', build)
        self.assertIn('NitrogenGas', plan('RocketFuel')[3]); self.assertLess(plan('RocketFuel')[3]['LiquidOil'], raw['LiquidOil'])
        self.assertGreater(plan('LiquidTurboFuel', 1.5)[3]['LiquidOil'], raw['LiquidOil'])      # a world where recipes take more
        self.assertIsNone(T.fuel_plan('LiquidTurboFuel', can - {'Recipe_Alternate_Turbofuel_C'}, 3000, 1, T.recipes_here(1)))      # not unlocked

    def test_world_costs_count_for_oil(self):
        self.c.own |= {k for k in DRIVES['gives'] if k.startswith('Schematic_') and 'Alternate' not in k}
        oil = lambda by: (setattr(self.c, 'parts', by), float(re.search(r'on (\d+) oil', next(x[2] for x in T.power_fix(self.c, {**self.facts, 'most': 3000}) if x[0] == 'fuel')).group(1)))[1]
        self.assertGreater(oil(1.5), oil(1) * 1.4)

    def test_build_list_has_everything(self):
        names = {x[0] for x in DRIVES['gun'].values()}; self.assertGreater(len(DRIVES['gun']), 500)
        for n in ('Tractor', 'Truck', 'Fluid Truck', 'Explorer', 'Cyber Wagon', 'Drone', 'Drone Port', 'Truck Station', 'Fluid Truck Station', 'Electric Locomotive', 'Freight Car', 'Railway', 'Conveyor Belt Mk.6', 'Main Portal'): self.assertIn(n, names)
        self.assertEqual({x[1] for x in DRIVES['gun'].values()}, set(T.drives.GROUPS)); self.assertEqual(DRIVES['cars']['Recipe_Tractor_C'], [55, 5])
        self.assertIn('Burns 11 coal a minute when you drive, 17 coal for each km', T.fuel_text(DRIVES['cars']['Recipe_Tractor_C'], DRIVES['energy']))

    def test_phase(self):
        save = lambda **k: b''.join(b'\0' + n.encode() + b'\0..../Game/GP_Project_Assembly_Phase_%d\0' % v + b' ' * 300 for n, v in k.items())
        self.assertEqual([T.phase_now(save(**x)) for x in ({'mCurrentGamePhase': 2, 'mTargetGamePhase': 3}, {'mCurrentGamePhase': 0, 'mTargetGamePhase': 1}, {'mCurrentGamePhase': 7}, {'mCurrentGamePhase': 5}, {})], [3, 1, 6, 6, None])

    def test_hub_upgrades(self):
        c = T.Counter(); c.own, c.put, c.phase = {'Schematic_Tutorial1_C'}, {}, 1; todo, done = T.groups_on('Tier 0', c, COSTS); self.assertEqual((len(todo), done), (5, ['HUB Upgrade 1'])); self.assertEqual(T.page_list(COSTS)['TIERS'][0], 'Tier 0')

    def test_sounds(self):
        import array, io, wave
        for k in (T.level_up, T.warning):
            with wave.open(io.BytesIO(k())) as f: x = array.array('h', f.readframes(f.getnframes())); self.assertLess(f.getnframes() / f.getframerate(), 2.5)
            self.assertTrue(4000 < max(x) < 17000); self.assertLess(abs(x[0]) + abs(x[-1]), 50)      # soft, and no click at the ends

    def test_pipes(self):
        self.assertEqual(T.pipes(300, 9, 1), (1, 1)); self.assertEqual(T.pipes(301, 9, 1), (2, 1)); self.assertEqual(T.pipes(301, 9, 2), (1, 2)); self.assertEqual(T.pipes(1300, 9, 2), (3, 2)); self.assertEqual(T.pipes(900, 1, 1), (1, 1))

    def test_first_what_you_can_do_now(self):
        self.c.own.add('Schematic_3-1_C'); order = lambda: [x[0] for x in T.power_fix(self.c, {**self.facts, 'dry': [30]})]
        self.c.update(IronPlate=9999, IronRod=9999, Wire=9999); self.assertEqual(order(), ['use', 'coal'])
        self.c.update(IronPlateReinforced=9999, Rotor=9999, Cable=9999, CopperSheet=9999); self.assertEqual(order(), ['use', 'coal'])


class Heading(unittest.TestCase):
    def test_which_stop(self):
        h, l = T.route.heading, [(1000, 0, 0), (0, 1000, 0), (-2000, 0, 0)]
        self.assertEqual([h((0, 0, 0), (300, 0, 0), l), h((0, 0, 0), (20, 400, 0), l), h((0, 0, 0), (-500, 30, 0), l)], [0, 1, 2])
        self.assertEqual([h((0, 0, 0), (20, 0, 0), l), h(None, (300, 0, 0), l), h((0, 0, 0), (0, -400, 0), l), h(None, (950, 0, 0), l), h(None, (0, 0, 0), [])], [None, None, None, 0, None])


class Together(unittest.TestCase):
    def test_groups(self):
        p = {'a': (0, 0, 0), 'b': (50, 0, 0), 'c': (100, 0, 90), 'd': (161, 0, 0), 'e': (-900, 5, 0)}; self.assertEqual(T.route.together(p, 60), [['a', 'b', 'c'], ['d'], ['e']]); self.assertEqual(T.route.together(p, 70), [['a', 'b', 'c', 'd'], ['e']]); self.assertEqual(T.route.together({}, 60), [])


class FloorPlan(unittest.TestCase):
    def test_rows_fit(self):
        import random
        P = T.plot; random.seed(4)
        for _ in range(60):
            l = []
            for n in range(random.randint(1, 14)):
                name = random.choice(list(P.SIZE)); m = random.randint(1, 40); b = P.block(name, m, P.usual(name, m), random.randint(1, 4), random.randint(1, 2)); self.assertEqual(len(b['machines']), m); w, h = b['size']
                self.assertTrue(all(0 <= x and x + w <= b['wide'] and 0 <= y and y + h <= b['high'] for x, y in b['machines'])); l.append((n, random.randint(0, 5), (b['wide'], b['high'])))
            at = P.shelves(l); r = [(*at[n], *s) for n, _, s in l]; self.assertEqual(len(at), len(l)); self.assertTrue(all(v % 8 == 0 for p in at.values() for v in p))
            for i, (x, y, w, h) in enumerate(r):
                for a, b, c, d in r[:i]: self.assertFalse(x < a + c and a < x + w and y < b + d and b < y + h)
        self.assertEqual(P.floor([(0, 0, 8, 8), (-3, 9, 10, 10)]), (2, 3))


class Lines(unittest.TestCase):
    """The drawing of a factory: every part made goes somewhere, and no box is on top of another."""
    def test_random_factories(self):
        import random
        L, R, raw = T.lines, DRIVES['recipes'], set(DRIVES['raw']); random.seed(3)
        for _ in range(40):
            many = {k: random.random() * 8 + .1 for k in random.sample(list(R), random.randint(1, 25))}; ores = {i: random.random() * 300 for i in random.sample(DRIVES['raw'], 3)}; share = L.running(many, raw, ores, R)
            nodes, l = L.graph([L.box(k, k, n, R, 1, share[k]) for k, n in many.items()], raw, ores, sink={'IronPlate'}); at, _ = L.places(nodes, l); cols = {}
            self.assertEqual(set(at), set(nodes))
            for x, y in at.values(): cols.setdefault(x, []).append(y)
            for v in cols.values(): self.assertTrue(all(q - p > .99 for p, q in zip(sorted(v), sorted(v)[1:])))
            for i, q in ores.items(): self.assertLessEqual(sum(x[3] for x in l if x[0] == 'ore:' + i), q * 1.02 + .1)
            for i in {i for k in many for i, _ in R[k]['out']}: self.assertAlmostEqual(sum(n['out'].get(i, 0) for n in nodes.values() if n['kind'] == 'make'), sum(x[3] for x in l if x[2] == i and x[0] in many), delta=.5)

    def test_short_of_ore(self):
        b = {'Recipe_IngotIron_C': 1, 'Recipe_IronPlate_C': 1, 'Recipe_IronRod_C': 1}
        share = T.lines.running(b, set(DRIVES['raw']), {'OreIron': 15}, DRIVES['recipes']); self.assertAlmostEqual(share['Recipe_IngotIron_C'], .5, 3); self.assertAlmostEqual(share['Recipe_IronPlate_C'], 1 / 3, 3)


class LiveLink(unittest.TestCase):
    """What the mod Pioneer GPS writes and what it gets back."""
    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp(); T.live.FOLDER = self.d; self.k = T.live.Link(T.LOOT)

    def write(self, text):
        with open(os.path.join(self.d, 'live.json'), 'w', encoding='utf-8') as f: f.write(text)

    def test_reads_only_good_news(self):
        self.assertFalse(self.k.read()); self.write('{"v":1,"wor'); self.k.read(); self.assertIsNone(self.k.now)
        slug = next(l for l in T.LOOT if l[0] == 'Blue Power Slug'); x, y = map(round, slug[2][:2])
        self.write(json.dumps({'v': 1, 'world': 'A', 'time': 1, 'me': [1, 2, 3], 'yaw': 90, 'stop': {'name': 'Crash site', 'at': [5, 6, 7], 'kind': 0}, 'way': [[1, 2, 3], ['x'], [5, 6, 7]], 'friends': [{'name': 'Pal', 'at': [9, 9, 9]}, 5], 'gone': [[x, y], [0]]}))
        self.k.seen = 0; self.assertTrue(self.k.read()); n = self.k.now; self.assertEqual((n['me'], len(n['way']), [f['name'] for f in n['friends']]), ([1, 2, 3], 2, ['Pal']))
        self.assertEqual(self.k.taken(T.GPS_KINDS), {slug[3]}); self.assertFalse(self.k.read())
        old = os.path.getmtime(os.path.join(self.d, 'live.json')) - 60; os.utime(os.path.join(self.d, 'live.json'), (old, old)); self.assertTrue(self.k.read()); self.assertIsNone(self.k.now)

    def test_every_gone_place_is_found(self):
        want = [l for l in T.LOOT if l[0] in T.GPS_KINDS]; self.k.now = {'gone': {(round(l[2][0]), round(l[2][1])) for l in want}}
        self.assertGreater(len(self.k.taken(T.GPS_KINDS)), len(want) * .97)

    def test_sends_the_route_once(self):
        self.assertFalse(self.k.send('A', [])); self.assertTrue(self.k.send('A', [(1, 2, 3)])); self.assertFalse(self.k.send('A', [(1, 2, 3)]))
        with open(os.path.join(self.d, 'route.json'), encoding='utf-8') as f: self.assertEqual(json.load(f), {'v': 1, 'world': 'A', 'stops': [[1, 2, 3]]})
        self.assertTrue(self.k.send('A', [])); T.live.FOLDER = self.d + 'x'; self.assertFalse(self.k.send('A', [(4, 5, 6)]))


class RouteEnd(unittest.TestCase):
    """What happens after the last stop. Runs the functions of the window itself, without a window."""
    NAMES = 'climbs ramps ask_route aim looted still_want goes_on room left_on_map replan shorter new_plan route_left ticked fresh_loot mark here storage summary route_check gps_taken'.split()

    def start(self, more, answers):               # answers: the stops the planner finds, for (pockets as they are, pockets emptied)
        L = open(os.path.join(HERE, 'tracker.pyw'), encoding='utf-8').read().split('\n'); g = self.g = dict(vars(T)); self.asked = asked = []
        def body(n):
            i = next(i for i, l in enumerate(L) if l.startswith(f'    def {n}(')); j = i + 1
            while j < len(L) and (not L[j].strip() or L[j].startswith('     ')): j += 1
            return __import__('textwrap').dedent('\n'.join(L[i:j]))
        class Worker:
            def __init__(s, *a, **k): pass
            def communicate(s, q): q = json.loads(q); asked.append(q); return [json.dumps([{'stops': answers[q['room']['free'] >= 29]}, None, None, None]).encode()]
        self.l = l = [x for x in T.LOOT if x[0] == 'Steel Beam'][:4]; stop = lambda x: {'pos': list(x[2]), 'items': [[x[0], x[1], x[3]]]}; self.stop = stop
        c = self.c = Counter(); c.taken = set(); c.kept = c.taken; c.me = (0, 0, 0); c.pockets = (30, [('Cable', 1)] * 15); c.fly, c.where = True, {'Build_StorageContainerMk1_C_1': (5, 5, 0)}
        self.t = t = {'start': 1., 'stops': [stop(x) for x in l[:2]], 'got': [], 'back': True, 'want': {'Steel Beam': sum(x[1] for x in l[:2]) + more}, 'base': {}, 'home': [0, 0, 0], 'km': 20, 'walked': 0, 'free': 15, 'planned': 100, 'full': False}
        none = types.SimpleNamespace(here=lambda w: False, tick=lambda x: None, now=None)
        g.update(st8={'time': 100, 'world': 'W', 'resume': False, 'data': (c, 1), 'fresh': None}, trip={'route': t, 'want': {}, 'space': 'now', 'back': True, 'nogas': False, 'norad': False, 'foes': 3, 'grab': True, 'build': True}, routes={'done': [], 'half': []}, costs=COSTS, together=none, gps=none, remember=lambda: None,
                 subprocess=types.SimpleNamespace(Popen=Worker, PIPE=-1, DEVNULL=-3), threading=types.SimpleNamespace(Thread=lambda target, daemon: types.SimpleNamespace(start=target)), changed=self.draw)
        for n in self.NAMES: exec(body(n), g)
        self.was = g['left_on_map'](c)['Steel Beam']

    def draw(self):                               # the order of draw_all and tick
        self.g['replan'](self.c); self.g['route_check'](self.c)
        if self.g['st8']['fresh']: self.g['new_plan'](self.c); self.g['replan'](self.c); self.g['route_check'](self.c)

    def finish(self): self.g['mark'](0, True); self.g['mark'](1, True)
    def save(self, when): self.g['st8']['time'] = when; self.c.kept = {x[3] for x in self.l[:2]}; self.c.taken = set(self.c.kept); self.g['gps_taken'](self.c); self.draw()

    def test_done_without_a_save(self):
        self.start(0, ([], [])); self.finish(); n = sum(x[1] for x in self.l[:2])
        self.assertTrue(self.t['ended']); self.assertEqual(self.asked, []); self.assertEqual(self.g['routes']['done'][0]['skipped'], 0)
        self.assertEqual(self.g['left_on_map'](self.c)['Steel Beam'], self.was - n)
        beam = next(k for k, v in COSTS['names'].items() if v == 'Steel Beam'); self.assertEqual(self.g['fresh_loot'](self.c)[beam], n)
        later = __import__('time').time() + 60; self.save(later); self.assertEqual((self.g['ticked'](), self.g['fresh_loot'](self.c)[beam]), (set(), 0)); self.assertEqual(self.g['left_on_map'](self.c)['Steel Beam'], self.was - n)

    def test_an_older_save_does_not_bring_it_back(self):
        self.start(0, ([], [])); self.finish(); self.c.kept = set(); self.g['st8']['time'] = 200; self.g['gps_taken'](self.c); self.assertEqual(self.c.taken, {x[3] for x in self.l[:2]})

    def test_next_part_comes_at_once(self):
        self.start(500, ([], [])); new = self.stop(self.l[2]); self.start(500, ([new], [new])); self.finish()
        self.assertEqual((len(self.asked), len(self.t['stops']), self.t.get('ended'), self.t['full']), (1, 3, None, False))
        self.assertEqual(self.asked[0]['room']['free'], 15 - T.route.slots(Counter({'Steel Beam': sum(x[1] for x in self.l[:2])}), {'free': 15, 'size': {'Steel Beam': COSTS['stack'][next(k for k, v in COSTS['names'].items() if v == 'Steel Beam')]}, 'part': {}}))
        self.assertNotIn('asked', self.g['st8'])      # that is the question in the ask box
        self.assertTrue({x[3] for x in self.l[:2]} <= set(self.asked[0]['taken'])); self.assertEqual(self.asked[0]['me'], list(self.l[1][2]))

    def test_nothing_in_reach_is_done(self):
        self.start(500, ([], [])); self.finish(); self.assertTrue(self.t['ended']); self.assertFalse(self.t['full']); n = len(self.asked)
        for w in (200, 300): self.save(w)
        self.assertEqual((len(self.asked), len(self.g['routes']['done'])), (n, 1))

    def test_full_pockets_still_say_so(self):
        self.start(500, ([], [])); new = self.stop(self.l[2]); self.start(500, ([], [new])); self.finish()
        self.assertTrue(self.t['full']); self.assertNotIn('ended', self.t); self.assertEqual(self.asked[1]['me'], [5, 5, 0])
        self.c.pockets = (30, []); self.save(200); self.assertEqual((self.t['full'], len(self.t['stops'])), (False, 3))      # emptied: on it goes

    def test_the_mod_saw_the_last_one(self):      # picked up in the running game, no save and no click
        self.start(500, ([], [])); new = self.stop(self.l[2]); self.start(500, ([new], [new])); self.draw()
        self.g['gps'] = types.SimpleNamespace(now={'world': 'W', 'me': list(self.l[1][2])}, taken=lambda k: {x[3] for x in self.l[:2]}); self.g['GPS_KINDS'] = ()
        self.assertTrue(self.g['gps_taken'](self.c)); self.draw(); self.assertEqual((len(self.asked), len(self.t['stops'])), (1, 3))

    def test_skipped_is_not_picked_up(self):
        self.start(0, ([], [])); self.g['mark'](0); self.assertEqual((self.g['ticked'](), self.g['left_on_map'](self.c)['Steel Beam']), (set(), self.was))


if __name__ == '__main__': unittest.main()
