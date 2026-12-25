"""The floor plan of a factory: how much room machines take with their belts, and where the rows go. Metres, the ground from above, what comes in at the bottom of a row and what goes out at the top. Only sums, no windows."""
import math

FLOOR = 8                                         # a foundation
LANE = 4                                          # a belt with its splitters or mergers
SIZE = {                                          # wide and long in metres, from the building list that comes with the game (the accelerator, the Fuel Generator and the Space Elevator from the wiki: their boxes are turned)
    'ConstructorMk1': (8, 10), 'AssemblerMk1': (9, 16), 'ManufacturerMk1': (18, 20), 'FoundryMk1': (10, 10), 'SmelterMk1': (5, 10), 'OilRefinery': (10, 22), 'Packager': (8, 8), 'Blender': (18, 16), 'HadronCollider': (24, 38), 'QuantumEncoder': (22, 50), 'Converter': (16, 16),
    'MinerMk1': (6, 14), 'WaterPump': (20, 18), 'OilPump': (8, 13), 'GeneratorBiomass_Automated': (8, 8), 'GeneratorCoal': (10, 26), 'GeneratorFuel': (20, 20), 'GeneratorNuclear': (36, 42), 'StorageContainerMk1': (5, 11), 'PipeStorageTank': (6, 6), 'IndustrialTank': (14, 14), 'ResourceSink': (16, 14),
    'TruckStation': (17, 15), 'TrainStation': (16, 34), 'TrainDockingStation': (16, 34), 'DroneStation': (24, 24), 'RadarTower': (10, 10), 'Mam': (6, 9), 'TradingPost': (14, 26), 'CentralStorage': (5, 9), 'SpaceElevator': (54, 54)}


def block(name, many, across, ins, outs):
    """Machines side by side, in as many rows as it takes: {wide, high, rows, machines [(x, y)], lanes [(y, side, number, how many machines, wide)]} from the top left corner.
    ins and outs: how many different parts go in and out, every one has a belt of its own along the row."""
    w, l = SIZE.get(name, (10, 10)); across = max(1, min(many, across)); rows = math.ceil(many / across); deep = outs * LANE + l + ins * LANE; machines, lanes = [], []
    for r in range(rows):
        top = r * deep; n = min(across, many - r * across); machines += [(x * w, top + outs * LANE) for x in range(n)]
        lanes += [(top + k * LANE + LANE / 2, 'out', k, n, n * w) for k in range(outs)] + [(top + outs * LANE + l + k * LANE + LANE / 2, 'in', k, n, n * w) for k in range(ins)]
    return {'wide': across * w, 'high': rows * deep, 'rows': rows, 'machines': machines, 'lanes': lanes, 'size': (w, l)}


def usual(name, many, wide=80):
    """How many machines next to each other look right: no row wider than this, and no short tail."""
    fit = max(1, int(wide // SIZE.get(name, (10, 10))[0])); return math.ceil(many / math.ceil(many / fit))


def turned(size, turn): return size[::-1] if turn % 2 else size


def shelves(items):
    """{id: (x, y)} for [(id, column, (wide, high))]: about as wide as it is long, the first column at the bottom and what is made of it after that, 8 m to walk between them, everything on whole foundations."""
    up = lambda v: math.ceil(v / FLOOR - 1e-9) * FLOOR; out, y, l = {}, 0, sorted(items, key=lambda i: i[1])
    if not l: return out
    wide = max(max(up(w) for _, _, (w, _) in l), math.sqrt(1.3 * sum((up(w) + FLOOR) * (up(h) + FLOOR) for _, _, (w, h) in l))); shelf, x = [], 0
    for k, _, (w, h) in l + [(None, 0, (1e9, 0))]:
        if shelf and x + w > wide + FLOOR:
            high = max(up(h_) for _, _, h_ in shelf); y -= high + FLOOR
            for k_, a, h_ in shelf: out[k_] = (a, y + high - up(h_))
            shelf, x = [], 0
        shelf.append((k, x, h)); x += up(w) + FLOOR
    top = min(v for _, v in out.values()); return {k: (x, v - top) for k, (x, v) in out.items()}


def floor(rects):
    """(foundations wide, long) under these (x, y, wide, high)."""
    if not rects: return 0, 0
    a, b = min(x for x, _, _, _ in rects) // FLOOR, min(y for _, y, _, _ in rects) // FLOOR
    return math.ceil(max(x + w for x, _, w, _ in rects) / FLOOR - 1e-9) - int(a), math.ceil(max(y + h for _, y, _, h in rects) / FLOOR - 1e-9) - int(b)
