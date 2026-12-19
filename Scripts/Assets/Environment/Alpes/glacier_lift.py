"""Static glacier gondola and trestle. Metres, +Y up, +X line direction.

Align tower sockets at (0, 14, +/-2.8). The cabin origin lies on the cable.
Turn the hanger 180 degrees around Y on the negative Z side of the tower.
Run from project root.
"""
from io import BytesIO
import json
import struct
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import zoom
from hamlet_street import Street, ROOT, encode
from mesh import tangent_frame

ZINC, STEEL, RUBBER, TRIM, RED, PAINT, CEMENT, ALLOY, BLUE, GLASS, VENT, DARK, \
    GUIDE, WHITE, OXIDE, SILL = range(16)
SOCKETS = ((0.,14.,-2.8),(0.,14.,2.8))


def atlas():
    rng=np.random.default_rng(2017)
    n=256
    y,x=np.indices((n,n),dtype='f')/n
    texture=np.empty((4*n,4*n,3),dtype='f')
    def noise(x,y):
        return zoom(rng.standard_normal((y,x)),(n/y,n/x),order=1)
    colours=[(143,150,153),(85,97,105),(38,40,40),(61,64,65),
             (153,25,36),(185,35,48),(152,151,142),(195,197,195),
             (46,60,73),(35,49,66),(38,47,51),(37,40,42),
             (208,137,46),(215,219,218),(109,77,56),(97,16,24)]
    for i,base in enumerate(colours):
        flecks=noise(91,91)
        scratch=noise(156,8)
        tone=noise(n,n)*3
        pigment=np.zeros((n,n,3))
        if i==CEMENT:
            tone+=14*flecks+11*noise(13,13)+8*scratch-42*y**4
        elif i in (GLASS,BLUE):
            # Dark cabin glass reflecting a desaturated snow ridge.
            hill=.42+np.cos(7*x)*.048+np.cos(29*x)*.034+noise(75,1)*.012
            if i==BLUE:
                hill=.38+np.cos(4*x)*.042+np.sin(13*x)*.032+noise(58,1)*.012
            tone+=np.where(y<hill,37-23*y,np.where(y<hill+noise(13,1)*.024+.047,43,-7))
            tone+=12*np.cos(12*x+y*2)-28*np.exp(-13*y)
            tone+=(11 if i==BLUE else 37)*np.exp(-np.square((x+.19*y-.39)*16))
            tone-=22*np.exp(-np.minimum(x,1-x)*27)
        elif i==VENT:
            tone+=np.where((y*11)%1<.42,-18,32)
        elif i in (PAINT,RED,SILL):
            tone+=31*np.exp(-np.square((y-.086)*16))-19*np.exp(-15*(1-y))
            tone+=5*noise(7,4)
        else:
            rust=np.clip(noise(16,5)+scratch*.54+flecks*.31-1.51,0,1)
            pigment=rust[:,:,None]*[-19,-47,-62]
            tone+=noise(14,25)*4+flecks*6+scratch*5-12*np.exp(-16*y)
        r,c=i//4*n,i%4*n
        texture[r:r+n,c:c+n]=base+tone[:,:,None]+pigment
    return encode(texture)


class Lift(Street):
    def tower(self):
        b,t=self.box,self.tube
        def mast(lo,hi,r,s,mat,n=12):
            t((0,lo,0),(0,hi,0),r,mat,n,s,True)

        b(0,-.581,0,2.131,2.838,2.091,CEMENT)
        b(0,.852,0,1.921,.163,1.931,CEMENT)
        mast(.922,1.031,.926,.926,STEEL)
        mast(1.028,6.881,.699,.554,ZINC)
        mast(6.873,13.041,.556,.404,ZINC)
        for y,r in [(1.103,.752),(6.877,.619),(11.023,.516)]:
            mast(y-.067,y+.067,r,r,STEEL)
        for a in np.arange(10)*np.pi/5:
            x,z=.774*np.cos(a),.774*np.sin(a)
            t((x,1.028,z),(x,1.154,z),.049,ALLOY,6,cap=True)
        # Heel-braced box truss underneath both wheel assemblies.
        b(0,12.726,0,.934,.548,5.692,ZINC)
        b(0,12.473,0,1.002,.108,5.774,STEEL)
        b(0,13.008,0,1.139,.126,5.673,ALLOY)
        for s in [-1,1]:
            b(0,11.784,s*1.433,.459,.312,2.238,STEEL,rake=s*.682)
            b(0,12.128,s*1.268,.333,.736,.19,ZINC)
            for x in [-.433,.433]:
                b(x,12.724,1.442*s,.123,.584,.137,STEEL)
                b(x,12.724,2.528*s,.123,.584,.137,STEEL)

        # A service ladder is offset from the tapered body on welded stand-offs.
        for y in [1.443,4.15,6.955,9.76,12.346]:
            b(-.609,y,0,.582,.074,.59,STEEL)
        for z in [-.247,.247]:
            b(-.896,7.578,z,.081,12.672,.066,ZINC)
        for y in np.arange(1.375,12.995,.353):
            b(-.895,y,0,.065,.063,.464,ALLOY)
        # Rear walkway, climbing gap and safety rails.
        for s in [-1,1]:
            b(-.767,13.021,s*1.248,.569,.117,1.885,STEEL)
            for z in [.351,1.232,2.146]:
                b(-1.021,13.543,z*s,.054,1.012,.056,ZINC)
            for y in [13.534,14.01]:
                b(-1.021,y,s*1.236,.063,.061,1.86,ZINC)
        b(0,13.716,0,.251,1.501,.254,STEEL)
        b(0,14.476,0,.223,.164,3.839,ZINC)
        for s in [-1,1]:
            b(0,14.074,s*.808,.136,.167,1.459,STEEL,rake=s*.487)

        for _,height,z in SOCKETS:
            sign=np.sign(z)
            # Seven support sheaves per side. The top edge of the centre pulley
            # is at the socket, including the polygonal rim's apothem.
            wheel_y=height-.259*np.cos(np.pi/14)
            b(0,13.232,z-sign*.094,2.176,.329,.313,STEEL)
            for x in [-1.287,1.287]:
                b(x,13.416,z-sign*.163,1.832,.237,.117,ZINC)
            for x in np.arange(-3,4)*.619:
                b(x,13.593,z-sign*.146,.183,.427,.106,STEEL)
                t((x,wheel_y,z-.076),(x,wheel_y,z+.076),.259,RUBBER,14,cap=True)
                t((x,wheel_y,z-.107),(x,wheel_y,z+.107),.195,ZINC,10,cap=True)
                t((x,wheel_y,z-.198),(x,wheel_y,z+.198),.073,STEEL,8,cap=True)
            for x in [-2.127,2.127]:
                b(x,13.417,z-.165*sign,.191,.268,.154,GUIDE)

    def cabin(self):
        b,t=self.box,self.tube

        def shell(y0,y1,w0,d0,w1,d1,mat,cap=False):
            def ring(w,d,y):
                a=w*.5
                c=d*.5
                k=min(.306,.31*c)
                return np.array([(-a+k,y,c),(a-k,y,c),(a,y,c-k),(a,y,-c+k),
                                 (a-k,y,-c),(-a+k,y,-c),(-a,y,-c+k),(-a,y,c-k)])
            lower,upper=ring(w0,d0,y0),ring(w1,d1,y1)
            for i in range(8):
                j=(i+1)%8
                material=BLUE if mat==GLASS and i%2 else mat
                self.face([lower[i],lower[j],upper[j],upper[i]],material)
            if cap:
                uv=np.array([(.15,1),(.85,1),(1,.85),(1,.15),(.85,0),(.15,0),(0,.15),(0,.85)])
                self.face(lower[::-1],mat,uv=uv[::-1])
                self.face(upper,mat,uv=uv)
            return lower,upper

        shell(-4.198,-4.099,1.978,1.524,2.173,1.701,DARK,True)
        shell(-4.1,-3.936,2.171,1.697,2.527,2.043,SILL)
        shell(-3.936,-3.594,2.527,2.043,2.702,2.186,RED)
        shell(-3.594,-3.498,2.702,2.186,2.712,2.201,PAINT)
        shell(-3.498,-3.451,2.712,2.201,2.698,2.191,WHITE)
        shell(-3.451,-3.369,2.698,2.191,2.697,2.184,RUBBER)
        floor,head=shell(-3.369,-2.147,2.697,2.184,2.512,2.015,GLASS)
        shell(-2.147,-2.056,2.512,2.015,2.604,2.114,RUBBER)
        shell(-2.056,-1.882,2.604,2.114,2.521,2.029,PAINT)
        shell(-1.882,-1.782,2.521,2.029,2.102,1.68,RED,True)
        for a,c in zip(floor,head):
            t(a,c,.046,DARK,6)
        for s in [-1,1]:
            for x in [-.78,0,.78]:
                t((x,-3.389,s*1.097),(x,-2.138,s*1.012),.037,DARK,6)
                t((x,-4.087,s*.864),(x,-3.448,s*1.112),.023,RUBBER,5)
            # Double door threshold, small upper vents and transverse roof ribs.
            b(0,-4.121,s*.893,1.659,.102,.234,STEEL)
            for x in [-.432,.432]:
                b(x,-1.974,s*1.054,.587,.119,.043,VENT)
            t((s*1.361,-3.378,0),(s*1.263,-2.126,0),.045,DARK,6)
            b(s*.693,-1.718,0,.162,.136,1.666,TRIM)
            b(s*.812,-4.164,0,.091,.127,1.53,RUBBER)
        b(0,-1.624,0,1.814,.179,.364,STEEL)
        b(0,-1.485,0,.62,.186,.442,ZINC)
        # Outboard swan neck clears the sheave carrier. The clamp centre is the origin.
        t((-.419,-1.452,0),(.419,-1.452,0),.135,TRIM,10,cap=True)
        sections=[((0,-1.416,0),(0,-1.11,.419)),((0,-1.127,.401),(0,-.222,.404)),
                  ((0,-.241,.416),(0,-.035,.125)),((0,-.049,.141),(0,0,0))]
        for a,c in sections:
            t(a,c,.112,STEEL,8,cap=True)
        t((-.44,0,0),(.44,0,0),.098,DARK,10,cap=True)
        for s in [-1,1]:
            b(s*.275,.015,.02,.104,.223,.249,ZINC)
            b(s*.439,.023,.013,.124,.135,.189,GUIDE)


def export(code):
    m=Lift(False)
    if code=='J10':
        m.tower()
    else:
        m.cabin()
    image_data=atlas()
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
    pbr = dict(baseColorTexture=dict(index=0),roughnessFactor=.44,metallicFactor=.31)
    prim = dict(attributes=dict(POSITION=0,NORMAL=1,TANGENT=2,TEXCOORD_0=3),indices=4,material=0)
    name = 'SM_'+code
    doc = dict(asset=dict(version='2.0', generator='Ridge Ride Lift'),scene=0,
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
    for code in (sys.argv[1:] or ('J10','J11')):
        if code not in ('J10','J11'):
            raise ValueError(code)
        export(code)
