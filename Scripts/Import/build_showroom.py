"""Build the showroom surface materials with UnrealEditor-Cmd -AllowCommandletRendering -run=pythonscript."""
import unreal as ue

ROOT = "/Game/RidgeRide/UI/Selection/Turntables"
MEL = ue.MaterialEditingLibrary
P = ue.MaterialProperty

NOISE = """
struct Grain {
    float hash(float2 p) {
        float3 a = frac(p.xyx * float3(.1031,.1030,.0973));
        a += dot(a,a.yzx+33.33);
        return frac((a.x+a.y)*a.z);
    }
    float n(float2 p) {
        float2 i=floor(p), f=frac(p);
        f=f*f*(3.-2.*f);
        return lerp(lerp(hash(i),hash(i+float2(1,0)),f.x),
                    lerp(hash(i+float2(0,1)),hash(i+1),f.x),f.y);
    }
    float plaster(float2 p) {
        return .32*n(p*2.2)+.24*n(p*9)+.21*n(p*27)+.14*n(p*69)+.09*n(p*148);
    }
};
Grain grain;
"""

FLOOR = NOISE + """
// UVs are metres in the room, independent of capture yaw and zoom.
float2 p = UV;
float d = length(p * float2(.69, .97));
float pool = .075+.925*exp(-d*d*.49);
float mottling = grain.plaster(p);
float pores = grain.n(p*182.);
float stone = .53 + .82*mottling + .12*pores;
float joint = min(abs(frac(p.x*.5+.28)-.5),abs(frac(p.y*.5+.15)-.5));
stone *= .85+.15*smoothstep(0,.0015+fwidth(joint),joint);
// Broad ambient occlusion under the rider and contact patches in room coordinates.
float2 sole = (float2(abs(p.x),p.y)-float2(.155,.03))*float2(7.,4.5);
float contact = .48*exp(-dot(sole,sole));
float2 a = p-ContactA.xy, b = p-ContactB.xy;
contact += .68*(exp(-dot(a,a)*57.) + exp(-dot(b,b)*57.));
return float3(.123,.131,.15)*stone*pool*(1.-saturate(contact));
"""

WALL = NOISE + """
// A single inward-facing surface contains both the frame and its view.
float side = floor((UV.x+4.)/8.);
float2 p = float2(UV.x-side*8.,6.-UV.y);
float2 q = float2(abs(p.x),p.y);
float edge = saturate((3.25-q.x)*3.);
float grainValue = grain.plaster(p);
float light = .34+.66*exp(-.19*dot(p-float2(0,1.6),p-float2(0,1.6)));
float3 wall = float3(.032,.030,.032)*light*(.72+.58*grainValue);
wall *= (.48+.52*edge)*(.42+.58*smoothstep(0.,.22,q.y));
if(q.y < .035) wall *= .28;
if(q.x > 2.09 || side > .5) {
    float x = frac((p.x+.011)*4.);
    wall *= (.38+.62*smoothstep(.012,.035,x))*(.82+.24*grain.n(float2(p.x*120.,p.y*2.)));
    wall += float3(.031,.014,.006)*exp(-8.*abs(q.x-2.16))*exp(-2.*abs(q.y-1.78));
    if(abs(q.x-2.16)<.006 && q.y>.13 && q.y<2.82) wall += float3(.4,.235,.11);
}
if(side>.5) return wall;
float2 aperture = float2(1.975,.308);
float2 delta = abs(p-float2(0,1.99))-aperture;
float dist = max(delta.x,delta.y);
if(dist < 0.) {
    float2 t = (p-float2(0,1.99))/aperture;
    float2 uv = float2(.5+.499*t.x,.486-.203*t.y);
    float3 peaks = Texture2DSample(Panorama,PanoramaSampler,uv).rgb;
    float rim = .48+.52*smoothstep(0.,.045,-dist);
    return rim*(peaks*float3(1.02,1.08,1.05)+float3(.038,.036,.033))*(1.-.26*t.x*t.x);
}
if(dist<.056) return float3(.006,.005,.006) + .016*exp(-420*abs(dist-.041));
return wall + float3(.03,.017,.009)*exp(-8*dist);
"""


def build(name, code, window):
    path = ROOT + "/" + name
    if ue.EditorAssetLibrary.does_asset_exist(path):
        material = ue.EditorAssetLibrary.load_asset(path)
        MEL.delete_all_material_expressions(material)
    else:
        material = ue.AssetToolsHelpers.get_asset_tools().create_asset(name, ROOT, ue.Material, ue.MaterialFactoryNew())
    if window:
        material.set_editor_property("shading_model", ue.MaterialShadingModel.MSM_UNLIT)
    def node(kind, x, y):
        return MEL.create_material_expression(material, kind, x, y)
    uv = node(ue.MaterialExpressionTextureCoordinate, -700, -150)
    expr = node(ue.MaterialExpressionCustom, -340, -150)
    expr.set_editor_property("code", code)
    expr.set_editor_property("output_type", ue.CustomMaterialOutputType.CMOT_FLOAT3)
    nodes = {"UV": uv}
    if window:
        tex = node(ue.MaterialExpressionTextureObject, -720, 110)
        tex.set_editor_property("texture", ue.EditorAssetLibrary.load_asset(ROOT + "/T_AlpineWindow"))
        nodes["Panorama"] = tex
    else:
        for index, name in enumerate(("ContactA", "ContactB")):
            param = node(ue.MaterialExpressionVectorParameter, -720, 90 + 190 * index)
            param.set_editor_property("parameter_name", name)
            param.set_editor_property("default_value", ue.LinearColor(50, 50, 0, 1))
            nodes[name] = param
    inputs = []
    for label in nodes:
        item = ue.CustomInput()
        item.set_editor_property("input_name", label)
        inputs.append(item)
    expr.set_editor_property("inputs", inputs)
    for label, source in nodes.items():
        if not MEL.connect_material_expressions(source, "", expr, label):
            raise RuntimeError("Missing input " + label)
    MEL.connect_material_property(expr, "", P.MP_EMISSIVE_COLOR if window else P.MP_BASE_COLOR)
    if not window:
        for prop, value, y in [(P.MP_ROUGHNESS, .91, 70), (P.MP_SPECULAR, .055, 200)]:
            scalar = node(ue.MaterialExpressionConstant, -300, y)
            scalar.set_editor_property("r", value)
            MEL.connect_material_property(scalar, "", prop)
    MEL.recompile_material(material)
    if not ue.EditorAssetLibrary.save_loaded_asset(material, only_if_is_dirty=False):
        raise RuntimeError(path)


build("M_ShowroomSlate", FLOOR, False)
build("M_ShowroomWall", WALL, True)
