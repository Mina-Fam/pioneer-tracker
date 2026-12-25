"""Checks that need no game and no save. Run: python tests/test_tracker.py"""
import json, os, struct, sys, tempfile, unittest
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
os.environ['TRACKER_DATA'] = DATA = tempfile.mkdtemp()
T = SourceFileLoader('tracker', os.path.join(HERE, 'tracker.pyw')).load_module()
route = T.route
COSTS, DRIVES = (json.load(open(os.path.join(HERE, f), encoding='utf-8')) for f in ('costs.json', 'drives.json'))
ROUTE = {'start': 1.5, 'stops': [{'pos': [1, 2, 3.5], 'items': [['Steel Beam', 50, 'a']]}], 'got': [0], 'back': True}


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

    def test_recipes_go_back_to_normal(self):
        before = json.dumps([COSTS['recipes'], DRIVES['recipes']])
        self.assertTrue(T.scale(COSTS, DRIVES, 2)); self.assertEqual(COSTS['recipes']['IronPlateReinforced'][1], [['IronPlate', 12], ['IronScrew', 24]])
        T.scale(COSTS, DRIVES, 1); self.assertEqual(json.dumps([COSTS['recipes'], DRIVES['recipes']]), before)

    def test_mam_order(self):
        known = {m['id'] for p in COSTS['pages'].values() for m in p}
        for k, (_, before) in T.MAM_ORDER.items(): self.assertTrue({k, *before} <= known, k)
        c = T.Counter(); c.trees, c.own = {'Quartz'}, {'Research_Quartz_0_C'}
        self.assertTrue(T.can_research('Research_Quartz_1_1_C', c)); self.assertFalse(T.can_research('Research_Quartz_2_C', c)); self.assertFalse(T.can_research('Research_Caterium_0_C', c))


class Routes(unittest.TestCase):
    def test_route_stays_in_reach(self):
        me, want = (109, 1586, 0), {'Steel Beam': 0}
        stops, _ = route.stops_for(route.load(), set(), want, True); a = route.best_route(stops, want, me, 6000, True)
        self.assertTrue(a['stops']); self.assertLessEqual(a['length'], 6000); self.assertAlmostEqual(a['length'], route.tour_len(me, a['stops'], True))

    def test_nearby(self):
        loot = route.load(); pod = next(l for l in loot if l[0] == 'Crash Pod'); near = route.nearby(pod[2], loot, {pod[3]}, {})
        self.assertNotIn(pod[3], [l[3] for _, l in near]); self.assertTrue(all(d <= 80 for d, _ in near)); self.assertEqual([d for d, _ in near], sorted(d for d, _ in near))


if __name__ == '__main__': unittest.main()
