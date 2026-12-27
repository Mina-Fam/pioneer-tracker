"""The realistic look of the map: ground, forests, cliffs, deep water that gets bright at the shore. Painted once from the map picture of the player's own game (gamemap.py) and biomes.txt, which says what kind of land is where."""
import os, random, struct, zlib
from itertools import accumulate
import gamemap

N, GRID = 2048, 512                               # pixels of the painting, letters in a row of biomes.txt
#        ground (red, green, blue), how thick the forest is; in the order of the letters
LAND = [((122, 56, 62), .9), ((128, 58, 58), .9), ((52, 74, 28), 1), ((74, 84, 46), .7), ((92, 120, 92), .35), ((150, 146, 104), .35), ((150, 112, 80), 0), ((202, 122, 90), 0), ((104, 98, 104), .2), ((226, 204, 158), 0), ((104, 118, 60), .6), ((226, 142, 108), 0), ((226, 180, 130), 0),
        ((104, 120, 62), .4), ((74, 104, 58), .8), ((66, 88, 42), 1), ((70, 94, 44), .9), ((60, 90, 44), .9), ((66, 90, 44), .9), ((200, 184, 122), .2)]


def soft(rows, r):                                # rows of numbers, blurred: three times a plain average, across and down
    k = 1 / (2 * r + 1); n = 2 * r + 1
    for _ in range(6):
        out = []
        for l in rows:
            s = list(accumulate([l[0]] * r + list(l) + [l[-1]] * r, initial=0)); out.append([(b - a) * k for a, b in zip(s, s[n:])])
        rows = list(zip(*out))
    return rows


def noise(n, r, seed):
    g = random.Random(seed).random; rows = soft([[g() - .5 for _ in range(n)] for _ in range(n)], r); k = 1 / (sum(v * v for l in rows for v in l) / n / n) ** .5; return [[v * k for v in l] for l in rows]


def small(rows, by): return [l[by // 2::by] for l in rows[by // 2::by]]


def wider(rows, by):
    """Row for row as large as the painting again, with even steps between the numbers."""
    n = len(rows)
    for y in range(N):
        v = min(max((y + .5) / by - .5, 0), n - 1.001); i = int(v); t = v - i; l = [a + (b - a) * t for a, b in zip(rows[i], rows[i + 1])]; l = [l[0], *l, l[-1]]; half = by // 2
        out = [a + d * k for a, d in zip(l, [b - a for a, b in zip(l, l[1:])]) for k in [(j + .5) / by for j in range(by)]]; yield out[half:half + N]


def read(path):
    """biomes.txt: rows of letters, packed."""
    import base64
    with open(path) as f: t = zlib.decompress(base64.b85decode(f.read())).decode()
    return [t[i * GRID:(i + 1) * GRID] for i in range(GRID)]


def ground(biomes):                               # red, green, blue, forest for every letter, soft at the borders
    n = len(biomes); at = {chr(65 + i): (*c, 1, w) for i, (c, w) in enumerate(LAND)}; none = (0, 0, 0, 0, 0); cells = [[at.get(b, none) for b in l] for l in biomes]
    r, g, b, sure, wood = (soft([[c[i] for c in l] for l in cells], 2) for i in range(5))
    return [[(118, 122, 84, w) if s < .02 else (x / s, y / s, z / s, w) for x, y, z, s, w in zip(*l)] for l in zip(r, g, b, sure, wood)]


def paint(data, biomes):
    """data: the plain map, N x N times red, green, blue. Gives the same again in the new look."""
    light = [[(r * 3 + g * 6 + b) / 10 for r, g, b in zip(data[i:i + 3 * N:3], data[i + 1:i + 3 * N:3], data[i + 2:i + 3 * N:3])] for i in range(0, 3 * N * N, 3 * N)]
    kind = [[1 if b - r > 14 else 2 if l < 45 else 0 for r, b, l in zip(data[i:i + 3 * N:3], data[i + 2:i + 3 * N:3], light[i // 3 // N])] for i in range(0, 3 * N * N, 3 * N)]      # 0 land, 1 water, 2 nothing
    dry = sorted(l for a, b in zip(small(light, 4), small(kind, 4)) for l, k in zip(a, b) if not k); mid = dry[len(dry) // 2] if dry else 128
    hill, wet = soft(light, 1), soft([[k == 1 for k in l] for l in kind], 2); few = small(kind, 4); shore = soft([[k == 0 for k in l] for l in few], 4); solid = soft([[k != 2 for k in l] for l in few], 7); beach = soft([[k == 0 for k in l] for l in small(kind, 2)], 3)
    fine, coarse, land = noise(256, 1, 3), wider(noise(N // 4, 3, 4), 4), ground(biomes); step = N // len(biomes); out = bytearray(3 * N * N); at = 0; shore, solid, beach = wider(shore, 4), wider(solid, 4), wider(beach, 2); land = zip(*(wider([[c[i] for c in l] for l in land], step) for i in range(4)))
    for y in range(N):
        l, k, h, up, down, w = light[y], kind[y], hill[y], hill[max(0, y - 1)], hill[min(N - 1, y + 1)], wet[y]; f, f0, c, s, so, be, (lr, lg, lb, lw) = fine[y & 255], fine[y - 1 & 255], next(coarse), next(shore), next(solid), next(beach), next(land)
        for x in range(N):
            deep = (w[x] - .5) * 3.5 + .5; deep = 0 if deep < 0 else 1 if deep > 1 else deep; r = g = b = 0
            if deep:
                a = s[x] * 2.1; a = 1 if a > 1 else a ** 1.3 if a > 0 else 0; z = be[x] * 1.6 - .25; z = 0 if z < 0 else .5 if z > 1 else z / 2; t = 1 + c[x] * .025
                sr, sg, sb = ((16 + 14 * a) * (1 - z) + 104 * z) * t, ((38 + 90 * a) * (1 - z) + 196 * z) * t, ((54 + 102 * a) * (1 - z) + 196 * z) * t
            if k[x] == 2: a = min(1, so[x] * 1.5); r, g, b = 34 + 44 * a, 44 + 36 * a, 72 + 32 * a
            elif deep < 1:
                r, g, b, wood = lr[x], lg[x], lb[x], lw[x]; v = l[x]; gx, gy = h[x + 1 if x < N - 1 else x] - h[x - 1 if x else 0], down[x] - up[x]
                steep = ((gx * gx + gy * gy) ** .5 - 3) / 9; steep = 0 if steep < 0 else 1 if steep > 1 else steep; high = (v - 165) / 70; high = 0 if high < 0 else 1 if high > 1 else high
                a = .4875 * max(steep, high * .8); r, g, b = r + (118 - r) * a, g + (106 - g) * a, b + (98 - b) * a; n = f[x & 255]      # bare rock
                t = 1 + (gx + gy) * .009; t = .55 if t < .55 else 1.35 if t > 1.35 else t; a = v / mid; t *= (.6 if a < .6 else 1.25 if a > 1.25 else a) ** .5 * (1 + n * .025)
                if wood > .02:                    # trees: dark crowns, lit from one side, with open ground between them
                    tree = (n * .75 + c[x] * .6 + wood * 2.6 - 1.9) * 1.6; tree = (0 if tree < 0 else 1 if tree > 1 else tree) * min(1, wood * 2) * (1 - steep * .8) * (1 - high); e = 1 + (n - f0[x - 1 & 255]) * .35; e = tree * (.5 if e < .5 else 1.5 if e > 1.5 else e); o = min(1, wood * 5) * (1 - tree); p = 1 - tree
                    r, g, b = r * (p + .22 * o + .72 * e), g * (p + .16 * o + .8 * e), b * (p + .1 * o + .7 * e)
                r, g, b = r * t, g * t, b * t
            if deep: r, g, b = r + (sr - r) * deep, g + (sg - g) * deep, b + (sb - b) * deep
            out[at], out[at + 1], out[at + 2] = 255 if r > 255 else int(r), 255 if g > 255 else int(g), 255 if b > 255 else int(b); at += 3
    return bytes(out)


def sharp(data, full):
    """The painting twice as large, row for row, with the fine lines of the plain map in it. full: that map, 2N x 2N."""
    w, bend = 6 * N, [max(.62, min(1.3, (i / 256) ** 1.5)) for i in range(1024)]; lit = [max(.6, min(1.35, 1 + (i - 200) * .012)) for i in range(401)]      # how much darker or brighter than around it: a line, an edge
    def twice(l): a = l[:1] + l; b = l + l[-1:]; n = [(p + 3 * q) / 4 for p, q in zip(a, l)]; m = [(3 * p + q) / 4 for p, q in zip(l, b[1:])]; o = [0] * (2 * len(l)); o[::2], o[1::2] = n, m; return o
    def light(y): l = full[y * w:(y + 1) * w]; return [(p * 3 + q * 6 + t) / 10 for p, q, t in zip(l[::3], l[1::3], l[2::3])]
    lights = {}; rows = {}
    for y in range(2 * N):
        for k in range(max(0, y - 3), min(2 * N, y + 4)):
            if k not in lights: lights[k] = light(k)
        lights.pop(y - 4, None); l = lights[y]; near = [sum(v) for v in zip(*lights.values())]; sums = list(accumulate([near[0]] * 3 + near + [near[-1]] * 3, initial=0)); m = 7 * len(lights) * 256
        line = [bend[min(1023, int(v * m / (b - a + 1)))] if v > 45 else 1 for v, a, b in zip(l, sums, sums[7:])]
        i = (y - 1) // 2; a, b = max(0, i), min(N - 1, i + 1); t = .25 if y % 2 else .75
        for k in (a, b):
            if k not in rows: q = data[k * 3 * N:(k + 1) * 3 * N]; rows[k] = [twice(list(q[c::3])) for c in range(3)]
        for k in [k for k in rows if k < a]: del rows[k]
        up, down = lights.get(y - 1, l), lights.get(y + 1, l)      # light from the top left, at full size: this is what makes cliffs and rocks sharp
        line = [e * lit[max(0, min(400, int(200 + p - o + d - u)))] if v > 45 else 1 for e, v, o, p, u, d in zip(line, l, l[:1] + l, l[1:] + l[-1:], up, down)]
        out = bytearray(w)
        for c in range(3): out[c::3] = bytes([v if v < 255 else 255 for v in [int((p + (q - p) * t) * e) for p, q, e in zip(rows[a][c], rows[b][c], line)]])
        yield bytes(out)


def mark(folder):                                 # which version of the game, and of this painter
    with open(os.path.join(folder, 'map.txt')) as f: return f.read() + ' painted 3'


def ready(folder):
    """The painted map in folder if it is there and from the game as it is now, or None."""
    try:
        with open(os.path.join(folder, 'land.txt')) as f: kept = f.read()
        if kept == mark(folder) and gamemap.ready(folder) and os.path.exists(to := os.path.join(folder, 'map.png')): return to
    except OSError: pass


def make(folder, path):
    """Paint map.png next to map.dds, once for every version of the game. path: biomes.txt."""
    if ready(folder) or not gamemap.ready(folder): return
    biomes = read(path)
    p = gamemap.Picture(os.path.join(folder, 'map.dds')); data = p.view(gamemap.WEST, gamemap.NORTH, gamemap.SIZE / N, N, N).split(b'\n', 1)[1]; full = p.view(gamemap.WEST, gamemap.NORTH, gamemap.SIZE / N / 2, 2 * N, 2 * N).split(b'\n', 1)[1]; p.close(); data = paint(data, biomes)
    part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d)); to = os.path.join(folder, 'map.png')
    z = zlib.compressobj(6); small = [z.compress(b'\0' + l) for l in sharp(data, full)] + [z.flush()]
    with open(to + '.new', 'wb') as f: f.write(b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', 2 * N, 2 * N, 8, 2, 0, 0, 0)) + part(b'IDAT', b''.join(small)) + part(b'IEND', b''))
    os.replace(to + '.new', to)
    with open(os.path.join(folder, 'land.txt'), 'w') as f: f.write(mark(folder))
