"""Alpes talus. Run from the project root with NumPy, SciPy and Pillow."""
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates, gaussian_filter
from scipy.spatial.transform import Rotation

from mesh import gltf, unit, tangent_frame


# Name, footprint, exposed height, rock count, dry mineral colour.
SITES = {
    21: ('细砾河道扇', 1.7, .70, .08, 69, (139,125,111)),
    22: ('冷灰板岩片堆', 2.7, 1.30, .35, 28, (112,113,119)),
    23: ('半埋风化崖石', 3.4, 2.30, 1.60, 12, (127,118,102)),
    24: ('雪线黑云母碎岩', 2.6, 1.40, .80, 17, (89,87,87)),
    25: ('苔藓林缘块石', 1.4, .90, .60, 11, (105,99,89)),
}


def face_grid(face, a, b):
    # Cyclic basis keeps the winding right handed across all chart boundaries.
    sign = (-1)**face
    return np.roll(np.stack((a*sign, b, np.full_like(a, sign)), -1),
                   face//2, axis=-1)


def fracture(number, variant, d):
    # Radial intersection with tilted cleavage planes. The same coordinates
    # drive the cut lines in the texture and the geometry of the rock.
    rng = np.random.default_rng(number*748+variant)
    cuts = np.concatenate((np.eye(3), -np.eye(3), unit(rng.normal(size=(14,3)))))
    cuts[:6] += rng.normal(0,.105,(6,3))
    cuts[6:] *= rng.uniform(.71,.98,(14,1))
    t = np.maximum.reduce([d[...,0]*float(x)+d[...,1]*float(y)+d[...,2]*float(z)
                           for x,y,z in cuts])
    p = d/t[...,None]
    x,y,z = p.transpose(2,0,1)
    u = x + .31*z + .2*y + .053*np.sin(9*y+z) + rng.uniform(-.7,.7)
    v = y - .27*x + .12*z + .08*np.sin(7*x+z) + rng.uniform(-.4,.4)
    bed = z + .23*x - .05*y + .041*np.cos(5*y-3*x)
    wear = .035*np.sin(6*x+3*y+z)*np.sin(11*y+4*z)
    wear += .012*np.sin(13*y-8*x)*np.sin(21*z-7*x)
    wear += .046*np.sin(bed*(21 if number==22 else 12))
    notch = np.exp(-np.abs(u)*13)*.23+np.exp(-np.abs(v)*19)*.115
    return p*(1+wear-notch)[...,None], (u,v,bed)


def material(number, variant, face, res, noise):
    margin = 6
    b,a = np.indices((res,res),dtype='f')
    d = face_grid(face,(a+.5-margin)*2/(res-2*margin)-1,(b+.5-margin)*2/(res-2*margin)-1)
    p,(u,v,bed) = fracture(number,variant,d)
    coords = np.moveaxis(p,-1,0)+7.52
    def f(freq):
        return map_coordinates(noise,coords*freq,order=1,mode='grid-wrap')
    foundation = f(2.3)
    grit = f(8.5)
    flakes = f(23.1)
    coarse = f(77)
    sand = f(160)
    grain = f(318)
    w = .048*grit+.022*flakes+.009*coarse+.004*sand
    split = np.minimum(abs(u+w*.74),abs(v+w*.56)*1.6)
    crack = np.exp(-split*58)+.44*np.exp(-split*14)
    layers = np.sin(bed*24+w*13+foundation*1.6)+.3*flakes+.21*coarse
    lamina = np.exp(-abs(layers+.69)*7)
    rust = np.clip(.12+.55*foundation+.3*grit+.15*sand,0,1)
    quartz = np.clip(1-abs(v-1.3*w-.45)*36,0,1)
    pores = np.clip(-(sand+.7*grain+coarse*.66)-1.1,0,1)
    fleck = np.clip(sand+.72*grain+flakes*.55-1.1,0,1)
    val = 10*foundation+11*grit+9*flakes+12*coarse+11*sand+9*grain
    val += 32*fleck-39*pores-40*crack+46*quartz-21*lamina+10*layers
    val += 9*np.sin(variant*6.88+number*1.14)
    col = val[...,None]+np.array(SITES[number][-1],dtype='f')
    col += rust[...,None]*[19,-3,-21]
    relief = .48*coarse+.45*sand+.25*grain+.7*flakes+1.2*grit+.9*layers
    relief += 2.4*quartz-5*crack-1.5*lamina-1.7*pores+.58*fleck
    rough = 197+12*rust+14*sand+17*pores-16*fleck
    if number in (23,24,25):
        frost = number==24
        # Keep rime on the ledges and let moss creep around weathered seams.
        m = .65*p[...,2]+.2*grit+.14*flakes+.11*coarse+.06*grain+.32*foundation
        m += .06*sand + (-.18 if frost else .21)*crack
        cover = np.clip((m-{23:.97,24:.68,25:.36}[number])*6,0,1)
        tint = {23:[166,161,124],24:[209,215,222],25:[79,87,42]}[number]
        stain = tint+((7 if frost else 18)*(grit+.65*sand+.75*grain))[...,None]
        col += (stain-col)*cover[...,None]
        relief += 2.7*cover+.63*grain*cover
        rough += cover*(14 if number==25 else -19)
    dy,dx = np.gradient(gaussian_filter(relief,.62))
    # DirectX tangent normal. UV v and raster rows increase down the atlas.
    normal = unit(np.stack((-dx*.39,-dy*.39,np.ones_like(dx)),axis=-1))
    ao = 240-57*crack-18*lamina-22*pores+10*(relief-gaussian_filter(relief,4))
    orm = np.stack((ao,rough,np.zeros_like(ao)),axis=-1)
    return [x.round().clip(0,255).astype('u1') for x in (col,(normal+1)*127.5,orm)]


def layout(n):
    k,res = ((8,128) if n==21 else (8,256) if n==22 else (2,512))
    return k,res


def bake(n, folder):
    k,res = layout(n)
    dest = folder/'Textures'
    dest.mkdir(parents=True,exist_ok=True)
    noise = np.random.default_rng(874+n).standard_normal((80,80,80),dtype='f')
    # Two large stones use 12 charts in a 4x4 grid, eight chips 48 in 8x8.
    tiles = 4 if k==2 else k
    atlas = [np.zeros((res*tiles,res*tiles,3),dtype='u1') for _ in range(3)]
    for j in range(k):
        for f in range(6):
            y,x = divmod(j*6+f,tiles)
            for target,data in zip(atlas,material(n,j,f,res,noise)):
                target[y*res:(y+1)*res,x*res:(x+1)*res] = data
    for target,kind in zip(atlas,('BaseColor','Normal','ORM')):
        used = target.shape[0]*3//4
        target[used:] = target[used-1:used]
        Image.fromarray(target).save(dest/f'T_N{n}_{kind}.png',compress_level=2)
    return (dest/f'T_N{n}_BaseColor.png').read_bytes()


def stones(n):
    rng = np.random.default_rng(537754+n)
    _,width,depth,height,count,_ = SITES[n]
    u = rng.uniform
    for i in range(count):
        if n==21:
            r = .102*(.27+.73*(1-i/count)**2)
            center = (u(-.77,.77),u(-.26,.26),-.006)
            size = (r,r*u(.35,.82),r*u(.4,.87))
            angles = [u(-18,18),u(-12,12),u(-170,170)]
            sub = 3 if i<8 else 2
        elif n==22:
            r = .45*(.20+.80*(1-i/count)**2)
            center = (u(-1.02,1.02),u(-.44,.44),.02)
            size = (r,r*u(.43,.88),r*u(.17,.37))
            angles = [u(4,25),u(9,32),u(-45,45)]
            sub = 6 if i<6 else 3
        else:
            # Dark splinters stand on end; the forest group has a broad low crest.
            r = {23:1.18,24:.79,25:.58}[n]
            if i==0:
                size = (r,r*.87,r*1.28)
                angles = {23:(8,18,-12),24:(-14,35,-12),25:(13,4,12)}[n]
                center = (-width*.106,0,height*.08)
                sub = 19
            elif i==1:
                size = (r*.65,r*.69,r*.87)
                angles = (-18,26,14)
                center = (width*.213,-depth*.064,-height*.02)
                sub = 12
            else:
                r *= u(.11,.42)
                center = (u(-.4,.4)*width,u(-.4,.4)*depth,-r*.12)
                size = (r,r*u(.42,.91),r*u(.34,.95))
                angles = [u(-40,30),u(0,47),u(-70,70)]
                sub = 4
        yield np.array(center),np.array(size),Rotation.from_euler('xyz',angles,degrees=True).as_matrix(),sub


def geometry(n,far):
    positions,uvs,faces = [],[],[]
    k,res = layout(n)
    tiles = 4 if k==2 else k
    for i,(center,radii,rot,sub) in enumerate(stones(n)):
        if far:
            if (n==21 and i>23) or (n==22 and i>15):
                continue
            sub = max(1,sub//2)
        b,a = np.indices((sub+1,sub+1))
        for f in range(6):
            xyz = face_grid(f,a*2./sub-1,b*2./sub-1)
            point,_ = fracture(n,i%k,xyz)
            base = sum(map(len,positions))
            positions.append((point.reshape(-1,3)*radii)@rot.T+center)
            y,x = divmod((i%k)*6+f,tiles)
            uv = np.stack((a,b),axis=-1).reshape(-1,2)/sub
            uvs.append(((uv*(1-12/res)+6/res)+[x,y])/tiles)
            start = (a[:-1,:-1]+b[:-1,:-1]*(sub+1)+base).ravel()
            faces.extend([start[:,None]+delta for delta in ([0,1,sub+1],[sub+1,1,sub+2])])
    pos = np.concatenate(positions)
    uv = np.concatenate(uvs)
    idx = np.concatenate(faces)
    return pos,uv,idx


def encode(name, pos, uv, idx, rgb):
    pos = gltf(pos)
    a,b,c = pos[idx].transpose(1,0,2)
    raw = np.cross(b-a,c-a)
    assert np.linalg.norm(raw,axis=1).min() > 1.e-10
    # Average across UV islands, retaining some angularity along cleavage.
    normal = np.zeros_like(pos)
    for j in idx.T:
        np.add.at(normal,j,raw)
    _,mapping = np.unique(pos.round(6),axis=0,return_inverse=True)
    smooth = np.zeros_like(pos)
    np.add.at(smooth,mapping,normal)
    normal = unit(unit(normal)*.32+unit(smooth[mapping])*.68)
    tangent = tangent_frame(pos,uv,normal,idx,[])
    assert np.allclose(np.linalg.norm(normal,axis=-1),1)
    data,views,acc = bytearray(),[],[]
    def view(blob):
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=len(blob)))
        data.extend(blob)
        data.extend(bytes(-len(data)%4))
        return len(views)-1

    def accessor(arr):
        scalar = arr.ndim==1
        values = np.asarray(arr,dtype='<u2' if scalar else '<f4')
        assert np.isfinite(values).all() and len(pos)<65535
        number = view(values.tobytes())
        views[number]['target'] = 34963 if scalar else 34962
        acc.append(dict(bufferView=number,count=len(values),componentType=5123 if scalar else 5126,
                        type='SCALAR' if scalar else f'VEC{arr.shape[1]}',
                        min=np.atleast_1d(values.min(0)).tolist(),max=np.atleast_1d(values.max(0)).tolist()))
        return len(acc)-1

    attrs = dict(POSITION=accessor(pos),NORMAL=accessor(normal),TANGENT=accessor(tangent),
                 TEXCOORD_0=accessor(uv))
    prim = dict(attributes=attrs,indices=accessor(idx.ravel()),material=0)
    pbr = dict(metallicFactor=0.,roughnessFactor=.81,baseColorTexture=dict(index=0))
    doc = dict(asset=dict(version='2.0',generator='Ridge Ride Alpine Talus'),scene=0,
               scenes=[dict(nodes=[0])],nodes=[dict(name=name,mesh=0)],
               meshes=[dict(name=name,primitives=[prim])],
               materials=[dict(name='M_'+name[:3],pbrMetallicRoughness=pbr)],
               images=[dict(name='T_'+name[:3]+'_BaseColor',mimeType='image/png',bufferView=view(rgb))],
               textures=[dict(source=0)],bufferViews=views,accessors=acc,buffers=[dict(byteLength=len(data))])
    header = json.dumps(doc,separators=(',',':')).encode()
    header += b' '*(-len(header)%4)
    return (struct.pack('<4sIII4s',b'glTF',2,len(header)+len(data)+28,len(header),b'JSON')+header+
            struct.pack('<I4s',len(data),b'BIN')+data)


def build(n, reuse=False):
    title,width,depth,height,count,_ = SITES[n]
    key = f'N{n}'
    folder = Path('Assets/Environment/Work')/key/'V01'
    target = folder/'Export'
    target.mkdir(parents=True,exist_ok=True)
    rgb = (folder/'Textures'/f'T_{key}_BaseColor.png').read_bytes() if reuse else bake(n, folder)
    tri = []
    for far in (False,True):
        pos,uv,idx = geometry(n,far)
        if not far:
            centre = (pos.min(0)+pos.max(0))*.5
            centre[2] = 0
            scale = np.array([width,depth,height]) / [*np.ptp(pos[:,:2],axis=0),pos[:,2].max()]
        pos = (pos-centre)*scale
        name = key+('_LOD1' if far else '')
        blob = encode(name,pos,uv,idx,rgb)
        assert np.all((uv>=0)&(uv<=1))
        assert len(blob) == struct.unpack_from('<I',blob,8)[0]
        (target/(name+'.glb')).write_bytes(blob)
        if not far:
            low = pos[:,2].min()
        print(name,len(idx),pos.min(0).round(3),pos.max(0).round(3))
        tri.append(len(idx))
    assert tri[0]>tri[1]
    (folder.parent/'README.md').write_text(
        f'# {key} · {title}\n\n'
        f'Alpes N 组，V01。原点在坡面中央，长轴 X，与坡面法线对齐。'
        f'占地 {width:g} × {depth:g} 米，露出约 {height:g} 米，埋入 {-low:.3f} 米。仅作环境装饰。\n\n'
        f'原创程序网格由 {count} 块岩石组成。倾斜节理面、层理和切口控制几何轮廓，'
        f'同一组空间采样产生铁锈斑、晶屑、石英脉与裂隙，使用固定随机种子。\n\n'
        f'在工程根目录使用装有 NumPy、SciPy、Pillow 的 Python 执行 '
        f'`python Scripts/Assets/Environment/Alpes/talus_variants.py {key}`。\n\n'
        f'[近景 {tri[0]} 面](V01/Export/{key}.glb) · [远景 {tri[1]} 面](V01/Export/{key}_LOD1.glb)'
        f' · [Blender 近景预览](V01/Review/{key}.png)\n\n'
        f'两个 GLB 使用米制 Y 向上，单材质，嵌入同一 sRGB 底色。UE 目标目录为 '
        f'`/Game/RidgeRide/Environment/Field/{key}`。由地图脚本另接 '
        f'[DirectX 法线](V01/Textures/T_{key}_Normal.png) 与 '
        f'[遮蔽度、粗糙度、金属度](V01/Textures/T_{key}_ORM.png)。'
        f'实机接入检查见[地图说明](../../../../Docs/Maps/Alpes/Alpes.md)。\n',encoding='utf8')


if __name__=='__main__':
    args = [int(a[1:]) for a in sys.argv[1:] if a.startswith('N')]
    for number in args or SITES:
        build(number,'--reuse-textures' in sys.argv)
