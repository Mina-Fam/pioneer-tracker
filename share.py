"""PLAY TOGETHER: a friend who plays in your world sees it too. Off until you press Share.
The newest save of that one world and a small note (your route and what you ticked off) go through a mailbox on the internet (server/worker.js).
Both are locked on your PC with the share code first (AES-256-GCM of Windows). The mailbox never gets the code, so it cannot read anything."""
import base64, ctypes, glob, hashlib, json, math, os, re, secrets, threading, time, urllib.error, urllib.request

SERVER = os.environ.get('TRACKER_SERVER') or 'https://pioneer-tracker.gravetide-game.workers.dev'
LETTERS = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'          # no 0 O 1 I, so nobody reads it wrong
EVERY, MOST, HOURS = 15, 25 * 1024 * 1024, 12        # seconds between two looks; biggest save; how long a tick counts


def new_code(): return '-'.join(''.join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(4))


def clean(text):
    """The code somewhere in what was copied, or None."""
    m = re.search(rf'(?<![A-Z0-9])([{LETTERS}]{{4}})[- ]?([{LETTERS}]{{4}})[- ]?([{LETTERS}]{{4}})[- ]?([{LETTERS}]{{4}})(?![A-Z0-9])', str(text).upper()); return '-'.join(m.groups()) if m else None


_keys = {}
def keys(code):
    """(address of the mailbox, key of the lock), both only to be had with the code."""
    if code not in _keys: b = hashlib.scrypt(code.encode(), salt=b'pioneer-tracker-share-1', n=2 ** 15, r=8, p=1, maxmem=2 ** 26, dklen=48); _keys[code] = b[:16].hex(), b[16:]
    return _keys[code]


class _Info(ctypes.Structure):                        # BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO
    _fields_ = [('size', ctypes.c_ulong), ('version', ctypes.c_ulong), ('nonce', ctypes.c_char_p), ('n_nonce', ctypes.c_ulong), ('auth', ctypes.c_char_p), ('n_auth', ctypes.c_ulong), ('tag', ctypes.c_void_p), ('n_tag', ctypes.c_ulong),
                ('mac', ctypes.c_void_p), ('n_mac', ctypes.c_ulong), ('n_aad', ctypes.c_ulong), ('n_data', ctypes.c_ulonglong), ('flags', ctypes.c_ulong)]


def _aes(key, nonce, what, data, tag, lock):
    b = ctypes.WinDLL('bcrypt'); alg, k = ctypes.c_void_p(), ctypes.c_void_p(); done = ctypes.c_ulong(); out = ctypes.create_string_buffer(len(data) or 1); mode = 'ChainingModeGCM'
    def ok(r):
        if r: raise ValueError('the lock does not open' if r & 0xffffffff == 0xC000A002 else f'bcrypt {r & 0xffffffff:x}')
    ok(b.BCryptOpenAlgorithmProvider(ctypes.byref(alg), ctypes.c_wchar_p('AES'), None, 0))
    try:
        ok(b.BCryptSetProperty(alg, ctypes.c_wchar_p('ChainingMode'), ctypes.c_wchar_p(mode), (len(mode) + 1) * 2, 0)); ok(b.BCryptGenerateSymmetricKey(alg, ctypes.byref(k), None, 0, key, len(key), 0))
        i = _Info(size=ctypes.sizeof(_Info), version=1, nonce=nonce, n_nonce=len(nonce), auth=what, n_auth=len(what), tag=ctypes.cast(tag, ctypes.c_void_p), n_tag=16)
        ok((b.BCryptEncrypt if lock else b.BCryptDecrypt)(k, data, len(data), ctypes.byref(i), None, 0, out, len(data), ctypes.byref(done), 0))
    finally:
        if k: b.BCryptDestroyKey(k)
        b.BCryptCloseAlgorithmProvider(alg, 0)
    return out.raw[:done.value]


def lock(key, what, data): n, tag = secrets.token_bytes(12), ctypes.create_string_buffer(16); out = _aes(key, n, what, data, tag, True); return n + tag.raw + out
def unlock(key, what, data):
    if len(data) < 28: raise ValueError('too short')
    return _aes(key, data[:12], what, data[28:], ctypes.create_string_buffer(data[12:28], 16), False)


def ask(method, path, data=None, owner=None, old=None):
    q = urllib.request.Request(SERVER + '/v1/' + path, data=data, method=method, headers={'User-Agent': 'PioneerTracker', 'Content-Type': 'application/octet-stream', **({'X-Owner': owner} if owner else {}), **({'X-Old': str(round(old))} if old is not None else {})})
    with urllib.request.urlopen(q, timeout=40) as a: return a.read(MOST + 1000), a.headers


def good_stop(x):
    n = lambda v: type(v) in (int, float) and math.isfinite(v) and abs(v) < 1e5
    return isinstance(x, dict) and isinstance(x.get('pos'), list) and len(x['pos']) == 3 and all(map(n, x['pos'])) and isinstance(x.get('items'), list) and bool(x['items']) and all(isinstance(i, list) and len(i) == 3 and isinstance(i[0], str) and type(i[1]) is int and isinstance(i[2], str) for i in x['items'])


def good_note(j):
    """What a friend sent, only what has the right form."""
    if not isinstance(j, dict): return None
    l = lambda k: j[k] if isinstance(j.get(k), list) else []
    g = j['gone'] if isinstance(j.get('gone'), dict) else {}      # {name of the loot: how many seconds ago}
    p = j['plan'] if isinstance(j.get('plan'), dict) else {}      # {part: how many a minute}
    return {'plan': {k: v for k, v in list(p.items())[:60] if re.fullmatch(r'\w{1,80}', k) and type(v) in (int, float) and 0 < v < 1e5}, 'with': j.get('with') is True, 'gone': {k: v for k, v in list(g.items())[:2000] if len(k) < 120 and type(v) in (int, float) and 0 <= v < HOURS * 3600}, 'stops': [{'pos': x['pos'], 'items': x['items']} for x in l('stops')[:60] if good_stop(x)], 'back': j.get('back') is True, 'main': [x for x in l('main')[:2000] if isinstance(x, str) and len(x) < 120]}


def good(d):
    """The part of the settings that belongs here, or {} when it is off or broken."""
    try: ok = isinstance(d, dict) and clean(d['code']) == d['code'] and isinstance(d['world'], str) and isinstance(d['host'], bool) and re.fullmatch('[0-9a-f]{12}', d['me']) and (not d['host'] or re.fullmatch('[0-9a-f]{32}', d['owner']))
    except (KeyError, TypeError): ok = False
    if not ok: return {}
    t = d.get('ticks'); return {**{k: d[k] for k in ('code', 'world', 'host', 'me', 'owner') if k in d}, **({'plan': True} if d.get('plan') is True else {}), 'ticks': {k: v for k, v in (t if isinstance(t, dict) else {}).items() if type(v) in (int, float)}}


def my_number(saves):
    """The 17 digit folder of whoever plays on this PC. The world then shows them, not the host."""
    l = [f for f in glob.glob(os.path.join(saves.split('*')[0], '*')) if re.fullmatch(r'\d{17}', os.path.basename(f))]
    return os.path.basename(max(l, key=os.path.getmtime)) if l else 'friend'


class Keep:
    """Sends the saves of a world you share while the window is closed. Lives in the small helper beside the game (watch in tracker.pyw)."""
    def __init__(self, on, newest_of, is_open): self.on, self.newest_of, self.is_open, self.sent = on, newest_of, is_open, None      # on: gives the part of the settings, read anew each time
    def step(self):
        """One look. True when a save went out."""
        if self.is_open(): self.sent = None; return False      # the window does it
        on = good(self.on())
        if not on or not on['host'] or not SERVER: return False
        f = self.newest_of(on['world'])
        if not f: return False
        st = os.stat(f); mark = (on['code'], f, st.st_mtime, st.st_size); old = time.time() - st.st_mtime
        if mark == self.sent or old < 3 or st.st_size > MOST - 1000: return False
        with open(f, 'rb') as x: b = x.read()
        if len(b) != st.st_size or self.is_open(): return False
        box, key = keys(on['code']); ask('PUT', box + '/save', lock(key, b'save', b), on['owner'], old); self.sent = mark; return True
    def loop(self):
        while True:
            try: self.step()
            except Exception: pass                    # no connection, a save that is being written: again with the next look
            time.sleep(EVERY)


class Share:
    """Looks in the mailbox every few seconds, in a thread of its own. The window only reads what is here."""
    def __init__(self, folder, saves, newest_of, now=None):
        self.dir, self.saves, self.newest_of, self.on = os.path.join(folder, 'shared'), saves, newest_of, good(now)
        self.friends, self.note, self.why, self.at, self.changed = {}, None, None, None, False      # why: what is wrong, in words; at: the last time it worked
        self.wake, self.sent, self.told, self.told_at, self.version, self.busy, self.next = threading.Event(), None, None, 0, None, time.time(), 0
        threading.Thread(target=self.loop, daemon=True).start()

    # ---- buttons
    def start(self, world): self.on = {'code': new_code(), 'world': world, 'host': True, 'me': secrets.token_hex(6), 'owner': secrets.token_hex(16), 'ticks': {}}; self.fresh()
    def join(self, code): self.on = {'code': code, 'world': '', 'host': False, 'me': secrets.token_hex(6), 'ticks': {}}; self.fresh()
    def stop(self):
        was, self.on = self.on, {}; self.fresh()
        for f in glob.glob(os.path.join(self.dir, '**', '*.sav'), recursive=True):
            try: os.remove(f)
            except OSError: pass
        if was.get('host'):
            def end():
                try: ask('DELETE', keys(was['code'])[0], owner=was['owner'])
                except OSError: pass
            threading.Thread(target=end).start()
    def fresh(self): self.friends, self.why, self.at, self.sent, self.told, self.version = {}, None, None, None, None, None; self.changed = True; self.wake.set()

    # ---- what the window uses
    def file(self):
        """The world of the host, on the PC of the friend."""
        if not self.on or self.on['host']: return None
        l = glob.glob(os.path.join(self.dir, '**', '*.sav'), recursive=True); return l[0] if l else None
    def here(self, world): return bool(self.on) and self.on['world'] == world
    def tick(self, names):
        if self.on: self.on['ticks'] = {**{k: v for k, v in self.on['ticks'].items() if time.time() - v < HOURS * 3600}, **{n: time.time() for n in names}}; self.wake.set()
    def gone(self, saved):
        """What one of you ticked off after this save. Older ticks do not count: the save itself knows better, so a wrong click heals by itself."""
        return {k for l in [self.on.get('ticks', {}), *(f['gone'] for f in list(self.friends.values()))] for k, v in dict(l).items() if v > (saved or 0) - 5}
    def tell(self, stops, back, along, main=(), plan=None):
        """My route, for the others. along: it is the route of one of them. main: the loot it is for. plan: my factory plan, only when I share it."""
        new = {'stops': stops[:60], 'back': back, 'with': along, 'main': list(main)[:2000], 'plan': dict(plan) if plan and self.on.get('plan') else {}}
        if new != self.note: self.note = new; self.wake.set()

    # ---- the mailbox
    def loop(self):
        while True:
            self.wake.wait(EVERY if time.time() - self.busy < 600 else 4 * EVERY); time.sleep(max(0, self.next - time.time())); self.wake.clear(); self.next = time.time() + 3      # nothing new for a while: less often
            if self.on and SERVER:
                try: self.look(self.on)
                except Exception as e: self.trouble(e)
    def trouble(self, e):
        code = getattr(e, 'code', None); why = ('Nobody shares with this code' if code == 404 else None if code == 429 else 'The save is too big to share' if code == 413 else 'No connection, it tries again by itself' if isinstance(e, OSError) else 'Nobody shares with this code')
        if why != self.why: self.why, self.changed = why, True

    def look(self, on):
        box, key = keys(on['code'])
        if on['host']:
            f = self.newest_of(on['world'])
            if f:
                st = os.stat(f); mark = (f, st.st_mtime, st.st_size)
                if mark != self.sent and time.time() - st.st_mtime > 3:
                    if st.st_size > MOST - 1000: self.why, self.changed, self.sent = 'The save is too big to share', True, mark; return
                    with open(f, 'rb') as x: b = x.read()
                    if len(b) == st.st_size: ask('PUT', box + '/save', lock(key, b'save', b), on['owner'], time.time() - st.st_mtime); self.sent, self.busy = mark, time.time()
        try: b, _ = ask('GET', box)
        except urllib.error.HTTPError as e:
            if e.code == 404 and on['host']: self.sent = None; return      # not there yet, or forgotten: it goes again with the next look
            raise
        j = json.loads(b)
        if not on['host'] and j['version'] != self.version:
            b = unlock(key, b'save', ask('GET', box + '/save')[0]); d = os.path.join(self.dir, my_number(self.saves)); os.makedirs(d, exist_ok=True); f = os.path.join(d, 'shared.sav')
            with open(f + '.new', 'wb') as x: x.write(b)
            t = time.time() - max(0, j['age']) / 1000; os.utime(f + '.new', (t, t))
            if self.on is not on: os.remove(f + '.new'); return      # stopped meanwhile
            os.replace(f + '.new', f); self.version, self.changed, self.busy = j['version'], True, time.time()
        l = {}
        for n in j['notes']:
            if n['who'] == on['me'] or n['age'] > HOURS * 3600e3: continue
            try: x = good_note(json.loads(unlock(key, n['who'].encode(), base64.b64decode(n['b']))))
            except ValueError: continue
            if x: l[n['who']] = {**x, 'gone': {k: time.time() - n['age'] / 1000 - v for k, v in x['gone'].items()}}
        same = lambda a: {k: (set(v['gone']), v['stops'], v['with'], v['plan']) for k, v in a.items()}
        if self.on is not on: return
        if same(l) != same(self.friends) or self.why: self.changed = True; self.busy = time.time()
        l = {k: {**v, 'gone': {a: self.friends.get(k, v)['gone'].get(a, b) for a, b in v['gone'].items()}} for k, v in l.items()}
        self.friends, self.why, self.at = l, None, time.time()
        ticks = {k: v for k, v in list(on['ticks'].items()) if time.time() - v < HOURS * 3600}; note = self.note or {'stops': [], 'back': False, 'with': False}; mark = json.dumps([sorted(ticks), note])
        if mark != self.told or time.time() - self.told_at > 3600: ask('PUT', f"{box}/note/{on['me']}", lock(key, on['me'].encode(), json.dumps({**note, 'gone': {k: round(max(0, time.time() - v), 1) for k, v in ticks.items()}}).encode())); self.told, self.told_at, self.busy = mark, time.time(), time.time()
