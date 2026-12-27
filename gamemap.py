"""The picture of the world map, read from the player's own copy of the game. Nothing of it is in the download.

The unpacker (Kraken) follows oozextract, https://github.com/lvlvllvlvllvlvl/oozextract (MIT). Only what the four map pictures need is here."""
import os, re, struct, sys, zlib

SIZE = 7500                                       # metres from side to side
WEST, NORTH = -3247, -3750                        # the left and top edge, the way the game shows coordinates


class Bits:
    """Bits from the front of some bytes, the highest bit of each byte first."""
    def __init__(self, data, pos=0): self.d, self.pos = data, pos

    def peek(self, n):
        p = self.pos; return int.from_bytes(self.d[p >> 3:(p >> 3) + 8].ljust(8, b'\0'), 'big') >> (64 - (p & 7) - n) & (1 << n) - 1

    def read(self, n): v = self.peek(n); self.pos += n; return v

    def zeros(self): return 32 - self.peek(32).bit_length()

    def distance(self, v):
        if v < 0xF0: n = (v >> 4) + 4; return ((1 << n) + self.read(n) << 4) + (v & 15) - 248
        n = v - 0xF0 + 4; a = (1 << n) + self.read(n); return 8322816 + (a << 12) + self.read(12)

    def length(self): n = self.zeros(); self.pos += n; return self.read(n + 7) - 64

    def fluff(self, n):
        if n == 256: return 0
        x = 2 * min(257 - n, n); y = (x - 1).bit_length(); v = self.peek(y); z = (1 << y) - x
        if v >> 1 >= z: self.pos += y; return v - z
        self.pos += y - 1; return v >> 1

    def unary(self, n):
        out = []
        for _ in range(n):
            k = 0
            while not (z := self.peek(32)): k += 32; self.pos += 32
            z = 32 - z.bit_length(); out.append(k + z); self.pos += z + 1
        return out

    def ranges(self, n, p, lens):                 # which symbols are used: [(first, how many)]
        i, sym, used, out = n, 0, 0, []
        if p & 1: v = lens[i]; i += 1; sym = self.read(v + 1) + (1 << v + 1) - 1
        for _ in range(p >> 1):
            v = lens[i]; num = self.read(v) + (1 << v); v = lens[i + 1]; i += 2; space = self.read(v + 1) + (1 << v + 1) - 1
            out.append((sym, num)); used += num; sym += num + space
        return out + [(sym, n - used)]


def code_table(b):
    """A Huffman table: for every 11 bits (code length, symbol), or the only symbol there is."""
    codes = [[] for _ in range(12)]
    if not b.read(1):
        if b.read(1):
            sym, avg, forced = 0, 32, b.read(2); skip = b.read(1)
            while sym != 256:
                if not skip:
                    sym += b.read(2 * (b.zeros() + 1)) - 1
                    if sym >= 256: break
                skip = 0
                for _ in range(b.read(2 * (b.zeros() + 1)) - 1):
                    z = b.zeros(); v = b.read(z + forced + 1) + (z - 1 << forced); k = (-(v & 1) ^ v >> 1) + (avg + 2 >> 2); avg = k + (3 * avg + 2 >> 2); codes[k].append(sym); sym += 1
        else:
            n = b.read(8)
            if n == 1: return b.read(8)
            w = b.read(3)
            for _ in range(n): s = b.read(8); codes[b.read(w) + 1].append(s)
    else:
        if b.read(1): raise ValueError('code table')
        forced, n = b.read(2), b.read(8) + 1; p = b.fluff(n); lens = b.unary(n + p); total = 30
        if forced: lens[:n] = [(x << forced) + b.read(forced) for x in lens[:n]]
        for i in range(n): v = -(lens[i] & 1) ^ lens[i] >> 1; lens[i] = v + (total >> 2) + 1; total += v
        i = 0
        r = b.ranges(n, p, lens)
        for s, m in r:
            for k in range(m): codes[lens[i]].append(s + k); i += 1
    flat = [(k, s) for k in range(1, 12) for s in codes[k] for _ in range(1 << 11 - k)]
    if len(flat) != 2048: raise ValueError('code table')
    return [flat[int(f'{i:011b}'[::-1], 2)] for i in range(2048)]


def symbols(data, table, n):
    """n symbols from the front of data, the lowest bits first. Gives (symbols, bytes used)."""
    out, pos, data = [], 0, data + bytes(16); add, num = out.append, int.from_bytes
    for _ in range(n // 5):
        v = num(data[pos >> 3:(pos >> 3) + 8], 'little') >> (pos & 7)
        a, s = table[v & 2047]; add(s); v >>= a; b, s = table[v & 2047]; add(s); v >>= b; c, s = table[v & 2047]; add(s); v >>= c
        d, s = table[v & 2047]; add(s); v >>= d; e, s = table[v & 2047]; add(s); pos += a + b + c + d + e
    for _ in range(n % 5): a, s = table[num(data[pos >> 3:(pos >> 3) + 3], 'little') >> (pos & 7) & 2047]; add(s); pos += a
    return out, pos + 7 >> 3


def huffman(src, n, table):                       # three streams that take turns, the second one runs backwards
    mid = 2 + src[0] + (src[1] << 8); one, rest = src[2:mid], src[mid:]; out = bytearray(n)
    out[0::3], a = symbols(one, table, (n + 2) // 3); out[1::3], b = symbols(rest[::-1], table, (n + 1) // 3); out[2::3], c = symbols(rest, table, n // 3)
    if a != len(one) or b + c != len(rest): raise ValueError('streams')
    return bytes(out)


def tans(src, n):
    b = Bits(src)
    if b.read(1): raise ValueError('tans')
    bits = b.read(2) + 8; size = 1 << bits; ones, more = [], []
    if b.read(1):
        q = b.read(3); m = b.read(8) + 1; p = b.fluff(m); rice = b.unary(m + p); avg = 6; i = 0
        for s, k in b.ranges(m, p, rice):
            for s in range(s, s + k):
                x = rice[i] + q; i += 1; v = b.read(x) + (1 << x) - (1 << q); quarter = avg >> 2; limit = 2 * quarter
                if v <= limit: v = quarter + (v >> 1 ^ -(v & 1))
                limit = min(limit, v); v += 1; avg += limit - quarter
                if v == 1: ones.append(s)
                elif v > 1: more.append((s, v))
    else:
        m = b.read(3) + 1; w = b.read(bits.bit_length()); weight = total = 0
        for _ in range(m):
            s = b.read(8); weight += b.read(w); total += weight
            if weight == 1: ones.append(s)
            else: more.append((s, weight))
        more.append((b.read(8), size - total)); ones.sort(); more.sort()
    if len(ones) + sum(v for _, v in more) != size: raise ValueError('tans')
    free = size - len(ones); at = [0]
    for k in range(3): at.append(at[-1] + (free >> 2) + ((free & 3) > k))
    lut = [None] * size; lut[free:] = [(s, bits, size - 1, 0) for s in ones]; total = 0
    for s, v in more:
        if v > 4:
            k = v.bit_length() - 1; z = bits - k; w = size - 1 & v << z; x = (2 << k) - v; mask = (1 << z) - 1
            for j in range(4):
                y = v + (total - j - 1 & 3) >> 2; first = min(x, y)
                for _ in range(first): lut[at[j]] = (s, z, mask, w); at[j] += 1; w += 1 << z
                if x >= y: x -= y
                else:
                    z -= 1; mask >>= 1; w = 0
                    for _ in range(y - x): lut[at[j]] = (s, z, mask, w); at[j] += 1; w += 1 << z
                    x = v
        else:
            turn = (1 << v) - 1 << (total & 3); turn |= turn >> 4; ww = v
            for _ in range(v):
                j = (turn & -turn).bit_length() - 1; turn &= turn - 1; z = bits - ww.bit_length() + 1; lut[at[j]] = (s, z, (1 << z) - 1, size - 1 & ww << z); at[j] += 1; ww += 1
        total += v
    rest = src[b.pos + 7 >> 3:]; f, g, num = rest + bytes(8), rest[::-1] + bytes(8), int.from_bytes; pf = pg = 0; st = []
    for k in range(5):
        if k & 1: st.append(num(g[pg >> 3:(pg >> 3) + 4], 'little') >> (pg & 7) & size - 1); pg += bits
        else: st.append(num(f[pf >> 3:(pf >> 3) + 4], 'little') >> (pf & 7) & size - 1); pf += bits
    out = bytearray(); left = n - 5
    while left > 0:
        for k in range(min(5, left)): s, z, mask, w = lut[st[k]]; out.append(s); st[k] = (num(f[pf >> 3:(pf >> 3) + 4], 'little') >> (pf & 7) & mask) + w; pf += z
        left -= 5
        if left <= 0: break
        for k in range(min(5, left)): s, z, mask, w = lut[st[k]]; out.append(s); st[k] = (num(g[pg >> 3:(pg >> 3) + 4], 'little') >> (pg & 7) & mask) + w; pg += z
        left -= 5
    return bytes(out) + bytes(st)


def runs(src, n):                                 # long stretches of the same byte
    if len(src) == 1: return src * n
    if src[0]: a, used = entropy(src); src = a + src[used:]
    else: src = src[1:]
    p, e, same, out = 0, len(src), 0, bytearray()
    while p < e:
        c = src[e - 1]; copy = rep = 0
        if c == 1: same = src[p]; p += 1; e -= 1; continue
        if not c or c > 0x2f: e -= 1; copy, rep = ~c & 15, c >> 4
        else:
            e -= 2; v = src[e] + (src[e + 1] << 8)
            if c >= 16: copy, rep = v - 4096 & 63, v - 4096 >> 6
            elif c >= 9: rep = (v - 0x8ff) * 128
            else: copy = (v - 511) * 64
        out += src[p:p + copy]; p += copy; out += bytes((same,)) * rep
    if len(out) != n: raise ValueError('runs')
    return bytes(out)


def sizes(src):
    """(kind, start, packed size, size) of the piece at the front."""
    a = src[0]; kind = a >> 4 & 7
    if not kind:
        if a >= 128: k = (a << 8 | src[1]) & 4095; return 0, 2, k, k
        k = int.from_bytes(src[:3], 'big'); return 0, 3, k, k
    if a >= 128: v = int.from_bytes(src[:3], 'big'); k = v & 1023; return kind, 3, k, k + (v >> 10 & 1023) + 1
    v = int.from_bytes(src[1:5], 'big'); return kind, 5, v & 0x3ffff, ((v >> 18 | a << 14) & 0x3ffff) + 1


def entropy(src):
    """The piece at the front, unpacked, and how long it was."""
    kind, at, k, n = sizes(src); d = src[at:at + k]
    if len(d) != k: raise ValueError('too short')
    if not kind: return d, at + k
    if kind in (2, 4):
        b = Bits(d); t = code_table(b); d = d[b.pos + 7 >> 3:]
        if isinstance(t, int): out = bytes((t,)) * n
        elif kind == 2: out = huffman(d, n, t)
        else: half = n + 1 >> 1; mid = 3 + int.from_bytes(d[:3], 'little'); out = huffman(d[3:mid], half, t) + huffman(d[mid:], n - half, t)
    elif kind == 1: out = tans(d, n)
    elif kind == 3: out = runs(d, n)
    elif kind == 5: out = many(d)
    else: raise ValueError('kind')
    if len(out) != n: raise ValueError('size')
    return out, at + k


def many(d):                                      # several pieces, one after another or mixed
    out, c, p = [], d[0], 1
    if c < 128:
        for _ in range(c): a, k = entropy(d[p:]); out.append(a); p += k
        return b''.join(out)
    if not c & 63: return entropy(d[1:])[0]
    for _ in range(c & 63): a, k = entropy(d[p:]); out.append(a); p += k
    q = d[p] + (d[p + 1] << 8); p += 2; which, k = entropy(d[p:]); p += k
    if q & 0x8000: lens = [x >> 4 for x in which]; which = [x & 15 for x in which]
    else: lens, k = entropy(d[p:]) if len(which) > 1 else (b'', sum(sizes(d[p:])[1:3])); p += k
    v = d[p:p + (q & 0x3fff)]; b = Bits(v), Bits(v[::-1]); long = [(1 << x) + b[i & 1].read(x) for i, x in enumerate(lens)]; at, res = [0] * len(out), []
    for i, w in enumerate(which):
        if not w: break
        res.append(out[w - 1][at[w - 1]:at[w - 1] + long[i]]); at[w - 1] += long[i]
    return b''.join(res)


def kraken(src, n):
    """Unpack one block of at most 128 KB."""
    if src[0] & 0x40: return src[2:2 + n]
    if src[0] & 15 != 12 or src[1] & 127 != 6: raise ValueError('not Kraken')
    head = int.from_bytes(src[2:5], 'big')
    if head & 0x3ffff == 0x3ffff: return src[5:6] * n
    src = src[5:]; h = int.from_bytes(src[:3], 'big')
    if not h & 0x800000: return entropy(src)[0]
    k = h & 0x7ffff; mode = h >> 19 & 15; src = src[3:3 + k]
    if k >= n: return src[:n]
    out = bytearray(src[:8]); p = 8
    if mode > 1 or src[8] & 128: raise ValueError('mode')
    lit, k = entropy(src[p:]); p += k; cmd, k = entropy(src[p:]); p += k; scale = 0; low = None
    if src[p] & 128:
        scale = src[p] - 127; p += 1; offs, k = entropy(src[p:]); p += k
        if scale != 1: low, k = entropy(src[p:]); p += k
    else: offs, k = entropy(src[p:]); p += k
    lens, k = entropy(src[p:]); p += k; b = Bits(src[p:]), Bits(src[p:][::-1])
    z = b[1].zeros(); b[1].pos += z; big = b[1].read(z + 1) - 1
    if scale:
        far = [(8 + (c & 7) << (c >> 3) | b[i & 1].read(c >> 3)) - 8 for i, c in enumerate(offs)]
        if low is not None: far = [x * scale + y for x, y in zip(far, low)]
    else: far = [b[i & 1].distance(c) for i, c in enumerate(offs)]
    bigs = iter([b[i & 1].length() for i in range(big)]); lens = iter([(next(bigs) + 255 if x == 255 else x) + 3 for x in lens]); far = iter(far)
    r0 = r1 = r2 = last = 8; q = 0

    def literal(m):                               # mode 0 keeps the difference with the byte at the last distance
        nonlocal q
        if mode: out.extend(lit[q:q + m])
        else:
            i = len(out) - last
            while m > last:
                out.extend([x + y & 255 for x, y in zip(lit[q:q + last], out[i:i + last])]); q += last; i += last; m -= last
            out.extend([x + y & 255 for x, y in zip(lit[q:q + m], out[i:i + m])])
        q += m
    for f in cmd:
        m = f & 3
        if m == 3: m = next(lens)
        if m: literal(m)
        k = f >> 6
        if k == 1: r0, r1 = r1, r0
        elif k == 2: r0, r1, r2 = r2, r0, r1
        elif k == 3: r0, r1, r2 = next(far), r0, r1
        last = r0; m = f >> 2 & 15; m = m + 2 if m != 15 else 14 + next(lens); i = len(out) - r0
        if i < 0: raise ValueError('distance')
        if r0 >= m: out += out[i:i + m]
        else: out += (bytes(out[i:]) * (m // r0 + 1))[:m]
    literal(n - len(out))
    if len(out) != n or q != len(lit): raise ValueError('length')
    return bytes(out)


class Pak:
    """The big file of the game: gives the bytes of one file in it."""
    def __init__(self, base):
        with open(base + '.utoc', 'rb') as f: d = f.read()
        if d[:16] != b'-==--==--==--==-': raise ValueError('not a game file')
        head, n, blocks, _, methods, long, self.block, size, _ = struct.unpack_from('<9I', d, 20); seeds, = struct.unpack_from('<I', d, 84); rest, = struct.unpack_from('<I', d, 96); self.d = d; self.base = base
        if d[80] & 2: raise ValueError('locked')
        self.where = head + n * 12; self.table = self.where + n * 10 + (seeds + rest) * 4; at = self.table + blocks * 12; self.kinds = [''] + [d[at + i * long:at + i * long + long].split(b'\0')[0].decode() for i in range(methods)]; at += methods * long
        if d[80] & 4: at += 4 + 2 * struct.unpack_from('<I', d, at)[0] + blocks * 20
        self.names(d[at:at + size])

    def names(self, d):
        def text(o): k, = struct.unpack_from('<i', d, o); o += 4; return (d[o:o + k - 1].decode('latin1'), o + k) if k >= 0 else (d[o:o - 2 * k - 2].decode('utf-16le'), o - 2 * k)
        _, o = text(0); k, = struct.unpack_from('<I', d, o); dirs = [struct.unpack_from('<4I', d, o + 4 + i * 16) for i in range(k)]; o += 4 + k * 16
        k, = struct.unpack_from('<I', d, o); files = [struct.unpack_from('<3I', d, o + 4 + i * 12) for i in range(k)]; o += 4 + k * 12; k, = struct.unpack_from('<I', d, o); o += 4; words = []
        for _ in range(k): w, o = text(o); words.append(w)
        self.files, todo, none = {}, [(0, '')], 0xffffffff
        while todo:
            i, path = todo.pop()
            while i != none:
                name, child, i, f = dirs[i]; here = path if name == none else path + words[name] + '/'
                while f != none: w, f, x = files[f]; self.files[here + words[w]] = x
                if child != none: todo.append((child, here))

    def read(self, name, start, size):
        x = self.d[self.where + self.files[name] * 10:][:10]; at = int.from_bytes(x[:5], 'big') + start; first, last = at // self.block, (at + size - 1) // self.block; out = []
        with open(self.base + '.ucas', 'rb') as f:
            for i in range(first, last + 1):
                e = self.d[self.table + i * 12:][:12]; f.seek(int.from_bytes(e[:5], 'little')); p = f.read(int.from_bytes(e[5:8], 'little')); n = int.from_bytes(e[8:11], 'little'); kind = self.kinds[e[11]]
                out.append(p[:n] if not kind else kraken(p, n) if kind == 'Oodle' else zlib.decompress(p))
        return b''.join(out)[at - first * self.block:][:size]


SLICES = 'FactoryGame/Content/FactoryGame/Interface/UI/Assets/MapTest/SlicedMap/Map_%d-%d.ubulk'
PIXELS = 4096                                     # the whole map, side to side
HEAD = b'DDS ' + struct.pack('<7I44x', 124, 0x81007, PIXELS, PIXELS, PIXELS * PIXELS // 2, 0, 1) + struct.pack('<2I4s5I', 32, 4, b'DXT1', 0, 0, 0, 0, 0) + struct.pack('<5I', 0x1000, 0, 0, 0, 0)


def games():
    """Where Satisfactory is installed: Steam and Epic."""
    import glob, json, winreg
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k: steam = winreg.QueryValueEx(k, 'SteamPath')[0]
        libs = [steam]
        try: libs += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', open(steam + '/steamapps/libraryfolders.vdf', encoding='utf-8').read())]
        except OSError: pass
        out += [os.path.join(p, 'steamapps', 'common', 'Satisfactory') for p in libs]
    except OSError: pass
    for f in glob.glob(os.path.join(os.environ.get('ProgramData', ''), 'Epic', 'EpicGamesLauncher', 'Data', 'Manifests', '*.item')):
        try: d = json.load(open(f, encoding='utf-8'))
        except (OSError, ValueError): continue
        if 'satisfactory' in str(d.get('DisplayName', '')).lower(): out.append(str(d.get('InstallLocation', '')))
    return out


def tocs():
    import glob
    return [t for g in games() for t in glob.glob(os.path.join(glob.escape(g), 'FactoryGame', 'Content', 'Paks', 'FactoryGame*.utoc'))]


def stamp(toc): st = os.stat(toc); return f'{PIXELS} 3 {st.st_size} {int(st.st_mtime)}'


def ready(folder):
    """The map picture in folder if it is there and from the game as it is now, or None."""
    to = os.path.join(folder, 'map.dds')
    try:
        with open(os.path.join(folder, 'map.txt')) as f: kept = f.read()
        if os.path.getsize(to) == len(HEAD) + PIXELS * PIXELS // 2 and kept in map(stamp, tocs()): return to
    except OSError: pass


ART = 'FactoryGame/Content/FactoryGame/'
ICONS = {'OreIron': 'Resource/RawResources/Nodes/UI/IconDesc_iron_new', 'OreCopper': 'Resource/RawResources/Nodes/UI/IconDesc_copper_new', 'Stone': 'Resource/RawResources/Stone/UI/Stone', 'Coal': 'Resource/RawResources/Coal/UI/IconDesc_CoalOre',
         'OreGold': 'Resource/RawResources/Nodes/UI/IconDesc_CateriumOre', 'RawQuartz': 'Resource/Parts/QuartzCrystal/UI/IconDesc_QuartzResource', 'Sulfur': 'Resource/RawResources/Sulfur/UI/Sulfur', 'OreBauxite': 'Resource/RawResources/Nodes/UI/IconDesc_Bauxite',
         'OreUranium': 'Resource/RawResources/OreUranium/UI/IconDesc_UraniumOre', 'SAM': 'Resource/RawResources/SAM/UI/IconDesc_SameOre', 'LiquidOil': 'Resource/RawResources/CrudeOil/UI/LiquidOil_Pipe', 'Geyser': 'World/Environment/HotSpring/UI/IconDesc_Geyser',
         'Somersloop': 'Prototype/WAT/UI/Wat_1', 'Mercer Sphere': 'Prototype/WAT/UI/Wat_2', 'Crash Pod': 'Resource/Environment/CrashSites/UI/HardDrive', 'Blue Power Slug': 'Resource/Environment/Crystal/UI/PowerSlugGreen', 'Yellow Power Slug': 'Resource/Environment/Crystal/UI/PowerSlugYellow', 'Purple Power Slug': 'Resource/Environment/Crystal/UI/PowerSlugPurple'}
DOT, BIG = 24, 48                                 # pixels of an item picture on the map and in the drawings


def dxt5(d, w):                                   # rows of (r, g, b, a)
    out = [[None] * w for _ in range(w)]
    for n in range(len(d) // 16):
        b = d[n * 16:n * 16 + 16]; x, y = n % (w // 4) * 4, n // (w // 4) * 4; a, z = b[0], b[1]; al = [a, z] + ([((7 - i) * a + i * z) // 7 for i in range(1, 7)] if a > z else [((5 - i) * a + i * z) // 5 for i in range(1, 5)] + [0, 255])
        ai = int.from_bytes(b[2:8], 'little'); c0, c1, ci = struct.unpack('<HHI', b[8:]); two = [((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31) for c in (c0, c1)]; two += [tuple((2 * p + q) // 3 for p, q in zip(two[i], two[1 - i])) for i in (0, 1)]
        for i in range(16): out[y + i // 4][x + i % 4] = (*two[ci >> 2 * i & 3], al[ai >> 3 * i & 7])
    return out


def png(rows):
    part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', len(rows[0]), len(rows), 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(v for p in r for v in p) for r in rows))) + part(b'IEND', b'')


def smaller(rows, n):                             # every new pixel is the average of the ones it covers
    w = len(rows); out = []
    for y in range(n):
        line = []
        for x in range(n):
            l = [p for r in rows[y * w // n:max(y * w // n + 1, (y + 1) * w // n)] for p in r[x * w // n:max(x * w // n + 1, (x + 1) * w // n)]]; a = sum(p[3] for p in l)
            line.append((*(sum(p[i] * p[3] for p in l) // a if a else 0 for i in range(3)), a // len(l)))
        out.append(line)
    return out


def picture(pak, name):                           # the 128 pixel copy of a picture in the game, as rows of (r, g, b, a)
    size = int.from_bytes(pak.d[pak.where + pak.files[name] * 10:][5:10], 'big'); at, plain = {81920: (65536, 0), 344064: (327680, 0), 327680: (262144, 1), 1376256: (1310720, 1)}[size]
    if not plain: return dxt5(pak.read(name, at, 16384), 128)
    d = pak.read(name, at, 65536); return [[(d[i + 2], d[i + 1], d[i], d[i + 3]) for i in range(y * 512, y * 512 + 512, 4)] for y in range(128)]


def icons(pak, folder, game, want):
    """The pictures of ore and loot for the map, and of the parts and buildings in want for the drawings. One that looks different than expected is left out, then a coloured dot or an empty box is drawn."""
    import json
    todo = [('icons', k, ART + name + '_256.ubulk', DOT) for k, name in ICONS.items()]
    try:                                          # which picture belongs to what is in the list that comes with the game
        with open(os.path.join(game, 'CommunityResources', 'Docs', 'en-US.json'), encoding='utf-16') as f: d = json.load(f)
        for x in (x for g in d for x in g.get('Classes', ())):
            m = re.search(r'/Game/([^.\s]+)', x.get('mPersistentBigIcon') or ''); k = re.sub(r'^Desc_|_C$', '', x.get('ClassName', ''))
            if m and k in want: todo.append(('items', k, 'FactoryGame/Content/' + m.group(1) + '.ubulk', BIG))
    except (OSError, ValueError, AttributeError, TypeError): pass
    for sub in ('icons', 'items'): os.makedirs(os.path.join(folder, sub), exist_ok=True)
    for sub, k, name, n in todo:
        try:
            with open(os.path.join(folder, sub, k + '.png'), 'wb') as f: f.write(png(smaller(picture(pak, name), n)))
        except (KeyError, ValueError, IndexError, OSError, struct.error, StopIteration): pass


def fetch(folder, want=()):
    """Copy the map picture out of the game into folder, once for every version of the game. Gives the file, or None if there is none we can read. Only reads the game."""
    to, mark = os.path.join(folder, 'map.dds'), os.path.join(folder, 'map.txt'); half = PIXELS // 2; n, line = half * half // 2, half * 2; at = {4096: 0, 2048: 8388608, 1024: 10485760}[half]
    if ready(folder): return to
    for toc in tocs():
        try: pak = Pak(toc[:-5]); four = {(x, y): pak.read(SLICES % (x, y), at, n) for y in (0, 1) for x in (0, 1)}; now = stamp(toc)
        except (KeyError, ValueError, IndexError, OSError, struct.error, StopIteration): continue
        with open(to + '.new', 'wb') as f:
            f.write(HEAD)
            for y in (0, 1):
                for o in range(0, n, line): f.write(four[0, y][o:o + line]); f.write(four[1, y][o:o + line])
        icons(pak, folder, toc.split(os.sep + 'FactoryGame' + os.sep)[0], want); os.replace(to + '.new', to)
        with open(mark, 'w') as f: f.write(now)
        return to
    return None


class Picture:
    """The map in memory. Windows does the work: it unpacks the picture and shrinks or stretches a piece of it."""
    def __init__(self, path):
        import ctypes; from ctypes import wintypes as w
        self.c = ctypes; V, I = ctypes.c_void_p, ctypes.c_int; g = self.g = ctypes.WinDLL('gdi32')
        for name, res, args in (('CreateCompatibleDC', V, [V]), ('CreateDIBSection', V, [V, V, w.UINT, V, V, w.DWORD]), ('SelectObject', V, [V, V]), ('DeleteObject', I, [V]), ('DeleteDC', I, [V]), ('SetStretchBltMode', I, [V, I]), ('SetBrushOrgEx', I, [V, I, I, V]), ('StretchBlt', I, [V] + [I] * 4 + [V] + [I] * 4 + [w.DWORD]), ('PatBlt', I, [V] + [I] * 4 + [w.DWORD])):
            f = getattr(g, name); f.restype, f.argtypes = res, args
        with open(path, 'rb') as f: h = f.read(24)
        self.n = int.from_bytes(h[16:20], 'big') if h[1:4] == b'PNG' else PIXELS      # the painted one (land.py) is smaller
        self.dc, self.bmp, self.old, bits = self.sheet(self.n, self.n); self.unpack(path, bits); self.out = None

    def sheet(self, wide, high):
        c = self.c; dc = self.g.CreateCompatibleDC(None); bits = c.c_void_p(); bmp = self.g.CreateDIBSection(dc, struct.pack('<IiiHHIIiiII', 40, wide, -high, 1, 24, 0, 0, 0, 0, 0, 0), 0, c.byref(bits), None, 0)
        if not bmp: raise OSError('no memory for the map')
        return dc, bmp, self.g.SelectObject(dc, bmp), bits

    def unpack(self, path, bits):                 # with the picture reader of Windows (WIC); red and blue change places, so a piece can go to tkinter as it is
        c = self.c; V = c.c_void_p; ole = c.WinDLL('ole32'); guid = lambda s: __import__('uuid').UUID(s).bytes_le; made = []
        def call(o, i, *a):
            r = c.WINFUNCTYPE(c.c_long, V, *[type(x) if isinstance(x, c._SimpleCData) else V for x in a])(c.cast(c.cast(o, c.POINTER(V))[0], c.POINTER(V))[i])(o, *a)
            if r < 0: raise OSError(f'WIC {r & 0xffffffff:08x}')
        def new(o, i, *a): p = V(); call(o, i, *a, c.addressof(p)); made.append(p); return p
        again = ole.CoInitializeEx(None, 0)
        try:
            f = V(); r = ole.CoCreateInstance(guid('cacaf262-9370-4615-a13b-9f5539da4c0a'), None, 1, guid('ec5ec8a9-c395-4314-9c77-54d7a935ff70'), c.byref(f))
            if r < 0: raise OSError('no WIC')
            made.append(f); name = c.create_unicode_buffer(path)
            d = new(f, 3, c.addressof(name), None, c.c_uint32(0x80000000), c.c_int(0)); frame = new(d, 13, c.c_uint(0)); conv = new(f, 10); rgb = c.create_string_buffer(guid('6fddc324-4e03-4bfe-b185-3d77768dc90d'), 16)
            call(conv, 8, frame, c.addressof(rgb), c.c_int(0), None, c.c_double(0), c.c_int(0)); call(conv, 7, None, c.c_uint(self.n * 3), c.c_uint(self.n * self.n * 3), bits)
        finally:
            for p in reversed(made): c.WINFUNCTYPE(c.c_ulong, V)(c.cast(c.cast(p, c.POINTER(V))[0], c.POINTER(V))[2])(p)
            if again >= 0: ole.CoUninitialize()

    def view(self, x, y, scale, wide, high):
        """A picture for tkinter: wide x high pixels (wide in steps of 4), x and y = metres at the top left corner, scale = metres in a pixel."""
        if not self.out or self.out[0] != (wide, high): self.drop(); self.out = (wide, high), *self.sheet(wide, high)
        _, dc, _, _, bits = self.out; k = SIZE / self.n; self.g.PatBlt(dc, 0, 0, wide, high, 0x42)
        a, b = max(0, int((x - WEST) / k)), max(0, int((y - NORTH) / k)); e, f = min(self.n, int((x + wide * scale - WEST) / k) + 2), min(self.n, int((y + high * scale - NORTH) / k) + 2)
        if e > a and f > b:
            p, q, s, t = (round((v * k + o - z) / scale) for v, o, z in ((a, WEST, x), (b, NORTH, y), (e, WEST, x), (f, NORTH, y)))
            self.g.SetStretchBltMode(dc, 4); self.g.SetBrushOrgEx(dc, 0, 0, None); self.g.StretchBlt(dc, p, q, s - p, t - q, self.dc, a, b, e - a, f - b, 0x00CC0020)
        self.g.GdiFlush(); return b'P6 %d %d 255\n' % (wide, high) + self.c.string_at(bits, wide * high * 3)

    def drop(self):
        if self.out: _, dc, bmp, old, _ = self.out; self.g.SelectObject(dc, old); self.g.DeleteObject(bmp); self.g.DeleteDC(dc); self.out = None

    def close(self): self.drop(); self.g.SelectObject(self.dc, self.old); self.g.DeleteObject(self.bmp); self.g.DeleteDC(self.dc)
