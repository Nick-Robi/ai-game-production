import math
from random import Random

if __package__:
    from .world_scene import BULB, CREAM, GOLD, IRON, RIVER, Model, World, bridge, circle, coach, engine
else:
    from world_scene import BULB, CREAM, GOLD, IRON, RIVER, Model, World, bridge, circle, coach, engine


def height(x, z):
    river = abs(x-2.8*math.sin(z*.085))
    edge = river-6.2-1.6*math.sin(.21*z)
    hills = math.sin(.39*x+.21*z) + .7*math.cos(.17*x-.32*z) + .25*math.sin(.78*x-.66*z)
    bank = edge * .405 + hills * min(1., abs(edge)*.23)
    ridge = 5.1*math.sin(.104*x+.05*z) + 3.2*math.sin(z*.19-x*.016)
    dist = max(0., math.hypot(.95*x, z)-29)
    y = min(10.9, bank) + min(1., dist/25.)*(ridge+.092*dist)
    if abs(z) < 4:
        y = min(y, 9.64)
    return max(-2., y)


def terrain(world, rng):
    land = Model()
    steps = [i*1.2 for i in range(-40, 41)]
    steps = sorted(steps+[s*(48+2.8*i) for i in range(1, 42) for s in (-1, 1)])
    last = []
    for i, z in enumerate(steps):
        row = []
        for j, x in enumerate(steps):
            u, v = x+rng.uniform(-.37, .37), z+rng.uniform(-.37, .37)
            y = height(u, v)
            drift = rng.uniform(-.15, .15)
            row.append((u, y+drift, v))
            if i*j:
                a, b, c, d = last[j-1], last[j], row[j], row[j-1]
                distance = math.hypot(x, z)
                if y < .68:
                    palette = ("b9b494", "c4b28a", "9f9e82")
                elif distance > 79:
                    palette = ("698494", "6f8996", "748999")
                elif distance > 46:
                    palette = ("487574", "567f72", "567878")
                elif max(a[1], b[1], c[1], d[1])-min(a[1], b[1], c[1], d[1]) > 1.6:
                    palette = ("756f60", "878474", "948674")
                elif y > 7:
                    palette = ("91a951", "97aa54", "a0ad59")
                else:
                    palette = ("82994d", "90a052", "809546")
                land.polygon(rng.choice(palette), [a, d, c, b])
        last = row
    world.place(world.mesh("Ravine", land))
    water = Model()
    for i in range(-100, 100):
        for j in range(-6, 6):
            shade = rng.choice([RIVER, "299aaa", "279cab", "299bac"])
            x, z = j*2.1, i*1.05
            water.polygon(shade, [(x, 0, z), (x, 0, z+1.05), (x+2.1, 0, z+1.05), (x+2.1, 0, z)])
    for _ in range(490):
        z = rng.uniform(-52, 36)
        x = 2.8*math.sin(z*.085)+rng.uniform(-6.6, 6.6)
        r = rng.uniform(.045, .43)
        water.polygon(rng.choice(["58c2c0", "c0efe2", "32909b"]),
                      [(x-r, .026, z), (x, .026, z+.04), (x+r, .026, z), (x, .026, z-.04)])
    world.place(world.mesh("River", water))


def peaks(world, rng):
    mountains = Model()
    for i, (u, v) in enumerate(circle(21, 1)):
        distance = rng.uniform(103, 143)
        x, z = distance*u, distance*v
        summit = rng.uniform(31., 60.)
        slices = 23
        ridge = [rng.uniform(.67, 1.17) for _ in range(slices)]
        lean = rng.uniform(-15., 15.)
        for j in range(10):
            scale = (10-j)*.1
            row = [(x+px*r+lean*scale, summit*(1-scale)+rng.uniform(-2., 2.), z-pz*r)
                   for (px, pz), r in zip(circle(slices, 50*scale, i), ridge)]
            if j:
                for k in range(slices):
                    if j + rng.uniform(-.8, 1.) > 7:
                        color = rng.choice(("dae4e8", "f0f3ed", "becfd9"))
                    else:
                        color = rng.choice(("8499ac", "7890a5", "879eaf"))
                    mountains.polygon(color, [last[k-1], last[k], row[k], row[k-1]])
            last = row
        for k in range(slices):
            mountains.polygon("edf1ec", [last[k-1], last[k], (x, summit, z)])
    world.place(world.mesh("Summits", mountains))


def pine(rng, colors):
    tree = Model()
    tree.rod("694839", (0, .31, 0), .042, .98, sides=7)
    for tier in range(5):
        radius = .29-.032*tier
        base = .16+tier*.15
        rings = []
        for i, (width, y) in enumerate(((.55, -.019), (1, 0), (.55, .145), (.065, .308))):
            rings.append([(x, base+y+rng.uniform(-.025, .025), -z)
                          for x, z in circle(10, radius*width, tier*.83+i*.065)])
        tree.loft(colors[tier], rings)
    return tree


def boulder(rng):
    stone = Model()
    rings = []
    for i, (r, h) in enumerate(((.65, -.48), (1., -.06), (.81, .33), (.42, .54))):
        rings.append([(x*rng.uniform(.81, 1.16), h+rng.uniform(-.08, .08), -z)
                      for x, z in circle(7, r, .195*i)])
    stone.loft(rng.choice(("808177", "777d74", "919387", "59666b")), rings)
    return stone


def forest(world, rng, attempts):
    casts = [
        ("184648", "1a4c49", "20594b", "2f6d54", "43865d"),
        ("183644", "184446", "235753", "2f6b60", "497965"),
        ("4b642e", "5b7531", "759238", "8ba542", "9cb748"),
        ("ab5724", "c36b25", "e5862d", "f4a739", "ffbd40"),
    ]
    firs = [world.mesh("Fir", pine(rng, colors)) for colors in casts]
    rocks = [world.mesh("Boulder", boulder(rng)) for _ in range(7)]
    used = set()
    for _ in range(attempts):
        x, z = rng.uniform(-70, 70), rng.uniform(-71, 57)
        y = height(x, z)
        cell = round(x/2.4), round(z/2.4)
        if y < .8 or abs(z) < 4. or cell in used:
            continue
        if z > 0 and z < 34 and -3 < x < 28 and abs(x-z*.61) < 8:
            continue
        if z < 0 and abs(x-z*.74) < 8 and abs(z) < 40:
            continue
        used.add(cell)
        k = rng.uniform(2.4, 6.7)
        index = rng.choices(range(4), [38, 39, 16, 7])[0]
        world.place(firs[index], (x, y-.38, z), (k*.79, k, k*.79), rng.random()*math.tau)
    for x, z, size in ((13, 22, 6), (11, 21, 5), (23, 17, 5.5), (-11, 10, 4.1)):
        world.place(firs[1], (x, height(x, z)-.2, z), (size*.83, size, size*.83))
    for _ in range(226):
        z = rng.uniform(-49, 36)
        x = 2.8*math.sin(z*.085)+rng.choice([-1,1])*rng.uniform(4.15, 8.2)
        size = rng.uniform(.18, 1.52)
        world.place(rng.choice(rocks), (x, max(-.3, height(x, z)-.28), z),
                    (size, size*rng.uniform(.6, 1.37), size*.93), rng.random()*math.tau)


def houses(world):
    m = Model()
    m.box("d3a872", (0, .89, 0), (4.75, 4.1, 3.34))
    m.extrude(CREAM, (0, 0, 0), 3.33, [(-2.37, 2.9), (2.37, 2.9), (0, 4.74)])
    for side in (-1, 1):
        m.beam("873732", (0, 4.81), (2.88*side, 2.61), .25, 4.31, 0)
        m.box("703925", (2.32*side, 1.04, 0), (.28, 3.48, 3.55))
        for i in (-1, 1):
            m.box(IRON, (i*1.32, 1.98, 1.69*side), (1.02, 1.21, .16))
            m.box(BULB, (i*1.32, 1.98, 1.78*side), (.82, 1.01, .05))
        m.box("623b2c", (0, .91, 1.71*side), (1.03, 2.48, .09))
    m.box(IRON, (1.39, 4., -.5), (.59, 1.81, .61))
    house = world.mesh("Chalet", m)
    for x, z, a in ((-17., -14., .35), (-23., -19., .20), (23., -15., -.52), (27., 11., -.16)):
        world.place(house, (x, height(x,z), z), yaw=a)


def railway(world):
    bridge(world)
    train = world.node(name="Express", translation=[0, 10.044, 0])
    world.place(world.mesh("Locomotive", engine()), (5.12, 0, 0), parent=train)
    car = world.mesh("Coach", coach())
    for i in range(3):
        world.place(car, (-4.97-11.14*i, 0, 0), parent=train)
    signal = Model()
    signal.rod(IRON, (0, 1.53, 0), .082, 3.15, sides=10)
    for y in (.47, 2.69, 3.56):
        signal.rod(GOLD, (0, y, 0), .195, .075)
    signal.rod(BULB, (0, 3.14, 0), .17, .7, sides=8)
    lamp = world.mesh("Lantern", signal)
    for x in (-13.5, -4.5, 4.5, 13.5):
        world.place(lamp, (x, 9.81, -1.89))
    hanging = Model()
    hanging.rod(IRON, (0, .65, 0), .031, .98)
    hanging.rod(IRON, (0, .19, 0), .29, .10)
    hanging.rod(BULB, (0, -.04, 0), .18, .36, sides=8)
    hanging.rod(IRON, (0, -.25, 0), .21, .076)
    world.place(world.mesh("ArchLamp", hanging), (0., 7.12, .45))


def build(over_limit=False):
    world = World()
    rng = Random(49261)
    terrain(world, rng)
    peaks(world, rng)
    forest(world, rng, 1650 if over_limit else 1310)
    houses(world)
    railway(world)
    world.camera((20, 14.7, 30), (0, 11.65, 0), 40)
    world.camera((23, 14.7, 28), (3, 11.65, -2), 40)
    world.camera((15, 13.14, 6.9), (6.4, 12.12, 0), 44)
    world.camera((2.9, 1.54, 12), (0, 5.15, 0), 62)
    world.camera((-27, 24.5, -36), (-2.2, 7.9, 0), 42)
    world.light("Daybreak", (6., 8., 3.5), 1.44, [1., .83, .63])
    world.light("Sky", (-4., 2., -5.), .53, [.42, .72, 1.])
    world.light("Headlamp", (9.99, 13.42, 0.), 5., [1., .57, .21], True)
    world.light("Arch", (0., 6.58, .46), 12., [1., .55, .19], True)
    return world
