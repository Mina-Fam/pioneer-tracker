"""UPDATE BY ITSELF: off until you turn it on. Looks on the page of the tracker on GitHub if there is a newer version, gets it, checks that it is exactly
the file GitHub has, and puts it in place the next time the tracker starts. Only the files of the program change, never your settings or saves."""
import hashlib, json, os, re, shutil, subprocess, sys, threading, time, urllib.request, zipfile

LIST = os.environ.get('TRACKER_RELEASES') or 'https://api.github.com/repos/Mina-Fam/pioneer-tracker/releases?per_page=10'
FROM = os.environ.get('TRACKER_FROM') or 'https://github.com/Mina-Fam/pioneer-tracker/releases/download/'
NAME, EXE, MOST = 'PioneerTracker', 'PioneerTracker.exe', 200 * 1024 * 1024


def number(v): m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', str(v)); return tuple(map(int, m.groups())) if m else (0,)


def pick(releases, now):
    """(version, address, sha256, size) of the newest release that is newer than now, or None."""
    l = [(number(r.get('tag_name')), a['browser_download_url'], a['digest'][7:], a['size']) for r in releases if isinstance(r, dict) and not r.get('draft') for a in r.get('assets') or ()
         if a.get('name') == NAME + '.zip' and str(a.get('browser_download_url')).startswith(FROM) and re.fullmatch('sha256:[0-9a-f]{64}', str(a.get('digest'))) and 0 < a.get('size', 0) < MOST]
    best = max(l, default=None); return best if best and best[0] > number(now) else None


def get(url, most): 
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': NAME}), timeout=60) as a: return a.read(most + 1)


def fetch(folder, now):
    """Gets a newer version into folder/ready. Returns its number, or None if there is none."""
    new = pick(json.loads(get(LIST, 5_000_000)), now)
    if not new: return None
    v, url, sha, size = new; ready = os.path.join(folder, 'ready'); mark = os.path.join(ready, 'version.txt'); name = '.'.join(map(str, v))
    if waiting(folder, now) == name: return name
    b = get(url, size)
    if len(b) != size or hashlib.sha256(b).hexdigest() != sha: raise ValueError('not the file that GitHub has')
    shutil.rmtree(ready, True); os.makedirs(ready); z = os.path.join(folder, 'new.zip')
    with open(z, 'wb') as f: f.write(b)
    with zipfile.ZipFile(z) as x: x.extractall(ready)      # extractall keeps every file inside ready
    os.remove(z)
    if not os.path.isfile(os.path.join(ready, NAME, EXE)): raise ValueError('no program in it')
    with open(mark, 'w') as f: f.write(name)
    return name


def waiting(folder, now):
    """The version that is ready to be put in place, or None."""
    try:
        with open(os.path.join(folder, 'ready', 'version.txt')) as f: v = f.read().strip()
    except OSError: return None
    return v if number(v) > number(now) else None


def swap(folder, app):
    """Puts the files of the new version in the folder app. A running program cannot be overwritten, but it can be renamed. Goes wrong: everything back as it was."""
    src = os.path.join(folder, 'ready', NAME); old = os.path.join(app, '_old'); new = os.path.join(app, '_new'); shutil.rmtree(old, True); shutil.rmtree(new, True)
    if os.path.exists(old): old += str(int(time.time()))
    files = lambda d: [os.path.relpath(os.path.join(a, f), d) for a, _, l in os.walk(d) for f in l]
    moved = []
    def move(a, b): os.makedirs(os.path.dirname(b), exist_ok=True); os.replace(a, b); moved.append((a, b))
    try:
        shutil.copytree(src, new); fresh = files(new)      # first a whole copy next to it, so the change itself is only renaming
        inside = os.path.join(app, '_internal')
        for f in dict.fromkeys([*fresh, *('_internal' + os.sep + x for x in (files(inside) if os.path.isdir(inside) else ()))]):
            if os.path.exists(os.path.join(app, f)): move(os.path.join(app, f), os.path.join(old, f))
        for f in fresh: move(os.path.join(new, f), os.path.join(app, f))
    except OSError:
        for a, b in reversed(moved): os.makedirs(os.path.dirname(a), exist_ok=True); os.replace(b, a)
        shutil.rmtree(new, True); return False
    shutil.rmtree(new, True); shutil.rmtree(os.path.join(folder, 'ready'), True); return True


def start(folder, now, app, argv):
    """At the very start of the program. True if the new version took over, then this one stops."""
    if not getattr(sys, 'frozen', False): return False
    import glob
    for d in glob.glob(os.path.join(app, '_old*')): shutil.rmtree(d, True)      # what the last change left; still in use = the next time
    if not waiting(folder, now): return False
    if not swap(folder, app):
        shutil.rmtree(os.path.join(folder, 'ready'), True); os.makedirs(folder, exist_ok=True); open(os.path.join(folder, 'failed'), 'w').close(); return False
    env = {k: v for k, v in os.environ.items() if not k.startswith('_PYI') and k != '_MEIPASS2'}; env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    p = subprocess.Popen([os.path.join(app, EXE)] + argv, env=env, cwd=app)
    if '--steam' in argv: p.wait()                # Steam follows the program that it started
    return True


class Look:
    """Looks now and then, in a thread of its own."""
    def __init__(self, folder, now, on):
        self.dir, self.now, self.on, self.ready, self.changed, self.wake = folder, now, on, waiting(folder, now), False, threading.Event(); f = os.path.join(folder, 'failed'); self.failed = os.path.exists(f)
        if getattr(sys, 'frozen', False) or os.environ.get('TRACKER_RELEASES'): threading.Thread(target=self.loop, daemon=True).start()
    def flip(self, on): self.on = on; self.wake.set()
    def loop(self):
        while True:
            if self.on:
                try:
                    v = fetch(self.dir, self.now); self.changed = self.changed or v != self.ready; self.ready = v
                except Exception: pass            # no connection, or GitHub is busy: the next time
            self.wake.wait(6 * 3600); self.wake.clear()
