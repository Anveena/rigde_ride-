"""Alpes basin colour multiplier. Bake the project DEM, no runtime changes.

The 14 m grid covers 14112 x 10584 m. Texture U and V run towards
negative game X and Y. The shader applies a 2.28 linear gain.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates


def ramp(a):
    a = a.clip(0., 1.)
    return a*a*(3.-2.*a)


def drainage(z, grade):
    """Split runoff among downhill neighbours, carrying debris from scarps."""
    height = gaussian_filter(z, .63)
    pad = np.pad(height, 1, mode='constant', constant_values=np.inf)
    rows, cols = height.shape
    offsets, weights = [], []
    for j, i in ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)):
        drop = height - pad[1+j:1+j+rows, 1+i:1+i+cols]
        # Each transfer crosses at least one elevation bin. This permits
        # vector processing of cells at a similar elevation in any order.
        slope = np.where(drop > .5, drop / float(np.hypot(i, j)), 0.)
        weights.append(slope**3)
        offsets.append(j*cols + i)
    shares = np.stack(weights, axis=-1).reshape(-1, 8).astype('f')
    shares /= shares.sum(axis=1, keepdims=True).clip(min=1.e-6)
    elevation = np.floor(2*(height-height.min())).astype('i').ravel()
    order = np.argsort(elevation, kind='stable')
    splits = np.bincount(elevation).cumsum()
    water = np.ones(height.size, 'f')
    debris = ramp((grade.ravel()-.68)/.68)
    travel = (.19 + .76*ramp((grade.ravel()-.12)/.61))
    for cells in reversed(np.split(order, splits[:-1])):
        if not len(cells):
            continue
        a, b = np.nonzero(shares[cells])
        src = cells[a]
        dst = src + np.take(offsets, b)
        w = shares[src, b]
        np.add.at(water, dst, w * water[src])
        np.add.at(debris, dst, w * debris[src] * travel[src])
    flux = np.log1p(water.reshape(z.shape))
    channel = gaussian_filter(flux, .50) - gaussian_filter(flux, 3.1)
    deposit = debris.reshape(z.shape)*(1.-travel.reshape(z.shape))
    fan = gaussian_filter(np.log1p(deposit), 1.17)
    return channel, fan


def bake():
    root = Path(__file__).resolve().parents[3]
    base = root/'Saved/Maps/Alpes'
    dest = root/'Assets/Maps/Alpes/Traverse/Textures'
    dest.mkdir(exist_ok=True, parents=True)
    fields = np.fromfile(base/'Alpes.bin', '<i4', count=1009*757*2, offset=16)
    z = fields[::2].reshape(757, 1009).astype('f')*.01
    grade = np.hypot(*np.gradient(z, 14.))
    cut, fan = drainage(z, grade)
    ref = np.asarray(Image.open(base/'region.jpg').convert('RGB'), dtype='f')
    assert ref.shape == (1512, 2016, 3)
    # Only broad, low-pass cover probabilities are retained from the reference.
    r, g, b = ref.transpose(2, 0, 1)
    lum = ref.mean(axis=2)
    cover = gaussian_filter(ramp((129.-lum)/80.)*ramp((g-r+15.)/20.), 1.1)
    slab = gaussian_filter(ramp((lum-78.)/90.)*ramp((b-g+25.)/26.), 1.4)
    ice = gaussian_filter(ramp((lum-173.)/58.), 1.3)
    ambient = np.zeros_like(z)
    v, u = np.indices(z.shape, dtype='f')
    for angle in np.arange(8)*np.pi/4:
        horizon = np.zeros_like(z)
        for step in (1, 3, 7, 15, 31, 55, 96):
            p = v + step*np.sin(angle), u + step*np.cos(angle)
            rise = map_coordinates(z, p, order=1, mode='nearest')-z
            horizon = np.maximum(horizon, rise/(step*14))
        ambient += np.arctan(horizon)/8
    spine = sum((z-gaussian_filter(z, w))/(w*14.) for w in (1., 3., 7., 18.))
    # Curvature on the short axis of spurs supplies the sharp cliff accents.
    ribs = (z-gaussian_filter(z, 1.65))/9.
    rng = np.random.default_rng(41247)
    layers = [rng.standard_normal((3*n, 4*n), dtype='f')
              for n in (17, 57, 235, 560, 1012, 1390)]
    size = 4096
    pixels = np.empty((size, size, 3), 'u1')
    for row in range(0, size, 96):
        y, x = (np.mgrid[row:min(size, row+96), :size].astype('f')+.5)/size

        def sample(a):
            coords = y*(a.shape[0]-1), x*(a.shape[1]-1)
            return map_coordinates(a, coords, order=1, mode='nearest')

        h, slope, ao, ridge, rib, gully, scree = map(sample, (z, grade, ambient, spine, ribs, cut, fan))
        foliage, rock, snow = map(sample, (cover, slab, ice))
        broad, patch, crag, chip, grain, fine = map(sample, layers)
        noise = broad*.58 + patch*.42 + crag*.37 + chip*.30 + grain*.22 + fine*.16
        cliff = ramp((slope-.27+noise*.14)/.70)
        chute = ramp((gully+.16*chip)/1.18)
        apron = ramp((scree-.11+.045*noise)/.43)*(1.-cliff)
        forest = (ramp((160.-h+noise*72.)/240.)*ramp((1.45-slope)*1.88) *
                  (.27+.99*foliage+.26*noise).clip(0., 1.)*(1.-.42*apron))
        high = ramp((h-480.)/260.)
        herb = ramp((450.-h+noise*95.)/210.)*(1.-cliff)*(1.-forest)*(1.-.61*apron)
        slate = (1.-herb)*(1.-forest)*(1.-high)
        drift = high*ramp((snow+.34*chute+.09*noise-.23)/.67)*(1.-.7*cliff)
        relief = (.41*ridge-.74*ao+.155*rib).clip(-.63, .28)
        fissure = ramp((.31-np.abs(crag+.32*chip+.41*rib))/.31)
        value = (1. + relief + .125*noise + .14*rock - .12*chute + .18*apron
                 - cliff*(.136 + .14*fissure - .054*fine) - high*(.18+.12*cliff-.14*snow))
        value = value*(1.-.46*forest) + .13*drift
        for i, (wood, grass, stone, talus, frost) in enumerate(
                ((.56, .76, .92, 1.09, .94), (1., 1.04, .94, 1., .99), (.75, .68, 1., .92, 1.07))):
            tint = (1. + (wood-1.)*forest + (grass-1.)*herb + (stone-1.)*slate
                    + (talus-1.)*apron + (frost-1.)*drift)
            pixels[row:row+len(x), :, i] = np.rint(255.*(value*tint/2.10).clip(0., 1.)**(1./2.2))
    if not np.isfinite(value).all():
        raise ValueError('Invalid terrain values')
    output = dest/'T_RidgeBasin_BaseColor.png'
    Image.fromarray(pixels).save(output, compress_level=3)
    print(output.name, pixels.shape, pixels.mean(axis=(0, 1)).round(2))


if __name__ == '__main__':
    bake()
