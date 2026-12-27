"""The link with the mod Pioneer GPS on the same PC. The mod writes where you are, the tracker writes the stops of your route. Two small files, nothing goes online."""
import json, math, os, time

FOLDER = os.environ.get('TRACKER_GPS') or os.path.join(os.environ.get('LOCALAPPDATA', ''), 'PioneerGPS')
OLD = 10                                          # seconds without news: the game is closed


def number(v): return type(v) in (int, float) and math.isfinite(v) and abs(v) < 1e5
def spot(v, n=3): return isinstance(v, list) and len(v) == n and all(map(number, v))


def good(j):
    """Only what has the right form, None if it is not from the mod."""
    if not isinstance(j, dict) or not isinstance(j.get('world'), str) or not spot(j.get('me')) or not number(j.get('yaw')): return None
    l = lambda k: j[k] if isinstance(j.get(k), list) else []; stop = j.get('stop')
    return {'world': j['world'], 'me': j['me'], 'yaw': j['yaw'], 'stop': stop if isinstance(stop, dict) and spot(stop.get('at')) and isinstance(stop.get('name'), str) else None, 'way': [p for p in l('way') if spot(p)],
            'friends': [{'name': f['name'][:40], 'at': f['at'], 'stop': f['stop'] if spot(f.get('stop')) else None} for f in l('friends') if isinstance(f, dict) and isinstance(f.get('name'), str) and spot(f.get('at'))][:32], 'gone': {tuple(p) for p in l('gone') if spot(p, 2)}}


class Link:
    def __init__(self, loot):
        self.now, self.seen, self.sent, self.near = None, None, None, {}
        for l in loot: self.near.setdefault((round(l[2][0] / 4), round(l[2][1] / 4)), []).append(l)

    def read(self):
        """True if there is something new. self.now is None when nobody plays with the mod."""
        f = os.path.join(FOLDER, 'live.json'); was = self.now
        try:
            at = os.path.getmtime(f)
            if time.time() - at > OLD: self.now = None
            elif at != self.seen:
                with open(f, encoding='utf-8') as x: self.now = good(json.load(x))
                self.seen = at
        except (OSError, ValueError): self.now = None if time.time() - (self.seen or 0) > OLD else was
        return self.now is not was

    def taken(self, kinds):
        """Which loot is gone in the running game. The mod tells only of these kinds."""
        out = set()
        for x, y in self.now['gone'] if self.now else ():
            a, b = round(x / 4), round(y / 4)
            l = [(math.dist(l[2][:2], (x, y)), l[3]) for i in (-1, 0, 1) for j in (-1, 0, 1) for l in self.near.get((a + i, b + j), ()) if l[0] in kinds]
            if l and min(l)[0] < 3: out.add(min(l)[1])
        return out

    def send(self, world, stops):
        """The stops of the route that are left, in order. The mod leads the player there."""
        new = (world, [[round(v, 1) for v in p] for p in stops])
        if new == self.sent or not os.path.isdir(FOLDER): return False      # no mod, no file
        if self.sent is None and not stops: self.sent = new; return False
        f = os.path.join(FOLDER, 'route.json')
        try:
            with open(f + '.new', 'w', encoding='utf-8') as x: json.dump({'v': 1, 'world': world, 'stops': new[1]}, x)
            os.replace(f + '.new', f); self.sent = new; return True
        except OSError: return False
