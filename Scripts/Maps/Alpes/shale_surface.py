"""Four-metre shale bed on the Alpes UV0 grid, including DirectX normals."""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom


DEST = Path(__file__).resolve().parents[3] / 'Assets/Maps/Alpes/Traverse/Textures'
N = 2048


def bake():
    rng = np.random.default_rng(15371)

    def noise(n):
        a = rng.standard_normal((n,n),dtype='f')
        return zoom(a,N/n,order=1,mode='grid-wrap',grid_mode=True)

    def blur(a,radius):
        return gaussian_filter(a,radius,mode='wrap')

    # Anisotropic, split plates settle among chips on the lee side of bands
    # of firmer sandy matrix. All elevations below use texels (1.95 mm).
    bands = noise(8)*.72 + noise(16)*.61 + noise(32)*.27
    exposure = np.clip(.78+bands*.32+.19*noise(64),.12,1.)
    strike = noise(4)*.69 + noise(8)*.51
    relief = np.zeros_like(bands)
    tone = np.zeros_like(bands)
    warmth = np.zeros_like(bands)
    face = np.zeros_like(bands)
    for count,span in ((38000,5),(11200,12),(2650,26),(670,55),(136,113)):
        # Each clipped plate is intersected with opposing fracture planes.
        # Vary the cut and the tilt independently of the mineral tint.
        for _ in range(count):
            x,y = rng.integers(0,N,2)
            if rng.random() > exposure[y,x]:
                continue
            length = span*rng.uniform(.56,1.44)*.5
            width = length*rng.uniform(.28,.91)
            extent = int(np.hypot(length,width))+2
            axis = np.arange(-extent,extent+1,dtype='f')
            iy = ((y+axis[:,None]).astype(int))%N
            ix = ((x+axis[None,:]).astype(int))%N
            angle = strike[y,x]+rng.normal(0,.72 if span>25 else 1.32)
            c,s = float(np.cos(angle)),float(np.sin(angle))
            u = (axis*c+axis[:,None]*s)/length
            v = (axis[:,None]*c-axis*s)/width
            p,q,r,t,k = rng.uniform(.1,1.02,5)
            cut = np.minimum(1.-np.abs(u),1.-np.abs(v))
            cut = np.minimum(cut,1.63-np.abs(.78*u+k*v+.23))
            cut = np.minimum(cut,1.34-np.abs(p*u-q*v-.17))
            cut = np.minimum(cut,1.08+r*.42-.55*v-t*u)
            depth = min(11.,width**.80)*rng.uniform(.53,1.43)
            fault = v + (k-.5)*u + q-.5
            tilt = .86+(p-.5)*.61*u+(t-.5)*.55*v
            tilt -= .32*np.maximum(0.,fault)
            tilt += .13*(fault>.15)
            h = np.minimum(tilt*depth,cut*width*(1.08+r))
            show = h>relief[iy,ix]
            if not show.any():
                continue
            loc = (iy[show.nonzero()[0],0],ix[0,show.nonzero()[1]])
            relief[loc] = h[show]
            tone[loc] = rng.normal(12.,21.)+5.*(fault[show]>.15)-7.*(cut[show]<.13)
            warmth[loc] = rng.normal(-4.,6.)
            face[loc] = 1.

    # Dust, mineral flecks and small cleavage veins. Disturb the outline
    # of the cut just enough to retain planar facets at riding distance.
    grain = rng.standard_normal((N,N),dtype='f')
    chip = noise(512)
    cleavage = noise(128)
    strata = np.maximum(0.,1.-np.abs(cleavage+noise(32)*.26)*5.)*face
    matrix = 1.-face
    h = blur(relief,.93) + .42*noise(64) + .37*cleavage
    h += (.23+.27*matrix)*chip + .16*strata + (.095+.15*matrix)*grain
    h = blur(h,.56)
    cavity = np.clip(blur(h,4.4)-h,0.,2.5)
    shade = 6.*bands+6.*noise(64)+5.*cleavage+6.*chip
    shade += tone+11.*strata+grain*(5.+5.*matrix)-17.*cavity
    shade -= np.clip(blur(h,16.)-h,0.,2.9)*5.
    warmth += noise(16)*4.+matrix*3.
    rgb = np.stack([blur(shade+w*warmth,.63) for w in (1.,.15,-.92)],axis=-1)
    rgb += np.array([116,111,106])-rgb.mean(axis=(0,1),dtype=np.float64)
    rgb = np.clip(np.rint(rgb),18,232).astype('uint8')
    # The +V tangent follows increasing image row. Keep the same green
    # convention as G05, so the Unreal normal import does not flip Y.
    dx,dy = ((np.roll(h,1,i)-np.roll(h,-1,i))*.5 for i in (1,0))
    normal = np.stack((dx,dy,np.ones_like(h)),axis=-1)
    normal /= np.linalg.norm(normal,axis=-1,keepdims=True)
    normal = np.rint(127.5+127.5*normal).astype('uint8')
    DEST.mkdir(parents=True,exist_ok=True)
    for suffix,data in (('BaseColor',rgb),('Normal',normal)):
        path = DEST/f'T_Shale_{suffix}.png'
        Image.fromarray(data).save(path)
        loaded = np.asarray(Image.open(path))
        assert np.array_equal(data,loaded)
        ratios = []
        for axis in (0,1):
            pixels = np.moveaxis(loaded.astype('f'),axis,0)
            ratios.append(np.abs(pixels[0]-pixels[-1]).mean()/np.abs(np.diff(pixels,axis=0)).mean())
        print(suffix, 'mean', data.mean((0,1)).round(2), 'std',data.std((0,1)).round(2),
              'seam/inner', np.round(ratios,2))
        assert max(ratios)<1.36


if __name__ == '__main__':
    bake()
