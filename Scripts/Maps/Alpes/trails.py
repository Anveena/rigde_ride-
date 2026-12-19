"""Bake local 87.5 cm riding grids, surface types and obstacle footprints.
Requires the exact Alpes.bin produced by mountain.py. Coordinates in metres
until serialization. All route intervals are indices on the design guide.
"""
import json
import argparse
import struct
import zlib
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
from build import OUT

# Spans selected for enough room to leave and rejoin the main line.
FORKS = [(10,51),(91,159),(215,325),(420,530),(815,890),(1090,1137),
         (1165,1275),(1305,1387),(1440,1508),(1605,1715),(1890,1944),(1985,2074)]
# Ground ids match ESurface. Marker ids match EObject.
NATURAL, PACKED, FAST, RIPPLE, TRAIL, GRAVEL = range(6)
ROPE, CRATE, ROCK, BOULDER = range(1,5)
LOG, STUMP, ROOTBALL, ROOT, ICE, ICE_FIN, FENCE = range(5,12)
ORIGIN = np.array([7056,5292])
STEP = 14/16
snow=False
field=False
detail=False
vista=False
summit=False
relief=False
traverse=False


def snow_base(data):
    """Recolour exposed high ground. Never edit the IGN heights or source file."""
    buf=bytearray(data)
    pixels=np.frombuffer(buf,dtype="u1",count=coarse.size*8,offset=16).reshape(*coarse.shape,8)
    rock=np.hypot(*np.gradient(coarse,14))
    y,x=np.indices(coarse.shape)
    drift=16*np.cos(x*.24+y*.07)+22*np.sin(y*.13)+9*np.sin(.45*x-.32*y)
    amount=np.clip((coarse-567+drift)/90,0,1)*np.clip((1.15-rock)/.57,0,1)
    old=pixels[:,:,4:7].astype(float)
    high=np.array([183.,206.,222.])+np.clip(drift*.18-rock*18,-32,9)[:,:,None]
    pixels[:,:,4:7]=np.rint(old+(high-old)*amount[:,:,None])
    struct.pack_into('<I',buf,12,zlib.crc32(buf[16:]))
    return buf


def read_map():
    data = (OUT/"Alpes.bin").read_bytes()
    tag, lines, count, crc = struct.unpack_from("<4sIII",data)
    if tag!=b"ALP1" or zlib.crc32(data[16:])!=crc or lines!=2083:
        raise ValueError("Recheck fork anchors for this terrain")
    size=1009*757
    z = np.frombuffer(data,"<i4",offset=16)[::2]
    coarse=z[:size].reshape(757,1009)*.01
    valley=z[size:size+513*769].reshape(769,513)*.01
    guide=np.frombuffer(data,"<i4",offset=16+8*(size+513*769),count=2*lines).reshape(-1,2)*.01
    return coarse,valley,guide,crc


def bed(grid,u,v):
    i,j=np.minimum(u.astype(int),grid.shape[1]-2),np.minimum(v.astype(int),grid.shape[0]-2)
    x,y=u-i,v-j
    a,b,c,d=grid[j,i],grid[j,i+1],grid[j+1,i],grid[j+1,i+1]
    return np.where(x+y<=1,a+x*(b-a)+y*(c-a),d+(1-x)*(c-d)+(1-y)*(b-d))


def ground(p):
    u,v=((ORIGIN-p)/14).T
    h=bed(coarse,u,v)
    m=(u>=144)&(u<=272)&(v>=392)&(v<=584)
    h[m]=bed(valley,(u[m]-144)*4,(v[m]-392)*4)
    return h


def unit(x):
    return x/np.linalg.norm(x,axis=-1,keepdims=True)


def normal(x):
    return np.stack((-x[...,1],x[...,0]),axis=-1)


def dense(points):
    dist=np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
    samples=np.linspace(0,dist[-1],int(dist[-1]*2)+1)
    return np.column_stack([np.interp(samples,dist,k) for k in points.T]),samples


def design():
    branches=[]
    objects=[]
    desc=[]
    for num,(a,b) in enumerate(FORKS):
        start,end=guide[[a,b]]
        direction=unit(end-start)
        xy=np.linspace(start,end,160)
        if num==0:
            # A teaching fork beside the snow rollers. Hold the right traverse,
            # clear the tape and stay on the shelf rather than ploughing snow.
            xy+=np.sin(np.linspace(0,np.pi,len(xy)))[:,None]*normal(direction)*19
        branch,chain=dense(xy)
        branches.append(branch)
        sep=main_tree.query(branch)[0]
        # Cross the exit tape clear of the main road. Tape follows the hillside.
        k=np.where(sep>8)[0][0]
        tangent=unit(branch[k+2]-branch[k-2])
        across=normal(tangent)
        for j in range(-4,4):
            objects.append((ROPE,branch[k]+j*across,branch[k]+(j+1)*across,.79))
        desc.append(dict(start=a,end=b,exit=round(float(chain[k]),2),
                         length=round(float(chain[-1]),2),gate=branch[k].tolist(),
                         saving=round(float(np.linalg.norm(np.diff(guide[a:b+1],axis=0),axis=1).sum()-chain[-1]),2)))
    # Stagger obstacles. The centre can cross a low obstacle, larger masses
    # alternate left and right with a clear ride-around line.
    side_tree=cKDTree(np.vstack(branches))
    rng=np.random.default_rng(481)
    s=109.
    n=0
    while s<metres[-1]-60:
        # Keep the first crate before the natural takeoff at 98 m.
        k=np.searchsorted(metres,92. if s==109. else s)
        grade=abs(np.diff(ground(main[[k-20,k+20]]))[0])/20
        bend=unit(main[k]-main[k-28])@unit(main[k+28]-main[k])
        if side_tree.query(main[k])[0]>6 and abs(s-7686)>50 and grade<.6 and bend>.91:
            side=1 if n%2 else -1
            axis=normal(unit(main[k+4]-main[k-4]))
            p=main[k]+side*axis*(2.15 if n%3 else 2.55)
            objects.append((BOULDER,p-axis*.92,p+axis*.92,rng.uniform(2.45,3.5)))
            # Lower clutter makes the straight line costly while leaving a gap.
            if n%3!=2:
                ahead=main[k+18] if n%3 else main[k]
                p=ahead-side*axis*(.25 if n%3==0 else .85)
                objects.append((CRATE if n%3==0 else ROCK,p-axis*.84,p+axis*.84,.54 if n%3==0 else .72))
            n+=1
        s+=rng.uniform(63,114)
    return branches,landscape(objects,side_tree),desc


def landscape(raw,side_tree):
    """A fallen tree has a solid root plate and a separately jumpable shaft."""
    buf=(OUT/"Alpes.bin").read_bytes()
    count=struct.unpack_from("<I",buf,8)[0]
    trees=np.frombuffer(buf,"<i4",offset=len(buf)-8*count).reshape(-1,2)*.01
    timber=cKDTree(trees)
    out=[]
    rng=np.random.default_rng(2731)
    def post(kind,p,axis,h):
        out.append((kind,p-.48*axis,p+.48*axis,h))

    def windfall(base,tip,h):
        axis=unit(tip-base)
        post(ROOTBALL,base,axis,2.45)
        out.append((LOG,base+.45*axis,tip,h))

    # Preserve the practice crate at the glacier start. High terrain has
    # fractured ice, then mixed rock and the remnants of timber snow fences.
    group=0
    forest=0
    for kind,a,b,h in raw:
        if kind==ROPE:
            out.append((kind,a,b,h))
            continue
        p=(a+b)/2
        _,k=main_tree.query(p)
        s=metres[k]
        z=ground(p[None])[0]+2000
        across=unit(b-a)
        if kind==BOULDER:
            group+=1
        if z>2845:
            if kind==BOULDER and group%4!=0: kind=ICE_FIN
            elif kind in (CRATE,ROCK) and s>110: kind=ICE if group%4 else ROCK
        elif z>2070:
            if kind==BOULDER and group%4 in (0,1):
                kind,h=FENCE,rng.uniform(1.85,2.4)
            elif kind==CRATE: kind=ROCK
        else:
            # Replace entire groups instead of lining up an unrelated
            # boulder next to the root plate. Alternate which side is open.
            if kind!=BOULDER: continue
            forest+=1
            axis=across*np.sign((p-main[k])@across)
            tangent=unit(main[k+4]-main[k-4])
            style=forest%7
            if style in (1,4,6):
                windfall(main[k]+axis*3.85,main[k]-axis*rng.uniform(.55,1.42)
                         +tangent*rng.uniform(-1.3,1.3),rng.uniform(.54,.78))
            elif style in (2,3,5):
                post(STUMP,p,axis,rng.uniform(1.65,2.35))
                if style!=3:
                    q=main[k+18]
                    out.append((ROOT,q-axis*2.45,q+axis*1.3+tangent*.85,.35))
            else:
                out.append((BOULDER,a,b,h))
            continue
        out.append((kind,a,b,h))

    # The two starting clearings have a long sight line and a wide right exit.
    k=np.searchsorted(metres,7761.)
    forward=unit(main[k+4]-main[k-4])
    windfall(main[k]-4*normal(forward),main[k]+1.25*normal(forward)+forward*1.4,.74)
    wild=np.array([3994.13,-1999.9])
    forward=np.array([np.cos(np.deg2rad(-63)),np.sin(np.deg2rad(-63))])
    centre=wild+forward*64
    windfall(centre-4.6*normal(forward),centre+1.45*normal(forward)-forward*.9,.68)

    # Find naturally open spaces between trees off the prepared routes.
    # Reject cliffs, crossing trails, tree overlaps and floating midsections.
    used=[centre]
    for i in rng.permutation(len(trees))[:4000]:
        if len(used)>=81: break
        base=trees[i]+rng.uniform(-6.,6.,2)
        if (np.linalg.norm(base-wild)<92 or np.linalg.norm(base-guide[-1])<95 or
            main_tree.query(base)[0]<18 or side_tree.query(base)[0]<14 or
            np.linalg.norm(base-used,axis=1).min()<42): continue
        if len(timber.query_ball_point(base,28))<9: continue
        slope=(ground(base+np.eye(2))-ground(base-np.eye(2)))/2
        if not .12<np.linalg.norm(slope)<.53: continue
        axis=normal(unit(slope))*rng.choice([-1.,1.])
        line=np.linspace(base,base+axis*rng.uniform(4.3,7.),13)
        if timber.query(line)[0].min()<2.: continue
        z=ground(line)
        if np.max(np.abs(z-np.linspace(z[0],z[-1],13)))>.23: continue
        if len(used)%4: windfall(base,line[-1],rng.uniform(.5,.82))
        else: post(STUMP,base,axis,rng.uniform(1.8,2.6))
        used.append(base)
    return out


def fit_roots(features):
    # Test the bed after applying the shoulder rollers. Slide along the
    # track until the exposed root hugs the ground over its entire width.
    for kind,a,b,h in features:
        if kind==ROOT:
            offsets=np.array([0,1,-1,2,-2,3,-3,4,-4,5,-5])[:,None]*normal(unit(a-b))
            samples=np.linspace(a,b,25)[None]+offsets[:,None]
            z=classify(samples.reshape(-1,2))["z"].reshape(len(offsets),-1).astype(float)
            error=np.abs(z-np.linspace(z[:,0],z[:,-1],25).T).max(axis=1)
            shift=offsets[np.argmin(error+.6*np.abs(offsets).sum(axis=1))]
            a,b=a+shift,b+shift
        yield kind,a,b,h


def rush_features(original, coords, payload):
    """Place one-sided slides and windfalls on the exact baked TRLA terrain."""
    # Keep both spawn windfalls and the following off-route forest population.
    spawn=next(i for i,(kind,a,b,_) in enumerate(original) if kind==LOG
               and abs(metres[main_tree.query(b)[1]]-7761)<4)
    out=[obj for obj in original if obj[0] in (ROPE,CRATE)]
    table=np.full((756,1008),-1,dtype=int)
    table[coords[:,1],coords[:,0]]=np.arange(len(coords))
    nodes=np.frombuffer(payload,dtype='u1',offset=len(coords)*4).reshape(-1,17,17,23)
    z=nodes[:,:,:,:4].copy().view('<i4')[...,0]*.01
    rng=np.random.default_rng(11341)
    def fits(group):
        points=np.linspace(*np.rint(np.array([[a,b] for _,a,b,_ in group])*100).transpose(1,0,2)*.01,27)
        flat=points.reshape(-1,2)
        if branch_tree.query(flat)[0].min()<5.5:
            return False
        u,v=((ORIGIN-flat)/STEP).T
        i,j=u.astype(int),v.astype(int)
        t=table[j//16,i//16]
        if np.any(t<0): return False
        x,y=u-i,v-j
        i,j=i%16,j%16
        a,b,c,d=[z[t,j+r,i+s] for r,s in ((0,0),(0,1),(1,0),(1,1))]
        heights=np.where(x+y<=1,a+x*(b-a)+y*(c-a),d+(1-x)*(c-d)+(1-y)*(b-d)).reshape(27,-1)
        bow=np.abs(heights-np.linspace(heights[0],heights[-1],27)).max(axis=0)
        return np.all(bow<np.array([.075 if k==ROOT else .135 for k,*_ in group]))

    # Look for an uphill bank and an open approach. One slide runs down
    # the slope as a fan, with its finer fragments reaching the wheel line.
    # Long clear sections include the village and every fork junction.
    # Second practice jump, just a low slab angled out of the snowbank.
    for station in (207.,206.,208.,205.,209.,204.,210.):
        k=np.searchsorted(metres,station)
        slab=[(ICE,main[k]+.33*perp[k]-.25*tangent[k],main[k]-1.32*perp[k]+.25*tangent[k],.49)]
        if fits(slab):
            out.extend(slab)
            break
    else:
        raise ValueError("No grounded practice ice")
    cursor=325.
    while cursor<metres[-1]-165:
        candidates=np.searchsorted(metres,cursor+np.arange(0.,56.,2.))
        scores=abs(cross_grade[candidates])*1.6+rng.random(len(candidates))*.36
        for k in candidates[np.argsort(-scores)]:
            s=metres[k]
            if 6770<s<7220 or 7560<s<7930 or branch_tree.query(main[k])[0]<13: continue
            if abs(ground(main[[k-25]])[0]-ground(main[[k+25]])[0])>14: continue
            if unit(main[k]-main[k-48])@unit(main[k+48]-main[k])<.94: continue
            sign=np.sign(cross_grade[k]+rng.uniform(-.035,.035))
            lateral=perp[k]*sign
            forward=tangent[k]
            group=[]
            def pin(kind,p,d,w,h):
                axis=unit(d)*(.5*w)
                group.append((kind,p-axis,p+axis,h))

            p=main[k]
            choice=rng.random()
            if s>7220:
                base=p+lateral*rng.uniform(3.8,5.3)
                lean=rng.uniform(-2.6,2.6)
                tip=p+lateral*rng.uniform(-.8,1.75)+forward*lean
                if choice<.55:
                    axis=unit(tip-base)
                    pin(ROOTBALL,base,axis,.96,2.45)
                    group.append((LOG,base+.45*axis,tip,rng.uniform(.47,.69)))
                else:
                    pin(STUMP,base,lateral,.96,rng.uniform(1.05,1.54))
                    if choice<.89:
                        group.append((ROOT,base-.47*lateral,tip,.31))
            elif 5640<s<6770 and choice<.46:
                pin(FENCE,p+lateral*rng.uniform(4.4,5.8),forward-.22*lateral,2.26,1.44)
            else:
                ice=ground(p[None])[0]>840
                if choice<.48:
                    pin(ICE_FIN if ice else BOULDER,p+lateral*rng.uniform(3.8,5.3),
                        forward+lateral*rng.uniform(-1.,1.),1.8,rng.uniform(1.34,1.96))
                if choice>.22:
                    # Occasionally allow a clean, profitable straight jump.
                    offset=rng.uniform(-.18,1.08) if rng.random()<.5 else rng.uniform(1.2,2.95)
                    pin(ICE if ice else ROCK,p+lateral*offset+forward*rng.uniform(1.9,3.4),
                        lateral+rng.uniform(-1.25,1.25)*forward,1.65,rng.uniform(.4,.66))
                if rng.random()<.48:
                    pin(ICE if ice else ROCK,p+lateral*rng.uniform(2.65,4.3)-forward*rng.uniform(2.3,4.9),
                        forward+lateral*rng.uniform(-1.5,1.5),1.58,rng.uniform(.29,.49))
            if fits(group):
                out.extend(group)
                cursor=s+rng.uniform(107,218)
                break
        else:
            cursor+=57
    return out+original[spawn-1:]


def tiles():
    # One tile per base quad; matches 4x4 of the fine DEM. Use identical
    # global integer coordinates at shared vertices, including patch edges.
    centres=np.vstack([main,*branches])
    cells=np.unique(np.floor((ORIGIN-centres)/14).astype(int),axis=0)
    offsets=np.mgrid[-1:2,-1:2].reshape(2,-1).T
    ends=np.vstack([(a,b) for _,a,b,_ in objects])
    extra=np.floor((ORIGIN-ends)/14).astype(int)
    return np.unique(np.vstack(((cells[:,None]+offsets).reshape(-1,2),extra)),axis=0)


def relief_profile(xy, along, cross, dist, k, branch, kind, h, light, stone, needle, track):
    """Carve the *sides* of a continuous tread without raising an exit lip.

    Every field is evaluated at absolute world positions. Bank heights are
    in metres. The masks here affect the surface mesh, never the drag IDs.
    """
    def fade(t):
        u=np.clip(t,0.,1.)
        return u*u*(3.-2.*u)

    # A cut into the uphill face, a lower eroded apron across the fall line
    # and a bank on the outside of actual bends. Smooth slope and curvature
    # along the guide before projecting them onto the shoulder.
    side=np.sign(cross)
    grade=side*cross_grade[k]
    high=fade((grade+.09)/.38)
    low=fade((.09-grade)/.42)
    bend=fade((-side*deflection[k]-.014)/.26)
    alpine=fade((along-2350)/690)*(1-fade((along-5500)/640))
    meadow=fade((along-5500)/640)*(1-fade((along-6785)/93))
    wood=fade((along-7155)/183)*(1-fade((along-metres[-1]+165)/103))
    zone=alpine+meadow+wood
    # Relief vanishes before both the DEM boundary and the shortcuts. A
    # linked table of feature samples also protects all obstacle contacts.
    if not zone.any():
        return
    apron=fade((12.75-dist)/4.55)
    access=fade((branch-4.8)/4.6)
    clearance=fade((hardware.query(xy,distance_upper_bound=6.)[0]-1.85)/3.4)
    usable=apron*access*zone
    x,y=xy.T
    # Fold the bedding gently. A fractured bench alternates with drainage
    # slots and scree fans, so it does not read as a continuous guardrail.
    strata=.51*np.sin(.29*x-.19*y)+.29*np.sin(.64*y+.37*x)+.20*np.sin(.97*x+.58*y)
    plates=.53+.22*np.cos(.125*x+.18*y)+.17*strata+.08*np.cos(.79*x-.63*y)
    gutters=np.exp(-((np.sin(.132*along+.41*np.sin(.19*cross))+.19*strata)/.27)**2)
    bench=fade((dist-3.35-.64*strata)/3.45)
    shelf=fade((dist-1.72)/2.65)
    brake=np.exp(-((dist-4.05-.52*strata)/1.68)**2)*bend
    erosion=.08*strata-.14*gutters
    rim=alpine*((1.72*high-.53*low)*plates*bench+erosion*bench+.52*brake)
    rim+=meadow*((.54*high-.33*low)*(.68+.49*plates)+.22*brake+.48*erosion)
    rim+=wood*((.78*high-.31*low)*(.48+.65*plates)+.42*brake+.72*erosion)
    # Gravel and roots gather on just one side. Keep the central triangles
    # and the quiet shoulder available to ride at speed.
    chatter=(.066*np.sin(.66*along+.7*cross)+.041*strata)*fade(.45+side*np.sin(along*.036))
    rim+=chatter*(alpine+.54*wood)+(.12+.056*strata)*(meadow+wood)
    h+=apron*access*clearance*shelf*rim

    # Wider pale berm entry breaking up into a narrow dirt ribbon, then
    # singletrack through the meadow and a banked groove in the duff.
    sway=.31*np.sin(.162*along)+.33*np.sin(.068*along)-.42*deflection[k]
    gap=np.abs(cross-sway)
    radius=alpine*(1.41+.45*np.cos(.043*along)+.42*bend)
    radius+=meadow*(.78+.105*np.sin(.174*along))+wood*(.84+.12*np.sin(.137*along))
    radius+=(1.-zone)*1.15
    wear=fade((radius+.51+.09*strata-gap)/1.02)
    wear*=1.-alpine*(.38+.14*strata+.11*(kind==GRAVEL))
    track+=usable*(wear-track)
    stone+=usable*(alpine*(.91+.065*strata-.21*gutters)
                   +wood*fade((strata-.39)/.48)*.31+.16*(kind==GRAVEL)-stone)
    needle+=usable*(wood*(.87+.18*strata-.16*gutters)-needle)
    gutter=np.exp(-((gap-radius-.48)/.56)**2)
    light*=1.+usable*(.095*strata-.16*gutter-.12*gutters*shelf
                      -.16*high*bench+.12*wear+.08*bend)


def traverse_profile(xy,along,cross,dist,k,branch,raw,kind,h,light,stone,needle,track,weights):
    """10: wind-scoured glacier, intermittent hillside drains and a thin tread.

    Snow weights, soil blends and heights share a ground-space pattern.
    Heights are in metres. Mask off the actual wheel line, feature anchors,
    jump exits, fork approaches and merge zones before moving any vertices.
    """
    def ramp(x):
        t=np.clip(x,0.,1.)
        return t*t*(3.-2.*t)

    x,y=xy.T
    edge=ramp((12.65-dist)/4.45)*ramp((branch-4.8)/4.2)
    free=ramp((hardware.query(xy,distance_upper_bound=6.)[0]-1.92)/3.65)
    move=edge*free*ramp((dist-2.02)/2.52)
    grain=.43*np.sin(.67*x-.81*y)+.35*np.sin(1.28*x+.46*y)+.22*np.cos(1.65*y+.72*x)
    fold=.47*np.cos(.16*x+.23*y)+.35*np.sin(.34*x-.18*y)+.18*grain
    # Sastrugi sweep obliquely across the piste. Loose snow builds up
    # beyond the compacted lines. Keep an unbroken fast strip at the grid.
    snow=ramp((raw-565)/54)*ramp((3380-along)/890)*edge
    drift=.53*np.sin(.76*cross+.48*along+fold)+.33*np.cos(1.48*cross-.73*along)+.14*grain
    churn=ramp((along-285)/1150)
    berm=dist-(4.65+1.64*fold+4.75*ramp((54-along)/54))
    rim=np.exp(-(berm/1.84)**2)
    fringe=ramp((berm+1.78)/3.2)
    spine=.34*np.sin(along*.073)+.24*np.cos(along*.19)
    rut=np.exp(-((np.abs(cross-spine)-1.48-.22*drift)/.58)**2)
    old=weights.astype(float)/255.
    # At low elevations channel 1 is asphalt. Never paint snow into it.
    powder=ramp(.38+.66*fringe+.43*drift+.12*grain+.12*churn)
    groom=ramp(.93-.69*churn-.78*fringe-.25*drift+.09*grain)
    printline=np.clip(rut*(.68+.28*churn)+(.11+.42*churn)*ramp(.4+drift+grain),0.,1.)
    for i,value in enumerate((powder,groom,printline)):
        weights[:,i]=np.rint(255*(old[:,i]+snow*(value-old[:,i])))
    reveal=ramp((along-990)/1020)*ramp(.19+.81*fold+.50*grain+.23*drift)
    reveal*=snow*fringe
    weights[:,3]=np.rint(weights[:,3]*(1.-.88*reveal))
    light*=1.+snow*(.125*drift+.063*grain-.14*printline-.135*rim+.045*fold)
    # Opening gate timing is measured over the first 270 m. Introduce
    # physical snow ridges only after the run-in; they fade near the exits.
    h+=.90*move*ramp((along-295)/260)*snow*(rim*(.22+.12*fold)+(.068+.09*fringe)*drift)

    rock=ramp((along-2360)/770)*(1-ramp((along-5480)/700))
    grass=ramp((along-5480)/700)*(1-ramp((along-6790)/78))
    trees=ramp((along-7162)/216)*(1-ramp((along-metres[-1]+169)/115))
    bank=rock+grass+trees
    uphill=np.tanh(cross_grade[k]*5)*np.sign(cross)
    # A discontinuous drainage course follows the toe of the cut. Runoff
    # fans spill diagonally down the hillside beyond the inner ditch.
    channel=dist-(4.22+.55*np.sin(.083*along)+.54*fold)
    width=.91+.28*fold
    trough=np.exp(-(channel/width)**2)*(.75+.25*uphill)
    deposit=np.exp(-((channel-1.39)/1.05)**2)
    fan=np.exp(-((np.sin(.072*along+.21*cross+.33*fold)+.22*grain)/.27)**2)
    flow=ramp(.52+.37*np.cos(.031*along)+.33*fold)
    drain=flow*(.9*trough+.4*fan*ramp((dist-4.2)/3.))
    split=rock*(.058*grain+.12*deposit-.33*drain)
    split+=grass*(.29*uphill*ramp((dist-2.85)/3.25)+.052*fold-.17*drain)
    split+=trees*(.085*fold+.062*deposit-.18*drain+.036*grain)
    h+=move*np.clip(split,-.36,.36)
    # The worn centre meanders within the same rideable shoulder. A low,
    # dark lip and broken green margins define it even in canopy shade.
    meander=.29*np.sin(.162*along)+.29*np.sin(.068*along)-.36*deflection[k]
    gap=np.abs(cross-meander)
    radius=.65+.067*np.sin(.162*along)+.07*fold+.06*grass
    narrow=ramp((radius+.399-gap)/.77)
    inner=np.exp(-((gap-radius-.47)/.47)**2)
    margin=ramp((gap-.58)/1.5)
    grassmix=ramp(.49+.49*fold+.42*grain+.23*np.sin(.12*along-.83*cross))
    # Keep a fine ribbon on the high scree. Distinguish compacted dust
    # from the darker gravel on its banks without masking the shortcuts.
    dust=ramp((1.71+.36*fold+.27*np.sin(.083*along)-gap)/1.17)
    dust*=.71-.16*(kind==GRAVEL)
    track+=edge*(rock*(dust-track)+(grass+trees)*(narrow-track))
    stone+=edge*(rock*(.15*grain-.19*drain)+
                 (trees+grass)*(.34*drain+.21*ramp((grain-.32)/.52))*margin)
    needle+=edge*(trees*(.91-.68*grassmix*margin+.14*fold-needle)
                  +grass*(.47*drain+.13*margin*(1-grassmix)-needle))
    light*=1.+edge*(bank*(.066*grain-.24*drain+.054*deposit)+rock*(.09*dust-.08*margin)
                    +(trees+grass)*(.14*narrow-.21*inner+.07*grassmix*margin))


def classify(xy):
    raw=ground(xy)
    dist,k=main_tree.query(xy)
    branch,j=branch_tree.query(xy)
    s=metres[k]
    cross=np.sum((xy-main[k])*perp[k],axis=1)
    width=4.5+.46*np.sin(s/39)+.32*np.cos(s/17)
    if snow:
        # Wide roll-out at the grid, back to the original fork by 50 m.
        t=np.clip(1-s/50,0,1)
        width+=5.1*t*t*(3-2*t)
    half=cross*np.where(np.sin(s/89+.2)>0,1,-1)
    # Rollers on one shoulder only. Fade to zero at both ends of the run.
    phase=(s+31)%162
    amp=np.clip((phase-35)/12,0,1)*np.clip((125-phase)/14,0,1)
    amp*=np.clip((half-.15)/2,0,1)*np.clip((width+1-dist)/1.5,0,1)
    amp*=np.clip((branch-3)/3,0,1)*np.clip((s-12)/20,0,1)
    ripple=amp*(.34+.31*np.cos(s*.49)+.09*np.sin(s*1.04))
    mainline=dist<width
    path=(branch<2.05)&~mainline
    # Reduce the transverse grade on the narrow trail. Return smoothly to
    # the original surface outside its shoulders and at the merge.
    blend=np.clip((4.8-branch)/3.6,0,1)*np.clip((dist-width)/4,0,1)
    delta=branch_z[j]+np.sum((xy-branch_tree.data[j])*branch_grad[j],axis=1)-raw
    h=raw+ripple+blend**2*(3-2*blend)*np.clip(delta,-2.,2.)
    if snow:
        # Low packed berms on the outside of snow bends. No artificial
        # edge where there is a jump exit, landing, or merging trail.
        snowline=np.clip((raw-578+12*np.cos(s*.037)+6*np.sin(xy[:,1]*.16))/54,0,1)
        curve=np.sum((perp[np.minimum(k+30,len(main)-1)]-perp[np.maximum(k-30,0)])*
                     np.stack((perp[k,1],-perp[k,0]),axis=1),axis=1)
        bank=np.clip((np.abs(curve)-.075)/.38,0,1)*np.clip((branch-5)/6,0,1)
        bank*=snowline*np.clip((s-120)/25,0,1)*(cross*curve>0)
        h+=bank*.48*np.exp(-((dist-width+.35)/1.48)**2)
    kind=np.zeros(len(h),dtype=np.uint8)
    kind[mainline]=PACKED
    kind[mainline&((s+218)%340<90)]=FAST
    kind[mainline&(amp>.18)]=RIPPLE
    kind[mainline&((s+155)%235<31)]=GRAVEL
    kind[path]=TRAIL
    # Shoulder noise, compacted wheel lines and a narrow light edge.
    light=1+.045*np.sin(xy[:,0]*2.45+xy[:,1]*1.9)+.04*np.cos(xy[:,1]*3.8)
    light-=.17*(np.abs(dist-1.55)<.42)
    light+=.23*(np.abs(dist-width)<.55)
    light+=.13*(np.abs(branch-1.8)<.43)
    light+=.24*ripple
    # Blend back to the original terrain colours at the outside of the
    # patches. Interpolate in linear light, following the DEM diagonals.
    u,v=((ORIGIN-xy)/14).T
    m=(u>=144)&(u<=272)&(v>=392)&(v<=584)
    terrain=np.empty((len(h),3))
    for i in range(3):
        terrain[:,i]=bed(base_rgb[:,:,i],u,v)
        terrain[m,i]=bed(valley_rgb[:,:,i],(u[m]-144)*4,(v[m]-392)*4)
    local=np.where((raw>845)[:,None],[190,215,232],
                   np.where((raw>270)[:,None],[138,132,123],[102,134,73]))
    fade=np.clip((np.minimum(dist,branch)-5.5)/8,0,1)[:,None]
    rgb=((1-fade)*local**2.2+fade*terrain)**(1/2.2)
    light=np.where(kind==NATURAL,1+(light-1)*(1-fade[:,0]),light)
    if snow:
        # Bake colour separately from contact type. Hardpack remains fast.
        soil=np.array([[0,0,0],[183,141,94],[204,166,112],[134,83,44],[226,139,44],[118,107,103]])
        ice=np.array([[196,217,229],[125,166,193],[154,193,206],[79,120,154],[220,143,46],[90,105,115]])
        rgb=np.where((kind==NATURAL)[:,None],rgb,soil[kind])
        snow_mix=snowline*np.where(kind==NATURAL,1-fade[:,0],1.)
        rgb+=(ice[kind]-rgb)*snow_mix[:,None]
        # Twin ruts and a painted edge running beside the prepared surface.
        ruts=np.exp(-((np.abs(cross+.23*np.sin(s/21))-1.42)/.42)**2)
        ribs=.033*np.cos(5.2*cross+.5*np.sin(.2*s))
        light+=mainline*snowline*(ribs-.13*ruts+.15*bank)
        dye=np.clip(1.12-np.abs(dist-width+.30)/.75,0,1)
        dye*=snowline*np.clip((branch-2.4)/1.8,0,1)*np.clip(s/4,0,1)
        rgb+=(np.array([13,68,131])-rgb)*dye[:,None]
        light*=1-.22*dye
        stripes=(np.abs(s-10)<.98)&(dist<width-.6)&(np.floor(cross+.5)%2==np.floor(s-9)%2)
        rgb[stripes]=[35,64,83]
    dtype=[("z","<i4"),("mat","u1"),("light","u1"),("rgb","u1",3)]
    if field:
        dtype.extend([("lateral","<i2"),("station","<i4"),("weights","u1",4)])
    if detail:
        dtype.append(("biome","u1",4))
    out=np.empty(len(h),dtype=dtype)
    if field:
        # The onboard footage is edited. The chainages below are art direction
        # on our existing line, not inferred GPS or a time-to-distance mapping.
        along=s+np.sum((xy-main[k])*np.stack((perp[k,1],-perp[k,0]),axis=1),axis=1)
        jitter=np.sin(xy[:,0]*.45+xy[:,1]*.9)+.45*np.cos(xy[:,1]*1.6-xy[:,0]*.73)
        glacier=np.clip((2790-s+195*np.sin(s*.015)+145*np.sin(s*.04+cross*.25)+32*jitter)/520,0,1)
        # The melt zone exposes coarse moraine between islands of soft snow.
        melt=np.clip((s-1920)/320,0,1)*np.clip((3900-s)/320,0,1)
        cover=snowline*(1-melt*(1-glacier))
        rough=np.clip((s-1380)/480,0,1)
        pack=np.clip((width+2.8-dist+.45*jitter)/3.4,0,1)
        powder=np.clip(1-pack+.16*jitter+.12*rough,0,1)
        groove=np.exp(-((np.abs(cross+.39*np.sin(s/23))-1.54)/.69)**2)
        groom=pack*(.87-.63*rough)
        rut=groove*pack*(.40+.58*rough)
        # Keep amber jump cuts. The lower forest only has a narrow worn
        # centre, with rideable softer shoulders continuing to the tree line.
        weight=cover*np.where(kind==NATURAL,1-fade[:,0],1.)*(~path)
        bedrock=np.array([111,101,93])+jitter[:,None]*13.
        wet=melt*(1-glacier)*(1-fade[:,0])*(~path)
        rgb+=wet[:,None]*(bedrock-rgb)
        cold=np.array([176,184,195])+powder[:,None]*16.-(kind==RIPPLE)[:,None]*23.
        cold-=((kind==GRAVEL)*19+groove*13+16*dye)[:,None]
        rgb+=(cold-rgb)*weight[:,None]
        light+=weight*(1-.12*rut-.06*rough+.036*jitter-light)
        canopy=np.clip((s-7320)/310,0,1)
        grass=np.clip((s-5960)/460,0,1)*(1-canopy)
        woods=canopy*np.clip((metres[-1]-s)/125,0,1)
        line=np.clip((1.55+.30*np.sin(s/19)+.19*jitter-dist)/.84,0,1)
        shoulder=np.clip((width+2.4-dist)/2.5,0,1)*(~path)
        for zone,litter in ((grass,[99,128,62]),(woods,[85,71,45])):
            mixed=(1-line[:,None])*(np.array(litter)+jitter[:,None]*12)+line[:,None]*[174,137,97]
            rgb+=(mixed-rgb)*(zone*shoulder)[:,None]
        # Keep actual surface types visible at range even on the shaded line.
        light-=.13*(kind==GRAVEL)*(grass+woods)
        out["lateral"]=np.rint(cross*100).clip(-32768,32767)
        out["station"]=np.rint(along*100)
        out["weights"]=np.rint(np.column_stack((powder,groom,rut,weight))*255).clip(0,255)
        if detail:
            # Follow the downhill cut, leaving the actual tape lines and
            # all approach/landing grids intact. Taper before the DEM seam.
            def ramp(x):
                t=np.clip(x,0,1)
                return t*t*(3-2*t)
            upper=ramp((s-2480)/920)*(1-ramp((s-5760)/850))
            outer=ramp((dist-width-.8)/2.9)*ramp((12.8-dist)/3.6)*ramp((branch-5.8)/3.8)
            uphill=ground(xy+perp[k]*np.sign(cross[:,None])*2.4)-raw
            cut=ramp((uphill+.12)/1.5)
            ridge=.64+.24*np.sin(s*.124+cross*.63)+.12*jitter
            h+=outer*(upper*(1.34*cut-.21)*ridge+woods*cut*.34)
            # All weights are continuous over the main line and forks.
            # Match the underlying DEM colour at the outer edge of a patch.
            verge=ramp((12.5-np.minimum(dist,branch))/5.)
            canopy=ramp((s-7340)/460)
            needle=canopy*(.75+.13*jitter+.1*np.sin(s*.24))
            stone=np.maximum(1-ramp((s-5680+110*jitter)/760),.67*(kind==GRAVEL))
            stone=np.maximum(stone,ramp((uphill-1.3)/1.6)*.62)
            width_mark=1.24+upper*(.76+.57*np.cos(s*.035))+.24*np.sin(s*.095)
            d=np.minimum(np.abs(cross-.21*np.sin(s*.18)),branch+.14)
            track=ramp((width_mark+.68+.18*jitter-d)/1.05)
            track*=1-.53*upper-.33*(kind==GRAVEL)
            track=np.maximum(track,.86*ramp((2.16-branch)/1.1))
            # Below the ice the worn soil, rather than an orange stripe,
            # indicates a shortcut. At the glacier keep the snow broken.
            out["weights"][:,3]=np.rint(255*cover*(1-.82*ramp((2.2-branch)/.9)))
            light=.86+.07*jitter+.085*np.sin(xy[:,1]*.183+xy[:,0]*.053)
            light+=.08*np.sin(s*.44+dist*.72)-.21*ripple-.14*(kind==GRAVEL)
            light+=.11*(kind==FAST)+.28*(kind==TRAIL)-.16*groove*cover
            distant=np.clip(np.sum(terrain**(1/2.2),axis=1)/600.,.32,.69)*255/165.
            light=verge*light+(1-verge)*distant
            if vista:
                # Below the snow line the second snow channel can carry
                # pavement. Keep the junctions rideable and unaltered.
                street=ramp((along-6920)/13)*ramp((7085-along)/16)*ramp((4.82-dist)/.83)
                out["weights"][:,1]=np.where(raw<400,np.rint(street*255),out["weights"][:,1])
                light+=street*(.86-light)
                # Cool the wooded shoulders and break up large continuous
                # fields without changing the surface ids or their grip.
                light*=1-canopy*verge*(.27-.15*track+.065*np.cos(along*.6))
                track*=1-.30*canopy
                needle+=canopy*.10
                if summit:
                    # Local shade, worn inside edges and dispersed grass margins.
                    # The readable singletrack can snake inside the wider rideable area.
                    meadow=ramp((along-5740)/400.)*(1-ramp((along-6870)/47.))
                    foot=ramp((along-7150)/320.)
                    sway=.39*np.sin(along*.18)+.31*np.sin(along*.081)
                    mark=np.abs(cross-sway)
                    wear=ramp((1.50+.15*jitter+.16*np.cos(along*.21)-mark)/1.13)
                    wear=np.maximum(wear,ramp((1.75-branch)/1.1))
                    track=track+(wear-track)*(meadow+foot)*verge
                    needle+=foot*(.15+.14*jitter)
                    light*=1.-foot*verge*(.25-.14*wear)
                    light*=1.-.22*upper*verge*(1.-track)
                    light*=1.-.17*cover*(.8+.2*jitter)
                    light+=.075*verge*np.sin(.51*along+.32*cross)
                    if relief and hardware is not None:
                        relief_profile(xy,along,cross,dist,k,branch,kind,h,light,stone,needle,track)
                        if traverse:
                            traverse_profile(xy,along,cross,dist,k,branch,raw,kind,h,light,
                                             stone,needle,track,out["weights"])
            out["biome"]=np.rint(np.column_stack((stone,needle,track,verge))*255).clip(0,255)
    out["rgb"]=np.rint(rgb).clip(0,255)
    out["z"]=np.rint(h*100)
    out["mat"]=kind
    out["light"]=np.clip(light*165,0,255)
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--snow",action="store_true")
    parser.add_argument("--field",action="store_true",help="Use V01 assets and fitted snow UVs")
    parser.add_argument("--detail",action="store_true",help="HD terrain cuts and surface masks")
    parser.add_argument("--vista",action="store_true",help="Mountain village and mixed forest")
    parser.add_argument("--summit",action="store_true",help="Alpine skyline and natural understory")
    parser.add_argument("--relief",action="store_true",help="Cut banks and worn alpine singletrack")
    parser.add_argument("--traverse",action="store_true",help="Windblown snow and hillside drainage")
    parser.add_argument("--rush",action="store_true",help="Open approaches and terrain-fitted rockfall")
    args=parser.parse_args()
    traverse=args.traverse or args.rush
    relief=args.relief or traverse
    summit=args.summit or relief
    vista=args.vista or summit
    detail=args.detail or vista
    field=args.field or detail
    snow=args.snow or field
    coarse,valley,guide,crc=read_map()
    target=OUT/"Traverse" if traverse else OUT/"Relief" if relief else OUT/"Summit" if summit else OUT/"Vista" if vista else OUT/"Detail" if detail else OUT/"Field" if field else OUT/"Snow" if snow else OUT
    if args.rush: target=OUT/"Rush"
    target.mkdir(exist_ok=True)
    base=(OUT/"Alpes.bin").read_bytes()
    if snow:
        base=snow_base(base)
        crc=struct.unpack_from('<I',base,12)[0]
        (target/"Alpes.bin").write_bytes(base)
    rgb=np.frombuffer(base,dtype="u1",count=8*(coarse.size+valley.size),
                      offset=16).reshape(-1,8)[:,4:7]**2.2
    base_rgb=rgb[:coarse.size].reshape(*coarse.shape,3)
    valley_rgb=rgb[coarse.size:].reshape(*valley.shape,3)
    main,metres=dense(guide)
    perp=normal(unit(np.gradient(main,axis=0)))
    main_tree=cKDTree(main)
    branches,objects,desc=design()
    branch_tree=cKDTree(np.vstack(branches))
    branch_z=np.concatenate([gaussian_filter1d(ground(b),5) for b in branches])
    branch_grad=np.vstack([unit(np.gradient(b,axis=0))*np.gradient(gaussian_filter1d(
        ground(b),5),.5)[:,None] for b in branches])
    # Fit anchors against the 08 bed. The 09 displacement mask protects
    # their complete spans, including the neighbouring interpolation cells.
    hardware=None
    objects=list(fit_roots(objects))
    if relief:
        hardware=cKDTree(np.vstack([np.linspace(a,b,33) for _,a,b,_ in objects]))
        cross_grade=gaussian_filter1d((ground(main+4*perp)-ground(main-4*perp))/8,10)
        tangent=unit(np.gradient(main,axis=0))
        deflection=gaussian_filter1d(np.sum(np.gradient(tangent,axis=0)*perp,axis=1)*40,14)
    coords=tiles()
    payload=bytearray()
    for u,v in coords:
        payload+=struct.pack("<HH",u,v)
    offsets=np.mgrid[0:17,0:17].reshape(2,-1).T[:,::-1]
    for i in range(0,len(coords),96):
        p=ORIGIN-(coords[i:i+96,None]*16+offsets).reshape(-1,2)*STEP
        payload+=classify(p).tobytes()
    if args.rush:
        objects=rush_features(objects,coords,payload)
    for kind,a,b,h in objects:
        payload+=struct.pack("<6i",kind,*np.rint(np.r_[a,b,h]*100).astype(int))
    for a,b in FORKS:
        payload+=struct.pack("<ii",a,b)
    version=b"TRLA" if traverse else b"TRL9" if relief else b"TRL8" if summit else b"TRL7" if vista else b"TRL6" if detail else b"TRL5" if field else b"TRL4" if snow else b"TRL3"
    if args.rush: version=b"TRLB"
    head=struct.pack("<4sIIIII",version,crc,len(coords),len(objects),len(FORKS),zlib.crc32(payload))
    (target/"Alpes.trails").write_bytes(head+payload)
    (target/"Forks.json").write_text(json.dumps(desc,indent=2))
    print("tiles, forks, counts by type",len(coords),len(desc),np.bincount([o[0] for o in objects]))
