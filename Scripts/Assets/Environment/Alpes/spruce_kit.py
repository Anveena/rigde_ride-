"""Stand-alone Alpine asset studies. Author limbs in RH Z-up cm, export Y-up metres."""
from pathlib import Path
import json
import struct
from math import sin, cos, pi
from random import Random

import numpy as np
from scipy.spatial.transform import Rotation
from canopy_trees import Part, wood, spray, unit, gltf, UP
from village_houses import House, PINE, BARN, IRON, WALNUT, SLATE, BOARDS, SCHIST, TRIM

BASE = Path('Assets/Environment')
TREES = BASE/'Vegetation'/'SpruceKit'
CABIN = BASE/'Buildings'/'HayLoft'
X, Y, Z = np.eye(3)
ZERO = np.zeros(3)


def extract_texture(asset, folder, name):
    """Reuse project atlases byte-for-byte. Do not re-save the source models."""
    src = next((BASE/'Work'/asset/'V01/Export').glob('SM_*0.glb' if asset=='H03' else 'SM_J04.glb'))
    raw = src.read_bytes()
    size = struct.unpack_from('<I', raw, 12)[0]
    meta = json.loads(raw[20:20+size])
    view = meta['bufferViews'][meta['images'][0]['bufferView']]
    start = 28+size+view.get('byteOffset',0)
    folder.mkdir(exist_ok=True, parents=True)
    (folder/name).write_bytes(raw[start:start+view['byteLength']])


def export(path, meshes, nodes, image, masked):
    """One shared texture per family. The editable GLB uses linked branch meshes."""
    path.parent.mkdir(parents=True,exist_ok=True)
    buf, views, access, shapes = bytearray(), [], [], []
    def add(array, index=False):
        a = np.asarray(array,dtype='<u2' if index else '<f4')
        assert np.isfinite(a).all()
        views.append(dict(buffer=0,byteOffset=len(buf),byteLength=a.nbytes,target=34963 if index else 34962))
        buf.extend(a.tobytes())
        buf.extend(bytes(-len(buf)%4))
        access.append(dict(bufferView=len(views)-1,componentType=5123 if index else 5126,
                           count=len(a),type='SCALAR' if index else 'VEC'+str(a.shape[1]),
                           min=np.atleast_1d(a.min(0)).tolist(),max=np.atleast_1d(a.max(0)).tolist()))
        return len(access)-1
    for name,(p,n,uv,idx) in meshes.items():
        assert len(p)<65536 and idx.min()>=0 and idx.max()<len(p)
        assert np.allclose(np.linalg.norm(n,axis=1),1)
        a,b,c = p[idx].transpose(1,0,2)
        assert np.linalg.norm(np.cross(b-a,c-a),axis=1).min()>1.e-9
        attr = dict(POSITION=add(p), NORMAL=add(n), TEXCOORD_0=add(uv))
        shapes.append(dict(name=name,primitives=[dict(attributes=attr,indices=add(idx.ravel(),True),material=0)]))
    mat = dict(name='M_SpruceKit' if masked else 'M_HayLoft',
               pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),roughnessFactor=.9,metallicFactor=0))
    if masked:
        mat.update(doubleSided=True,alphaMode='MASK',alphaCutoff=.49)
    doc = dict(asset=dict(version='2.0'),scene=0,scenes=[dict(nodes=[0])],nodes=nodes,
               meshes=shapes,images=[dict(uri='../Textures/'+image)],textures=[dict(source=0)],
               materials=[mat],accessors=access,bufferViews=views,buffers=[dict(byteLength=len(buf))])
    js=json.dumps(doc,separators=(',',':')).encode()
    js+=b' '*(-len(js)%4)
    path.write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(js)+len(buf),len(js),b'JSON')+
                     js+struct.pack('<I4s',len(buf),b'BIN')+buf)


def geometry(part):
    p=gltf([v[0] for v in part.verts])/100
    uv=np.array([v[1] for v in part.verts])
    idx=np.array(part.tris)
    a,b,c=p[idx].transpose(1,0,2)
    cross=np.cross(b-a,c-a)
    n=np.zeros_like(p)
    for col in idx.T:
        np.add.at(n,col,cross)
    for i,j in part.seams:
        n[i]=n[j]=n[i]+n[j]
    n=unit(n)
    leaves=uv[:,0]>.375
    n[leaves]=unit(n[leaves]*.32+unit(p[leaves]*[.33,0,1]+[0,.68,0])*.68)
    return p,n,uv,idx


def stem(lod, length):
    # A common taper and buttress for the living trees. Short shafts reuse
    # the same cross-sections up to the break, followed by a splintered cap.
    f=Part('SpruceKit','Tree')
    sizes=[(-48,26),(0,24),(25,21),(130,18),(390,16),(740,13),(1050,10),(1340,6),(1560,1.1)]
    r=np.interp(length,*zip(*sizes))
    pts=[(h,w) for h,w in sizes if h<length and (not lod or h not in (25,390,1340))]+[(length,r)]
    sides=6 if lod else 12
    wood(f,[UP*h for h,_ in pts],[s for _,s in pts],sides)
    if length<700:
        f.cap([v[0] for v in f.verts[:sides]],-48*Z,flip=True,scale=.14,uv=(.18,.58))
    if length<1500:
        end=[v[0] for v in f.verts[-sides-1:-1]]
        f.cap(end,UP*length,scale=.11,uv=(.18,.5))
        for i in range(5):
            d=(X*cos(i*2.4)+Y*sin(i*2.4))*.6*r
            wood(f,[d+Z*(length-6),d*1.3+Z*(length+5+i*4)],[r*.26,.2],3)
    if not lod:
        for i in range(7):
            d=X*cos(i*2.4)+Y*sin(i*2.4)
            wood(f,[Z*42+d*9,Z*10+d*23,d*42-Z*3,d*(63+i*4)-Z*18],[8,10,6,1],5,.99,.78)
    return geometry(f)


def limb(kind,lod):
    # Pivot at the trunk centreline. Positive X points towards the tip.
    f=Part('SpruceKit','Tree')
    if kind=='Stub':
        wood(f,[ZERO,X*41-Z*7,X*73+Y*8-Z*2],[4.4,2.7,.45],4)
        if not lod:
            wood(f,[X*41-Z*7,X*58-Y*12+Z*15],[1.7,.2],3)
        return geometry(f)
    reach,rise,sag,spread,tile = {
        'Skirt':(258,-55,-36,59,2), 'Fan':(217,-23,-17,55,0),
        'Fork':(187,12,-12,51,3), 'Leader':(155,66,-10,38,1)
    }[kind]
    step=X*reach+Z*rise
    bow=Z*sag+Y*(11 if kind=='Fork' else -7)
    mid=step*.43+bow*.95
    if not lod:
        wood(f,[ZERO,mid,step*.92+bow*.25],[4.1,2.4,.45],3,.85,.28)
    spray(f,ZERO,step,Y*spread*(1.18 if lod else 1),bow,tile,2 if lod else 3,Z*31)
    for sign in [-1,1]:
        start=mid if kind=='Fork' else step*.12+bow*.32
        end=step*(.77 if kind=='Fork' else .91)+Y*sign*spread*(1.06 if kind=='Fork' else .44)
        wing=Z*(-.66*spread)+Y*sign*.39*spread
        if kind=='Fork' and not lod:
            wood(f,[mid,end],[2.2,.6],3,.81,.31)
        spray(f,start,end-start,wing,bow*.74,(tile+sign)%4,1 if lod else 2,Y*21)
        if not lod and kind!='Leader':
            # Short pendulous shoots break the flat edge of the bough.
            for j in range(2):
                t=.32+j*.29+.07*sign
                p=step*t+bow*sin(t*pi)
                v=X*(reach*.28)+sign*Y*(spread*1.12)-Z*spread*(1.26-.43*j)
                spray(f,p,v,(X*.37+Y*sign*.13)*spread,Y*sign*9,(tile+j)%4,1,X*9)
    return geometry(f)


def recipe(style, lod):
    rng=Random(691+list(STYLES).index(style))
    u=rng.uniform
    length=STYLES[style]
    fallen=style.startswith('Fall')
    # Rotate the trunk and all the sockets as one assembly for windthrow.
    base=Rotation.from_euler('y',90 if fallen else 0,degrees=True)
    foot=np.array([-length/2,0,18]) if fallen else ZERO
    yield 'Stem'+str(length),foot,base,np.ones(3)
    count=14 if fallen else 26 if style=='Snag' else 84
    for i in range(count):
        t=i/(count-1)
        angle=(i*137.508+u(-17,17))%360
        h=length*(.19+.77*t) if length<1500 else 348+1162*t
        h+=u(-6,6)
        pitch=u(-12,10)
        roll=u(-18,18)
        length_scale=u(.77,1.19)
        if fallen:
            kind='Stub' if style=='FallBare' or i%4 else 'Fork'
            angle=rng.choice([82,106,256,281])+u(-7,7)
            length_scale*=.47 if kind=='Fork' else .66
        elif style=='Snag':
            kind='Stub' if i<19 or i%3 else 'Skirt'
            length_scale*=.56
        else:
            wind=cos(np.deg2rad(angle))
            low={'Edge':496,'Shade':819,'Flag':550}[style]
            if h<low or (style=='Flag' and wind<-.32):
                if i%3 or lod: continue
                kind='Stub'
                length_scale*=.6
            else:
                kind='Leader' if t>.88 or (t>.74 and i%3==0) else 'Skirt' if t<.42 else 'Fork' if i%3==0 else 'Fan'
                length_scale*=1.14-.83*t**2.4
                pitch+=23*t**4
                if style=='Flag':
                    length_scale*=.89+.49*wind
                    pitch-=10
                if style=='Shade':
                    length_scale*=.85
                    pitch+=10
        if lod and i%2 and i!=count-1: continue
        scale=np.array([length_scale,length_scale**.62*(1.31 if lod else 1),length_scale**.52])
        rot=base*Rotation.from_euler('ZYX',[angle,-pitch,roll],degrees=True)
        yield kind,foot+base.apply(Z*h),rot,scale


STYLES={'Edge':1560,'Shade':1560,'Flag':1560,'Snag':835,'FallBare':465,'FallFork':635}

def trees():
    texture='T_SpruceKit.png'
    extract_texture('H03',TREES/'Textures',texture)
    basis=gltf(np.eye(3)).T
    for lod in [0,1]:
        library={f'Stem{h}':stem(lod,h) for h in sorted(set(STYLES.values()))}
        library.update({k:limb(k,lod) for k in ['Fan','Skirt','Leader','Fork','Stub']})
        for style in STYLES:
            name=f'SM_Spruce{style}_LOD{lod}'
            nodes=[]
            rows=[]
            offset=0
            for i,(kind,pos,rot,s) in enumerate(recipe(style,lod)):
                p,n,uv,idx=library[kind]
                mat=basis@rot.as_matrix()@basis.T
                scale=s[[0,2,1]]
                xyz=gltf(pos)/100
                rows.append(((p*scale)@mat.T+xyz, unit((n/scale)@mat.T),uv,idx+offset))
                offset+=len(p)
                if i==0:
                    origin,frame=xyz,mat
                else:
                    xyz=frame.T@(xyz-origin)
                    mat=frame.T@mat
                nodes.append(dict(name=f'{kind}_{i:02}',mesh=list(library).index(kind),
                                  translation=xyz.tolist(),rotation=Rotation.from_matrix(mat).as_quat().tolist(),
                                  scale=scale.tolist()))
            if lod==0:
                # Shared limb data in the modelling file. Every pivot stays
                # editable in Blender even when other instances use that mesh.
                nodes[0]['children']=list(range(1,len(nodes)))
                export(TREES/'Source'/f'{style}.glb',library,nodes,texture,True)
            mesh=tuple(np.concatenate(chunk) for chunk in zip(*rows))
            p,n,uv,idx=mesh
            if STYLES[style]==1560:
                assert p[uv[:,0]>.375,1].min()>2.7
            export(TREES/'Export'/(name+'.glb'),{name:mesh},[dict(name=name,mesh=0)],texture,True)
            print(name,len(idx),'tris',len(nodes)-1,'links',p.min(0).round(2),p.max(0).round(2))


def loft():
    texture='T_HayLoft.jpg'
    extract_texture('J04',CABIN/'Textures',texture)
    # Narrow street-front hay barn with a stone base, projecting hoist,
    # open-sided rack and a single low roof over stacked split firewood.
    m=House(True)
    m.width,m.depth,m.eave,m.rise=5.67,6.52,4.85,2.33
    m.shell()
    b=m.box
    z=m.depth/2
    b(0,1.21,z+.065,3.49,2.53,.20,WALNUT,front=BARN)
    for side in [-1,1]:
        b(1.77*side,1.24,z+.18,.16,2.62,.17,TRIM)
        for h in [.44,2.04]:
            b(side*1.49,h,z+.176,.54,.081,.065,IRON)
        b(side*1.02,3.29,z+.073,.88,1.28,.14,PINE,pitch=0,front=BOARDS)
        for h in [2.91,3.73]:
            b(side*1.02,h,z+.165,.93,.094,.088,WALNUT)
        b(side*1.33,3.72,z+.54,.13,.14,1.09,WALNUT,rake=.96)
    b(0,2.54,z+.21,3.95,.15,.28,PINE)
    b(0,4.38,z+.62,3.19,.16,1.26,WALNUT,rake=-.27,cap=SLATE)
    b(0,5.48,z+.74,.17,.19,1.56,PINE)
    b(0,5.26,z+1.44,.15,.34,.17,IRON)
    # Lean-to on the right gable return.
    x=m.width/2
    b(x+.88,2.79,0,1.93,.18,6.66,WALNUT,pitch=-.35,cap=SLATE)
    for a in [-2.95,0,2.95]:
        b(x+1.57,1.12,a,.16,2.82,.16,PINE)
        b(x+.82,2.57,a,1.76,.18,.19,TRIM,pitch=-.35)
        b(x+1.57,.08,a,.31,.68,.30,SCHIST)
    for j in range(9):
        for k in range(5):
            b(x+.19+k*.242,.085+j*.17,2.38,.227,.17,1.04+.24*sin(j*17+k),
              WALNUT if (k+j)%3 else PINE,front=PINE if (k+j)%2 else TRIM)
    for side in [1,2,3]:
        m.wall=side
        for u in [-1.46,1.46]:
            m.window(u,3.09,m.depth/2 if side==2 else m.width/2,.72,.97,shutters=True)
    name='SM_HayLoft'
    mesh=tuple(map(np.asarray,(m.pos,m.norm,m.tex,m.tris)))
    export(CABIN/'Export'/(name+'.glb'),{name:mesh},[dict(name=name,mesh=0)],texture,False)
    print(name,len(mesh[3]),'tris',mesh[0].min(0),mesh[0].max(0))


if __name__=='__main__':
    trees()
    loft()
