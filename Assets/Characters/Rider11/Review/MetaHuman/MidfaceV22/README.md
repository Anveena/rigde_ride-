# Rider11 · 尽墨for车 · MetaHuman V22 面中部复验

2026-12-12，UE 5.9，Windows，RTX 4090。采用 V22 作为静态造型候选，[V9](../BrowsV9/README.md) 保留作返工前的对照。参考为[用户提供的正面镜像照](../../../../../../Research/Characters/Promoters/尽墨for车/README.md)。身高约束沿用 176 cm 的制作假设。

[正面](v22-front.png) · [左前斜](v22-left-quarter.png) · [右前斜](v22-right-quarter.png) · [低机位](v22-low-angle.png) · [八机位](comparison.png) · [本机对照](../../../../../../Saved/Reports/Assets/Rider11MetaHuman/20261212-midface-v22/Final/midface.png) · [可编辑源资产](../../../Source/Rider11MetaHumanV22.zip)

## 修形取舍

- 在 V9 上先改颧部、脸颊和鼻部，保留眉毛。V11 的颧下阴影减弱，但鼻尖仍遮住鼻孔。V12 的眉尾过长，V13 眉头斜压。
- V14 至 V16 比较鼻尖、鼻底和鼻翼的相对位置，保留颧下的软组织过渡。V14 和 V15 的眉身过重，V16 的鼻尖上抬过多。
- V17 至 V19 统一几何后对比三款眉毛。M_Wide 整体太宽，M_FlatThick 在内侧堆积。沿用 V18 的 M_Thick，在 V20、V21 中改变眉头间距、眉峰到眉尾的落差，补偿眼睑联动，并在 V16 和 V18 的鼻部之间继续调整。
- 采纳 V22。它在 V20 上进一步抬起眉头、下调眉峰，保留外侧清楚的折角和鼻翼位置。

## 骑手与保真度 Skill 复核

[固定机位规范](../../../../../../.agents/skills/ridge-rider-model-qa/SKILL.md#角色模型验收)的七个角度外加俯仰角 −12° 的低机位。三版均为编辑器中立脸，每张输出 3840 × 2160，水平视角 31°，俯视距离 116 cm，其他 108 cm。灯光强度乘 0.38，曝光偏移 −1.6 EV。对照图按双眼中点和间距等比取景，原照约 120 像素瞳距，UE 约 466 像素。机位、表情及光照差异保留。

| 检查 | 结果 | V9 与 V22 的差异 |
| --- | --- | --- |
| 颧部过渡 | 通过 | 颧部相对下脸颊的平均前向差从 16.35 降至 10.94 mm，正面和左右斜侧的颧下暗带减弱。 |
| 眉形 | 部分改善 | 眉头上移 3.02 / 2.42 mm，眉尾向内收 4.09 / 3.73 mm，外侧转折更清楚。末端仍比参考中画面右侧的眉尾稍细。 |
| 鼻部 | 正面改善，侧面缺参考 | 鼻尖相对鼻翼的高度从 1.34 增至 5.67 mm，鼻翼控制点间距从 36.86 缩至 32.19 mm。正面能看到两侧开口，低机位复查鼻底连续。 |
| 控制点与网格 | 通过 | 眼睑最大位移 0.587 mm，口周与下巴受检点 0 mm。三版头身网格的顶点、三角面和材质槽计数相同。[24 张图像检查](image-checks.json)无近黑或头顶触边提示。UE 重启复读 V22 后，全部 79 个控制点与出图时一致。 |
| 身份和动态表现 | 缺参考 / 未验证 | 缺少侧面、仰视及高清原照。高分辨率源贴图、绑定、正式组装、眨眼抬眉和游戏内表现均未验收。未改主游戏资源。 |

上述数据来自[重新加载的三维控制点](report.json)，只作版本比较。颧部数值取两侧 66、23 对 2、29 的平均前向差，鼻尖高度取 64 对 67、45 的平均高度差。它们无法换算为照片中本人的骨骼尺寸或鼻孔真实角度。

## 复建

[评审工程](../../../../../../Saved/CharacterQuality/CharacterQuality.uproject)打开 `/Game/CharacterReview/Rider11MetaHumanV22`。归档内的 uasset SHA-256 为 `a3bd687bffe52397ea707cefe7acf9ee2d80654e38a316df5455b293ce7eeb87`，恢复时保留原来的 Content/CharacterReview 路径，并使用同版 MetaHuman Creator 核心数据。按 [V4 说明](../README.md#复跑)运行[构建脚本](../../../../../../Scripts/Assets/Characters/build_rider11_metahuman.py)，把 `RIDGE_RIDER_PHASE` 改为 `face_review`。脚本保留已有同名资产。中间批次分别使用 `midface`、`rotate`、`balanced`、`angular`，每批位移相对本批首项。最终批次以 V9 为基准。报告完成后运行以下命令。

```powershell
./Scripts/Validation/Build-Rider11BrowSheet.ps1 -ReviewDirectory $latest.FullName -Labels v9,v22 -Midface
./Scripts/Validation/Build-Rider11BrowSheet.ps1 -ReviewDirectory $latest.FullName -Labels v9,v22
```
