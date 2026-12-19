# Rider11 · 尽墨for车

## MetaHuman 人物重建

当前静态造型候选为 UE 5.9 MetaHuman Character 的 Rider11MetaHumanV29。在[角色评审工程](../../../Saved/CharacterQuality/CharacterQuality.uproject)打开 `/Game/CharacterReview/Rider11MetaHumanV29`。本轮从 V22 调整眉形和下唇厚度，保留上轮体型和默认试穿服。正式组装、动画和游戏接入仍待完成。

[V29 源资产](Source/Rider11MetaHumanV29.zip) · [4K 正面](Review/MetaHuman/BrowLipV29/v29-front.png) · [4K 斜侧](Review/MetaHuman/BrowLipV29/v29-left-quarter.png) · [八机位评审与复建](Review/MetaHuman/BrowLipV29/README.md) · [V22 面中部记录](Review/MetaHuman/MidfaceV22/README.md) · [V9 眉眼记录](Review/MetaHuman/BrowsV9/README.md) · [V4 历史记录](Review/MetaHuman/README.md) · [生成脚本](../../../Scripts/Assets/Characters/build_rider11_metahuman.py)

## 早期 Blender 试配件

[可编辑场景](Source/Rider11Race.blend) · [带蒙皮与动作的 GLB](Export/Rider11Race.glb) · [首轮试配](Review/Rider11Race.md)

Rider11Race 是单独重建的试配样件。旧的 [静态稿](Review/Rider11.md) 与 [选人版](Source/README.md) 保持原用途。当前 UE 选人和比赛不加载 Race 文件。

- 参考为[用户提供的镜像照](../../../Research/Characters/Promoters/尽墨for车/README.md)。只取可见五官、偏分短发、深色开襟连帽外套与内搭。手套、袖条、背号 11、长裤、护膝和鞋为试配设计。真人年龄、身高及下巴轮廓未确认。
- 面部用项目已有的 [MakeHuman 基础拓扑](../Rider01/Source/base.obj) 的头颈与眼球区域重新塑形，沿用 [CC0 许可](../Rider01/Source/LICENSE.ASSETS.md)。未读取其他角色的身份变形，也未在模型内嵌入参考照片。服装、头发、鞋、手套、骨架与动作由[构建脚本](../../../Scripts/Assets/Characters/build_rider11_race.py)生成。
- Blender 米制，脚下为原点，−Y 前、+X 为人物左、+Z 上。GLB 采用 glTF 坐标约定，回读到 Blender 检查。33 关节、12 个蒙皮网格、166,440 三角面，含织物法线。尚未做比赛 LOD。
- 在 Blender 动作编辑器选择 RaceIdle、RaceLook（各 1–61 帧）或 RacePedal（1–31 帧）。30 fps，末帧重复首帧。踩踏以 Bike01 水平曲柄为起点，右脚在前。双臂双腿用两段解析 IK 离线求解，随后烘焙。动作只含骑手。

## 复建

在工程根运行，使用 Blender 5.3.1。默认读取 [Bike01](../../Vehicles/Bikes/Bike01/Export/Bike01.glb) 的 Grip、Pedal、PedalContact 和 CrankPivot。可给两个脚本传入相同的 --bike 路径锁定版本。每次复评使用新目录。

```powershell
$out = "Saved/Temp/Assets/Rider11Race"
$batch = "Saved/Reports/Assets/Rider11Race/$(Get-Date -Format yyyyMMdd-HHmmss)"
$run = @("-b", "--factory-startup", "--python-exit-code", "1", "--python")
& $env:BLENDER_EXE @run Scripts/Assets/Characters/build_rider11_race.py -- --out $out
& $env:BLENDER_EXE @run Scripts/Assets/Characters/review_rider11_race.py -- --asset "$out/Rider11Race.glb" --out "$batch/details"
& $env:BLENDER_EXE @run Scripts/Validation/render_model_review.py -- --asset "$out/Rider11Race.glb" --preset rider --forward=-Y --output "$batch/full"
python .agents/skills/ridge-model-capability-qa/scripts/inspect_asset.py "$out/Rider11Race.glb" > "$batch/structure.json"
python .agents/skills/ridge-model-fidelity-qa/scripts/check_views.py "$out/Rider11Race.glb" "$batch/full" --preset rider --coverage full
```
