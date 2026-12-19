"""Alpes roadside hamlet. Y-up metres, +Z street side. Run from project root."""
from io import BytesIO
import json
import struct
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import zoom
from mesh import tangent_frame, unit
from village_houses import (House, atlas, ROOT, N, STONE, LIME, BOARDS, SLATE,
                            WALNUT, PINE, SHUTTER, COPPER, GLASS, CURTAIN,
                            DOOR, BARN, DECK, SCHIST, TRIM, IRON)


def encode(rgb):
    buf = BytesIO()
    Image.fromarray(rgb.clip(0,255).astype('uint8')).save(buf,format='JPEG',quality=93,subsampling=0)
    return buf.getvalue()


def masonry():
    """Weathered larch, silver grey limestone, cut slates and reflections."""
    rgb = np.asarray(Image.open(BytesIO(atlas(True)))).astype('f')
    rng = np.random.default_rng(87)
    y,x = np.mgrid[0:N,0:N]/N
    for k, base in [(STONE,[183,178,169]), (SCHIST,[164,157,150]), (BOARDS,[136,114,90]),
                    (SLATE,[67,82,99]), (SHUTTER,[90,71,57]), (PINE,[120,90,69]),
                    (WALNUT,[73,58,47]), (TRIM,[160,135,105]), (LIME,[213,212,200])]:
        block=rgb[k//4*N:(k//4+1)*N,k%4*N:(k%4+1)*N]
        block+=np.asarray(base)-block.mean((0,1))
        if k in (BOARDS, PINE, WALNUT):
            bleaching=zoom(rng.normal(0,1,(5,96)),(N/5,N/96),order=1)
            block+=(bleaching*8-16*np.exp(-8*y))[:,:,None]
    for k in (GLASS, CURTAIN):
        tile=rgb[k//4*N:(k//4+1)*N,k%4*N:(k%4+1)*N]
        ridge=.42+.055*np.sin(x*8.2)+.033*np.cos(x*23)+.021*np.cos(x*39)+rng.normal(0,.01,x.shape)
        reflected=np.where(y<ridge, 45, np.where(y<ridge+.087,19,-7))
        tone=(reflected+7*np.cos(32*x)-22*y)[:,:,None]
        tile[:]=np.where((tile[:,:,2]>tile[:,:,0]-1)[:,:,None],tile+tone,tile)
    return encode(rgb)


class Chalet(House):
    def build(self):
        b=self.box
        # Recessed side wing and full-height stone chimney change the skyline.
        b(-1.8,.05,0,6.48,5.7,7.98,STONE)
        b(-1.8,4.20,0,6.44,2.70,7.93,BOARDS)
        b(-1.8,2.895,0,6.71,.207,8.072,WALNUT)
        b(-1.8,.183,0,6.58,.372,8.084,SCHIST)
        for x in [-4.99,1.39]:
            for z in [-3.946,3.946]:
                b(x,4.17,z,.219,2.77,.212,PINE)
        # Offset ridge, deeper at the terrace. Fascia beams conceal the raw tile ends.
        for facing in [0,2]:
            self.wall=facing
            s=1 if facing==0 else -1
            p=[(-5.02*s,5.55,3.965),(1.42*s,5.55,3.965),(-2.12*s,7.39,3.965)]
            self.face(p[::s],BOARDS,uv=np.array([(0,1),(1,1),(.45 if s==1 else .55,0)]))
            b(-1.8*s,5.536,3.989,6.68,.197,.213,WALNUT)
            for x in [-3.22,-2.12,-1.02]:
                h=(1.84-abs(x+2.12)*(.634 if x<-2.12 else .52))*.88
                b(x*s,5.57+h/2,4.018,.135,h,.173,TRIM)
        self.wall=0
        for end in [-5.62,2.053]:
            slope=1.84/(2.90 if end<0 else -3.54)
            x=(end-2.12)*.5
            y=7.39+(x+2.12)*slope
            span=abs(end+2.12)
            b(x,y,.342,span,.234,9.843,WALNUT,pitch=slope,cap=SLATE)
            for z in [5.251,-4.57]:
                b(x,y-.031,z,span+.038,.288,.104,TRIM,pitch=slope)
            b(end,7.315+(end+2.12)*slope,.342,.141,.169,9.91,IRON)
            for z in np.linspace(-4.33,5.037,12):
                x=end+np.sign(slope)*.384
                b(x,7.184+(x+2.12)*slope,z,.809,.199,.141,PINE,pitch=slope)
        b(-2.12,7.491,.34,.278,.161,10.002,IRON)
        b(-4.217,5.602,-1.781,.872,4.402,1.148,SCHIST)
        b(-4.217,7.81,-1.781,1.014,.133,1.262,IRON)
        b(-4.217,7.978,-1.781,.718,.238,1.003,IRON)
        b(-4.217,8.116,-1.781,.952,.084,1.203,SLATE)

        # Garage with visible overhead door tracks and clerestory lights.
        b(3.211,.144,.365,3.774,5.888,6.974,SCHIST)
        b(3.277,3.166,.366,3.575,.27,6.91,BOARDS)
        # Wedge fills the space under the single-pitch annex roof.
        for f in [0,2]:
            self.wall=f
            s=1 if f==0 else -1
            row=[(1.40*s,3.06,3.486+.365*s),(5.098*s,3.06,3.486+.365*s),
                 (5.098*s,3.216,3.486+.365*s),(1.40*s,4.237,3.486+.365*s)]
            self.face(row[::s],BOARDS)
        self.wall=0
        b(3.499,3.672,.419,4.23,.174,8.054,PINE,pitch=-.276,cap=SLATE)
        b(3.499,3.606,4.441,4.235,.239,.099,TRIM,pitch=-.276)
        b(5.602,3.04,.419,.153,.17,8.141,IRON)
        b(5.203,1.461,3.691,.115,3.042,.119,IRON)
        b(5.371,2.969,3.691,.411,.115,.119,IRON,pitch=.38)
        b(3.217,1.279,3.901,3.081,2.559,.16,WALNUT,front=BARN)
        for dx in [-1.553,1.553]:
            b(3.217+dx,1.328,3.982,.118,2.646,.247,IRON)
        for h in [.107,.659,1.213,1.765,2.338,2.602]:
            b(3.217,h,3.994,3.104,.067,.086,IRON)
        for x in [2.239,3.217,4.195]:
            b(x,2.044,4.012,.745,.313,.091,IRON,front=GLASS)
        b(3.217,.566,4.093,.436,.041,.114,IRON)

        # Street terrace carried by paired posts and mortised knee braces.
        self.entrance(-3.848,4.002)
        b(-.673,1.595,4.023,2.958,1.728,.182,IRON,front=CURTAIN)
        b(-.673,.686,4.094,3.178,.093,.288,SCHIST)
        b(-.681,1.563,4.141,.081,1.738,.096,IRON)
        b(-1.804,2.831,4.52,6.493,.204,1.253,PINE,cap=DECK)
        for x in [-4.779,-2.547,1.112]:
            b(x,1.129,4.921,.181,3.331,.203,WALNUT)
            b(x,.197,4.92,.301,.812,.32,SCHIST)
            b(x,2.539,4.51,.18,.181,.843,PINE,rake=-.487)
        for x in [-3.844,-2.383,-.93,.55]:
            b(x,4.058,4.017,1.333,2.214,.153,IRON,front=GLASS if x< -1 else CURTAIN)
        for x in [-4.683,-3.133,-1.654,-.177,1.335]:
            b(x,4.215,4.087,.111,2.515,.164,PINE)
        for x in [-4.864,1.207]:
            self.box(x,4.066,4.102,.347,2.211,.084,SHUTTER)
        for y in [3.071,3.422,3.68,3.96]:
            b(-1.79,y,5.035,6.331,.067 if y<3.9 else .113,.098,IRON if y<3.9 else PINE)
            for x in [-4.906,1.316]:
                b(x,y,4.544,.091,.072,1.092,IRON)
        for x in np.linspace(-4.903,1.322,7):
            b(x,3.415,5.028,.096,1.123,.101,WALNUT)
        for x in np.linspace(-4.74,-3.762,8):
            b(x,4.151,4.739,.061,2.439,.123,TRIM)

        self.wall=1
        for x in [-1.467,.936]:
            b(x,1.775,5.128,1.415,.673,.182,IRON,front=GLASS)
        self.wall=2
        for x in [-.047,1.842,3.836]:
            self.window(x,1.041,3.98,1.212,1.291)
            self.window(x,3.312,3.951,1.173,1.672,drapes=x>1.)
        b(-3.111,1.717,3.146,1.631,1.224,.182,IRON,front=CURTAIN)
        self.wall=3
        for x in [-2.243,.176,2.531]:
            self.window(x,.948,5.032,1.165,1.46,shutters=True)
            self.window(x,3.369,5.021,1.135,1.541,shutters=True,drapes=x<2)
        self.wall=0


OAK, ASH, BARK, PALE, STEEL, VERDIGRIS, BRASS, LIGHT, IVY, SAGE, LIMELEAF, BLOOM, \
    LILAC, POLLEN, EARTH, FROST = range(16)


def details():
    rng=np.random.default_rng(206)
    size=256
    rgb=np.empty((size*4,size*4,3),dtype=np.float32)
    y,x=np.mgrid[0:size,0:size]/size
    for k,col in enumerate([(121,87,52),(150,113,76),(76,57,34),(170,144,109),
                            (48,55,59),(56,89,85),(165,127,65),(255,218,152),
                            (45,70,24),(71,103,45),(101,128,41),(209,36,52),
                            (174,77,134),(249,171,38),(62,44,32),(224,221,211)]):
        noise=rng.normal(0,3.5,x.shape)
        if k<4:
            knot=np.hypot(x-.43,(y-.368)*5)
            warp=zoom(rng.normal(0,1,(6,19)),(size/6,size/19),order=1)
            noise+=8*np.sin(105*x+warp+9*np.exp(-7*knot))
            noise+=zoom(rng.normal(0,11,(8,91)),(size/8,size/91),order=1)
            noise-=39*np.exp(-14*knot)
        elif k==LIGHT:
            edge=np.minimum(np.minimum(x,1-x),np.minimum(y,1-y))
            noise-=119*np.exp(-edge*23)+31*y+24*np.cos(44*x)**8
            noise+=65*np.exp(-13*((x-.5)**2+(y-.365)**2))
        elif k in (IVY,SAGE,LIMELEAF):
            noise+=np.where(abs(x-.5)<.019,27,0)+11*np.cos(29*(y+abs(x-.5)*.54))
        else:
            noise+=zoom(rng.normal(0,5,(17,17)),(size/17,size/17),order=1)
        i,j=k//4*size,k%4*size
        rgb[i:i+size,j:j+size]=np.array(col)+noise[:,:,None]
    return encode(rgb)


class Street(House):
    def tube(self, a, b, r, mat, n=6, r2=None, cap=False):
        a,b=np.asarray(a),np.asarray(b)
        v=unit(b-a)
        side=unit(np.cross(v,np.eye(3)[np.argmin(np.abs(v))]))
        angles=np.arange(n)*2*np.pi/n+np.pi/n
        ring=np.cos(angles[:,None])*side+np.sin(angles[:,None])*np.cross(v,side)
        lo,hi=a+r*ring,b+(r2 if r2 is not None else r)*ring
        for i in range(n):
            j=(i+1)%n
            self.face([lo[i],lo[j],hi[j],hi[i]],mat)
        if cap:
            uv=np.column_stack((np.cos(angles),np.sin(angles)))*.47+.5
            self.face(lo[::-1],mat,uv=uv[::-1])
            self.face(hi,mat,uv=uv)

    def leaf(self, rng, root, direction, radius):
        side=unit(np.cross(direction,[0.,0.,1.]))*radius
        tip=root+direction
        mid=root+direction*.41
        spine=mid+np.array([0.,0.,.015])
        mat=int(rng.choice([IVY,SAGE,LIMELEAF]))
        for s in [-1,1]:
            leaf=[root,mid+s*side,tip,spine]
            uv=np.array([(.5,1),(.5+s*.47,.61),(.5,0),(.5,.61)])
            # Split along the central rib to catch light on both sides.
            for i,j in ((0,1),(1,2)):
                for order in ([i,j,3],[3,j,i]):
                    self.face([leaf[k] for k in order],mat,uv=uv[order])

    def blossom(self, p, r, mat):
        self.tube(p+[0,0,-r*.5],p+[0,0,r*.38],r*.56,mat,6,r*1.08,True)
        self.tube(p+[0,0,r*.34],p+[0,0,r*.57],r*.36,POLLEN,5,cap=True)

    def fence(self):
        b=self.box
        rng=np.random.default_rng(617)
        for i,x in enumerate([-1.427,-.042,1.427]):
            h=.923 if i!=1 else .943
            b(x,(h-.28)/2,0,.136,h+.28,.142,OAK if i!=1 else ASH)
            b(x,h,0,.145,.049,.156,PALE,pitch=.114*(-1)**i)
            for y in [.251,.783]:
                self.tube((x,y,.118),(x,y,.145),.017,STEEL,6,cap=True)
        for y in [.251,.783]:
            b(0,y,.093,2.988,.131,.061,ASH if y>.51 else OAK)
        for x,s,w in [(-.737,1,1.295),(.691,-1,1.377)]:
            b(x,.515,.023,w,.116,.074,PALE,pitch=s*.524/w)
        # A trailing runner winds over the lower rail, a shorter one climbs the centre post.
        for i,(count,origin,delta) in enumerate([(20,[-1.36,.012,.131],[.057,.014,.0]),
                                                 (13,[-.086,.031,.137],[.006,.062,.0]),
                                                 (10,[1.392,.014,.129],[-.047,.037,.0])]):
            last=np.array(origin)-[0,.04,0]
            for k in range(count):
                p=origin+np.multiply(delta,k+1)+[.036*np.sin(k),.031*np.cos(k),.04+.014*np.sin(k*2)]
                self.tube(last,p,.0067,BARK,4)
                if abs(p[0])<.095 or abs(p[1]-.251)<.051:
                    self.tube(p,p-[.016,-.018,.124],.005,IVY,4)
                last=p
                d=np.array([rng.uniform(-.118,.118),rng.uniform(.036,.131),rng.uniform(.007,.068)])
                if (i==1 and k>10) or (i==0 and k%3==0): d[1]*=-1
                self.leaf(rng,p,d,.044)
                if k in [4,10,15]:
                    self.blossom(p+d*.72+[0,0,.022],.026,FROST if i==0 else LILAC)

    def lamp(self):
        rng=np.random.default_rng(416)
        def pole(y,z,r,s,m=STEEL,n=10,cap=False):
            self.tube((0,y,0),(0,z,0),r,m,n,s,cap)
        # Fluted plinth, recessed bands, tapering cast mast and bronze collar.
        profile=[(-.30,.17),(.055,.17),(.089,.146),(.136,.146),(.157,.12),
                 (.664,.108),(.718,.136),(.759,.136),(.85,.074),
                 (2.614,.056),(2.656,.082),(2.723,.082),(2.765,.055),
                 (3.468,.046),(3.504,.082),(3.558,.082),(3.645,.175),(3.699,.218)]
        for i,((y,r),(z,s)) in enumerate(zip(profile,profile[1:])):
            pole(y,z,r,s,BRASS if i in [2,6,10,14] else STEEL)
        for a in np.arange(8)*np.pi/4:
            x,z=np.cos(a),np.sin(a)
            self.tube((.117*x,.16,.117*z),(.106*x,.676,.106*z),.012,STEEL,4)
        pole(3.693,3.723,.231,.231,VERDIGRIS,6,True)
        pole(3.718,4.092,.188,.254,LIGHT,6)
        for a in np.arange(6)*np.pi/3+np.pi/6:
            x,z=np.cos(a),np.sin(a)
            self.tube((x*.19,3.701,z*.19),(x*.256,4.099,z*.256),.017,STEEL,5)
        pole(4.092,4.135,.302,.302,STEEL,6,True)
        pole(4.13,4.266,.305,.095,VERDIGRIS,6)
        pole(4.259,4.301,.101,.052,BRASS,8,True)
        pole(4.30,4.347,.052,.061,STEEL,8)
        pole(4.347,4.421,.061,.009,STEEL,8,True)

        # Forged scrolls, three wire hangers and a planted half bowl.
        arm=[(0,2.97),(.134,3.063),(.361,3.102),(.56,3.067),(.649,2.984),
             (.641,2.923),(.579,2.914),(.561,2.949)]
        brace=[(.025,2.724),(.174,2.769),(.368,2.922),(.484,3.077)]
        for path in [arm,brace]:
            for a,b in zip(path,path[1:]):
                self.tube((*a,0),(*b,0),.022,STEEL)
        for i in range(3):
            a=i*2*np.pi/3
            self.tube((.601,2.916,0),(.601+.237*np.cos(a),2.465,.237*np.sin(a)),.008,STEEL,4)
        self.tube((.601,2.291,0),(.601,2.456,0),.127,VERDIGRIS,10,.234,True)
        self.tube((.601,2.446,0),(.601,2.489,0),.242,BRASS,10,cap=True)
        self.tube((.601,2.49,0),(.601,2.577,0),.221,IVY,10,.093,True)
        for i in range(29):
            a=i*2.399
            d=np.array([np.cos(a),0,np.sin(a)])
            p=np.array([.601,2.501,0])+d*.167
            self.leaf(rng,p,d*.158+[.001,rng.uniform(-.159,.146),0],.058)
            if i%2==0:
                flower=p+d*.074+[0,rng.uniform(-.026,.107),0]
                self.tube(p,flower,.0067,SAGE,4)
                self.blossom(flower,.049,BLOOM if i%6 else LILAC)


def export(code):
    m = Chalet(False) if code=='J04' else Street(False)
    if code=='J04':
        m.build()
        image_data = masonry()
    else:
        if code=='J05':
            m.fence()
        else:
            m.lamp()
        image_data = details()
    pos, norm, uv, idx = map(np.array, (m.pos, m.norm, m.tex, m.tris))
    tangents = tangent_frame(pos, uv, norm, idx, [])
    assert np.allclose(np.linalg.norm(norm, axis=1), 1)
    print(code, len(idx), 'triangles', pos.min(0), pos.max(0))
    data = bytearray()
    views, access = [], []

    def pack(buf, **kw):
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=len(buf),**kw))
        data.extend(buf)
        data.extend(bytes(-len(data)%4))
        return len(views)-1

    for i, a in enumerate((pos, norm, tangents, uv, idx.ravel())):
        arr = a.astype('<u2' if i==4 else '<f4')
        assert np.isfinite(arr).all()
        access.append(dict(bufferView=pack(arr.tobytes(),target=34963 if i==4 else 34962),
                           count=len(arr),componentType=5123 if i==4 else 5126,
                           min=np.atleast_1d(arr.min(0)).tolist(),max=np.atleast_1d(arr.max(0)).tolist(),
                           type='SCALAR' if i==4 else f'VEC{arr.shape[1]}'))
    image = dict(name='T_'+code+'_BaseColor',bufferView=pack(image_data),mimeType='image/jpeg')
    pbr = dict(baseColorTexture=dict(index=0),roughnessFactor=.83,metallicFactor=0)
    prim = dict(attributes=dict(POSITION=0,NORMAL=1,TANGENT=2,TEXCOORD_0=3),indices=4,material=0)
    name = 'SM_'+code
    doc = dict(asset=dict(version='2.0', generator='Ridge Ride Hamlet'),scene=0,
               scenes=[dict(nodes=[0])],nodes=[dict(name=name,mesh=0)],
               meshes=[dict(name=name,primitives=[prim])],materials=[dict(name='M_'+code,pbrMetallicRoughness=pbr)],
               textures=[dict(source=0)],images=[image],accessors=access,bufferViews=views,
               buffers=[dict(byteLength=len(data))])
    body=json.dumps(doc,separators=(',',':')).encode()
    body+=b' '*(-len(body)%4)
    out=ROOT/code/'V01'/'Export'
    out.mkdir(exist_ok=True, parents=True)
    (out/(name+'.glb')).write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(body)+len(data),len(body),b'JSON')+
                                   body+struct.pack('<I4s',len(data),b'BIN')+data)


if __name__=='__main__':
    for code in (sys.argv[1:] or ('J04','J05','J06')):
        if code not in ('J04','J05','J06'):
            raise ValueError(code)
        export(code)
