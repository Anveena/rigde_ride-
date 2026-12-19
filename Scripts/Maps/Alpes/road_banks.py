"""Alpes cosmetic road shoulders, resampled on the exact Rush diagonals."""
from pathlib import Path
import json
import struct
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
from trails import dense, unit, normal
from outcrop_scatter import guide, tiles, ground, shortcut, features, root, trees

stage=root/'Saved/Temp/AlpesBanks'
tex=root/'Assets/Maps/Alpes/Traverse/Textures'
step=.875
sub=6
origin=np.array([896.,-3136.])
main,station=dense(guide)
tangent=unit(np.gradient(main,axis=0))
perp=normal(tangent)
curve=gaussian_filter1d((np.gradient(tangent,axis=0)*perp).sum(1)*40,14)
# Same meander as the Traverse tread. Interpolate through the nearest guide
# segment to avoid visible steps on the inner edge of a bend.
centre=main+perp*(.29*np.sin(.162*station)+.29*np.sin(.068*station)-.36*curve)[:,None]
direction=unit(np.gradient(centre,axis=0))
centre_tree=cKDTree(centre)
grade=gaussian_filter1d((ground(main+perp*2)[1]-ground(main-perp*2)[1])/4,6)


def ease(v):
    v=np.clip(v,0.,1.)
    return v*v*(3-2*v)


def coords(p):
    k=centre_tree.query(p)[1]
    offset=p-centre[k]
    s=station[k]+(offset*direction[k]).sum(1)
    lateral=(offset*normal(direction[k])).sum(1)
    return s,lateral,k


def profile(p):
    s,l,k=coords(p)
    x,y=p.T
    sign=np.sign(l)
    forest=ease((s-7165)/210)
    active=ease((s-5520)/480)*(1-ease((s-6780)/85)+forest)*(1-ease((s-10145)/105))
    # Protect jump approaches, fallen timber, fork mouths and the paved street.
    active*=ease((shortcut.query(p,distance_upper_bound=5.)[0]-1.65)/2.3)
    active*=ease((features.query(p,distance_upper_bound=4.)[0]-.65)/1.36)
    uphill=np.tanh(grade[k]*5.8)*sign
    rock=.47*np.sin(x*1.72+.73*y)+.33*np.cos(2.2*y-.6*x)+.20*np.sin(3.1*x-3.7*y)
    patch=.51*np.cos(.43*s+1.16*sign)+.29*np.sin(.91*s+.7*l)+.20*rock
    width=.64+.063*np.sin(s*.162)+.099*patch+.073*rock+.06*(1-forest)
    d=np.abs(l)-width
    # Pockets of loose earth accumulate on the outside of a bend. The uphill
    # cut rises more abruptly, with a rounded root mat above the dark wash.
    crown=.52+.18*np.sin(.13*s+sign*2)+.20*patch+.20*uphill+.14*rock
    cover=ease(.5+.57*patch+.44*rock+.19*np.cos(.055*s+1.8*l))
    crest=.53+.19*patch+.11*rock-.10*uphill
    attack=ease((d-.064-.036*rock)/(crest+.02))
    width_out=.98+.45*cover+.29*uphill+.14*patch
    decay=1-ease((d-crest)/width_out)
    loose=attack*decay
    broken=ease(.71+.42*np.sin(.34*s+1.73*sign)+.36*rock+.31*patch)
    height=(.067+.129*np.clip(crown,0,1)+.026*rock+.013*np.sin(7.7*x-6.9*y))*loose*(.41+.59*broken)
    # Overlapping triangles end below the original grade, never coplanar.
    offset=height*active-.031
    soil=ease((d-.10-.044*rock)/.58)
    return s,d,active,offset,soil,cover,forest


def depth_map():
    # G8 at exactly one texel per original vertex, no compression or filtering
    # across neighbouring patches. World origin and axes are shared with UE.
    mask=np.zeros((4096,4096),np.uint8)
    xy=([7056,5292]-tiles[:,None,:]*14-np.indices((17,17)).reshape(2,-1).T*step).reshape(-1,2)
    p=xy[(xy[:,0]>1200)&(xy[:,1]>-3080)]
    p=p[centre_tree.query(p,distance_upper_bound=3.)[0]<3.]
    s,d,active,_,_,_,_=profile(p)
    depth=active*ease((d+.27)/.46)*(1-ease((d-.24)/.66))
    u,v=np.rint((p-origin)/step).astype(int).T
    if min(u.min(),v.min())<1 or max(u.max(),v.max())>=4095:
        raise ValueError('Bank atlas bounds')
    mask[v,u]=np.rint(255*depth).astype('u1')
    Image.fromarray(mask).save(tex/'T_Shoulder_Masks.png')
    return mask


def depression(p,mask):
    uv=(p-origin)/step
    i,j=np.floor(uv).astype(int).T
    x,y=(uv-np.floor(uv)).T
    i,j=np.clip(i,0,4094),np.clip(j,0,4094)
    a,b,c,d=[mask[j+dy,i+dx].astype(float) for dx,dy in ((0,0),(1,0),(0,1),(1,1))]
    return -.047/255*np.where(x+y<=1,a+(b-a)*x+(c-a)*y,d+(c-d)*(1-x)+(b-d)*(1-y))


def surface(p,mask):
    valid,h,_,_,_=ground(p)
    s,d,active,rise,soil,cover,forest=profile(p)
    surface_z=h+depression(p,mask)
    return surface_z+np.maximum(rise,0),valid,s,d,active,rise,soil,cover,forest


def write_glb(name,p,idx,uv,output=stage):
    # UE Interchange maps glTF (X,Y,Z) to (X,Z,Y), in centimetres.
    pos=p[:,[0,2,1]]
    a,b,c=pos[idx].transpose(1,0,2)
    faces=np.cross(b-a,c-a)
    if not (faces[:,1]>0).all():
        raise ValueError(name+' winding')
    norm=np.zeros_like(pos)
    for col in idx.T:
        np.add.at(norm,col,faces)
    norm=unit(norm)
    blob=bytearray()
    doc=dict(asset=dict(version='2.0'),scenes=[dict(nodes=[0])],scene=0,nodes=[dict(mesh=0,name=name)],
             bufferViews=[],accessors=[],materials=[dict(name='Soil')])
    def pack(values,index=False):
        array=np.ascontiguousarray(values,dtype='<u4' if index else '<f4')
        if not np.isfinite(array).all():
            raise ValueError(name)
        j=len(doc['bufferViews'])
        doc['bufferViews'].append(dict(buffer=0,byteOffset=len(blob),byteLength=array.nbytes))
        doc['accessors'].append(dict(bufferView=j,componentType=5125 if index else 5126,count=len(array),
                                     type={1:'SCALAR',2:'VEC2',3:'VEC3'}[array.shape[1]],
                                     min=array.min(0).tolist(),max=array.max(0).tolist()))
        blob.extend(array.tobytes())
        return j
    attrs=dict(POSITION=pack(pos),NORMAL=pack(norm),TEXCOORD_0=pack(p[:,[1,0]]*[.25,-.25]),
               TEXCOORD_1=pack(uv[:,:2]),TEXCOORD_2=pack(uv[:,2:]))
    doc['meshes']=[dict(name=name,primitives=[dict(attributes=attrs,indices=pack(idx.reshape(-1,1),True),material=0)])]
    doc['buffers']=[dict(byteLength=len(blob))]
    body=json.dumps(doc,separators=(',',':')).encode()
    body+=b' '*(-len(body)%4)
    with (output/(name+'.glb')).open('wb') as f:
        f.write(struct.pack('<4sIII4s',b'glTF',2,28+len(body)+len(blob),len(body),b'JSON'))
        f.write(body)
        f.write(struct.pack('<I4s',len(blob),b'BIN\0'))
        f.write(blob)


def mesh(mask, *, output=stage, sub=sub, sample=surface, record=None):
    # Subdivide the same triangles as FTrails. A grid cell belongs to one
    # chunk, even when a hairpin or a seam crosses it.
    cells=(tiles.astype(int)[:,None]*16+np.indices((16,16)).reshape(2,-1).T).reshape(-1,2)
    p=[7056,5292]-(cells+.5)*step
    dist,k=centre_tree.query(p)
    use=(dist<4.1)&(station[k]>5510)&(station[k]<10260)
    cells=cells[use]
    parts=np.floor(station[k[use]]/320).astype(int)
    records=[]
    local=np.indices((sub,sub)).reshape(2,-1).T
    for num in np.unique(parts):
        start=(cells[parts==num,None]*sub+local).reshape(-1,2)
        # Unique lattice keys, with a stride larger than the mountain.
        keys=start[:,0]*131072+start[:,1]
        ids,indices=np.unique(keys[:,None]+[0,1,131072,131073],return_inverse=True)
        indices=indices.reshape(-1,4)
        p=[7056.,5292.]-np.column_stack((ids//131072,ids%131072))*(step/sub)
        h,valid,s,d,active,rise,soil,cover,forest=sample(p,mask)
        tri=indices[:,[0,1,2,2,1,3]].reshape(-1,3)
        tri=tri[(rise[tri].max(1)>-.011)&valid[tri].all(1)]
        if not len(tri):
            continue
        keep,idx=np.unique(tri,return_inverse=True)
        pos=np.column_stack((p,h+np.minimum(0,rise)))[keep]
        pivot=np.rint(pos.mean(0)/4)*4
        name=f'SM_Bank{num:02}'
        # First data channel marks the soil cut, second the growth density.
        uv=np.stack((soil,.12+.86*cover,np.clip(rise/(.06 if record else .052),0,1),ease((d-.22)/1.18)),axis=1)[keep]
        write_glb(name,pos-pivot,idx.reshape(-1,3),uv,output)
        if record is not None:
            record(ids[keep],rise[keep])
        records.append(dict(name=name,origin=(pivot*100).tolist(),triangles=len(tri),
                            forest=bool(np.mean(forest[keep])>.5)))
        print(name,len(tri),flush=True)
    (output/'banks.json').write_text(json.dumps(records,indent=1),encoding='utf8')


def plants(mask):
    rng=np.random.default_rng(181031)
    old=root/'Saved/Maps/Alpes/Placement/Outcrop'
    # Adjust plants on the old shoulders to the new surface. A fern on a
    # worn edge is younger and shorter than the same species in open shade.
    for key in ('N11','N12','N13','N14','N15','N21'):
        tr=np.fromfile(old/(key+'.bin'),'<f4').reshape(-1,9)
        p=tr[:,:2].astype(float)*.01
        h,ok,s,d,active,rise,soil,cover,forest=surface(p,mask)
        tr[:,2]+=100*(h-ground(p)[1])
        if key!='N21':
            proximity=1-active*(1-ease((d-.06)/1.95))*(.78-.36*cover)
            tr[:,6:]*=proximity[:,None]
        tr.tofile(stage/(key+'.bin'))
    for key,n,cluster,reach,spread in [
            ('N31',8650,6,.47,.35),('N32',5710,6,.95,.56),
            ('N33',1890,2,.77,.43),('N34',3270,3,.76,.58)]:
        woody=key in ('N33','N34')
        chain=rng.uniform(7190 if woody else 5670,10230,n)
        counts=rng.integers(1,cluster*2,n)
        sample=np.repeat(chain,counts)+rng.normal(0,.86,counts.sum())
        side=np.repeat(rng.choice([-1,1],n),counts)
        k=np.clip(np.searchsorted(station,sample),1,len(station)-2)
        width=.65+reach+np.repeat(rng.normal(0,spread*.66,n),counts)+rng.normal(0,spread*.64,len(k))
        p=centre[k]+normal(direction[k])*(side*width)[:,None]
        h,ok,s,d,active,rise,soil,cover,forest=surface(p,mask)
        ok&=(active>.42)&(d>.09 if key=='N31' else d>.18)&(d<2.55)
        chance=.36+.70*(1-cover if woody else cover)
        ok&=rng.random(len(k))<chance
        keep=np.flatnonzero(ok)
        pairs=cKDTree(p[keep]).query_pairs(.25 if woody else .145,output_type='ndarray')
        ok[keep[pairs[:,1]]]=False
        p,h,d,k,cover=p[ok],h[ok],d[ok],k[ok],cover[ok]
        yaw=np.arctan2(direction[k,1],direction[k,0])+rng.normal(0,.42 if key=='N31' else .76,len(k))
        if key=='N33':
            yaw+=np.pi*.32
        axis=np.column_stack((np.cos(yaw),np.sin(yaw)))
        def slope(a,r):
            return (surface(p+a*r,mask)[0]-surface(p-a*r,mask)[0])/(r*2)
        along=slope(axis,.29 if woody else .18)
        pitch=np.arctan(along)
        roll=-np.arctan(slope(normal(axis),.109)/np.sqrt(1+along**2))
        scale=rng.uniform(.62,1.25,len(k))*(.68+.32*ease(d/.76))
        height=scale*rng.uniform(.69,1.22,len(k))
        if not woody:
            height*=1.03+.67*cover
        rows=np.column_stack((p*100,h*100-(.38 if woody else .58),np.degrees(roll),
                              np.degrees(pitch),np.degrees(yaw),scale,scale*rng.uniform(.72,1.32,len(k)),height))
        print(key,len(rows),'min tread offset',round(d.min(),3))
        rows.astype('<f4').tofile(stage/(key+'.bin'))
        if key=='N32':
            # Clumps creep inwards from the mature sward in small patches.
            # A short, uneven fringe hides the contact of the bank with the
            # lower forest floor while leaving bare mineral cuts in the gaps.
            subset=(d>.43)&(rng.random(len(d))<.32+.52*cover)
            tufts=rows[subset].copy()
            size=rng.uniform(.28,.64,len(tufts))*(.64+.36*ease(d[subset]/1.15))
            tufts[:,6:]=size[:,None]*rng.uniform([.81,.76,.5],[1.21,1.03,.99],(len(size),3))
            tufts[:,2]-=.6
            grass=stage/'N11.bin'
            np.vstack((np.fromfile(grass,'<f4').reshape(-1,9),tufts)).astype('<f4').tofile(grass)


def bake():
    stage.mkdir(parents=True,exist_ok=True)
    mask=depth_map()
    mesh(mask)
    plants(mask)


if __name__=='__main__':
    bake()
