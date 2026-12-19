# Jackson Goldstone · V5 静态造型评审

2026-12-12，Windows，UE 5.9，RTX 4090。[源资产](../../Source/Rider02V5.zip)内 uasset SHA-256 为 `821475c45852ec160613c927b30b3fcb3e1fdc1bf9f85fa027ffce2e318b6383`。

[正面](v5-front.png) · [左前斜](v5-left-quarter.png) · [右前斜](v5-right-quarter.png) · [全身](v5-body-000.png) · [15 机位对照](comparison.png) · [本机肖像对照](../../../../../Saved/Reports/Assets/Rider02MetaHuman/20261212-v05/Final/portraits.png) · [完整批次](../../../../../Saved/Reports/Assets/Rider02MetaHuman/20261212-v05/review.md)

## 依据与取舍

[项目参考照与出处](../../../../../Research/Characters/Bikes/Jackson%20Goldstone/README.md)的三份文件均已校验。UCI 正面照用于闭嘴微笑的唇线、头发和颈肩比例。Syndicate 肖像用于核对眉眼、鼻翼和面颊，帽子遮挡发际线，露齿大笑改变了眼睑、嘴角和颊部。林中骑行照只补充装备背景。照片没有写入角色贴图。

- 独立比较 Orlando 和 Mateo 的预设副本，分别有 125 和 85 个面部控制点，不在两个预设间直接比较编号。取前者的眼睛、皮肤及头脸作为起点。未使用 Rider11 或 Rider01 的身份资产。
- V1、V2 同一脸型分别试用分层发和短发上梳，后者更贴近正面赛服照。V3 收窄下颌和颈部，调整嘴角、眉弓和身体尺寸。V4 修正耳廓和脸颊，换较厚的眉毛。
- V5 降低眉毛黑色素参数，调高眼睑，调整鼻翼和下唇，收拢耳廓并修正肩颈。以此版作为下一次静态造型的起点。试配目标为身高 178 cm、颈围 35.8 cm、胸围 94 cm、腰围 75 cm、臀围 94 cm。没有用这些数值推断本人尺寸。

## 骑手与保真度 Skill 复核

[固定机位规范](../../../../../.agents/skills/ridge-rider-model-qa/SKILL.md#角色模型验收)的七张头部与八张全身视图。V4、V5 各 15 张，单视口离屏截图 3840 × 2160，水平视角 31°，头部拍摄距离 120 cm，全身 680 cm。头部机位以最高控制点下方 11.6 cm 为中心，俯视上移 1 cm。四盏灯乘 0.38，曝光偏移 −1.85 EV。

| 检查 | 状态 | 依据与限制 |
| --- | --- | --- |
| 可编辑源资产 | 通过 | [UE 回读](report.json)记录面部 33,845 顶点、身体 30,455 顶点。重启后核对 V5 的 125 个控制点与体型目标。 |
| 4K 机位覆盖 | 通过 | [图像统计](image-checks.json)将两版 270° 侧视标为近黑，复核原图可见完整侧面，人物窄、背景占比大。全身均为参考姿。 |
| 近景外观 | 需返工 | V5 的眉弓、颧部仍较硬，发梢比参考贴头，后颈缺少向外翻卷的发束。微笑比照片克制。 |
| 形变复核 | 已复查 | V4 到 V5 眼睑、鼻尖、下巴最大位移为 2.71 / 3.12 / 3.54 mm，超过本次提示线。颈长变化带动头部，取 6、12、58 号参考点的平均平移量，垂直分量约 2.24 mm。扣除三轴平移后分别约 0.47 / 1.21 / 1.56 mm。原始标记保留。 |
| 试穿服 | 需返工 | 正面画面左侧上臂靠肩处和腹部仍有露肤。调整肩宽和臂围后未消除。默认衣装不能作为比赛服签收。 |
| 身份与装备 | 缺参考 | 缺同版正侧背、无帽侧面和护具细节。背面轮廓和配色为估算。 |
| 动态及游戏入口 | 未验证 | 未绑定、未正式组装、无高分辨率源贴图。选人、骑行动作、跟车和分屏未验收。 |

## 复跑

在工程根目录运行。使用带 MetaHuman Creator 核心数据、PythonScriptPlugin 和 ReviewStudio 的本地评审工程，`$Editor` 由本机环境提供。[构建脚本](../../../../../Scripts/Assets/Characters/build_rider02_metahuman.py)按依赖生成缺少的版本，已有同名资产保留。阶段为 `sources`、`fit`、`slim`、`review` 和 `final`。

```powershell
$project = (Resolve-Path 'Saved/CharacterQuality/CharacterQuality.uproject').Path
$script = (Resolve-Path 'Scripts/Assets/Characters/build_rider02_metahuman.py').Path
$env:RIDGE_RIDER_PHASE = 'final'
Start-Process -FilePath $Editor -ArgumentList @(
    ('"' + $project + '"'), ('-ExecutePythonScript="' + $script + '"'),
    '-RenderOffScreen', '-Unattended', '-NoSplash', '-corelimit=4'
) -WindowStyle Hidden -Wait
$latest = Get-ChildItem Saved/CharacterQuality/Saved/RiderReview -Directory |
    Sort-Object Name -Descending | Select-Object -First 1
./Scripts/Validation/Build-Rider02PortraitSheet.ps1 -ReviewDirectory $latest.FullName
./Scripts/Validation/Build-HeadReviewSheet.ps1 -ReviewDirectory $latest.FullName
```
