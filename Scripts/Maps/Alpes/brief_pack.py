"""Pack one self-contained artist brief per team. Run after asset_brief.py."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import csv
import json
import re
import struct

game=Path(__file__).resolve().parents[3]
root=game/"Assets"/"Maps"/"Alpes"/"Placement"
captures=game/"Saved/Maps/Alpes"/"Snow"
output=game/"Saved"/"Reports"/"Assets"/"Environment"
output.mkdir(exist_ok=True,parents=True)
doc=(game/"Docs"/"Maps"/"Alpes"/"赛道环境精模清单.md").read_text(encoding="utf-8")
# Convert repository links to paths inside the standalone brief.
doc=doc.replace("../../../Assets/Maps/Alpes/Placement/Placement.csv","Placement.csv")
doc=doc.replace("../../Art/Standards/模型验收通用约定.md","通用约定.md")
for n in (1,2):
    doc=doc.replace(f"../../../Assets/Environment/Vegetation/Foliage0{n}/Export/", "Models/")
    doc=doc.replace(f"Scripts/Assets/Environment/foliage0{n}.py", f"Source/foliage0{n}.py")
header,common=doc.split("## 看懂尺寸")
common="## 看懂尺寸"+common.split("## A ·")[0]
review="## 交付和验收"+doc.split("## 交付和验收")[1]
rows=list(csv.DictReader((root/"Placement.csv").read_text(encoding="utf-8-sig").splitlines()))
crc=struct.unpack_from("<I",(captures/"Alpes.trails").read_bytes(),20)[0]
assert len(rows)==415 and all(r["trail_crc32"]==f"{crc:08x}" for r in rows)
assert {r["task"] for r in rows}<=set(re.findall(r"^\| ([A-F]\d\d) ",doc,re.M))
groups={
    'A':('林地障碍','按 L272 做可装配的 A01 与 A02，交粗端和梢端净空叠图。',['Windthrow','Deadfall']),
    'B':('植被','从包内原件派生一株 B01 比赛候选，列出每级三角数与材质槽。',['Trees','Thicket']),
    'C':('冰川与岩沟','各做一个 C01 和 C02，交来车方向 20 米与 50 米剪影对比。',['Serac','Ridge']),
    'D':('赛事设施','按 T01 做一组色带与两端杆，核对绳顶高度、接缝和坡面高差。',['Glacier','Ridge','TrailGuide']),
    'E':('地表材质','先交 E01 压雪、松雪及浅车辙的可平铺材质和实尺测试平面。',['Glacier','Ridge','Trees']),
    'F':('远景建筑','本轮只交可核实的位置、比例与视线参考表，标明来源和置信度。暂不制作模型。',['Thicket']),
}
template={"units":"UE cm","asset_id":"","variant":"","version":"",
          "anchors":[{"name":"","parent":"","xyz_cm":[None]*3,"rotation_deg_xyz":[None]*3}],
          "lod_triangles":[],"materials":[],"source":"","license":"","ue_tested":False}
packages=[]
for key,(title,first,images) in groups.items():
    part=doc.split("## "+key+" · ")[1].split("\n## ")[0]
    info=f"# {key} 组 · {title}\n\n{first}\n\n"
    info+="只处理本组。地图组保留地形、摆放、代码和碰撞的修改权。请写入自己的新目录。截图为灰盒机位和尺度参考。\n\n"
    info+=common+"## "+key+" · "+part+"\n"+review
    package=output/f"{key}-{title}.zip"
    with ZipFile(package,'w',ZIP_DEFLATED) as z:
        z.writestr("00-任务单.md",info)
        z.writestr("anchors.template.json",json.dumps(template,ensure_ascii=False,indent=2))
        z.write(root/"Placement.csv","Placement.csv")
        z.write(game/"Docs"/"Art"/"Standards"/"模型验收通用约定.md","通用约定.md")
        for image in images: z.write(captures/(image+'.png'),image+'.png')
        if key=='B':
            for n in (1,2):
                for partname,ext in [('Source','py'),('Models','glb')]:
                    file = (game / "Scripts/Assets/Environment" / f"foliage0{n}.py" if ext == "py"
                            else game / "Assets/Environment/Vegetation" / f"Foliage0{n}/Export/Foliage0{n}.glb")
                    z.write(file,partname+'/'+file.name)
    with ZipFile(package) as z:
        assert z.testzip() is None
        assert z.read("00-任务单.md").decode().startswith("# "+key)
    packages.append(package)
with ZipFile(output/"SnowLine-Environment.zip","w",ZIP_DEFLATED) as z:
    z.writestr("00-赛道环境精模清单.md",doc.replace(
        "[Foliage01.glb](Models/Foliage01.glb)","Foliage01.glb（B 组包）").replace(
        "[Foliage02.glb](Models/Foliage02.glb)","Foliage02.glb（B 组包）"))
    z.write(root/"Placement.csv","Placement.csv")
    z.write(game/"Docs"/"Art"/"Standards"/"模型验收通用约定.md","通用约定.md")
    for package in packages: z.write(package,package.name)
print('Verified',len(packages),'briefs,',len(rows),'records')
