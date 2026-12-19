"""World-space distant vegetation, talus and outcrops for Alpes."""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from basin_relief import drainage, ramp

ROOT = Path(__file__).resolve().parents[3]


def bake():
    src = ROOT/'Saved/Maps/Alpes'
    out = ROOT/'Assets/Maps/Alpes/Traverse/Textures/T_Valley_BaseColor.png'
    z = np.fromfile(src/'Rush/Alpes.bin', '<i4', offset=16, count=757*1009*2)[::2]
    z = z.reshape(757,1009).astype('f')*.01
    grade = np.hypot(*np.gradient(z,14))
    cut, fan = drainage(z,grade)
    rib = (z-gaussian_filter(z,1.42))*.12
    crest = (z-gaussian_filter(z,5.3))*.033
    # Use broad land cover only. Tree-sized highlights and shadowed gaps
    # are generated separately on the 3.45 m x 2.58 m output grid.
    ref = np.asarray(Image.open(src/'region.jpg').convert('RGB'),dtype='f')
    r,g,b = ref.transpose(2,0,1)
    cover = gaussian_filter(ramp((126.-ref.mean(2))/86.)*ramp((g-r+17.)/20.),1.3)
    rng = np.random.default_rng(1527)
    scales = [rng.standard_normal((3*n,4*n),dtype='f') for n in (25,79,209,492,937)]
    n = 4096
    result = np.empty((n,n,3),'u1')
    for row in range(0,n,64):
        y,x = (np.mgrid[row:row+64,:n].astype('f')+.5)/n

        def sample(a):
            return map_coordinates(a,[y*(a.shape[0]-1),x*(a.shape[1]-1)],order=1,mode='nearest')

        h,s,channel,talus,sharp,convex,tree = map(sample,(z,grade,cut,fan,rib,crest,cover))
        coarse,soil,shelf,grain,twig = map(sample,scales)
        fine = rng.standard_normal(x.shape,dtype='f')
        patch = .36*coarse+.4*soil+.32*shelf+.27*grain+.22*twig
        gully = ramp((channel+.14*grain+.08*fine)/1.17)
        rock = ramp((s+.28*sharp+.28*patch-.34)/.53)
        foot = ramp((talus+.11*patch-.04)/.5)*(1-rock)
        timber = ramp((153.-h+66*patch)/221.)*ramp((1.35-s)*2.4)
        timber *= ramp((tree+.18+.37*patch+.1*fine)/.81)*(1-.73*foot)
        high = ramp((h-215.+85.*patch)/262.)
        # Broken bedding planes run up through a face. Undercuts sit below
        # pale edges. Edge detail is attenuated on flat areas and in forest.
        beds = h*.095 + 99*x - 53*y + 1.4*coarse + .59*soil + .39*grain
        edge = np.sin(beds)
        split = np.exp(-np.square(edge*4.8))
        ledge = np.exp(-np.square((edge-.36)*5.))
        shadow = np.tanh(.36*convex+.52*sharp)
        base = 1.+.18*shadow+.095*patch-.20*gully
        crags = base+.08*grain+.051*fine-.21*split+.14*ledge
        bushes = base+.18*twig+.14*fine-.11*np.abs(grain)
        alpine = 1-(1-rock)*(1-high)
        for k,(wood,meadow,cliff,fan_colour) in enumerate(
                ((47,89,106,131),(66,102,102,122),(61,72,101,109))):
            value = meadow*(base+.057*twig+.025*fine)
            value += alpine*(cliff*crags-value)
            value += foot*(fan_colour*(base+.05*fine)-value)
            value += timber*(wood*bushes-value)
            result[row:row+64,:,k] = value.clip(14,207).astype('u1')
    Image.fromarray(result).save(out,compress_level=3)
    print(out.name,result.mean((0,1)),result.std((0,1)))


if __name__=='__main__':
    bake()
