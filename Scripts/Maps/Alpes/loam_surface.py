"""Alpes forest trail. Four metres in each direction, U across the wheel line."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates


def bake():
    root = Path(__file__).resolve().parents[3]
    dest = root/'Assets/Maps/Alpes/Traverse/Textures'
    dest.mkdir(exist_ok=True, parents=True)
    n = 2048
    rng = np.random.default_rng(49771)
    y, x = np.indices((n, n), dtype='f')/n

    def noise(h, w):
        return map_coordinates(rng.standard_normal((h, w), dtype='f'), [y*h, x*w],
                               order=3, mode='grid-wrap')

    bank = noise(7, 12)
    grit = noise(304, 343)
    dirt = noise(47, 55)
    fines = noise(800, 841)
    groove = np.zeros_like(x)
    edges = np.zeros_like(x)
    for _ in range(11):
        centre = rng.random()+.015*np.sin(y*2*np.pi+rng.random()*6.28)+.002*dirt
        d = np.abs((x-centre+.5) % 1.-.5)/rng.uniform(.004,.018)
        use = np.clip(.56+.47*noise(4, 7)+.25*bank, 0., 1.)
        groove += use*np.exp(-d*d)
        edges += use*np.exp(-((d-1.17)*3)**2)
    # Fine ridges within the line the tyre has pressed into wet earth.
    streak = noise(12, 356)
    wet = np.clip(.24-.2*bank+.20*dirt+.48*groove, 0, 1)
    h = (1.6*bank + 1.2*dirt + .65*grit + .35*fines + .56*streak
         -7.2*groove + 3.6*edges)
    alb = (np.array([149,118,89], dtype='f') + (9*bank + 8*dirt + 10*grit +
           7*fines + 4*streak + 7*edges - 16*groove - 18*wet)[:,:,None])
    # Stable periodic scatter, from chips of exposed shale to thin fir needles.
    for i in range(6400):
        needle = i > 4900
        j, k = rng.integers(0,n,size=2)
        if groove[j,k]>.43 and rng.random()<.80:
            continue
        r = rng.uniform(8.,23.) if needle else min(27.,1.6+rng.pareto(2.25)*4.)
        radius = int(r)+3
        ix = np.arange(-radius,radius+1)
        yy, xx = np.ogrid[-radius:radius+1,-radius:radius+1]
        a = rng.uniform(0., np.pi)
        u = (xx*np.cos(a)+yy*np.sin(a))/r
        v = (yy*np.cos(a)-xx*np.sin(a))/(1.05 if needle else r*rng.uniform(.41,.93))
        d = np.maximum(np.abs(u),np.abs(v+.42*u*u)) if needle else np.hypot(u,v)*(
            1.+.17*np.cos(3*np.arctan2(v,u)+a))
        mask = np.clip((1.-d)*min(5.,r),0,1).astype('f')
        ids = np.ix_((j+ix)%n,(k+ix)%n)
        h[ids] += mask*(1.2 if needle else min(9.,r*.66))*(1.-.50*d)
        col = np.array([126,77,34] if needle else [140,130,118]) + rng.uniform(-39,42)
        edge = np.exp(-((d-.98)*5.)**2)*23.
        alb[ids] += mask[:,:,None]*(col+(17*u-9*v)[:,:,None]-alb[ids])-edge[:,:,None]
    g = gaussian_filter(h, .78, mode='wrap')
    dy, dx = [(np.roll(g,-1,axis)-np.roll(g,1,axis))*n/8000. for axis in (0,1)]
    norm = np.stack([-dx,dy,np.ones_like(h)], -1)
    norm /= np.linalg.norm(norm,axis=-1,keepdims=True)
    alb += np.array([140,111,86])-alb.mean(axis=(0,1),dtype=np.float64)
    for name, values in [('BaseColor',alb),('Normal',127.5*(norm+1.))]:
        im = np.clip(values.round(),0,255).astype('u1')
        Image.fromarray(im).save(dest/f'T_Loam_{name}.png')
        print(name, im.mean(axis=(0,1)), im.std(axis=(0,1)))


if __name__ == '__main__':
    bake()
