"""Eroded forest verge. Generate from project root, or preview the exported GLB with Blender."""
from math import pi, sin, cos, tau
from pathlib import Path
from random import Random
import sys
import numpy as np

WORK = Path('Assets/Environment/Work')
UP = np.array([0.,0.,1.])


def atlas(key):
    from PIL import Image, ImageDraw
    from scipy.ndimage import map_coordinates
    rng=np.random.default_rng(188+jitter(key))
    y,x=np.indices((1024,2048),dtype='f')
    def fb(h,w):
        return map_coordinates(rng.standard_normal((h,w),dtype='f'),(y*h/1024,x*w/2048),
                               order=1,mode='grid-wrap')
    # V runs along the wood grain, U wraps round it. Vary the exposed
    # cambium from branch to branch by choosing different v intervals.
    knot=fb(6,12)
    x+=11*fb(5,25)+4*fb(17,63)+1.8*fb(94,171)+7*knot
    striae=fb(86,137)
    hair=fb(319,380)
    grit=rng.standard_normal(x.shape,dtype='f')
    bark=fb(89,70)*13+12*striae+15*hair+13*grit+6*knot
    cleft=np.exp(-np.square(6*fb(74,75)))
    patina=np.clip(.92*fb(63,39)+.4*hair+.41*grit-.68,0,1)
    buff=np.clip(.56*fb(37,25)+.38*striae+.31*hair-.35,0,1)
    rgb=(np.array([91,65,46]) if key=='N33' else np.array([88,68,50]))+(bark-31*cleft)[...,None]
    rgb+=buff[...,None]*[45,42,34]+patina[...,None]*[8,25,1]
    atlas=Image.new('RGBA',(2048,2048),(94,73,49,0))
    atlas.paste(Image.fromarray(rgb.clip(12,229).astype('u1')),(0,0))
    draw=ImageDraw.Draw(atlas)
    r=Random(413+jitter(key))
    u=r.uniform
    # Four conifer needle drifts. Individual needles cast thin coloured
    # margins, broken twigs and bark curls collect towards the centre.
    for i in range(4):
        cx=256+512*i
        for _ in range(183):
            a=u(0,tau)
            radius=r.random()**1.25
            px=cx+cos(a)*radius*160+u(-49,49)
            py=1280+sin(a)*radius*116+u(-82,82)
            angle=u(-1.28,1.28)+.82*i
            length=u(13,85)
            vec=np.array([cos(angle),sin(angle)])*length
            tip=np.array([px,py])+.5*vec
            base=tip-vec
            mid=(tip+base)*.5+np.array([-vec[1],vec[0]])*u(-.06,.06)
            tint=np.array(r.choice([(162,119,73),(99,73,45),(122,79,44),(78,62,42),(129,110,57),(96,91,51)]))
            shade=r.randint(-22,30)
            width=r.randint(2,4)
            line=[tuple(base),tuple(mid),tuple(tip)]
            draw.line(line,tuple((tint+shade-17).tolist()),width)
            draw.line(line[0:2],tuple((tint+shade+24).tolist()),max(1,width//2))
    # Curling, serrated beech leaves with central and secondary ribs.
    for i in range(8):
        left=i*256
        tint=np.array(r.choice([(135,98,65),(135,86,53),(106,73,42),(125,102,66),(94,65,39),(149,111,63)]))
        mid=lambda t:left+128+13*sin(4*t+i)
        for j in range(425):
            t=j/425
            width=(sin(pi*t)**.79)*(107-18*t)
            w=width*u(.957,1.01)
            py=1580+j
            shade=5*sin(49*t)+u(-17,14)
            for edge in (-1,1):
                draw.line([(mid(t),py),(mid(t)+w*edge,py)],tuple((tint+int(shade+edge*11)).tolist()),1)
        for j in range(11):
            t=.055+j*.071
            for sign in (-1,1):
                end=t+u(.09,.16)
                draw.line([(mid(t),1580+t*425),(mid(end)+sign*77*sin(pi*end)**.8,1580+425*end)],
                          tuple((tint+19).tolist()),2)
        draw.line([(mid(t),1580+t*425) for t in np.linspace(.01,1.,44)],tuple((tint+36).tolist()),4)
        draw.line([(mid(.99),1997),(mid(1.)+6,2030)],tuple(tint.tolist()),6)
        for _ in range(305):
            t=u(.1,.91)
            px=mid(t)+u(-64,64)*sin(pi*t)
            py=1580+425*t
            draw.ellipse((px,py,px+u(1,8),py+u(1,8)),tuple((tint-r.randint(6,36)).tolist()))
    return atlas


def jitter(key):
    return int(key[1:])


def stem(part,path,radii,sides,seed):
    from mesh import unit
    rng=Random(seed)
    phase=rng.random()*tau
    way=np.array(path,dtype=float)
    dirs=unit(np.gradient(way,axis=0))
    side=unit(np.cross(UP,dirs[0]))
    rows=[]
    start=rng.uniform(.012,.19)
    for j,(pt,d,radius) in enumerate(zip(way,dirs,radii)):
        side=unit(side-d*side.dot(d))
        lift=np.cross(d,side)
        row=[]
        for i in range(sides+1):
            a=tau*i/sides+phase+j*.058
            rnd=1.+.095*sin(3*a+.48*j)+.061*cos(5*a-j*.23)
            p=pt+radius*rnd*(side*cos(a)+lift*.84*sin(a))
            uv=(.002+.996*i/sides,start+.304*j/(len(way)-1))
            row.append((p,uv))
        rows.append(row)
    part.grid(rows,True)
    for j in (0,-1):
        part.cap([item[0] for item in rows[j][:-1]],way[j],j==0,.007,(.37,.206))


def duff(part,leaf,p,a,length,width,bend,index,far):
    walk=np.array([cos(a),sin(a),0.])
    wing=np.cross(UP,walk)
    if leaf:
        x0,y0,x1,y1=256*(index%8)+4,1548,256*(index%8)+251,2037
    else:
        x0,y0,x1,y1=512*(index%4)+3,1032,512*(index%4)+508,1529
    rows=[]
    for j in ([0.,1.] if far else [0.,.5,1.]):
        row=[]
        for u in (0.,1.):
            v=p+walk*(j-.5)*length+wing*(u-.5)*width
            v[2]+=bend*(sin(j*pi)-.31)+.36*bend*(u-.5)*(2*j-1)
            row.append((v,((x0+u*(x1-x0))/2048,(y0+j*(y1-y0))/2048)))
        rows.append(row)
    part.grid(rows,flip=True)


def drift(part,key,far):
    rng=Random(18001+jitter(key))
    u=rng.uniform
    for i in range(52 if key=='N34' else 26):
        leaf=i%3!=0
        x=u(-58,58) if key=='N34' else u(-45,45)
        y=sin(x*.063)*4+u(-16,16)
        p=np.array([x,y,u(.20,.63)])
        if far and i>10:
            continue
        length=u(4,9) if leaf else u(13,23)
        duff(part,leaf,p,u(0,tau),length,length*(.54 if leaf else .83),u(.4,.97),i,far)


def root(part,far):
    # Asymmetric exposed arch with two separate points of ground contact.
    points=[(-56,-2,-5),(-49,-4,-2),(-39,-3,.9),(-31,0,1.6),(-21,1,1.4),
            (-15,2,2.1),(-8,1,3.4),(-2,3,4.2),(7,3,3.7),(15,2,2.6),
            (22,4,1.3),(28,4,.74),(39,2,1.2),(47,1,0),(55,3,-3.2)]
    radii=[4.8,4.7,4.45,4.05,3.7,4.05,4.8,5.03,4.7,4.1,3.4,3.1,2.3,1.9,1.3]
    ids=[0,2,4,7,9,11,13,14] if far else range(len(points))
    if far:
        stem(part,[points[i] for i in ids],[radii[i] for i in ids],5,6713)
    else:
        from scipy.interpolate import CubicSpline
        spline=CubicSpline(range(len(points)),np.c_[points,radii])
        smooth=spline(np.linspace(0,len(points)-1,21))
        stem(part,smooth[:,:3],smooth[:,3],10,6713)
    forks=[
        [(-27,1,1.5),(-21,-5,1.6),(-18,-10,2.3),(-14,-13,1.7),(-3,-16,.2),(3,-21,-2)],
        [(-11,2,2.5),(-5,8,3.8),(4,11,3.4),(12,12,1.9),(19,19,.8),(22,23,-2.8)],
        [(9,3,3.2),(13,-2,2.7),(18,-6,2.3),(21,-10,.8),(29,-13,.7),(37,-20,-2.2)],
        [(28,4,1.1),(31,9,1.1),(36,10,.92),(39,13,.23),(41,17,-1.5)]]
    for i,branch in enumerate(forks):
        radii=np.linspace([2.8,3.25,2.34,1.6][i],.47,len(branch))
        ids=[0,2,len(branch)-1] if far else range(len(branch))
        stem(part,[branch[j] for j in ids],[radii[j] for j in ids],3 if far else 6,81+i)
        if not far:
            for k in (1,2,3):
                start=np.array(branch[k])
                side=(1 if i%2 else -1)*(-1)**k
                end=start+[9,side*8,-start[2]-1.57]
                mid=(start+end)*.5+[2.,side*2,1.]
                stem(part,[start,mid,end],[1.02,.68,.26],4,234+i+k)


def debris(part,far):
    # Main branch broken in two, with side forks and slender scattered twigs.
    branches=[
        [(-56,13,-.7),(-47,10,.97),(-37,4,2.1),(-26,1,2.28),(-14,-1,1.18),(3,-7,.82)],
        [(7,-8,1.),(14,-8,1.4),(23,-13,1.1),(32,-14,.4),(41,-13,-.25)],
        [(-19,-17,-.27),(-11,-14,.61),(4,-7,1.37),(13,-2,1.77),(21,7,.75),(26,14,-.41)],
        [(28,12,-.26),(34,11,.59),(45,8,1.2),(52,4,.99),(59,4,.25),(65,3,-.51)],
        [(-64,-8,-.3),(-53,-7,.33),(-47,-9,.52),(-38,-9,.27),(-34,-10,-.35)],
        [(7,20,-.8),(3,17,.41),(-8,14,.72),(-17,11,.53),(-29,9,-.58)]]
    rng=Random(18118)
    for i,branch in enumerate(branches):
        radii=np.linspace([1.67,.96,1.2,.92,.69,.66][i],.75 if i==0 else .22,len(branch))
        ids=[0,2,len(branch)-1] if far else range(len(branch))
        stem(part,[branch[j] for j in ids],[radii[j] for j in ids],3 if far else 6,83+i)
        for j in (1,2,3):
            p=np.array(branch[j])
            q=p+[rng.uniform(4,10),(-1)**j*rng.uniform(4,8),rng.uniform(-.6,2.2)]
            end=q+[rng.uniform(4,7),(-1)**j*rng.uniform(2,5),-q[2]-.4]
            if i==0 and j==2:
                end[2]=6.27
            if not far or (i==0 and j==2):
                stem(part,[p,q,end],[.66,.39,.13],3,874+i+j)


def bake(key):
    from mesh import Part,export
    dest=WORK/key/'V01'
    (dest/'Textures').mkdir(parents=True,exist_ok=True)
    atlas(key).save(dest/'Textures'/f'{key}_BaseColor.png',compress_level=3)
    for lod in range(2):
        part=Part(key,key,mask=True,both=True)
        (root if key=='N33' else debris)(part,lod)
        drift(part,key,lod)
        assert len(part.tris)<(180 if lod else 1100),len(part.tris)
        export(key,'Edge',lod,[part],{'Root':[0,0,0]})
        dst=dest/'Export'
        name=key+('_LOD1' if lod else '')
        (dst/f'SM_{key}_Edge_LOD{lod}.glb').replace(dst/f'{name}.glb')


def preview(key):
    import bpy
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import review
    review.reset()
    root=(WORK/key/'V01').resolve()
    review.dest=root/'Review'
    review.dest.mkdir(exist_ok=True)
    review.shots,review.hashes={},{}
    bpy.ops.import_scene.gltf(filepath=str(root/'Export'/f'{key}.glb'))
    bpy.ops.mesh.primitive_plane_add(size=6,location=(0,0,0))
    floor=bpy.context.object
    mat=bpy.data.materials.new('Neutral contact plane')
    mat.use_nodes=True
    shader=mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value=(.157,.137,.116,1.)
    shader.inputs['Roughness'].default_value=.98
    floor.data.materials.append(mat)
    review.scene.cycles.samples=20
    review.shoot('Quarter',(.29,-1.,1.16),size=1.5 if key=='N34' else 1.31,
                 center=(0,0,.009),wide=1500,height=810)


if __name__=='__main__':
    if '--' in sys.argv and '--preview' in sys.argv:
        for key in ['N33','N34']:
            preview(key)
    else:
        for key in sys.argv[1:] or ['N33','N34']:
            bake(key)

