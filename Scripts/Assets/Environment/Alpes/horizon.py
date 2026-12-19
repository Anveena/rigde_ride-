"""Alpes 09 skyline groups from three swaths of the local IGN relief.

The in-game background is an original arrangement of the DEM. Samples follow
curved transects, with altered heights, eroded shoulders and a closed skirt.
See Saved/Maps/Alpes/MountainSources.json for the source, licence and coverage.
Coordinates are metres in glTF, +Y vertical, +Z front, X along the skyline.
Invoke from the project root with no arguments or a subset of K07 K08 K09.
"""
from io import BytesIO
from pathlib import Path
import struct
import sys
import zlib

import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter, map_coordinates
from mesh import gltf, unit
from relief_outcrops import write

BOTTOM = -1500.
GROUPS = {
    'K07': (9000, 4600, 1690),
    'K08': (8000, 4000, 1450),
    'K09': (9600, 4200, 930),
}


def load_region():
    raw=(Path('Saved/Maps/Alpes')/'Alpes.bin').read_bytes()
    magic, _, _, crc=struct.unpack_from('<4sIII', raw)
    assert magic==b'ALP1' and zlib.crc32(raw[16:])==crc
    # ALP1 stores centimetres relative to the 2000 m local altitude datum.
    region=np.frombuffer(raw, dtype='<i4', count=1009*757*2, offset=16)
    return region.reshape(757,1009,2)[:,:,0].astype('f')*.01


def smooth(t):
    a=np.clip(t,0.,1.)
    return a*a*(3.-2.*a)


def terrain(code, region, size=(1024,2048)):
    width, depth, height=GROUPS[code]
    rng=np.random.default_rng(3700+int(code[1:]))
    h,w=size
    v,u=np.indices(size, dtype='f')
    v/=h-1
    u/=w-1

    def noise(nx,ny, x=u,y=v):
        data=rng.standard_normal((ny,nx),dtype='f')
        return map_coordinates(data,(y*(ny-1),x*(nx-1)),order=1,mode='reflect')

    def profile(knots):
        a,b=np.asarray(knots).T
        return PchipInterpolator(a,b)(u[0]).astype('f')

    # The same 14 m base field supplies the shape of each ridge and the
    # tributaries on its flanks. Only broad landforms receive art-direction.
    if code=='K07':
        # Oblique traverse through glacier headwalls and the scalloped
        # southern rim. The broad secondary summit drops into a hanging valley.
        col=978-618*u+63*(v-.5)
        row=449 + (v-.46)*376 + 63*u
        swell=profile([(0,-510),(.164,-218),(.322,185),(.462,-51),(.602,37),
                       (.708,-301),(.817,143),(1,-193)])
        gain=1.03
        apron=.16
    elif code=='K08':
        # Southern cirques cut obliquely across the local watershed.
        col=542+511*u+28*(v-.45)
        row=663+(v-.51)*269 + 36*np.cos((u-.55)*5.5)
        swell=profile([(0,-124),(.135,116),(.275,29),(.51,185),(.575,-8),
                       (.654,124),(.761,-103),(.862,-32),(1,-392)])
        gain=1.12
        apron=.226
    else:
        # Broken lower divide. The low saddle follows the real drainage.
        col=-46+692*u+57*(v-.5)
        row=348+230*u+(v-.50)*288
        swell=profile([(0,-91),(.152,350),(.233,245),(.368,-94),
                       (.49,-81),(.66,63),(.739,144),(.894,-80),(1,-400)])
        gain=.864
        apron=.206

    # Bend the transects gradually to break out straight sampling axes.
    col+=noise(8,4)*3.2+noise(26,11)*.83
    row+=noise(8,4)*3.6+noise(21,9)*.89
    src=map_coordinates(region,(row,col),order=1,mode='reflect')
    base=src*gain+swell
    # A low-pass residual accentuates actual tributary erosion without
    # planting random vertical peaks. Keep the large facets uncluttered.
    residual=src-gaussian_filter(src,8.)
    sheltered=np.clip(-residual/26.,0,1)
    strata=noise(206,81)*1.42+noise(480,184)*.56
    rock=base+.58*residual+strata
    rough=noise(15,5)*.024+noise(37,12)*.009+noise(96,28)*.0033
    side=smooth(np.minimum(u,1-u)/(apron*1.48+.033*np.cos(13.*v+6.*u)+rough))
    shoulder=.405+.035*np.sin(18*u+15*v)+rough
    shoulder=np.clip(shoulder,.26,.494)
    depth_ratio=np.minimum(v,1-v)/shoulder
    edge=smooth(depth_ratio)**.74
    # Fall steadily into the foreground. Taper corners before the vertical
    # closure so each end forms an oblique spur, not a transverse wall.
    edge*=side
    rock-=273*(2*v-1)**2
    rock+=(((8*noise(142,59)+23*noise(69,23)+47*noise(27,5)) +
            92*noise(12,4))*np.clip(1.25-depth_ratio,.16,1.))
    z=BOTTOM+(rock-BOTTOM)*edge
    z=BOTTOM+(z-BOTTOM)*((height-BOTTOM)/(z.max()-BOTTOM))
    z=np.clip(z,BOTTOM,height)

    # Analyse slope and drainage before baking tonal variation into the rock.
    smooth_z=gaussian_filter(z,1.35)
    dzdy,dzdx=np.gradient(smooth_z,depth/(h-1),width/(w-1))
    grade=np.hypot(dzdx,dzdy)
    hollow=np.clip((gaussian_filter(z,11.)-z)/32.,-1,1)
    ledge=np.clip((smooth_z-z)*.24,-1,1)
    warp=u+.032*noise(13,6)+.005*noise(66,21)
    beds=z/1580.+u*.6+.16*np.sin(8*u+v*4)+.008*noise(63,26)
    gneiss=noise(81,69,warp,beds)
    bands=noise(193,161,warp,beds)
    oxidized=noise(14,8)
    grit=noise(641,374)
    dust=noise(1203,662)
    schist=gneiss*.46+bands*.29+grit*.35+dust*.18
    # Simulated crevice occlusion is independent of the renderer's sun.
    cavity=23*hollow+13*ledge+9*sheltered
    relief=11*np.clip(dzdx,-1.,1.)+12*schist-cavity
    bare=np.stack((115+relief+11*oxidized,110+relief+5*oxidized,105+relief-3*oxidized),axis=-1)

    # Grey olive shrubs below treeline, silvered scree in exposed high bowls.
    pasture=smooth((1.31-grade+.09*schist)*1.87)*smooth((650-z+63*oxidized)/521.)
    forest=smooth((-10-z)/485.)
    leaf=6*oxidized+11*schist+4*grit-cavity*.68
    cover=np.stack((108+leaf-48*forest,110+leaf-35*forest,78+leaf-14*forest),axis=-1)
    albedo=bare+(cover-bare)*pasture[...,None]

    # Snow lodges in depressions on gentle inclines and recedes on ridges.
    snowline={'K07':995,'K08':961,'K09':1270}[code]
    retention=(z-snowline+.27*residual+407*hollow+114*sheltered+53*dzdy+89*schist+33*oxidized)
    snow=smooth(.49+retention/234.)*smooth((1.76-grade+.53*hollow+.28*schist)/.69)
    snow*=smooth((z-490)/490.)
    ice=np.array([194,200,202],dtype='f')+(3*grit+4*schist-.53*cavity)[...,None]
    albedo+=(ice-albedo)*snow[...,None]
    print(code,'snow above datum',round(float(snow[z>0].mean()),3),'skyline',
          z.max(axis=0).reshape(16,-1).max(axis=1).round().astype(int),flush=True)
    body=BytesIO()
    Image.fromarray(albedo.clip(20,229).astype('uint8')).save(body,format='PNG',compress_level=2)
    return z,body.getvalue()


def group(code, region, *, sculpt=terrain, grid_size=(224,108)):
    width,depth,peak=GROUPS[code]
    z,texture=sculpt(code,region)
    rng=np.random.default_rng(190+int(code[1:]))
    nx,ny=grid_size
    grid=np.arange((ny+1)*(nx+1)).reshape(ny+1,nx+1)
    y,x=np.indices(grid.shape,dtype='f')
    for plane,n in ((x,nx),(y,ny)):
        plane[1:-1,1:-1]+=rng.uniform(-.16,.16,(ny-1,nx-1))
        plane/=n
    height=map_coordinates(z,[y*(z.shape[0]-1),x*(z.shape[1]-1)],order=1)
    height=BOTTOM+(height-BOTTOM)*((peak-BOTTOM)/(height.max()-BOTTOM))
    xyz=np.stack(((x-.5)*width,(y-.5)*depth,height),axis=-1)
    a,b,c,d=grid[:-1,:-1],grid[:-1,1:],grid[1:,:-1],grid[1:,1:]
    split=abs(height[:-1,:-1]-height[1:,1:])<abs(height[1:,:-1]-height[:-1,1:])
    faces=np.where(split[...,None],np.stack((a,b,d,a,d,c),-1),
                   np.stack((a,b,c,b,d,c),-1)).reshape(-1,3)
    uv=np.stack((x,y),axis=-1).reshape(-1,2)*.999+.0005
    pos=gltf(xyz.reshape(-1,3))
    na,nb,nc=pos[faces].transpose(1,0,2)
    fn=unit(np.cross(nb-na,nc-na))
    assert np.all(fn[:,1]>0)
    normal=np.zeros_like(pos)
    for ids in faces.T:
        np.add.at(normal,ids,fn)
    normal=unit(normal)
    ring=np.concatenate([grid[0,:-1],grid[:-1,-1],grid[-1,:0:-1],grid[:0:-1,0]])
    start=len(pos)
    ids=np.arange(start,start+len(ring))
    pos=np.vstack((pos,pos[ring],[0,BOTTOM,0]))
    uv=np.vstack((uv,uv[ring],[.5,.5]))
    normal=np.vstack((normal,np.tile([0,-1,0],(len(ring)+1,1))))
    faces=np.vstack((faces,np.stack((np.roll(ids,-1),ids,np.full_like(ids,len(pos)-1)),axis=1)))
    return pos,normal,uv,faces,[texture]


if __name__=='__main__':
    dem=load_region()
    for key in (sys.argv[1:] or GROUPS):
        write(key,group(key,dem))
