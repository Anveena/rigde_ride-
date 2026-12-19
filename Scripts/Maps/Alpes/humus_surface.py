"""Four metres of moist, root-bound soil at the transition to Alpine woods.

All fields are periodic. Height is in mm. The packed linear mask contains
height (-32..32 mm), visible moss coverage and roughness. Tangent normals
are DirectX, suitable for UE import without flipping the green channel.
"""
from math import cos, sin, tau
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates


DEST = Path(__file__).resolve().parents[3]/'Assets/Maps/Alpes/Traverse/Textures'
SIZE = 2048
MM = 4000 / SIZE


def blur(a, width):
    return gaussian_filter(a, width, mode='wrap')


def saturate(a):
    return np.clip(a, 0., 1.)


def bake():
    rng = np.random.default_rng(181722)
    uniform = rng.uniform
    y, x = np.indices((SIZE, SIZE), dtype='f')

    def octave(frequency, warp=0.):
        field = rng.standard_normal((frequency, frequency), dtype='f')
        return map_coordinates(field, ((y+warp)*(frequency/SIZE), (x-warp)*(frequency/SIZE)),
                               order=3, mode='grid-wrap')

    # Metric-scale hummocks collect soil crumbs on their moist lower edges.
    warp = 13*octave(14) + 3*octave(62)
    bank, mound, peats, mulch = [octave(f, warp) for f in (6, 17, 42, 113)]
    tuft, grains = octave(298), octave(718)
    fine = rng.standard_normal(x.shape, dtype='f')
    moist = saturate(.48-.2*bank-.22*mound+.11*mulch)
    crumb = saturate(.61*mulch+.26*tuft+.16*grains+.09*peats-.23)
    porous = np.maximum(-1.5, np.minimum(.68, .7*fine+.25*grains))
    height = (5.4*bank+4.7*mound+2.3*peats+2.7*crumb+1.4*mulch+.91*tuft+
              .57*grains+.65*porous)
    earth = (14*(.5-moist)+5.8*peats+6*mulch+8*crumb+5*tuft+6*grains+9*porous)
    colour = np.stack((earth+87+5*mulch, earth+71+1.4*bank, earth+55-1.2*bank), axis=2)
    rough = .874-.19*moist+.024*grains+.036*crumb
    # Soft cushions give way to disconnected tufts and bright tips. The same
    # pockets determine which needles remain on the ground instead of moss.
    habitat = .72*octave(9, warp)+.48*mound+.33*peats+.23*mulch+.12*tuft
    colonise = saturate((habitat+.16*moist-.54)*1.65)
    moss = saturate(1.6*colonise+.23*tuft+.21*grains+.12*porous-.32)
    tips = saturate(.35+.26*tuft+.28*grains+.18*fine)
    verdant = np.stack((61+42*tips+6*peats, 70+53*tips+3*bank, 36+20*tips+3*mulch), axis=2)
    colour += moss[..., None]*(verdant-colour)
    height += 6.7*colonise+(2.6+4.6*tips)*moss
    rough += moss*(.91-rough)

    def patch(px, py, radius):
        # Local coordinates stay continuous even when the patch crosses a seam.
        i = np.arange(int(px)-radius, int(px)+radius+1)
        j = np.arange(int(py)-radius, int(py)+radius+1)[:, None]
        return (j % SIZE, i % SIZE), (i-px).astype('f'), (j-py).astype('f')

    roots = np.zeros_like(height)

    def branch(px, py, bearing, reach, radius, depth):
        progress, curvature = 0., 0.
        junction = uniform(.24, .72)
        split = False
        phase = uniform(0, tau)
        while progress < reach:
            t = progress/reach
            r = radius*(1.-.82*t)*(.96+.09*sin(31*t+phase))
            if depth and not split and t >= junction:
                split = True
                branch(px, py, bearing+uniform(.39, .95)*rng.choice((-1, 1)),
                       reach*uniform(.31, .56), r*.58, depth-1)
            idx, sx, sy = patch(px, py, int(r)+2)
            profile = np.sqrt(np.maximum(0., r*r-sx*sx-sy*sy))
            exposure = min(1., t*10, (1.-t)*12)*(.71+.24*sin(14*t+phase))
            roots[idx] = np.maximum(roots[idx], exposure*profile)
            step = max(.8, .34*r)
            curvature = .82*curvature+uniform(-.038, .038)
            bearing += curvature
            px += step*cos(bearing)
            py += step*sin(bearing)
            progress += step

    for _ in range(33):
        branch(*uniform(0, SIZE, 2), uniform(0, tau), uniform(130, 475), uniform(2., 8.4), 2)
    root_cover = saturate((roots-.14)*1.45-.51*colonise+.11*grains)
    colour += root_cover[..., None]*(np.array([126., 95., 65.])+
                                    (6*peats+9*mulch+6*grains+6*fine)[..., None]-colour)
    height += roots*1.59
    moss *= 1-root_cover
    rough += (.81-rough)*root_cover

    # Deposit gravel, shredded bark, decomposing leaves and finally pine
    # needles. Use joint coverage in all outputs to keep colours registered.
    catch = saturate(.51-.18*peats+.19*octave(16, warp)+.11*moist-.29*moss-.28*root_cover)
    flow = 1.2*octave(8, warp)
    palette = np.array([[122, 78, 41], [129, 97, 49], [110, 87, 55],
                        [93, 70, 45], [152, 114, 61], [124, 94, 62]], dtype='f')
    for kind, count in [('rock', 5060), ('chip', 5540), ('leaf', 740), ('needle', 28100)]:
        for _ in range(count):
            px, py = rng.integers(0, SIZE, 2)
            if rng.random() > catch[py, px]:
                continue
            angle = flow[py, px]+rng.normal(0., .87)+rng.choice((0., tau/2))
            if kind == 'rock':
                half = min(16., 1.84+2.24*rng.pareto(2.15))
                width = half*uniform(.49, .95)
            elif kind == 'chip':
                half = min(23., 2.75+3.16*rng.pareto(1.51))
                width = half*uniform(.12, .36)
            elif kind == 'leaf':
                half = uniform(8., 28.)
                width = half*uniform(.39, .69)
            else:
                half, width = uniform(4., 17.), uniform(.34, .77)
            idx, dx, dy = patch(px, py, int(1.26*half+2))
            a = (dx*cos(angle)+dy*sin(angle))/half
            b = (dy*cos(angle)-dx*sin(angle))/width
            grit, fibre = grains[idx], fine[idx]
            if kind == 'leaf':
                b = b+uniform(-.29, .29)*(1.-a*a)
                rim = (1.-a*a)*(.86+.14*np.cos(11*a)+.08*np.cos(26*a))
                chip = np.maximum(0., .27*tuft[idx]+.17*grit+.08*fibre-.11)
                over = saturate((rim-np.abs(b)+.04-chip)*5)
                vein = np.maximum(saturate(1.-14*np.abs(b)),
                                  .52*saturate((np.cos(18*a-7*np.abs(b))-.69)*3))
                lift = 1.1+2.1*np.abs(b)+.81*vein+.68*grit
                tint = palette[rng.integers(len(palette))]
                pigment = 22*vein+8*grit+6*fibre+6*tuft[idx]-15*chip
                gloss = .82
            elif kind == 'rock':
                u = np.maximum(np.abs(a+.28*b), np.abs(b-.11*a))
                edge = np.maximum(u, np.abs(.66*a-.75*b))
                over = saturate((1.-edge+.058*grit+.04*fibre)*width+.28)
                lift = (.65+.26*uniform(-1., 1.)*a+.31*b-.29*edge)*width
                tint = np.array([120, 114, 104])
                pigment = uniform(-36, 30)+5*grit+6*fibre
                gloss = .68
            elif kind == 'chip':
                d = np.maximum(np.abs(a+b*.21), np.abs(b+.14*np.cos(a*4)))
                over = saturate((.88-d+.16*grit)*width+.16)
                tint = palette[rng.integers(len(palette))]
                lift = (.5+.65*saturate(1-d))*width
                pigment = 9*np.cos(11*b)+6*grit+9*fibre-13
                gloss = .86
            else:
                curve = b+uniform(-1.1, 1.1)*(1.-a*a)
                over = saturate(.52+width*(.94-np.abs(curve)-.53*a*a))*saturate((1.-np.abs(a))*half)
                lift = 1.26
                tint = np.array([151, 111, 64])
                pigment = uniform(-41, 11)+6*grit+6*a
                gloss = .76
            colour[idx] += over[..., None]*(tint+pigment[..., None]-colour[idx])
            rough[idx] += over*(gloss-rough[idx])
            height[idx] += over*lift
            moss[idx] *= 1-over

    h = blur(height, .64)
    # Contact darkening from local curvature only, without a fixed sun direction.
    cavity = np.maximum(0., blur(h, 2.4)-h)
    colour *= (1.-.25*saturate(.42*cavity))[..., None]
    colour += np.array([90, 76, 55])-colour.mean((0, 1), dtype='d')
    sx, sy = [(np.roll(h, -1, i)-np.roll(h, 1, i))/(2.*MM) for i in (1, 0)]
    normal = np.stack((-sx, sy, np.ones_like(sx)), axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    masks = np.stack((.5+h/64, moss, rough), axis=2)
    DEST.mkdir(exist_ok=True, parents=True)
    for name, data in [('BaseColor', colour), ('Normal', 127.5*(1+normal)), ('Masks', masks*255)]:
        pixels = np.clip(np.rint(data), 0, 255).astype('u1')
        path = DEST/f'T_Humus_{name}.png'
        Image.fromarray(pixels).save(path, compress_level=4)
        print(name, 'mean', pixels.mean((0, 1)).round(2), 'seam / typical step', end=' ')
        for axis in (0, 1):
            plane = np.moveaxis(pixels, axis, 0).astype('f')
            seam = np.abs(plane[-1]-plane[0]).mean(axis=0)
            step = np.abs(plane[1::8]-plane[::8]).mean(axis=(0, 1))
            ratio = seam/np.maximum(.01, step)
            print(ratio.round(2), end=' ')
            if ratio.max() > 1.65:
                raise ValueError(f'{name} discontinuity along axis {axis}')
        print()


if __name__ == '__main__':
    bake()
