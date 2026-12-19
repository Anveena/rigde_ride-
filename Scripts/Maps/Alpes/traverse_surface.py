"""Macro terrain modulation, aligned with the existing Alpes grid in world space.
Inputs are the existing IGN-sourced Alpes DEM and regional land-cover reference.
Bake hemisphere occlusion, rock spurs and vegetation weights, not a projected photo.
"""
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

root=Path(__file__).resolve().parents[3]
base=root/'Saved/Maps/Alpes'
dest=root/'Assets/Maps/Alpes/Traverse/Textures'
dest.mkdir(exist_ok=True,parents=True)
z=np.fromfile(base/'Alpes.bin','<i4',count=1009*757*2,offset=16)[::2].reshape(757,1009).astype('f')*.01
ref=np.asarray(Image.open(base/'region.jpg').convert('RGB'),dtype='f')
assert ref.shape==(1512,2016,3)
def sat(v):
    return np.clip(v,0,1)
def ramp(v):
    q=sat(v)
    return q*q*(3-2*q)

# Separate dark foliage, exposed bedrock and reflective high ice from the
# orthophoto at landscape scale. Suppress man-made details and cast shadows.
r,g,b=ref.transpose(2,0,1)
lum=(r+g+b)/3.
cover=gaussian_filter(ramp((129.-lum)/80.)*ramp((g-r+15)/20.),1.1)
rock=gaussian_filter(ramp((lum-78.)/90.)*ramp((b-g+25)/26.),1.4)
bright=gaussian_filter(ramp((lum-173.)/58.),1.3)
del r,g,b,ref
dy,dx=np.gradient(z,14)
slope=np.hypot(dx,dy)
# Integrate occlusion along eight rays out to 1.34 km, independent of the
# runtime shadow distance. Weight distant ridges less than nearby gullies.
ambient=np.zeros_like(z)
v,u=np.indices(z.shape,dtype='f')
for a in np.arange(8)*np.pi/4:
    horizon=np.zeros_like(z)
    for step in (1,3,7,15,31,55,96):
        h=map_coordinates(z,[v+step*np.sin(a),u+step*np.cos(a)],order=1,mode='nearest')
        horizon=np.maximum(horizon,(h-z)/(step*14))
    ambient+=np.arctan(horizon)/8
curv=sum((z-gaussian_filter(z,w))/(w*14.) for w in (1.,3.,7.,18.))
rng=np.random.default_rng(41247)
layers=[(rng.standard_normal((3*n,4*n),dtype='f'),gain) for n,gain in
        [(17,.67),(57,.44),(235,.39),(560,.26),(1012,.18)]]
size=4096
pixels=np.empty((size,size,3),'u1')
for row in range(0,size,96):
    y,x=(np.mgrid[row:min(size,row+96),:size].astype('f')+.5)/size
    def grid(a):
        return map_coordinates(a,[y*(a.shape[0]-1),x*(a.shape[1]-1)],order=1,mode='nearest')
    h,grade,ao,spine,foliage,slab,ice=map(grid,(z,slope,ambient,curv,cover,rock,bright))
    noise=sum(grid(layer)*gain for layer,gain in layers)
    forest=ramp((155.-h+noise*65.)/240.)*ramp((1.47-grade)*1.83)*sat(.28+.97*foliage+.25*noise)
    cliff=ramp((grade-.26+noise*.12)/.63)
    high=ramp((h-500)/200.)
    herb=ramp((445.-h+noise*95.)/210.)*(1.-cliff)*(1.-forest)
    slate=(1.-herb)*(1.-forest)*(1.-high)
    beds=np.sin(h*.319+noise*1.4+x*63+y*165)
    ridges=np.clip(.43*spine-.77*ao,-.62,.24)
    value=(1.+ridges+.115*noise+.125*beds*cliff-.17*cliff+.14*slab)
    value*=1.-.46*forest
    # Ice and diffuse shadow on nearby glacial rolls.
    value*=1.-high*(.18+.13*cliff-.13*ice)
    for i,(wood,grass,stone) in enumerate(((.55,.70,.89),(1.,1.05,.93),(.73,.69,.99))):
        tint=1.+(wood-1)*forest+(grass-1)*herb+(stone-1)*slate
        pixels[row:row+len(x),:,i]=np.rint(255*sat(value*tint/2.10)**(1/2.2))
Image.fromarray(pixels).save(dest/'T_Basin_BaseColor.png')
print('Basin map',pixels.shape,pixels.mean(axis=(0,1)).round(1))
