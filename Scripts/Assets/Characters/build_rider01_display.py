"""Blender rebuild for the Loïc Bruni character selection asset."""

from collections import defaultdict
from math import atan2, cos, exp, pi, sin, tau
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parents[3] / "Assets/Characters/Rider01/Source"
OUT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
weights = {}
Z_FLOOR = 8.18
SCALE = .1035


def weave_image():
    cached = bpy.data.images.get("Woven textile normal")
    if cached:
        return cached
    size = 1024
    u, v = np.meshgrid(np.arange(size)/size, np.arange(size)/size)
    sin_pattern = np.sin(tau*75*u)*np.cos(tau*39*v)
    h = .72*sin_pattern + .28*np.sin(tau*146*u+tau*2*v)
    nx = (np.roll(h,1,axis=1)-np.roll(h,-1,axis=1))*.18
    ny = (np.roll(h,1,axis=0)-np.roll(h,-1,axis=0))*.18
    scale = np.sqrt(nx*nx+ny*ny+1.)
    channels = np.stack((.5+.5*nx/scale,.5+.5*ny/scale,.5+.5/scale,np.ones_like(h)),axis=-1)
    image = bpy.data.images.new("Woven textile normal",size,size,alpha=True)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(channels.astype(np.float32).ravel())
    image.pack()
    return image


def pbr(name, color, roughness, texture=None, cloth=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    if texture:
        image = nodes.new("ShaderNodeTexImage")
        image.image = bpy.data.images.load(str(HERE / texture), check_existing=True)
        links.new(image.outputs["Color"], bsdf.inputs["Base Color"])
    if cloth:
        bsdf.inputs["Sheen Weight"].default_value = .17
        fine = nodes.new("ShaderNodeTexImage")
        fine.image = weave_image()
        normal = nodes.new("ShaderNodeNormalMap")
        normal.inputs["Strength"].default_value = .62
        links.new(fine.outputs["Color"], normal.inputs["Color"])
        links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def geometry(name, verts, polygons, mat, influences, tex=None, paint=None):
    m = bpy.data.meshes.new(name)
    m.from_pydata(verts, [], polygons)
    m.update()
    obj = bpy.data.objects.new(name, m)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    for poly in m.polygons:
        poly.use_smooth = True
    if tex:
        uv = m.uv_layers.new()
        for poly in m.polygons:
            for loop in poly.loop_indices:
                uv.data[loop].uv = tex(m.loops[loop].vertex_index, poly.index)
    if paint:
        color = m.color_attributes.new(name="Tint", type="FLOAT_COLOR", domain="POINT")
        for i, vertex in enumerate(verts):
            color.data[i].color = (*paint(vertex), 1)
    weights[obj] = influences
    return obj


def station_value(stations, index, t):
    a, b, c, d = [np.array(stations[min(len(stations)-1, max(index + j, 0))])
                  for j in (-1, 0, 1, 2)]
    return .5*((2*b)+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t)


def sweep(name, stations, mat, influence, sides=64, rows=8, cloth=0., chest=False, axis=(1, 0, 0)):
    """Sections give a center and transverse radii. The radial folds follow the material."""
    samples=[station_value(stations, i, j/rows) for i in range(len(stations)-1) for j in range(rows)]
    samples.append(np.array(stations[-1]))
    verts, faces = [], []
    for i, (x, y, z, rx, ry) in enumerate(samples):
        before=samples[max(0,i-1)]
        after=samples[min(i+1,len(samples)-1)]
        tangent=Vector(after[:3]-before[:3]).normalized()
        h=Vector(axis)
        h=(h-tangent*h.dot(tangent)).normalized()
        v=tangent.cross(h).normalized()
        for j in range(sides):
            phi=tau*j/sides
            wrinkle=cloth*(.58*sin(95*z+2.1*cos(3*phi))*cos(phi+1)
                            +.24*cos(155*z+4*phi)+.18*sin(227*z-5*phi))
            verts.append(Vector((x,y,z))+h*((rx+wrinkle)*cos(phi))+v*((ry+wrinkle)*sin(phi)))
    for i in range(len(samples)-1):
        for j in range(sides):
            k=(j+1)%sides
            faces.append((i*sides+j, i*sides+k, (i+1)*sides+k, (i+1)*sides+j))
    faces.extend([tuple(reversed(range(sides))),tuple((len(samples)-1)*sides+i for i in range(sides))])

    def uv(index, polygon):
        i,j=divmod(index,sides)
        if chest:
            # Front graphic placed across the entire chest, with enough red padding for sides.
            sector=j/sides
            if .5<sector<1:
                u=.5+.50*cos(sector*tau)
            else:
                u=.004 if j>sides//4 else .996
            if polygon<len(faces)-2 and polygon%sides==sides//2-1:
                u=.004
            return u, min(.997,max(.003,(verts[index].z-1.04)/.452))
        return ((1 if j==0 and polygon%sides==sides-1 else j/sides), i/(len(samples)-1))

    return geometry(name,verts,faces,mat,influence,uv)


def fixed(name):
    return lambda v: [(name, 1.)]


def blend(z, lo, hi, lower, upper):
    a=max(0.,min(1.,(z-lo)/(hi-lo)))
    a=a*a*(3-2*a)
    return [(lower,1.-a),(upper,a)]


def ellipsoid(name, location, scale, mat, bone, segments=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=segments//2, location=location)
    obj=bpy.context.object
    obj.name=name
    obj.scale=scale
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth=True
    weights[obj]=fixed(bone)
    return obj


def tube(name, points, radii, mat, bone, axis=(1,0,0)):
    return sweep(name,[(*p,r,r) for p,r in zip(points,radii)],mat,fixed(bone),12,4,axis=axis)


def meter(v):
    return (v[0]*SCALE,-v[2]*SCALE+.035,(v[1]+Z_FLOOR)*SCALE)


def anatomy():
    verts, polys, group = [], defaultdict(list), ""
    for line in (HERE/"base.obj").read_text(encoding="utf-8").splitlines():
        terms=line.split()
        if not terms:
            continue
        if terms[0]=="v":
            verts.append([float(x) for x in terms[1:4]])
        elif terms[0]=="g":
            group=terms[1]
        elif terms[0]=="f":
            polys[group].append(tuple(int(x.split("/")[0])-1 for x in terms[1:]))
    verts=np.array(verts)
    for target, strength in (("caucasian-male-young.target",1.),("universal-male-young-maxmuscle-averageweight.target",.35)):
        for line in (HERE/target).read_text(encoding="utf-8").splitlines():
            terms=line.split()
            if len(terms)==4 and terms[0].isdigit():
                verts[int(terms[0])]+=strength*np.array([float(x) for x in terms[1:]])

    for vertex in verts:
        x,z,front=vertex
        if z>6.75:
            vertex[0]*=1.035
            vertex[2]+=.125*exp(-((z-7.55)/.39)**2-(x/.5)**2)*max(0,min(1,front))
        if 6.47 < z < 7.10:
            vertex[0]*=.49+.51*(z-6.47)/.63
            vertex[2]=.25+(vertex[2]-.25)*(.78+.22*(z-6.47)/.63)

    def convert(name, faces, mat, paint):
        used=sorted({v for f in faces for v in f})
        remap={v:i for i,v in enumerate(used)}
        return geometry(name,[Vector(meter(verts[v])) for v in used],
                        [tuple(remap[v] for v in f) for f in faces],mat,fixed("head"),paint=paint)

    def tone(v):
        x,y,z=v
        f=exp(-((z-1.632)/.082)**2)*(1-exp(-abs(x)*28))
        lip=exp(-((z-1.628)/.008)**2-(x/.038)**4)*max(0.,min(1.,(-y-.083)*125))
        jaw=exp(-((z-1.603)/.034)**2)*max(0.,min(1.,(-y-.035)*14))
        noise=.009*sin(x*370+z*95)+.005*cos(y*333+z*464)
        cx=abs(x)
        brow=.83*exp(-((z-1.719-.006*sin((cx-.025)*57))/.0063)**2-((cx-.045)/.027)**6) if y<-.079 else 0.
        base=(.56+.05*f-.10*lip-.058*jaw+noise,.289+.006*f-.10*lip-.04*jaw+noise,
              .181-.012*f-.065*lip-.012*jaw+noise)
        return tuple(c*(1-brow) + q*brow for c,q in zip(base,(.061,.033,.018)))

    face=convert("Head • anatomically sculpted", [f for f in polys["body"]
        if all(verts[i,1]>=6.47 and abs(verts[i,0])<1.8 for i in f)],skin,tone)
    modifier=face.modifiers.new("Smooth sculpt subdivision","SUBSURF")
    modifier.levels=modifier.render_levels=1

    for side in ("l","r"):
        name="helper-"+side+"-eye"
        center=np.mean([verts[i] for i in sorted({v for f in polys[name] for v in f})],axis=0)
        cx,_,cz=meter(center)
        def eye(v):
            r=((v.x-cx)**2+(v.z-cz)**2)**.5
            if r<.0040: return .013,.010,.008
            if r<.0071: return .104,.070,.035
            return .61,.535,.456
        convert("Eyeball • "+side,polys[name],eyes,eye)
    hairline = lambda v: v[1] > 8.22 + .55*max(0.,min(1.,v[2]-.25)) + .065*sin(v[0]*7)
    hair_faces=[f for f in polys["body"] if all(hairline(verts[i]) for i in f)]
    scalp=convert("Hair • fitted side sweep",hair_faces,hair,lambda v:(.042,.024,.014))
    for vert in scalp.data.vertices:
        x,y,z=vert.co
        crown=min(1.,max(0.,(z-1.704)/.10))
        vert.co.x=x*(1.012+.075*crown)+.012*crown*crown
        vert.co.y=.005+(y-.005)*(1.014+.087*crown)
        vert.co.z=z+.003+.018*crown*crown+.0022*sin(x*275+y*104)*crown
    smoothing=scalp.modifiers.new("Fitted scalp and unified swept silhouette","SUBSURF")
    smoothing.levels=smoothing.render_levels=3
    bpy.context.view_layer.objects.active=scalp
    bpy.ops.object.modifier_apply(modifier=smoothing.name)
    strand_tint=scalp.data.color_attributes["Tint"]
    for vertex in scalp.data.vertices:
        x,y,z=vertex.co
        angle=atan2(x,y-.013)
        flow=angle+(z-1.73)*4.7
        grain=.005*sin(83*flow)+.008*sin(41*flow+3*sin(z*53))+ .009*sin(11*flow)
        color=tuple(max(.005,c+grain*f) for c,f in zip((.035,.019,.009), (1.,.65,.41)))
        strand_tint.data[vertex.index].color=(*color,1.)


def outfit():
    torso=lambda v: blend(v.z,1.12,1.39,"spine","chest")
    sweep("Jersey • 4K UV chest and back",[
        (0,.027,1.012,.143,.092), (0,.017,1.074,.160,.099), (0,.010,1.157,.166,.105),
        (0,.007,1.245,.158,.116),(0,.001,1.334,.179,.120),
        (0,.002,1.425,.197,.113),(0,.006,1.485,.159,.093),
        (0,.006,1.521,.104,.073),(0,.002,1.531,.070,.062),
    ],jersey,torso,96,10,.0045,True)
    sweep("Collar • double knit piping",[(0,.002,1.525,.084,.071),(0,.002,1.532,.077,.067),
                                      (0,.001,1.538,.073,.063)],cuff,fixed("chest"))
    yoke=sweep("Trousers • hip yoke",[(0,.018,.862,.135,.086),(0,.025,.925,.166,.113),
                                (0,.020,.987,.162,.108),(0,.017,1.038,.150,.096)],pants,fixed("pelvis"),
          cloth=.004)
    trouser_legs=[]
    for s,tag,stagger in ((1,"l",-.016),(-1,"r",.023)):
        arm=lambda v,side=tag: blend(v.z,1.135,1.285,"forearm_"+side,"upperarm_"+side)
        sweep("Jersey sleeve • "+tag,[
            (s*.119,.005,1.440,.051,.071), (s*.172,.012,1.433,.068,.077),
            (s*.225,.013,1.401,.063,.075),(s*.237,.018,1.333,.055,.064),
            (s*.241,.020,1.259,.047,.057),(s*.247,.010,1.204,.046,.048),
            (s*.251,-.008,1.150,.042,.045),(s*.254,-.022,1.075,.033,.035),
            (s*.251,-.028,1.027,.029,.029),
        ],red,arm,72,9,.0036)
        for i,mat in enumerate(bands):
            z=1.031+.006*i
            sweep("World championship cuff",[(s*.251,-.027,z,.0332,.034),(s*.251,-.027,z+.004,.0334,.034)],
                  mat,fixed("forearm_"+tag),64,3)
        sweep("Glove • back and palm "+tag,[
            (s*.250,-.027,1.042,.027,.030),(s*.253,-.032,.999,.036,.025),
            (s*.251,-.046,.958,.033,.022),(s*.247,-.048,.945,.025,.018),
        ],glove,fixed("hand_"+tag),48)
        for j in range(4):
            x=s*(.225+j*.016)
            tube("Finger "+tag,[(x,-.042,.967),(x,-.041,.941),(x-s*.003,-.051,.924+j*.003),
                               (x-s*.006,-.063,.927+j*.003)],(.011,.010,.008,.005),glove,"hand_"+tag)
        tube("Thumb "+tag,[(s*.229,-.029,.996),(s*.210,-.041,.970),(s*.211,-.063,.951)],
             (.013,.011,.008),glove,"hand_"+tag)

        legs=lambda v,side=tag: blend(v.z,.47,.62,"calf_"+side,"thigh_"+side)
        trouser_legs.append(sweep("Pants • tapered leg "+tag,[
            (s*.092,.012,.957,.075,.093),(s*.097,.024,.890,.095,.110),
            (s*.106,.022+stagger,.810,.093,.100),(s*.118,.006+stagger,.717,.081,.087),
            (s*.122,-.014+stagger,.635,.071,.073),(s*.126,-.017+stagger,.545,.067,.069),
            (s*.131,-.012+stagger,.486,.067,.064),(s*.136,.004+stagger,.368,.061,.058),
            (s*.147,.016+stagger,.241,.054,.054),(s*.151,.019+stagger,.145,.045,.044),
            (s*.151,.015+stagger,.083,.044,.047),
        ],pants,legs,72,9,.0071))
        sweep("Knee guard • "+tag,[(s*.126,-.071+stagger,.463,.044,.019),(s*.126,-.078+stagger,.500,.058,.022),
            (s*.123,-.079+stagger,.550,.060,.025),(s*.121,-.074+stagger,.594,.043,.014)],glove,legs,54,8,.002)
        for name, mat, sections in (
            ("grippy sole",glove,[(-.169,.028,.041,.009),(-.119,.028,.053,.015),(-.040,.029,.050,.016),
                                  (.059,.031,.042,.015),(.106,.033,.031,.009)]),
            ("microfiber upper",shoe,[(-.166,.044,.030,.013),(-.114,.051,.048,.022),(-.045,.067,.048,.036),
                                     (.020,.076,.044,.053),(.081,.061,.035,.040),(.107,.048,.029,.019)])):
            sweep("DH shoe • "+name,[((s*.151),y+stagger,z,w,h) for y,z,w,h in sections],
                  mat,fixed("foot_"+tag),54,9)
        for i in range(5):
            y=-.082+i*.019+stagger
            z=.086+i*.005
            tube("Laces",[ (s*.151-.028,y,z),(s*.151,y+.009,z+.006),(s*.151+.028,y+.015,z)],
                 (.0015,.0017,.0015),lace,"foot_"+tag,(0,0,1))

    bpy.context.view_layer.objects.active=yoke
    for leg in trouser_legs:
        weld=yoke.modifiers.new("Sewn trouser panels","BOOLEAN")
        weld.operation="UNION"
        weld.solver="EXACT"
        weld.object=leg
        bpy.ops.object.modifier_apply(modifier=weld.name)
        weights.pop(leg)
        bpy.data.objects.remove(leg,do_unlink=True)
    yoke.name="Trousers • fitted geometry and stitched seams"
    for polygon in yoke.data.polygons:
        polygon.use_smooth=True
    seam=yoke.vertex_groups.new(name="Hip smoothing")
    for v in yoke.data.vertices:
        amount=exp(-((v.co.z-.890)/.064)**4)
        if amount>.03:
            seam.add([v.index],amount,"REPLACE")
    smooth=yoke.modifiers.new("Smooth blend at hip seams","SMOOTH")
    smooth.vertex_group=seam.name
    smooth.factor=.9
    smooth.iterations=4
    bpy.ops.object.modifier_apply(modifier=smooth.name)
    weights[yoke]=lambda v: (blend(v.z,.477,.578,"calf_l" if v.x>0 else "calf_r",
                                                      "thigh_l" if v.x>0 else "thigh_r")
                            if v.z<.790 else blend(v.z,.790,.917,"thigh_l" if v.x>0 else "thigh_r","pelvis"))

def armature():
    data=bpy.data.armatures.new("Rider01Armature")
    obj=bpy.data.objects.new("Rider01Display",data)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active=obj
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name,parent,head,end):
        item=data.edit_bones.new(name)
        item.head=head
        item.tail=end
        if parent:
            item.parent=data.edit_bones[parent]
        return item

    origin=(0,0,0)
    bone("root",None,origin,(0,0,.10)).use_deform=False
    bone("pelvis","root",(0,.025,.902),(0,.019,1.062))
    bone("spine","pelvis",(0,.019,1.062),(0,.002,1.298))
    bone("chest","spine",(0,.002,1.298),(0,.006,1.548))
    bone("head","chest",(0,.006,1.548),(0,.005,1.784))
    for s,tag,stagger in ((1,"l",-.016),(-1,"r",.023)):
        shoulder=(s*.179,.018,1.453)
        elbow=(s*.242,.02,1.224)
        wrist=(s*.251,-.028,1.038)
        hip=(s*.097,.02,.91)
        knee=(s*.124,-.015+stagger,.535)
        ankle=(s*.151,.019+stagger,.11)
        bone("upperarm_"+tag,"chest",shoulder,elbow)
        bone("forearm_"+tag,"upperarm_"+tag,elbow,wrist)
        bone("hand_"+tag,"forearm_"+tag,wrist,(s*.25,-.045,.944))
        bone("thigh_"+tag,"pelvis",hip,knee)
        bone("calf_"+tag,"thigh_"+tag,knee,ankle)
        bone("foot_"+tag,"calf_"+tag,ankle,(s*.151,-.10+stagger,.048))
    bpy.ops.object.mode_set(mode="OBJECT")

    for component,influences in weights.items():
        matrix=component.matrix_world.copy()
        component.parent=obj
        component.matrix_world=matrix
        modifier=component.modifiers.new("Rider01 shared anatomy","ARMATURE")
        modifier.object=obj
        modifier.use_deform_preserve_volume=True
        groups={}
        for vertex in component.data.vertices:
            for name,value in influences(matrix @ vertex.co):
                if value>1.e-5:
                    if name not in groups:
                        groups[name]=component.vertex_groups.new(name=name)
                    groups[name].add([vertex.index],value,"REPLACE")

    return obj


def action(rig, name, samples):
    pose=rig.pose.bones
    movement=bpy.data.actions.new(name)
    rig.animation_data_create().action=movement
    movement.use_fake_user=True
    relaxed={"upperarm_l":(2,6,-2),"upperarm_r":(-2,-6,2),
             "forearm_l":(-4,12,2),"forearm_r":(5,-8,2),"hand_r":(-5,0,0)}
    for frame, changes in samples:
        for part in ("spine","chest","head","upperarm_l","upperarm_r","forearm_l","forearm_r","hand_l","hand_r"):
            pose[part].rotation_mode="XYZ"
            pose[part].rotation_euler=tuple((rest+offset)*pi/180 for rest,offset in
                zip(relaxed.get(part,(0,0,0)),changes.get(part,(0,0,0))))
            pose[part].keyframe_insert("rotation_euler",frame=frame,group=part)
    return movement


def clips(rig):
    neutral={"chest":(.5,0,.5),"head":(-.7,-6.,1.6)}
    idle=action(rig,"Rider01Idle",[(1,neutral),(39,{"chest":(1.7,1.,.9),
        "head":(-.3,-5.,1.5),"upperarm_l":(1,0,-1),"upperarm_r":(.7,0,1)}),(77,neutral),
        (113,{"chest":(-.5,-.6,.15),"head":(-1.,-6.7,1.3)}),(145,neutral)])
    accent=action(rig,"Rider01IdleAccent",[(1,neutral),(33,{"chest":(0,3.,1.2),"head":(2,12.,-2.6),
        "upperarm_l":(0,.5,-3),"forearm_l":(2,0,0)}),(61,{"chest":(.45,4.,1.7),
        "head":(3,18.,-4.),"upperarm_l":(.3,0,-3.5),"forearm_l":(4,0,-1)}),
        (92,{"head":(-.7,-3.,1.)}),(112,neutral)])
    for movement in (idle,accent):
        rig.animation_data.action=None
        track=rig.animation_data.nla_tracks.new()
        track.name=movement.name
        track.strips.new(movement.name,1,movement)
        track.mute=True
    rig.animation_data.action=idle


def studio():
    scene=bpy.context.scene
    scene.render.engine="BLENDER_EEVEE"
    scene.render.resolution_x=1200
    scene.render.resolution_y=1600
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.view_settings.view_transform="AgX"
    scene.world=bpy.data.worlds.new("Review environment")
    scene.world.color=(.23,.24,.28)
    for name,pos,power,tint,size in (
        ("Key",(-2,-3.3,3.4),335,(1,.90,.84),3.4),
        ("Fill",(2.2,-2.3,2.45),135,(.80,.89,1),2.8),
        ("Rim",(.2,2.1,2.9),290,(.94,.97,1),2.5)):
        light=bpy.data.lights.new(name,"AREA")
        light.energy=power
        light.color=tint
        light.shape="DISK"
        light.size=size
        o=bpy.data.objects.new(name,light)
        bpy.context.collection.objects.link(o)
        o.location=pos
        o.rotation_euler=(Vector((0,0,1.1))-o.location).to_track_quat("-Z","Y").to_euler()
    camera=bpy.data.cameras.new("Review camera")
    camera.type="ORTHO"
    o=bpy.data.objects.new("Review camera",camera)
    bpy.context.collection.objects.link(o)
    scene.camera=o
    for name,pos,center,view in (
        ("Front",(.08,-3.8,1.42),(0,0,.96),2.04),
        ("Quarter",(1.99,-3.4,1.63),(0,0,.95),2.06),
        ("Portrait",(.58,-3.1,1.94),(0,-.02,1.565),.70)):
        o.location=pos
        o.rotation_euler=(Vector(center)-o.location).to_track_quat("-Z","Y").to_euler()
        camera.ortho_scale=view
        scene.render.filepath=str(OUT/(name+".png"))
        bpy.ops.render.render(write_still=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    OUT.mkdir(parents=True,exist_ok=True)
    scene=bpy.context.scene
    scene.render.fps=30
    scene.frame_end=145
    scene.unit_settings.system="METRIC"
    global skin,eyes,hair,jersey,cuff,red,pants,glove,shoe,lace,bands
    skin=pbr("Skin • painted tone",(.56,.289,.181),.47)
    skin.node_tree.nodes.get("Principled BSDF").inputs["Subsurface Weight"].default_value=.075
    skin.node_tree.nodes.get("Principled BSDF").inputs["Subsurface Scale"].default_value=.014
    eyes=pbr("Eye • warm grey iris",(.56,.51,.48),.27)
    hair=pbr("Hair • medium brown",(.083,.049,.029),.57)
    for mat in (skin,eyes,hair):
        attribute=mat.node_tree.nodes.new("ShaderNodeVertexColor")
        attribute.layer_name="Tint"
        mat.node_tree.links.new(attribute.outputs["Color"],mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"])
    red=pbr("Jersey • red technical knit",(.51,.021,.025),.67,cloth=True)
    jersey=pbr("Jersey • 4096 race graphic",(.53,.023,.027),.67,"Jersey.png",True)
    cuff=pbr("Cuff • red ribbed knit",(.38,.017,.020),.78,cloth=True)
    pants=pbr("Trousers • dark technical fabric",(.025,.029,.035),.78,cloth=True)
    glove=pbr("Protection • charcoal",(.016,.018,.024),.65,cloth=True)
    shoe=pbr("Shoe • smooth charcoal",(.036,.038,.047),.62)
    lace=pbr("Lace • woven dark silver",(.077,.081,.096),.79)
    bands=[pbr("Champion cuff "+str(i),color,.66,cloth=True) for i,color in enumerate(
        ((.02,.16,.45),(.029,.032,.039),(.71,.029,.026),(.80,.43,.034),(.026,.36,.13)))]
    anatomy()
    outfit()
    rig=armature()
    clips(rig)
    scene.frame_set(1)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Rider01Display.blend"))
    bpy.ops.export_scene.gltf(filepath=str(OUT/"Rider01Display.glb"),export_format="GLB",
        export_animations=True,export_animation_mode="ACTIONS",export_apply=True)
    studio()


if __name__=="__main__":
    main()
