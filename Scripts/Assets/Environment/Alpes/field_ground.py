"""G05 Alpes. Original 4 m repeating surfaces, 1024 px, sRGB and DirectX normals.

Run with Python, Pillow, NumPy and SciPy. Heights are in texels (3.90625 mm).
Loam tire impressions follow V. The three bank materials have no preferred axis.
"""
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter

DEST = Path(__file__).resolve().parents[4] / "Assets/Environment/Work/G05/V01/Textures"
N = 1024
TAU = math.tau
Y, X = np.mgrid[:N, :N].astype(np.float32)


def noise(cells, rows=None):
    """Random lattice on the torus with a border for the cubic filter."""
    rows = rows or cells
    if cells == rows == N:
        return rng.standard_normal((N, N), dtype=np.float32)
    field = rng.standard_normal((rows, cells), dtype=np.float32)
    w, h = N // cells, N // rows
    src = Image.fromarray(np.pad(field, 2, mode='wrap'))
    a = np.asarray(src.resize((N+4*w, N+4*h), Image.Resampling.BICUBIC))[2*h:-2*h, 2*w:-2*w]
    return (a-a.mean()) / a.std()


def blur(a, sigma):
    return gaussian_filter(a, sigma, mode='wrap')


def layer():
    return Image.new("RGB", (N, N))


def stamp(draw, x, y, size, points, colour, width=0):
    """On edge crossings paint the complete stroke into the neighboring tile."""
    horiz = (0, N) if x < size else (0, -N) if x >= N-size else (0,)
    vert = (0, N) if y < size else (0, -N) if y >= N-size else (0,)
    for dx in horiz:
        for dy in vert:
            p = [(int(round(u+dx)), int(round(v+dy))) for u, v in points]
            if width:
                draw.line(p, colour, width=width)
            else:
                draw.polygon(p, colour)


def gravel(height, density, scales):
    """Scatter angular slivers in overlapping size classes. Height uses the
    inner distance to a chip edge plus an individual weathered top plane.
    """
    delta = np.zeros((N, N, 3), dtype=np.float32)
    for count, size, amplitude in scales:
        stones = layer()
        draw = ImageDraw.Draw(stones)
        for _ in range(count):
            x, y = rand.randrange(N), rand.randrange(N)
            if rand.random() > density[y, x]:
                continue
            radius = size*rand.uniform(.38, 1.06)
            angle = rand.random()*TAU
            c, s = math.cos(angle), math.sin(angle)
            aspect = rand.uniform(.29, .86)
            sides = rand.randint(4, 8)
            outline = []
            for i in range(sides):
                a = TAU*(i + rand.uniform(-.23, .23))/sides
                r = rand.uniform(.73, 1.15)*radius
                u, v = r*math.cos(a), aspect*r*math.sin(a)
                outline.append((x+c*u-s*v, y+s*u+c*v))
            tint = rand.randrange(90, 166)
            value = min(228, max(41, round(rand.gauss(136, 34))))
            stamp(draw, x, y, size*1.35+2, outline, (value, tint, rand.randrange(83, 247)))
        data = np.asarray(stones).astype(np.float32)
        mask = data[..., 0] > 0
        pad = math.ceil(size+4)
        inside = distance_transform_edt(np.pad(mask, pad, mode='wrap'))[pad:-pad, pad:-pad]
        profile = np.minimum(1., (inside-.25)/(size*.25))
        raised = mask * (.24 + .76*profile) * (data[..., 2]/180.)
        elevation = blur(raised, .53)
        height += amplitude * elevation
        warm = data[..., 1]-128
        chip = (data[..., 0]-125)*.89 + 7*profile
        for i, chroma in enumerate((.31, .08, -.28)):
            delta[..., i] = np.where(mask, chip+warm*chroma, delta[..., i])
        delta -= (np.maximum(blur(elevation, 1.35)-elevation, 0)*46)[..., None]
    return delta


def tracks(height):
    # Sparse fragments of tread, with smooth compression on the wheel centre.
    rut = np.zeros_like(height)
    for centre in (148, 312, 565, 646, 842):
        offset = X - centre - 16*np.sin(TAU*Y/N+centre) - 5*np.sin(2*TAU*Y/N+centre)
        tread = np.cos(83*TAU*Y/N + .61*abs(offset) + centre)
        dirt = np.clip(.32+.38*noise(16, 8), 0, 1)
        rut += dirt * (np.exp(-(offset/13)**2) +
                       .53*np.maximum(tread, 0)*np.exp(-(offset/7)**4))
    height -= 1.36*rut
    return rut


def wood(height):
    marks = layer()
    draw = ImageDraw.Draw(marks)
    # Exposed roots and forked broken twigs, tapering into the soil.
    for i in range(133):
        x, y = rand.randrange(N), rand.randrange(N)
        angle = rand.random()*TAU
        thick = rand.uniform(4, 10) if i < 14 else rand.uniform(1.1, 3)
        length = rand.uniform(12, 23) if i < 14 else rand.uniform(6, 11)
        colour = rand.randrange(71, 171)
        count = rand.randrange(5, 12)
        for j in range(count):
            angle += rand.uniform(-.44, .44)
            w = max(1, round(thick*(1-j/count)))
            end = (x + length*math.cos(angle), y + length*math.sin(angle))
            tone = colour + rand.randint(-6, 6)
            ink = (tone, round(24*w), 255)
            stamp(draw, x, y, 44, [(x, y), end], ink, w)
            if j == 3 or rand.random() < .12:
                a = angle + rand.choice([-1, 1])*rand.uniform(.38, 1.3)
                stamp(draw, x, y, 66, [(x, y), (x+2*length*math.cos(a), y+2*length*math.sin(a))],
                      (tone, round(12*w), 255), max(1, w//2))
            x, y = end[0] % N, end[1] % N
    # Warm and dark spruce needles accumulate in pockets.
    for _ in range(1750):
        cx, cy = rand.randrange(N), rand.randrange(N)
        angle = rand.random()*TAU
        for _ in range(rand.randint(2, 11)):
            x, y = rand.gauss(cx, 10) % N, rand.gauss(cy, 10) % N
            a, r = rand.gauss(angle, .91), rand.uniform(3, 14)
            stamp(draw, x, y, 18, [(x, y), (x+r*math.cos(a), y+r*math.sin(a))],
                  (rand.randint(72, 178), 18, 255), 1)
    data = np.asarray(marks).astype(np.float32)
    height += blur(data[..., 1]/54, .76)
    tone = (data[..., 0]-101)*.72
    return np.stack((tone+6, tone*.89, tone*.69-8), axis=-1)*(data[..., 2:]/255)


def meadow(height):
    blades = layer()
    draw = ImageDraw.Draw(blades)
    flow = noise(16)*1.83
    wet = noise(8)
    for _ in range(11580):
        x, y = rand.randrange(N), rand.randrange(N)
        lean = flow[y, x] + rand.gauss(0, .67)
        straw = rand.random() < .14
        size = rand.uniform(7, 21)
        for _ in range(rand.randint(5, 12)):
            a = rand.gauss(lean, .82)
            length = size*rand.uniform(.34, 1.13)
            u, v = math.cos(a), math.sin(a)
            tx, ty = rand.gauss(x, 2.1), rand.gauss(y, 2.1)
            w = rand.uniform(.35, 1.45)
            shape = [(tx-w*v, ty+w*u), (tx+w*v, ty-w*u),
                     (tx+length*u, ty+length*v)]
            ink = min(240, max(16, int(rand.gauss(126, 39)+7*wet[y, x])))
            stamp(draw, x, y, 42, shape, (ink, 190 if straw else 111, rand.randint(75, 200)))
    data = np.asarray(blades).astype(np.float32)
    cover = data[..., 0] > 0
    height += blur(data[..., 2]/160, .68)
    value = np.where(cover, data[..., 0]-119, -19)
    dry = np.where(cover, data[..., 1]-111, 14)
    return np.stack((value*.59+.47*dry, value*.62+.18*dry, value*.33+.09*dry), axis=-1)


def make(name):
    large, medium, coarse, fine = noise(8), noise(32), noise(128), noise(512)
    powder, grains = noise(256), noise(1024)
    base = .62*large + .38*medium
    height = 1.85*large + 1.15*medium + .48*coarse + .15*powder + .11*fine
    tone = 9*base + 4*coarse + 4*fine + 3*powder + 4.7*grains
    density = np.clip(.81+.19*large+.12*medium, .2, 1)
    if name == 'Scree':
        target = (116, 111, 106)
        detail = gravel(height, density, [(14000, 3, .93), (5100, 7, 2.35),
                                           (1140, 14, 4), (145, 27, 6.3)])
        tint = (-4, 0, 4)
    elif name == 'Loam':
        target = (139, 110, 86)
        detail = gravel(height, density, [(3200, 2.7, .67), (660, 5.5, 1.2), (95, 9, 1.9)])
        tone -= 18*tracks(height)
        tone += 2.7*noise(128, 8)
        height *= .81
        tint = (3, 1, -2)
    elif name == 'Duff':
        target = (88, 69, 54)
        detail = gravel(height, density, [(830, 4, .74), (169, 8, 1.72)])
        detail += wood(height)
        tint = (3, 0, -3)
    elif name == 'Turf':
        target = (80, 91, 50)
        height *= 1.29
        detail = meadow(height)
        tone += 6*medium+4*coarse
        tint = (9, 2, -2)
    height += .069*grains
    # Mild cavity darkening, kept independent of sun azimuth.
    cavity = np.maximum(blur(height, 3.2)-height, 0)
    tone -= 14*np.minimum(cavity, 2.45)
    albedo = tone[..., None]+detail+noise(16)[..., None]*tint
    albedo = np.stack([blur(channel, .38) for channel in albedo.transpose(2,0,1)], axis=-1)
    albedo += np.array(target)-albedo.mean(axis=(0, 1))
    albedo = np.clip(np.rint(albedo), 12, 239).astype('uint8')

    # DirectX positive V points down the image.
    dx, dy = [(np.roll(height, 1, i)-np.roll(height, -1, i))*.5 for i in (1, 0)]
    normal = np.stack((dx, dy, np.ones_like(height)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal = np.rint(127.5+127.5*normal).astype('uint8')
    for suffix, source in (('BaseColor', albedo), ('Normal', normal)):
        dest = DEST / f'{name}_{suffix}.png'
        Image.fromarray(source).save(dest)
        pixels = np.asarray(Image.open(dest)).astype(np.float32)
        assert pixels.shape == (N, N, 3) and np.array_equal(source, pixels)
        seams = []
        for axis in (0, 1):
            a = np.moveaxis(pixels, axis, 0)
            gradient = np.abs(np.diff(a, axis=0)).mean()
            seams.append(float(np.abs(a[0]-a[-1]).mean()/gradient))
        print(dest.stem, "mean", pixels.mean(axis=(0, 1)).round(1),
              "std", pixels.std(axis=(0, 1)).round(1), "boundary ratios", np.round(seams, 2), flush=True)
        assert max(seams) < 1.65


if __name__ == '__main__':
    DEST.mkdir(exist_ok=True, parents=True)
    for index, surface in enumerate(('Scree', 'Loam', 'Duff', 'Turf')):
        rng = np.random.default_rng(19731 + index)
        rand = random.Random(37921 + index)
        make(surface)
