"""Alpes H05. Procedural, periodic RGB8 albedo and DirectX normals.

Use 52 m, 38 m and 5 m tiles for Alpine, Hummock and Asphalt respectively.
Run with Python, NumPy, Pillow and SciPy. Coordinates along V point downslope.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates

DEST = Path(__file__).resolve().parents[4] / 'Assets/Environment/Work/H05/V01/Textures'


def noise(cols, rows=None):
    # Power-of-two lattices. Bicubic reconstruction with a wrapped apron.
    rows = rows or cols
    a = rng.standard_normal((rows, cols), dtype='f')
    if cols == rows == n:
        return a
    w, h = n // cols, n // rows
    src = Image.fromarray(np.pad(a, 2, mode='wrap'))
    field = np.asarray(src.resize((n+4*w, n+4*h), Image.Resampling.BICUBIC))[2*h:-2*h, 2*w:-2*w]
    return (field-field.mean())/field.std()


def blurred(a, sigma):
    return gaussian_filter(a, sigma, mode='wrap')


def clamp(a):
    return a.clip(0., 1.)


def bent(cols, rows, u, v):
    return map_coordinates(noise(cols, rows), [v, u], order=1, mode='grid-wrap')


def slope_wash(u, v):
    # Incised channels that divide into smaller channels as the slope breaks.
    basis = bent(16, 4, u, v)
    tributary = bent(32, 8, u, v)
    cuts = np.abs(basis + .23*tributary)
    runoff = np.exp(-4*cuts) * clamp(.76 + .46*noise(4))
    runoff += .47*np.exp(-4*np.abs(tributary)) * clamp(1.06-cuts)
    return runoff


def fault(u, v, cols, rows, skew):
    # Periodic, anisotropic Voronoi cells. A per-block offset displaces
    # subsequent strata across the bedding joints.
    fx, fy = u*(cols/n), v*(rows/n)
    x, y = np.floor(fx).astype('i'), np.floor(fy).astype('i')
    fx -= x
    fy -= y
    centres = rng.uniform(.11, .89, (rows, cols, 3)).astype('f')
    first = np.full_like(u, 99)
    second = first.copy()
    uplift = np.zeros_like(u)
    for j in (-1, 0, 1):
        for i in (-1, 0, 1):
            # Crossing the U edge also shifts v by skew rows.
            row = y+j-skew*((x+i)//cols)
            jitter = centres[row % rows, (x+i) % cols]
            dist = (fx-i-jitter[..., 0])**2 + (fy-j-jitter[..., 1])**2
            uplift = np.where(dist < first, jitter[..., 2], uplift)
            second = np.minimum(second, np.maximum(first, dist))
            first = np.minimum(first, dist)
    gap = np.sqrt(second)-np.sqrt(first)
    return np.exp(-15*gap), uplift-.5


def alpine():
    # Coarse, tilted plates; rounded stratification is then broken into
    # narrow compressed bands with irregular hairline fractures.
    u = X + 41*noise(4) + 12*noise(16) + 4*noise(64) + 1.2*noise(256)
    v = Y + 58*noise(4, 8) + 7*noise(16, 32) + 1.8*noise(128)
    wash = slope_wash(u, v)
    joints, lift = fault(X + .27*(u-X), v + X*(7/23), 16, 23, 7)
    v += 36*blurred(lift, 1.6) - 11*wash
    # Use multiples of the lattice period to close the tilted layers.
    tilt = 4*v+X
    layers = bent(4, 16, u, tilt)
    foliation = bent(16, 64, u, tilt)
    sulphide = bent(64, 128, u, tilt)
    veins = np.exp(-7*np.abs(layers+.24*foliation-.86))
    parting = np.exp(-6*np.abs(layers+.19*foliation+.73))
    grit = noise(512)
    gravel = noise(1024)
    talus = noise(64)+.66*noise(128)+.42*noise(256)
    exposed = clamp(.81+.38*noise(8)+.24*noise(32)+.22*talus)
    weathering = clamp(.04+.40*noise(8)+.18*noise(64)-.17*wash-.18*layers)
    height = (23*noise(4) + 9*noise(16) + 3.2*talus + .65*grit + .32*gravel
              + exposed*(14*lift - 6*joints + 2.75*layers + .88*foliation
                         - 2.1*parting + .30*sulphide) - 10*wash)
    value = (7*noise(8) + 5.3*talus + 12*lift + 4*grit + 3.1*gravel + 3.8*noise(n)
             + exposed*(9*layers + 5.3*foliation + 3*sulphide + 23*veins - 13*parting)
             - 29*joints - 24*wash)
    mineral = .7*noise(8) + .36*noise(32)
    rgb = np.stack((value+6*mineral-22*weathering, value+mineral-8*weathering,
                    value-6*mineral-43*weathering), axis=-1)
    return rgb, height, (122, 116, 106)


def hummock():
    u = X + 54*noise(4, 8) + 9*noise(32) + 2*noise(128)
    v = Y + 38*noise(4, 8)
    wash = slope_wash(u, v)
    # Longer grazing patches and partially wooded pockets. Coarse variation
    # survives mip selection; the smallest tufts are visible only at close range.
    sward = .6*noise(8) + .34*noise(16) + .26*noise(32) + .14*noise(128)
    crown = np.abs(noise(32)+.44*noise(64)+.24*noise(128))
    pocket = clamp(.36-.52*noise(4)-.41*sward+.16*noise(64))
    wood = pocket * (.5 + .5*clamp(1.45-.9*crown))
    meadow = clamp(.12+.56*sward+.14*noise(128)-.67*wood)
    grit = noise(512)
    roots = noise(64)+.72*noise(128)+.49*noise(256)
    grass = bent(512, 128, u, v)
    height = (21*noise(4) + 6*sward + 1.5*roots + .45*grit + .34*grass +
              .24*noise(1024) + 11*wood - 8*wash)
    value = (8*noise(4) + 4.7*roots + 3.7*grit + 4*grass + 3.2*noise(n)
             + 8*sward - 21*wash - 23*wood - 10*pocket*clamp(crown-.46))
    rgb = np.stack((value+26*meadow-11*wood+7*wash, value+14*meadow,
                    .74*value+8*meadow+9*wood+8*wash), axis=-1)
    return rgb, height, (86, 98, 56)


def asphalt():
    # Jagged fatigue cracks. A periodic centreline and sparse branching
    # fissures are deposited without placing distinct road markings.
    canvas = Image.new('L', (n, n))
    draw = ImageDraw.Draw(canvas)
    for x0, count in ((128, 24), (663, 14)):
        path = np.full(n, x0, dtype='f')
        for samples, scale in ((4, 45), (16, 13), (64, 3.8), (256, 1.6)):
            path += scale*noise(2, samples)[:, 0]
        reveal = clamp(.52+.54*noise(2, 16)[:, 0])
        for j in range(n):
            for shift in (0, n if j == 0 else -n):
                draw.line([(int(path[j-1]), j-1+shift), (int(path[j]), j+shift)],
                          fill=int(244*reveal[j]), width=2)
        for j in rng.integers(n, size=count):
            angle = rng.choice((-1, 1))*rng.uniform(.48, 1.42)
            x, y = path[j], j
            width = rng.integers(11, 51)
            for k in range(width):
                angle += rng.normal(0, .26)
                xn = x+math.sin(angle)*4 + rng.normal(0, .94)
                yn = y+math.cos(angle)*4 + rng.normal(0, .94)
                for dx in (-n, 0, n):
                    for dy in (-n, 0, n):
                        draw.line([(x+dx, y+dy), (xn+dx, yn+dy)], int(184*(1-k/width)))
                x, y = xn % n, yn % n
    fissure = np.asarray(canvas).astype('f') / 255.
    rim = blurred(fissure, 4)
    fine = noise(n)
    grit = noise(512)
    aggregate = clamp(.95*(grit+.39*fine-.78))
    sand = noise(256)
    patches = .74*noise(8)+.32*noise(32)
    height = (.34*aggregate + .15*grit + .08*fine + .09*sand + .47*patches
              - 1.6*blurred(fissure, .58) - 1.2*rim)
    value = (26*aggregate + 6*grit + 6*fine + 4*sand + 5*patches
             - 74*blurred(fissure, .37) + 17*rim)
    tint = 2*noise(8) + .9*sand
    return np.stack((value+tint, value, value-tint), axis=-1), height, (121, 115, 109)


def save(name, rgb, height, target):
    cavity = np.maximum(0, blurred(height, 2.7)-height)
    rgb -= np.minimum(cavity*7, 24)[..., None]
    rgb += np.asarray(target) - rgb.mean(axis=(0, 1), dtype=np.float64)
    base = np.clip(np.rint(rgb), 9, 238).astype('uint8')
    h = blurred(height, .55)
    dx, dy = [(np.roll(h, 1, axis)-np.roll(h, -1, axis)) * .5 for axis in (1, 0)]
    normal = np.stack((dx, dy, np.ones_like(h)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal = np.rint(127.5+127.5*normal).astype('uint8')
    for label, image in (('BaseColor', base), ('Normal', normal)):
        filename = DEST / f'{name}_{label}.png'
        Image.fromarray(image).save(filename, compress_level=3)
        pixels = np.asarray(Image.open(filename), dtype='f')
        assert pixels.shape == (n, n, 3) and np.array_equal(image, pixels)
        seams = []
        for axis in (0, 1):
            a = np.moveaxis(pixels, axis, 0)
            ratio = np.abs(a[0]-a[-1]).mean()/np.abs(np.diff(a, axis=0)).mean()
            seams.append(float(ratio))
        print(filename.stem, 'mean', pixels.mean(axis=(0, 1), dtype=np.float64).round(1),
              'seams', np.round(seams, 2), flush=True)
        assert max(seams) < 1.65


if __name__ == '__main__':
    DEST.mkdir(exist_ok=True, parents=True)
    for index, fn in enumerate((alpine, hummock, asphalt)):
        n = 1024 if fn is asphalt else 2048
        Y, X = np.mgrid[:n, :n].astype('f')
        rng = np.random.default_rng(932415+index)
        save(fn.__name__.capitalize(), *fn())
