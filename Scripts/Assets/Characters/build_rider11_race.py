"""Build the clothed Rider11 trial rig and baked Bike01 fitting actions, Blender 5.3.
All design coordinates in cm. Forward = -Y. Anatomical left = +X.
"""
import argparse
from collections import defaultdict
from math import acos, cos, sin, pi, tau, exp, radians, sqrt
from pathlib import Path
import random
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector as V, Matrix, Quaternion
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
SIDES = [(1, "_L"), (-1, "_R")]
X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
rng = random.Random(11)


def smooth(x):
    x = min(max(x, 0), 1)
    return x*x*(3-2*x)


def gradient(t, stops):
    if t <= stops[0][0]:
        return {stops[0][1]: 1}
    for (a, first), (b, second) in zip(stops, stops[1:]):
        if t <= b:
            w = smooth((t-a)/(b-a))
            if first == second:
                return {first: 1}
            return {first: 1-w, second: w}
    return {stops[-1][1]: 1}


def material(name, rgb, rough=.65, metal=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb,1)
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = m.diffuse_color
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    return m


def fabric(materials):
    # Tile a small twill normal, with two yarn directions and staggered crossing points.
    a,b = np.mgrid[0:256,0:256]
    u,v = a*tau/8,b*tau/8
    h = np.where((a//8+b//8)%4<2,np.cos(u),np.cos(v))
    dx,dy = np.gradient(h)
    pixels = np.stack((.5+dx*.23,.5+dy*.23,np.sqrt(1-.0529*(dx*dx+dy*dy)),np.ones_like(h)),axis=2)
    image = bpy.data.images.new("Rider11_Twill",width=256,height=256)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(pixels.astype(np.float32).ravel())
    image.pack()
    for mat in materials:
        tree = mat.node_tree
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        normal = tree.nodes.new("ShaderNodeNormalMap")
        normal.inputs["Strength"].default_value = .48
        tree.links.new(tex.outputs["Color"],normal.inputs["Color"])
        tree.links.new(normal.outputs["Normal"],tree.nodes["Principled BSDF"].inputs["Normal"])


def mesh(name, points, faces, mat, bind, sub=0, tint=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata([V(p)*.01 for p in points], [], faces)
    data.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(data)
    bm.free()
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    for f in data.polygons:
        f.use_smooth = True
    if tint:
        colors = data.color_attributes.new(name="Complexion", type="FLOAT_COLOR", domain="POINT")
        for p, c in zip(points, colors.data):
            c.color = (*tint(*p), 1)
        attr = mat.node_tree.nodes.new("ShaderNodeVertexColor")
        attr.layer_name = "Complexion"
        mat.node_tree.links.new(attr.outputs[0], mat.node_tree.nodes["Principled BSDF"].inputs[0])
    if isinstance(bind, str):
        obj.vertex_groups.new(name=bind).add(list(range(len(points))), 1, "REPLACE")
    else:
        for i, p in enumerate(points):
            for bone, weight in bind(*p).items():
                if weight > 0:
                    group = obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)
                    group.add([i], weight, "REPLACE")
    if sub:
        mod = obj.modifiers.new("Tailoring", "SUBSURF")
        mod.levels = mod.render_levels = sub
    return obj


def loft(name, rings, mat, bind, sub=1, closed=True, caps=True):
    n = len(rings[0])
    faces = []
    for row in range(len(rings)-1):
        for i in range(n if closed else n-1):
            a, b = row*n+i, row*n+(i+1)%n
            faces.append((a,b,b+n,a+n))
    if caps and closed:
        faces.extend([tuple(reversed(range(n))),tuple(range((len(rings)-1)*n,len(rings)*n))])
    obj = mesh(name, sum(rings, []), faces, mat, bind, sub)
    if mat in (slate,pants_mat):
        uv = obj.data.uv_layers.new(name="Weave")
        length = [0.]
        for r1,r2 in zip(rings,rings[1:]):
            length.append(length[-1]+sum((V(a)-V(b)).length for a,b in zip(r1,r2))/n)
        middle = rings[len(rings)//2]
        width = sum((V(a)-V(b)).length for a,b in zip(middle,middle[1:]+middle[:1]))
        for face in obj.data.polygons:
            seam = closed and {0,n-1}.issubset(i%n for i in face.vertices)
            for idx in face.loop_indices:
                r,c = divmod(obj.data.loops[idx].vertex_index,n)
                uv.data[idx].uv = (width*(n if seam and not c else c)/n/4,length[r]/4)
    return obj


def cord(name, path, radius, mat, bind, n=8, sub=1):
    pts = [V(p) for p in path]
    rings = []
    u = None
    for i, p in enumerate(pts):
        d = (pts[min(len(pts)-1,i+1)]-pts[max(0,i-1)]).normalized()
        if u is None:
            u = X if abs(d.x)<.85 else Y
        u = (u-d*u.dot(d)).normalized()
        v = d.cross(u)
        r = radius[i] if isinstance(radius,list) else radius
        rings.append([p+r*(cos(t*tau/n)*u+sin(t*tau/n)*v) for t in range(n)])
    return loft(name, rings, mat, bind, sub)


def profile(name, rows, mat, bind, n=24, ripple=0, sub=1):
    rings = []
    for x,y,z,w,d in rows:
        ring = []
        for j in range(n):
            a = j*tau/n
            f = ripple*(.6*sin(5*a+.24*z)+.4*sin(8*a-.4*z))
            ring.append((x+(w+f)*sin(a),y-(d+f)*cos(a),z))
        rings.append(ring)
    return loft(name,rings,mat,bind,sub)


def head():
    # Only the CC0 cranial topology and eye helpers are used, without identity targets.
    groups = defaultdict(list)
    verts = []
    for line in (ROOT/"Assets/Characters/Rider01/Source/base.obj").read_text().splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "g":
            group = t[1]
        if t[0] == "v":
            x,h,f = map(float,t[1:4])
            z = (h+8.18)*10
            y = 6.15-10*f
            # Shape jaw, mid-face, orbital openings and nose bridge in the same space as eyes.
            x *= 10.35+.9*exp(-((z-146)/3.4)**2)
            front = smooth((-y-2)/4)
            eye = front*exp(-((abs(x)-3.2)/2.0)**4-((z-154.65)/1.6)**2)
            y += front*(.73*exp(-((z-150.6)/2.6)**2-(x/1.3)**2)+.32*exp(-((z-147)/2.4)**2))
            y -= 4.6*(1-smooth((z-141)/3.5))
            z += 7.85-.22*(z-154.65)*eye
            if y>0 and z<155:
                y *= .74+.26*smooth((z-150)/5)
            verts.append(V((x,y,z)))
        if t[0] == "f":
            groups[group].append(tuple(int(i.split("/")[0])-1 for i in t[1:]))
    def convert(name, faces, mat, color, bind="Head"):
        ids = sorted({i for f in faces for i in f})
        index = {k:i for i,k in enumerate(ids)}
        return mesh(name, [verts[i] for i in ids], [tuple(index[j] for j in f) for f in faces],
                    mat, bind, 1, color)

    def tone(x,y,z):
        lip = smooth((-y-7.8)/1.1)*exp(-((z-155.35)/.8)**2-(x/2.7)**6)
        shade = .19*exp(-((z-163)/1.5)**2-((abs(x)-3.2)/2.3)**2)
        shade += .32*exp(-((z-158.1)/.46)**2-(x/1.5)**4)
        shade += .52*exp(-((z-155.35)/.23)**2-(x/2.45)**6)
        blush = exp(-((z-159.5)/2.6)**2-((abs(x)-5)/2.3)**2)
        shade *= smooth((-y-3)/3)
        return ( .426+.038*blush-.12*lip-.49*shade, .201-.134*lip-.032*blush-.27*shade,
                .119-.055*lip-.014*blush-.16*shade)

    face = [f for f in groups["body"] if all(verts[i].z>148.1 and abs(verts[i].x)<10 for i in f)]
    convert("Head and neck",face,material("Skin",(1,1,1),.52),tone,
            lambda x,y,z: gradient(z,[(149,"Neck"),(153,"Head")]))
    bvh = BVHTree.FromPolygons(verts,face)
    def surface(x,z):
        hit = bvh.ray_cast(V((x,-25,z)),Y)[0]
        return hit.y if hit else -5
    for s, tag in SIDES:
        def iris(x,y,z):
            r = sqrt((x-s*3.19)**2+((z-162.52)*1.32)**2)
            if r<.31 or .55<r<.64:
                return (.009,.006,.006)
            if r<.64:
                return (.083,.038,.017)
            return (.63,.56,.47)
        convert("Eyes"+tag,groups["helper-"+tag[1].lower()+"-eye"],material("Sclera"+tag,(1,1,1),.25),iris)
        arch = []
        for j in range(12):
            t = j/11
            x = s*(1.38+t*4.23)
            z = 164.21+.37*sin(t*2.9)-.20*t**4
            arch.append((x,surface(x,z)-.075,z))
        cord("Brow"+tag,arch,[.07,.19,.25,.265,.27,.27,.255,.22,.19,.145,.08,.015],hair,"Head")
    # Curved cap with higher forehead, close temples, short nape and a displaced parting.
    def cap(a,t):
        front = smooth((cos(a)-.39)/.39)
        base = 158.6+3.4*cos(a)+6.5*front+.26*sin(6*a)+5.6*exp(-((cos(a)-.04)/.36)**4)
        p = acos((base-163)/12)*(1-t)
        normal = V((sin(a)*sin(p),-cos(a)*sin(p),cos(p)))
        center = V((0,.2,163))
        hit = bvh.ray_cast(center+normal*21,-normal)[0]
        if hit is None:
            hit = center+normal*9
        vol = .46+1.6*max(0,cos(p))**2+.24*sin(3*a)*sin(p)
        return hit+normal*vol+V((-.5,0,.25))*t
    loft("Taper fade",[[cap(i*tau/80,t) for i in range(80)]
                     for t in (0,.012,.03,.05,.08,.12,.16,.2,.26,.32,.39,.47,.56,.68,.82,.95,.99)],hair,"Head")
    for s in (-1,1):
        for j in range(36):
            t = j/35
            a = .34+s*(.02+(.82 if s>0 else 1.46)*t)
            height = (.82 if s<0 else .48)*(1-.54*t)+.025*cos(j*2.3)
            path = []
            for k in (0,.09,.25,.43,.61,.78,1):
                angle = a-s*(.17 if s<0 else .045)*sin(k*pi)+s*.44*k*k
                lift = (1.48 if s<0 else .53)+.14*sin(j*.81)
                path.append(cap(angle,height*k)+V((0,-.81,lift))*sin(k*pi))
            path[0].z -= rng.uniform(0,.65)
            cord("Swept fringe",path,[.015,.42,.69,.8,.72,.45,.025],
                 sheen if j%5==0 else hair,"Head",6)
    for j in range(68):
        a = 1.12+j*.06
        path = [cap(a+.14*k,.01+.48*k)+V((sin(a),-cos(a),.15))*.09 for k in (0,.1,.31,.58,.8,1)]
        cord("Short layers",path,[.01,.13,.18,.17,.13,.01],hair,"Head",5)
    for j in range(14):
        t = j/13
        cord("Falling lock",[(2+t,-8.1,171),(2-t,-10,169.7),
             (1-t,-10.3,168.8),(-.55-t,-9.7,167.3),(-1.4-t,-9.2,166.3+rng.random())],
             [.31,.37,.29,.115,.01],hair,"Head",6)


def trunk(x,y,z):
    return gradient(z,[(96,"Pelvis"),(108,"Spine01"),(121,"Spine02"),(137,"Chest")])


def jacket():
    body = [(87,18.9,14.2),(89,19,14.2),(94,19,13.5),(103,17.8,12.4),(114,15.8,10.7),(127,19,12.3),
            (135,20,12),(141,19,10),(144,14,8),(146,7.4,7),(149.8,6,6)]
    profile("Base layer",[(0,0,z,w,d) for z,w,d in body],black,trunk,36,.24)
    profile("Crew neck",[(0,0,z,r,r) for z,r in [(145,7.5),(148,7.1),(150.7,6.3),(150.8,4.8)]],rib,trunk)
    # Front edges and pocket welts follow the same drape as the outer fabric.
    rows = [(87,20.5,14.3),(90,20.6,14.6),(92,21.2,14.9),(94,21.1,15.2),
            (95,20.4,14.6),(98,21.1,15.2),(102,20,14.8),(107,19,14.3),
            (115,18.6,13.5),(123,20,14.3),(132,22.2,15.3),(138,23.5,14.5),
            (142,22,13.5),(145,18.5,11.7),(147.4,12.6,9),(148,8.5,7)]
    def cloth(row,t,pad=0):
        z,w,d = row
        a = .36+.13*sin((z-90)/18)+t*(tau-.72-.26*sin((z-90)/18))
        f = .62*sin(9*a+.084*z)+.31*cos(15*a-.17*z)+.25*sin(5*a+.45*z)
        return V(((w+f+pad)*sin(a),-(d+f+pad)*cos(a),z+.48*sin(3*a+.15*z)))
    shell = loft("Split front softshell",[[cloth(row,j/56) for j in range(57)] for row in rows],
                 slate,trunk,1,False)
    thick = shell.modifiers.new("Turned lining","SOLIDIFY")
    thick.thickness = .003
    loft("Ribbed waistband",[[cloth(row,j/56,.34) for j in range(57)] for row in rows[:3]],
         rib,trunk,1,False)
    for s, tag in SIDES:
        edge = [cloth(row,0 if s>0 else 1,.18) for row in rows]
        cord("Zipper tape"+tag,edge,.49,black,trunk)
        cord("Zip coil"+tag,[v-Y*.4 for v in edge],.135,metal,trunk)
        def at(row,t,pad=.4):
            return cloth(row,t if s>0 else 1-t,pad)
        pocket = [at(row,.114-.011*i) for i,row in enumerate(rows[4:9])]
        cord("Pocket welt"+tag,pocket,.59,rib,trunk)
        cord("Pocket zipper"+tag,[p-Y*.43 for p in pocket],.13,metal,trunk)
        cord("Pull tab"+tag,[pocket[-1]-.6*Y,pocket[-1]-Y-Z*2],.24,mint,trunk,8,0)
        seam = [at(row,.167-.016*i) for i,row in enumerate(rows[9:])]
        cord("Raglan tape"+tag,seam,.35,rib,trunk)
        cord("Reflective insert"+tag,seam[1:4],.19,mint,trunk)
    # Two slanted 1s inset on the jacket back. Project the print onto the smoothed fabric.
    graph = bpy.context.evaluated_depsgraph_get()
    back = shell.evaluated_get(graph)
    for offset in (-3.6,3.6):
        stripe = []
        for j in range(24):
            z = 111+j
            mid = offset-(z-122)*.16
            l = mid-1.55
            right = mid+1.55+3.4*max(0,1-abs(z-130)/3)
            band = []
            for k in range(6):
                x = l+(right-l)*k/5
                ok,hit,_,_ = back.ray_cast(V((x,35,z))*.01,-Y)
                if not ok:
                    raise ValueError("Back print missed jacket")
                band.append(hit*100+Y*.095)
            stripe.append(band)
        loft("Eleven",stripe[3:],ice,trunk,1,False)
        loft("Jade stripe",stripe[:3],mint,trunk,1,False)
    hood = []
    for w,d,z in [(7,6,146),(13,7,141),(16,10,139),(17,11,142),(16,10,148),(14,8,151),(12,6,148)]:
        hood.append([(w*sin(a),2-d*cos(a)+3.1*(1-cos(a)),z-3*cos(a)-10*(1-cos(a))**2/4)
                     for a in [(.47+5.34*j/40) for j in range(41)]])
    loft("Folded hood",hood,slate,trunk,2,False)
    cord("Hood binding",[(V(a)+4*V(b)+V(c))/6 for a,b,c in zip(*hood[-3:])],.35,rib,trunk)
    for s,tag in SIDES:
        p = V((s*7.1,-8.6,146.5))
        cord("Drawcord"+tag,[p,p-Y*4-Z*3,p-Y*6.5-Z*9,p-Y*7-Z*14],.24,black,trunk)
        cord("Aglet"+tag,[p-Y*7-Z*13.8,p-Y*7.1-Z*15.5],.27,metal,trunk,8,0)


def arm(s,tag):
    def bind(x,y,z):
        return gradient(z,[(84,"Hand"+tag),(90,"LowerArm"+tag),(104,"LowerArm"+tag),
                           (119,"UpperArm"+tag),(139,"UpperArm"+tag),(148,"Clavicle"+tag)])
    rows = [(86,29,-6,3.8),(88,29,-5.8,4.1),(91,29,-5,4.2),(92,29,-5,5.6),
            (94,29,-4.6,6.1),(95,29,-4.2,5.4),(98,29,-3,6),(104,28.5,-1,6.6),
            (108,28,1,6.6),(110,28,1.6,6),(112,27.7,1.8,7),(114,27,1.8,6.5),
            (117,27,1.6,7.4),(125,25.4,.9,7.3),(133,23.4,0,7.9),
            (139,21.8,0,8.4),(144,20.5,0,7.1),(146,18,0,5),(147,16,0,2.6)]
    def sleeve(seq,pad=0):
        return [(s*x,y,z,r*.93+pad,r*1.02+pad) for z,x,y,r in seq]
    profile("Articulated sleeve"+tag,sleeve(rows),slate,bind,28,.45)
    profile("Stretch cuff"+tag,sleeve(rows[:3],.41),rib,bind,28,.13)
    profile("Elbow patch"+tag,sleeve(rows[7:13],.34),rib,bind,28,.43)
    for z,h,mat in [(125,1.5,mint),(128,.53,ice)]:
        profile("Visibility band"+tag,[(s*(25.4-i*.23),.9-i*.1,z+i,7.41,8.04)
                                         for i in (0,h*.12,h*.88,h)],mat,bind,28,.3)
    hand = "Hand"+tag
    profile("Glove"+tag,[(s*x,y,z,w,d) for x,y,z,w,d in
            [(28,-7,76.8,1.7,4),(28.5,-7,78,2.25,4.6),(29,-6.6,82,2.55,4.7),
             (29,-6,86,2.4,3.7),(29,-6,88,2.6,3.6)]],black,hand)
    for i in range(4):
        y = -10+i*2.08
        length = [6.9,7.6,7,5.5][i]
        path = [(s*x,y+dy,78.7-h*length) for x,dy,h in
                [(28.3,0,0),(28.4,0,.25),(27.6,0,.59),(25.6,.07,.77),(23.7,.12,.66),(23,.15,.46)]]
        cord("Finger"+tag,path,[1.23,1.13,1.06,.97,.82,.36],rib,
             lambda x,y,z: gradient(z,[(75.9,"Fingers"+tag),(78,hand)]),10)
    cord("Thumb"+tag,[(s*28,-9,83),(s*26,-11,81),(s*24,-11.6,78),
                      (s*23,-11,76),(s*23,-10,75)],[1.7,1.65,1.44,1.23,.56],black,hand,10)
    cord("Glove trim"+tag,[(s*30.25,-10,81),(s*31.7,-7,80),(s*30.2,-3.8,81)],.28,mint,hand)


def leg(s,tag):
    def bind(x,y,z):
        return gradient(z,[(8,"Foot"+tag),(15,"Calf"+tag),(43,"Calf"+tag),(59,"Thigh"+tag),
                           (82,"Thigh"+tag),(99,"Pelvis")])
    rows = [(10,14,0,4,4.7),(13,14,0,4.8,5),(16,14,0,5.6,5.7),(18,14,0,5,5.1),
            (22,14,0,5.45,6.1),(32,13.5,0,6.2,7.3),(39,13,-1,6,7.6),
            (45,12.5,-2.4,6,7),(50,12,-3,6.9,7.7),(55,12,-3,7,8),(58,12,-2,7.6,8),
            (61,11.8,-2,7.25,8.8),(69,11.2,-1.7,8.2,9.4),(79,10,-.7,9.45,11.1),
            (85,9,0,9.8,11.5),(94,8,0,9.2,11.4),(101,8,0,8.4,10)]
    def pants(seq,pad=0):
        return [(s*x,y,z,w+pad,d+pad) for z,x,y,w,d in seq]
    profile("Tapered trail pant"+tag,pants(rows),pants_mat,bind,28,.37)
    profile("Knee sleeve"+tag,pants(rows[6:11],.38),black,bind,28,.23)
    profile("Knee shield"+tag,[(s*12,y,z,w,d) for y,z,w,d in
            [(-8,42,2,1),(-8.6,44,4,1.7),(-9.6,50,5.9,2.75),(-9,56,5.6,2.55),
             (-8,58,3,1.8)]],rib,bind)
    cord("Knee reflector"+tag,[(s*8,-10.8,54),(s*12,-12.43,53),(s*16,-10.8,54)],.21,ice,bind)
    foot = "Foot"+tag
    # Cross-sections run from toe to heel. The contact patch is flat at z=0.
    def shoe(name,rows,mat):
        rings = []
        for y,w,b,h in rows:
            rings.append([(s*14+u*w,y,b+v*(h-b)) for u,v in
                 [(-.95,0),(.95,0),(1,0),(1,.45),(.83,.93),(.4,1),(-.4,1),(-.83,.93),(-1,.45),(-1,0)]])
        loft(name+tag,rings,mat,lambda x,y,z: gradient(y,[(-18,'Toe'+tag),(-11,foot)]))
    tread = [(-21,2,1.2),(-20.3,4,.65),(-17.5,5.7,0),(-13,5.85,0),(-6,5.6,0),
             (0,4.8,0),(6,4.9,0),(7,3.6,.3),(7.3,2,.7)]
    shoe("Outsole",[(y,w,b,2.7+b*.4) for y,w,b in tread],black)
    shoe("Midsole",[(y,w+.035,b*.4+1.72,b*.44+3.05) for y,w,b in tread],ice)
    shoe("Flat pedal trainer",[(y,w-.22,2.32,h) for (y,w,b),h in
                              zip(tread,[4,5.2,6.1,7.5,11,14.3,13.3,10,6])],slate)
    for i in range(5):
        y,z = -13+i*1.7,7.25+i*.78
        for d in (-1,1):
            cord("Lacing"+tag,[(s*14+u,y+v*d,z+w+v*.42*d+.59)
                 for u,v,w in [(-3.25,-.8,-.96),(0,0,.58),(3.25,.8,-.96)]],.21,black,foot,6)
    for d in (-1,1):
        cord("Shoe flash"+tag,[(s*14+d*x,y,z) for x,y,z in
             [(5.46,-13,4.2),(5.35,-9,4.9),(4.83,-4,6),(4.5,2,8.3)]],.37,mint,foot)


def outfit():
    profile("Hip yoke",[(0,0,z,w,d) for z,w,d in [(82,8,8),(85,16.8,10.5),(92,17.4,11.7),
            (98,17,12),(102,16,11)]],pants_mat,trunk,32)
    jacket()
    for s,tag in SIDES:
        arm(s,tag)
        leg(s,tag)


def batch_export(rig):
    # Keep the .blend layered. Merge by material on the export copy only.
    grouped = defaultdict(list)
    for obj in list(rig.children):
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            if mod.type!="ARMATURE":
                bpy.ops.object.modifier_apply(modifier=mod.name)
        grouped[obj.data.materials[0]].append(obj)
    for mat,items in grouped.items():
        if len(items)<2:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        for obj in items:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = items[0]
        bpy.ops.object.join()
        # Subdivision can overshoot unit weights by one float32 ULP.
        for v in items[0].data.vertices:
            for influence in v.groups:
                if 1 < influence.weight <= 1.000001:
                    influence.weight = 1.0
        if items[0].data.validate(verbose=True):
            raise ValueError(f"Invalid export mesh {mat.name}")
        items[0].name = "Rider11_"+mat.name.replace(" ","")


def skeleton():
    bpy.ops.object.armature_add(enter_editmode=True)
    rig = bpy.context.object
    rig.name = "Rider11Race"
    bones = rig.data.edit_bones
    bones.remove(bones[0])

    def add(name,p,q,parent=None):
        bone = bones.new(name)
        bone.head, bone.tail = V(p)*.01,V(q)*.01
        if parent:
            bone.parent = bones[parent]
    add("Root",(0,0,0),(0,0,10))
    parent = "Root"
    for name,z,end in [("Pelvis",94,101),("Spine01",101,115),("Spine02",115,130),
                       ("Chest",130,145),("Neck",145,155),("Head",155,174)]:
        add(name,(0,0,z),(0,0,end),parent)
        parent = name
    for s,t in SIDES:
        shoulder,elbow,wrist = (s*20,0,143),(s*27.5,2,112),(s*29,-6,86)
        hip,knee,ankle = (s*10,0,94),(s*12,-3,51),(s*14,0,9)
        add("Clavicle"+t,(s*3,0,141),shoulder,"Chest")
        add("UpperArm"+t,shoulder,elbow,"Clavicle"+t)
        add("LowerArm"+t,elbow,wrist,"UpperArm"+t)
        add("Hand"+t,wrist,(s*28,-7,77),"LowerArm"+t)
        add("Fingers"+t,(s*28,-7,77),(s*26,-7,72),"Hand"+t)
        add("Palm"+t,(s*25.2,-7,78),(s*25.2,-10,78),"Hand"+t)
        add("Thigh"+t,hip,knee,"Pelvis")
        add("Calf"+t,knee,ankle,"Thigh"+t)
        add("Foot"+t,ankle,(s*14,-14,4),"Calf"+t)
        add("Toe"+t,(s*14,-14,4),(s*14,-20,4),"Foot"+t)
        for name,y in [("Sole",-9),("Heel",5),("Tip",-19)]:
            add(name+t,(s*14,y,0),(s*14,y,-2),"Toe"+t if name=="Tip" else "Foot"+t)
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.data.display_type = "STICK"
    for obj in list(bpy.context.scene.objects):
        if obj.type=="MESH":
            obj.parent = rig
            obj.modifiers.new("Race skin","ARMATURE").object = rig
    return rig


def bike_fit(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    bpy.context.view_layer.update()
    nodes = bpy.data.objects
    origin = nodes["CrankPivot"].matrix_world.translation
    contacts = {}
    for s,t in SIDES:
        grip = nodes["Grip"+t]
        pedal = nodes["Pedal"+t].matrix_world.translation
        sole = nodes["PedalContact"+t].matrix_world.translation
        contacts[t] = (grip.matrix_world.translation.copy(), V(grip["axis_blender"]).normalized(),
                       pedal-origin,origin+(sole-pedal))
    return contacts


def animate(rig,contacts):
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_end = 61
    rig.animation_data_create()
    bones = rig.pose.bones

    def apply(name,rotation,origin=None):
        b = bones[name]
        m = rotation.to_matrix().to_4x4() @ b.bone.matrix_local
        m.translation = origin if origin is not None else b.head.copy()
        b.matrix = m
        bpy.context.view_layer.update()

    def solve(a,b,target,pole):
        origin = bones[a].head.copy()
        d = target-origin
        u = d.normalized()
        l,r = bones[a].length,bones[b].length
        if not abs(l-r)<d.length<l+r:
            raise ValueError(f"{a} out of reach {d.length} vs {l+r}")
        proj = (l*l-r*r+d.length_squared)/(2*d.length)
        joint = origin+u*proj+(pole-u*pole.dot(u)).normalized()*sqrt(l*l-proj*proj)
        for name,direction in ((a,joint-origin),(b,target-joint)):
            bone = bones[name].bone
            apply(name,(bone.tail_local-bone.head_local).rotation_difference(direction))

    def ride(phase):
        # Standing on Bike01. Match the authored crank angle and opposite platform.
        apply("Pelvis",Quaternion(X,.18),V((0,.205,1.096+.012*sin(phase*2))))
        for name,degrees in [("Spine01",35),("Spine02",45),("Chest",49),("Neck",26),("Head",8)]:
            apply(name,Quaternion(X,radians(degrees)))
        for s,t in SIDES:
            grip,axle,throw,center = contacts[t]
            cross = V((-axle.y*s,axle.x*s,0)).normalized()
            rotation = Matrix((axle.cross(cross),axle,cross)).transposed().to_quaternion()
            palm = bones["Palm"+t].bone.head_local-bones["Hand"+t].bone.head_local
            solve("UpperArm"+t,"LowerArm"+t,grip-rotation@palm,V((s*.84,1,.1)))
            apply("Hand"+t,rotation)
            pedal = center+Quaternion(X,phase)@throw
            solve("Thigh"+t,"Calf"+t,pedal+V((0,.09,.09)),V((s*.18,-1,0)))
            apply("Foot"+t,Quaternion())

    for label,count in [("RaceIdle",61),("RaceLook",61),("RacePedal",31)]:
        rig.animation_data.action = None
        for b in bones:
            b.matrix_basis = Matrix.Identity(4)
        clip = bpy.data.actions.new(label)
        rig.animation_data.action = clip
        previous = {}
        for frame in range(1,count+1):
            phase = tau*(frame-1)/(count-1)
            if label=="RacePedal":
                ride(phase)
            else:
                bones["Spine02"].rotation_quaternion = Quaternion(X,.019*sin(phase))
                for s,tag in SIDES:
                    finger = bones["Fingers"+tag]
                    q = finger.bone.matrix_local.to_quaternion()
                    finger.rotation_quaternion = q.inverted() @ Quaternion(Y,-s*.57) @ q
                look = (1-cos(phase))*.5 if label=="RaceLook" else 0
                for part,angle in (("Chest",.096),("Neck",.13),("Head",.35)):
                    b = bones[part]
                    q = b.bone.matrix_local.to_quaternion()
                    b.rotation_quaternion = q.inverted() @ Quaternion(Z,angle*look) @ q
            for b in bones:
                q = b.rotation_quaternion.copy()
                if b.name in previous and q.dot(previous[b.name])<0:
                    q.negate()
                    b.rotation_quaternion = q
                previous[b.name] = q
                b.keyframe_insert("rotation_quaternion",frame=frame)
                if b.name=="Pelvis":
                    b.keyframe_insert("location",frame=frame)
        clip.use_fake_user = True
    rig.animation_data.action = bpy.data.actions["RaceIdle"]
    scene.frame_set(1)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--bike",type=Path,default=ROOT/"Assets/Vehicles/Bikes/Bike01/Export/Bike01.glb")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    dest = args.out.resolve()
    contacts = bike_fit(args.bike.resolve())
    dest.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    hair = material("Soft black",(.006,.004,.003),.64)
    sheen = material("Chestnut",(.013,.009,.007),.61)
    slate = material("Graphite",(.026,.034,.042),.78)
    rib = material("Rib knit",(.016,.021,.026))
    black = material("Onyx",(.009,.013,.019))
    pants_mat = material("Technical twill",(.028,.036,.052))
    mint = material("Alpine jade",(.033,.57,.48),.44)
    ice = material("Ice",(.53,.64,.62),.5)
    metal = material("Gunmetal",(.21,.25,.28),.39,.7)
    fabric([slate,pants_mat])
    head()
    outfit()
    rig = skeleton()
    animate(rig,contacts)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                space = area.spaces.active
                space.region_3d.view_location = (0,0,.9)
                space.region_3d.view_distance = 2.9
                space.region_3d.view_rotation = V((-.3,1,-.08)).to_track_quat("-Z","Y")
                space.shading.color_type = "MATERIAL"
                space.overlay.show_overlays = False
    bpy.ops.wm.save_as_mainfile(filepath=str(dest/"Rider11Race.blend"))
    batch_export(rig)
    bpy.ops.export_scene.gltf(filepath=str(dest/"Rider11Race.glb"),export_format="GLB",
        export_apply=True,export_animation_mode="ACTIONS",export_anim_single_armature=True,
        export_force_sampling=True,export_extras=True)
