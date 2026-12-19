"""Alpes. Bake static terrain-light and land-cover masks from the Rush dataset."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates, distance_transform_edt

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'Assets/Maps/Alpes/Traverse/Textures'
BASE = ROOT/'Saved/Maps/Alpes/Rush'


def ramp(x):
    t = np.clip(x, 0, 1)
    return t*t*(3.-2.*t)


def alpine(z, line):
    # Light points downhill, world yaw -11 deg, pitch -34 deg. The DEM
    # axes run opposite world X/Y. Integrate the visible solar horizon.
    v, u = np.indices(z.shape, dtype='f')
    slope = np.hypot(*np.gradient(z, 14.))
    horizon = np.full_like(z, -1.)
    angle = np.deg2rad(-11)
    for step in np.geomspace(1, 227, 57):
        delta = [v+np.sin(angle)*step, u+np.cos(angle)*step]
        rise = map_coordinates(z, delta, order=1, mode='nearest')-z
        horizon = np.maximum(horizon, rise/(14*step))
    shade = ramp((horizon-np.tan(np.deg2rad(34))+.12)/.24)
    protected = np.ones_like(z, dtype=bool)
    x, y = np.rint(([7056,5292]-line)/14.).astype(int).T
    protected[y,x] = False
    dist = distance_transform_edt(protected).astype('f')*14
    # Eroded bedrock is more likely to surface along convex, exposed spurs.
    ridge = np.tanh((z-gaussian_filter(z,2.2))/8.+(z-gaussian_filter(z,8))/40.)
    rng = np.random.default_rng(13403)
    grids = [rng.standard_normal((int(s*.75),s), dtype='f') for s in (118,412,1000,2220,4096)]
    n = 4096
    pixels = np.empty((n,n,3),'u1')
    for j in range(0,n,64):
        b, a = (np.mgrid[j:j+64, :n].astype('f')+.5)/n

        def sample(g):
            return map_coordinates(g, [b*(g.shape[0]-1), a*(g.shape[1]-1)], order=1, mode='nearest')

        h, grade, sunlight, spine, away = map(sample,(z,slope,shade,ridge,dist))
        terrain, bed, flake, gravel, grit = map(sample,grids)
        noise = .45*terrain+.52*bed+.38*flake+.3*gravel+.15*grit
        exposure = grade+.33*spine+.16*noise-.08*sunlight
        rock = ramp((exposure-.24)/.43)*ramp((away-17.)/36.)*ramp((h-505.)/170.)
        # Uneven fractures cut upslope. Keep the broad shadow and the exposed
        # facets separate so the material can preserve the colour of the trail.
        strata = (h*.27+a*263-b*102+1.1*terrain+.9*bed+.42*gravel)
        flake_edge = ramp((.38-np.abs(np.sin(strata)))/.38)
        contrast = (.48*noise+.64*spine-.74*flake_edge+.32*grit)
        facets = np.tanh(contrast)*ramp((exposure-.07)/.54)*ramp((away-12.)/36.)
        pixels[j:j+64] = (np.stack([sunlight,rock,.5+.5*facets],-1)*255).round().astype('u1')
    print("Horizon / exposed alpine rock / mean relief", pixels.mean((0,1)))
    Image.fromarray(pixels).save(OUT/'T_Spur_Masks.png', compress_level=3)


def grounding(trees):
    # 1.125 x 1 m texels, +X right, +Y down. Use the original coordinates and
    # the actual spans, including off-route trees. No generated collision.
    w,h = 8192,4096
    base = np.array([-3584.,-3328.])
    pitch = np.array([1.125,1.])
    result = np.zeros((h,w,3), dtype='u1')
    t = (trees-base)/pitch-.5
    assert ((t>32)&(t<[w-32,h-32])).all()
    # Splat soft understorey and needles, with a second patch under the crown.
    rng = np.random.default_rng(772)
    for sigma, shift, strength in [(1.14,0.,1.36), (2.3, 3.4, .66)]:
        pos = t + np.array([.98,-.19])*shift/pitch
        x,y = pos.T
        u,v = np.floor(pos).astype(int).T
        field = np.zeros((h,w),dtype='f')
        amp = rng.uniform(.62,1.,len(t))*(2*np.pi*sigma**2)
        for i in (0,1):
            for j in (0,1):
                np.add.at(field,(v+j,u+i),amp*(1-np.abs(x-u-i))*(1-np.abs(y-v-j)))
        field = gaussian_filter(field, sigma, mode='constant')
        result[:,:,1]=np.maximum(result[:,:,1],np.uint8(255*ramp(field*strength)))
        del field
    trail = BASE/'Alpes.trails'
    tiles, count = map(int,np.fromfile(trail,'<u4',count=2,offset=8))
    features = np.fromfile(trail,'<i4',count=count*6,offset=24+tiles*(4+289*23)).reshape(-1,6)
    for kind,ax,ay,bx,by,height in features:
        if kind in (1,11):
            continue
        start = np.array([ax,ay])*.01
        end = np.array([bx,by])*.01
        u,v = np.rint(((start+end)*.5-base)/pitch).astype(int)
        span = end-start
        gy,gx = np.mgrid[v-12:v+13,u-12:u+13]
        xy = (np.stack([gx,gy],-1)+.5)*pitch+base-start
        assert 12<=u<w-12 and 12<=v<h-12
        # Feather across the bank, with a thinner, darker strip along the base.
        section = result[v-12:v+13,u-12:u+13]
        radius = np.clip(height*.009,.52,1.86)
        for channel, offset, width in ((0, .12, radius*.64+.27),(2, .42, radius+1.9)):
            p = xy-np.array([.98,-.19])*offset*radius
            along = np.clip((p@span)/(span@span),0.,1.)
            length = np.linalg.norm(p-along[:,:,None]*span,axis=-1)
            if channel==2:
                length *= rng.uniform(.63,1.34,length.shape)
            value = np.exp(-np.square(length/width))
            section[:,:,channel] = np.maximum(section[:,:,channel],np.uint8(value*255.))
    print("Trees",len(t),"features",count,"contact / understory / apron texels",np.count_nonzero(result,axis=(0,1)))
    Image.fromarray(result).save(OUT/'T_Grounding_Masks.png', compress_level=3)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True,parents=True)
    dem = BASE/'Alpes.bin'
    k,n = map(int,np.fromfile(dem,'<u4',count=2,offset=4))
    points = np.fromfile(dem,'<i4',count=(k+n)*2,offset=16+8*(757*1009+513*769)).reshape(-1,2)*.01
    terrain = np.fromfile(dem,'<i4',count=757*1009*2,offset=16)[::2].reshape(757,1009).astype('f')*.01
    grounding(points[k:])
    alpine(terrain,points[:k])
